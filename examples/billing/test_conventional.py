"""Ordinary pytest integration with direct Pika and psycopg2 assertions."""

import json
import os
import random
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest

pytestmark = pytest.mark.skipif(
    "rabbitmq" not in os.getenv("COMMITGAP_TEST_MODES", ""),
    reason="Requires isolated services",
)
HERE = Path(__file__).parent


def exercise(policy, n, point, tmp_path):
    import pika
    import psycopg2

    start = time.monotonic()
    ns = "billing_" + uuid4().hex
    env = dict(
        os.environ,
        PGHOST="127.0.0.1",
        PGHOSTADDR="127.0.0.1",
        PGPORT="55432",
        PGUSER="commitgap",
        PGDATABASE="commitgap_test",
        PGPASSWORD=os.environ["COMMITGAP_DB_PASSWORD"],
        PGOPTIONS="-c search_path=" + ns,
        QUEUE_NAME=ns,
        WRITE_POLICY=policy,
        AMQP_PORT="55672",
        AMQP_PASSWORD=os.environ["COMMITGAP_BROKER_PASSWORD"],
        EVIDENCE=str(tmp_path / (ns + ".jsonl")),
    )
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=55432,
        dbname="commitgap_test",
        user="commitgap",
        password=env["PGPASSWORD"],
    )
    rng = random.Random(42)
    events = [
        dict(
            id=str(uuid5(NAMESPACE_URL, f"commitgap/billing/42/{i}")),
            value=rng.randint(100, 50000),
        )
        for i in range(n)
    ]
    with (
        closing(conn),
        conn.cursor() as cur,
        closing(
            pika.BlockingConnection(
                pika.ConnectionParameters(
                    host="127.0.0.1",
                    port=55672,
                    virtual_host="commitgap_test",
                    credentials=pika.PlainCredentials(
                        "commitgap", env["AMQP_PASSWORD"]
                    ),
                )
            )
        ) as client,
    ):
        conn.autocommit = True
        ch = client.channel()
        ch.queue_declare(ns, durable=True, arguments={"x-expires": 300000})
        try:
            cur.execute(f"CREATE SCHEMA {ns}")
            ch.confirm_delivery()
            for event in events:
                ch.basic_publish("", ns, json.dumps(event).encode(), mandatory=True)
            if point:
                code = subprocess.run(
                    [sys.executable, HERE / "probe.py"],
                    env=env | {"BREAK_AT": point},
                    timeout=30,
                ).returncode
                assert code == 73
                cur.execute(f"SELECT count(*) FROM {ns}.charges")
                assert cur.fetchone()[0] == min(10, n)
            subprocess.run(
                [sys.executable, HERE / ("probe.py" if point else "worker.py")],
                env=env,
                check=True,
                timeout=30,
            )
            assert ch.queue_declare(ns, passive=True).method.message_count == 0
            cur.execute(f"SELECT reference,cents FROM {ns}.charges")
            actual = cur.fetchall()
            if point:
                trace = [
                    json.loads(line)
                    for line in Path(env["EVIDENCE"]).read_text().splitlines()
                ]
                assert sum(x.get("redelivered", 0) for x in trace) == min(10, n)
                assert (
                    sum(
                        x["count"]
                        for x in trace
                        if x["step"] in {"acknowledged", "mid-ack"}
                    )
                    == n
                )
        finally:
            ch.queue_delete(ns)
            cur.execute(f"DROP SCHEMA IF EXISTS {ns} CASCADE")
    return (
        sorted(actual),
        sorted((e["id"], e["value"]) for e in events),
        time.monotonic() - start,
    )


@pytest.mark.parametrize("policy", ["append", "unique", "inbox"])
@pytest.mark.parametrize("point", [None, "after-commit"])
def test_charges(policy, point, tmp_path):
    rows, want, _ = exercise(policy, 100, point, tmp_path)
    if point and policy == "append":
        from collections import Counter

        assert len(rows) == 110 and not (Counter(want) - Counter(rows))
    else:
        assert rows == want
