"""Small, bounded PostgreSQL archive for a single broker-free simulator."""
from contextlib import closing
import logging
import time

import psycopg2
from psycopg2.extras import Json, execute_values

INTERVAL = 30
SLOTS = 120
log = logging.getLogger("simulation-archive")


def database(url):
    return psycopg2.connect(url, connect_timeout=5, sslmode="require")


def save(url, samples, initialize=False):
    rows = [(key, int(sample["timestamp"] // INTERVAL) % SLOTS,
             sample["timestamp"], Json(sample)) for key, sample in samples.items()]
    if not rows:
        return
    with closing(database(url)) as conn, conn, conn.cursor() as cur:
        cur.execute("SET LOCAL statement_timeout = '5s'")
        if initialize:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.skygrid_sim_samples_v1 (
                    aircraft text NOT NULL, slot smallint NOT NULL,
                    observed double precision NOT NULL, sample jsonb NOT NULL,
                    PRIMARY KEY (aircraft, slot)
                )
            """)
        execute_values(cur, """
            INSERT INTO public.skygrid_sim_samples_v1 AS old
                (aircraft, slot, observed, sample) VALUES %s
            ON CONFLICT (aircraft, slot) DO UPDATE
            SET observed = excluded.observed, sample = excluded.sample
            WHERE old.observed < excluded.observed
        """, rows)


def read(url, aircraft, limit):
    with closing(database(url)) as conn, conn, conn.cursor() as cur:
        cur.execute("SET LOCAL statement_timeout = '5s'")
        cur.execute("""
            SELECT sample FROM public.skygrid_sim_samples_v1
            WHERE aircraft = %s ORDER BY observed DESC LIMIT %s
        """, (aircraft, limit))
        return [row[0] for row in cur.fetchall()]


class Archive:
    def __init__(self):
        self.last_write = None
        self.state = "disabled"

    def run(self, url, buffers, lock, stop):
        self.state = "starting"
        while not stop.wait(2 if self.last_write is None and self.state == "starting" else INTERVAL):
            with lock:
                batch = {key: rows[0] for key, rows in buffers.items() if rows}
            if not batch:
                continue
            try:
                save(url, batch, initialize=self.state != "ready")
                self.last_write = time.time()
                self.state = "ready"
                log.info("Saved %d simulator samples to PostgreSQL", len(batch))
            except psycopg2.Error as exc:
                self.state = "unavailable"
                log.warning("Simulator archive unavailable (%s). Retrying.", type(exc).__name__)
