"""Standalone billing importer. Drain a dedicated RabbitMQ queue and exit."""

import json
import os
from contextlib import closing
from time import sleep

import pika
import psycopg2


def post_charges(cursor, batch, policy):
    for _, event in batch:
        if policy == "inbox":
            cursor.execute(
                "INSERT INTO processed VALUES (%s) ON CONFLICT DO NOTHING",
                (event["id"],),
            )
            if not cursor.rowcount:
                continue
        cursor.execute(
            "INSERT INTO charges VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (event["id"], event["value"]),
        )


def main(observe=lambda *a, **kw: None):
    env = os.environ
    policy = env["WRITE_POLICY"]
    if policy not in {"append", "unique", "inbox"}:
        raise ValueError("Invalid policy")
    client = pika.BlockingConnection(
        pika.ConnectionParameters(
            host="127.0.0.1",
            port=int(env["AMQP_PORT"]),
            virtual_host="commitgap_test",
            credentials=pika.PlainCredentials("commitgap", env["AMQP_PASSWORD"]),
            socket_timeout=3,
            blocked_connection_timeout=5,
        )
    )
    name = env["QUEUE_NAME"]
    with closing(client), closing(psycopg2.connect("", connect_timeout=3)) as db:
        ch = client.channel()
        with db, db.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS charges (reference TEXT NOT NULL, cents INTEGER NOT NULL)"
            )
            if policy == "unique":
                cur.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS billed_once ON charges(reference)"
                )
            if policy == "inbox":
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS processed (reference TEXT PRIMARY KEY)"
                )
        while True:
            batch = []
            for _ in range(10):
                method, _, body = ch.basic_get(name, auto_ack=False)
                if not method:
                    break
                batch.append((method, json.loads(body)))
            if not batch:
                break
            observe(
                "received",
                count=len(batch),
                redelivered=sum(m.redelivered for m, _ in batch),
            )
            for attempt in range(3):
                try:
                    with db, db.cursor() as cur:
                        post_charges(cur, batch, policy)
                        observe("before-commit")
                    break
                except (
                    psycopg2.errors.SerializationFailure,
                    psycopg2.errors.DeadlockDetected,
                ):
                    if attempt == 2:
                        raise
                    sleep(0.02 * (2**attempt))
            observe("after-commit")
            for i, (method, _) in enumerate(batch, 1):
                ch.basic_ack(method.delivery_tag)
                if i == len(batch) // 2 or i == len(batch):
                    ch.queue_declare(name, passive=True)
                    observe(
                        "mid-ack" if i < len(batch) else "acknowledged",
                        count=i if i < len(batch) else i - len(batch) // 2,
                    )


if __name__ == "__main__":
    main()
