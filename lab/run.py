"""Bounded commit/ack fault experiments on disposable local infrastructure."""
import argparse
from collections import Counter
from contextlib import closing
import json
import multiprocessing as mp
import os
from pathlib import Path
import random
import tempfile
import sqlite3
import time
from types import SimpleNamespace
from uuid import uuid4, uuid5, NAMESPACE_URL

import pika
import psycopg2
from psycopg2.extensions import connection
from backend.packet import normalize_telemetry
from simulator.load_test import generate_payload

ROOT = Path(__file__).resolve().parents[1]
CASES = ("clean", "before_commit", "after_commit", "mid_ack", "retry")
EXIT = 73


def workload(n, seed):
    random.seed(seed)
    for i in range(n):
        raw = generate_payload(i % 20)
        raw.update(timestamp=1700000000 + i, event_id=str(uuid5(NAMESPACE_URL, f"lab/{seed}/{i}")))
        packet = normalize_telemetry(raw)
        packet.pop("processed_at_gateway")
        yield packet


def check(expected, observed):
    """Compare multisets, including payload changes and unknown records."""
    want, got = Counter(expected), Counter(observed)
    if any(v != 1 for v in want.values()):
        raise ValueError("Expected manifest must have unique identities")
    return dict(missing=list(want - got), extra=list(got - want))


def fingerprint(p):
    t = p["telemetry"]
    return (p["device_id"], p["timestamp"], {**p["location"], "speed_mps": t["speed_mps"]},
            {k: t[k] for k in ("battery_pct", "operational_state")},
            {k: t[k] for k in ("source_type", "active_order", "destination")})


def canonical(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"))


def broker():
    return pika.BlockingConnection(pika.ConnectionParameters(
        host="rabbitmq", credentials=pika.PlainCredentials("lab", "isolated"),
        socket_timeout=4, blocked_connection_timeout=5, heartbeat=60))


def consume(dsn, schema, variant, fault, bodies, queue):
    # Run in a child. A hard exit skips cleanup and forces socket teardown.
    if variant == "original":
        from lab import original as worker
    else:
        from backend import worker
    worker.BATCH_SIZE = len(bodies)
    if queue:
        client = broker()
        ch = client.channel()

    sqlite = dsn.endswith(".sqlite")
    if sqlite:
        # Adapt only the bulk driver. Keep the worker's INSERT and conflict rule.
        def insert(cursor, sql, records):
            values = "(" + ",".join("?" for _ in records[0]) + ")"
            cursor.executemany(sql.replace("%s", values), records)
        worker.execute_values = insert

    class Boundary(sqlite3.Connection if sqlite else connection):
        def cursor(self):
            cur = super().cursor()
            return closing(cur) if sqlite else cur

        def commit(self):
            if fault == "before_commit":
                os._exit(EXIT)
            super().commit()
            if fault == "after_commit":
                os._exit(EXIT)

    worker.get_db_connection = lambda: sqlite3.connect(dsn, factory=Boundary) if sqlite else psycopg2.connect(
        dsn, options=f"-c search_path={schema} -c statement_timeout=5000",
        connection_factory=Boundary, connect_timeout=4)

    class Channel:
        count = 0

        def basic_ack(self, delivery_tag):
            if queue:
                ch.basic_ack(delivery_tag)
            self.count += 1
            if fault == "mid_ack" and self.count == len(bodies) // 2:
                if queue:
                    # A synchronous RPC fences earlier ACK frames on this channel.
                    ch.queue_declare(queue, passive=True)
                os._exit(EXIT)

        def basic_reject(self, **kwargs):
            raise RuntimeError(f"unexpected rejection {kwargs}")

    sink = Channel()
    for tag, body in enumerate(bodies, 1):
        method = SimpleNamespace(delivery_tag=tag)
        if queue:
            deadline = time.monotonic() + 8
            while True:
                method, _, body = ch.basic_get(queue, auto_ack=False)
                if method:
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError("missing delivery")
                time.sleep(.05)
            if fault == "recover" and not method.redelivered:
                raise RuntimeError("expected broker redelivery")
        worker.process_message(sink, method, None, body)
    if sink.count != len(bodies):
        raise RuntimeError("incomplete ACKs")
    if queue:
        client.close()


def attempt(*args):
    proc = mp.get_context("spawn").Process(target=consume, args=args)
    proc.start()
    proc.join(25)
    if proc.is_alive():
        proc.kill()
        proc.join()
        raise TimeoutError("worker timed out")
    expected = EXIT if args[3] in CASES[1:4] else 0
    if proc.exitcode != expected:
        raise RuntimeError(f"expected exit {expected}, got {proc.exitcode}")


def trial(dsn, variant, case, packets, live):
    n = len(packets)
    schema = "gap_" + uuid4().hex
    bodies = [canonical(p) for p in packets]
    if case == "retry":
        bodies.append(bodies[0])
    queue = None
    sqlite = dsn.endswith(".sqlite")
    db = sqlite3.connect(dsn, isolation_level=None) if sqlite else psycopg2.connect(dsn, connect_timeout=4)
    with closing(db), closing(db.cursor()) as cur:
        if not sqlite:
            db.autocommit = True
            cur.execute(f"CREATE SCHEMA {schema}")
        try:
            ddl = "lab/original.sql" if variant == "original" else "telemetry/init.sql"
            sql = (ROOT / ddl).read_text()
            if sqlite:
                cur.executescript(sql.replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN"))
            else:
                cur.execute(f"SET search_path TO {schema}")
                cur.execute(sql)
            if live:
                client = broker()
                ch = client.channel()
                ch.queue_declare(schema, arguments={"x-expires": 120000})
                queue = schema
                ch.confirm_delivery()
                for body in bodies:
                    ch.basic_publish("", queue, body, mandatory=True)
            start = time.monotonic()
            attempt(dsn, schema, variant, case, bodies, queue)
            cur.execute("SELECT count(*) FROM drone_telemetry_records")
            at_exit = cur.fetchone()[0]
            pending = []
            if case in CASES[1:4]:
                pending = bodies[n // 2:] if case == "mid_ack" else bodies
                attempt(dsn, schema, variant, "recover", pending, queue)
            elapsed = round((time.monotonic() - start) * 1000, 2)
            if queue and ch.queue_declare(queue, passive=True).method.message_count:
                raise RuntimeError("undrained queue")
            cur.execute("SELECT * FROM drone_telemetry_records")
            rows = cur.fetchall()
            if sqlite:
                rows = [r[:2] + tuple(json.loads(x) for x in r[2:5]) + r[5:] for r in rows]
            keyed = variant == "keyed"
            diff = check((canonical(fingerprint(p) + ((p["event_id"],) if keyed else ()))
                          for p in packets), map(canonical, rows))
            # Compare exact excess record identities too. Order within a batch
            # is immaterial, except for the ACK prefix in the mid-ACK case.
            surplus = {"retry": packets[:1], "after_commit": packets,
                       "mid_ack": packets[n // 2:]}.get(case, []) if not keyed else []
            ok = (not diff["missing"] and Counter(diff["extra"]) ==
                  Counter(canonical(fingerprint(p)) for p in surplus)
                  and at_exit == (0 if case == "before_commit" else n + int(case == "retry" and not keyed)))
            return dict(variant=variant, case=case, sent=len(bodies), rows_at_exit=at_exit,
                        replayed=len(pending), final_rows=len(rows), missing=len(diff["missing"]),
                        excess=len(diff["extra"]), wall_ms=elapsed, expected_outcome=ok,
                        sample=(diff["missing"] + diff["extra"])[:1])
        finally:
            if sqlite:
                cur.execute("DROP TABLE IF EXISTS drone_telemetry_records")
            else:
                cur.execute(f"DROP SCHEMA {schema} CASCADE")
            if queue:
                ch.queue_delete(queue)
                client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="dedicated Compose broker")
    parser.add_argument("--size", type=int, choices=range(2, 101), default=20, metavar="2..100")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--repeat", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        dsn = str(Path(temp) / "run.sqlite")
        version = "SQLite " + sqlite3.sqlite_version
        if args.live:
            dsn = "host=labdb user=lab password=isolated dbname=gaplab connect_timeout=4"
            with closing(psycopg2.connect(dsn)) as db:
                version = "PostgreSQL " + str(db.server_version)
        experiment(args, dsn, version)


def experiment(args, dsn, version):
    report = dict(database=version, transport="rabbitmq" if args.live else "model",
                  size=args.size, seed=args.seed, results=[])
    packets = list(workload(args.size, args.seed))
    print("transport", report["transport"], version, "events", args.size)
    for i in range(args.repeat):
        for case in CASES:
            for variant in (("keyed", "original") if i % 2 else ("original", "keyed")):
                r = trial(dsn, variant, case, packets, args.live)
                report["results"].append(r)
                print(f"{variant:8} {case:14} rows={r['final_rows']:3} missing={r['missing']:3} "
                      f"excess={r['excess']:3} {'OK' if r['expected_outcome'] else 'FAIL'}", flush=True)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    if not all(x["expected_outcome"] for x in report["results"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
