"""Private child process. Each stage is supervised and has a fixed entry point."""

import importlib.util
import json
import os
import random
import sqlite3
import sys
import time
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from . import Event, Transaction, orders
from .config import Config
from .services import database, queue
from .verify import verify

EXIT = 73
LOCKED = 74


class Incomplete(Exception):
    pass


def adapter(folder, cfg):
    if cfg.adapter == "orders":
        return orders
    spec = importlib.util.spec_from_file_location(
        "registered_consumer", folder / "adapter.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def journal(folder, step, **detail):
    record = {"step": step, "time": time.monotonic(), **detail}
    with (folder / "trace").open("a", encoding="utf8") as f:
        f.write(json.dumps(record) + "\n")


def make_manifest(cfg, app):
    rng = random.Random(cfg.seed)
    items = []
    for i in range(cfg.events):
        value = app.generate(i, rng)
        if type(value) is not int or abs(value) > 2147483647:
            raise ValueError("Use a signed integer event value.")
        items.append(
            dict(
                id=str(uuid5(NAMESPACE_URL, f"commitgap/{cfg.project}/{cfg.seed}/{i}")),
                value=value,
            )
        )
    return items


def publish(folder, cfg, name, manifest, channel):
    messages = manifest + manifest[: int(cfg.scenario == "duplicate")]
    journal(folder, "submitted", submitted=len(messages))
    for n, item in enumerate(messages, 1):
        if channel:
            wire = {cfg.wire_id: item["id"], cfg.wire_value: item["value"]}
            channel.basic_publish("", name, json.dumps(wire).encode(), mandatory=True)
        if n % 25 == 0 or n == len(messages):
            journal(folder, "published", published=n)
    return messages


def consume(folder, cfg, name, schema, messages, recover):
    app = adapter(folder, cfg)
    scenario = cfg.scenario if not recover else "recovery"

    def boundary(step):
        if step == scenario:
            journal(folder, "exit requested", boundary=step)
            os._exit(EXIT)

    batch = []
    with queue(cfg, name) as ch:
        for i, expected in enumerate(messages):
            if ch:
                while True:
                    method, _, body = ch.basic_get(name, auto_ack=False)
                    if method:
                        break
                    time.sleep(0.025)
                if json.loads(body) != expected or bool(method.redelivered) != recover:
                    raise Incomplete()
                tag = method.delivery_tag
            else:
                tag = i + 1
            batch.append((tag, Event(**expected)))
            if len(batch) % 25 == 0 or len(batch) == len(messages):
                journal(
                    folder,
                    "redelivered" if recover else "received",
                    deliveries=len(batch),
                )
        boundary("crash-before-processing")
        try:
            with database(cfg, folder, schema) as (conn, cur):
                if cfg.mode == "local":
                    cur.execute("BEGIN")
                journal(folder, "transaction started")
                tx = Transaction(cur, cfg.mode != "local")
                for i, (_, event) in enumerate(batch, 1):
                    app.handle(tx, event, cfg.implementation)
                    if i == len(batch) // 2:
                        boundary("crash-mid-batch")
                boundary("crash-before-commit")
                conn.commit()
                journal(folder, "committed", handled=len(batch))
                boundary("crash-after-commit")
        except sqlite3.OperationalError as exc:
            if (
                scenario == "database-locked"
                and exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
            ):
                journal(folder, "database busy")
                os._exit(LOCKED)
            raise
        for i, (tag, _) in enumerate(batch, 1):
            if ch:
                ch.basic_ack(tag)
            if i == len(batch) or (
                scenario == "crash-mid-ack" and i == len(batch) // 2
            ):
                if ch:
                    ch.queue_declare(name, passive=True)
                journal(folder, "acknowledged", acks=i)
            if i == len(batch) // 2:
                boundary("crash-mid-ack")


def stage(folder, action, offset):
    cfg = Config.model_validate_json((folder / "config").read_text())
    schema = folder.name
    name = cfg.queue_prefix + "_" + schema
    if action == "watch":
        from .external import watch

        watch(cfg, folder)
        return
    if action == "cleanup":
        try:
            with database(cfg, folder, schema, drop=True) as (conn, _):
                conn.commit()
        finally:
            with queue(cfg, name, delete=True):
                pass
        journal(folder, "resources released")
        return
    if action == "setup":
        app = adapter(folder, cfg) if cfg.integration == "adapter" else orders
        manifest = make_manifest(cfg, app)
        with database(cfg, folder, schema, create=True) as (conn, cur):
            if cfg.integration == "adapter":
                app.setup(Transaction(cur, cfg.mode != "local"), cfg.implementation)
            conn.commit()
            if cfg.integration == "adapter":
                cur.execute(f'SELECT COUNT(*) FROM "{cfg.table}"')
            else:
                cur.execute(
                    "SELECT count(*) FROM information_schema.tables WHERE table_schema=%s",
                    (schema,),
                )
            if cur.fetchone()[0]:
                raise Incomplete()
        journal(folder, "empty database verified", effects=0)
        with queue(cfg, name, create=True) as ch:
            messages = publish(folder, cfg, name, manifest, ch)
        (folder / "messages").write_text(json.dumps(messages))
        return

    messages = json.loads((folder / "messages").read_text())
    if action in ("first", "recover"):
        consume(folder, cfg, name, schema, messages[offset:], action == "recover")
        return
    with database(cfg, folder, schema) as (_, cur):
        if action == "inspect":
            if cfg.integration != "adapter":
                # The app may have died before its own DDL became visible.
                cur.execute("SELECT to_regclass(%s)", (cfg.table,))
                if cur.fetchone()[0] is None:
                    journal(
                        folder, "projection unavailable at interruption", effects=None
                    )
                    return
            cur.execute(f'SELECT COUNT(*) FROM "{cfg.table}"')
            journal(folder, "effects after interruption", effects=cur.fetchone()[0])
            return
        columns = f'"{cfg.event_key}"'
        if cfg.value_column:
            columns += f',"{cfg.value_column}"'
        cur.execute(f'SELECT {columns} FROM "{cfg.table}" LIMIT 20001')
        rows = cur.fetchall()
        if len(rows) > 20000:
            raise Incomplete()
        result = verify(
            messages[: cfg.events],
            rows,
            cfg.expected_effects,
            cfg.value_column is not None,
        )
    with queue(cfg, name) as ch:
        if ch and ch.queue_declare(name, passive=True).method.message_count:
            raise Incomplete()
    (folder / "result").write_text(json.dumps(result))
    journal(folder, "verification completed", effects=result["actual"])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        stage(folder, sys.argv[2], int(sys.argv[3]))
    except Incomplete:
        journal(folder, "evidence incomplete")
        sys.exit(75)
    except Exception as exc:
        journal(folder, "stage error", kind=type(exc).__name__)
        sys.exit(76)
