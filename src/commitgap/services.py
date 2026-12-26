"""Private ephemeral SQL namespaces and AMQP queues. No user-supplied URLs."""

import os
import sqlite3
from contextlib import contextmanager


def password(key):
    value = os.environ.get(key)
    if not value:
        raise RuntimeError("Missing test credential")
    return value


@contextmanager
def database(cfg, folder, schema, create=False, drop=False):
    if cfg.mode == "local":
        conn = sqlite3.connect(folder / "effects.sqlite", timeout=0)
    else:
        import psycopg2

        conn = psycopg2.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            port=cfg.db_port,
            dbname=cfg.database,
            user="commitgap",
            password=password("COMMITGAP_DB_PASSWORD"),
            connect_timeout=3,
            options="-c statement_timeout=4000 -c lock_timeout=2000",
            sslmode="disable",
        )
    try:
        cur = conn.cursor()
        if cfg.mode != "local":
            if drop:
                cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            else:
                if create:
                    cur.execute(f'CREATE SCHEMA "{schema}"')
                cur.execute(f'SET search_path TO "{schema}"')
        yield conn, cur
    finally:
        conn.close()


@contextmanager
def queue(cfg, name, create=False, delete=False):
    if cfg.mode != "rabbitmq":
        yield None
        return
    import pika

    client = pika.BlockingConnection(
        pika.ConnectionParameters(
            host="127.0.0.1",
            port=cfg.broker_port,
            virtual_host="commitgap_test",
            credentials=pika.PlainCredentials(
                "commitgap", password("COMMITGAP_BROKER_PASSWORD")
            ),
            socket_timeout=3,
            stack_timeout=5,
            blocked_connection_timeout=4,
            heartbeat=60,
        )
    )
    try:
        ch = client.channel()
        if create:
            ch.queue_declare(name, durable=True, arguments={"x-expires": 300000})
            ch.confirm_delivery()
        if delete:
            ch.queue_delete(name)
        yield ch
    finally:
        if client.is_open:
            client.close()
