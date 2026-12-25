"""Example order service. Both consumers receive the same order amounts."""

from commitgap import Event, Transaction


def generate(index, rng):
    return rng.randint(100, 50000)


def setup(tx: Transaction, implementation: str):
    if implementation == "inbox":
        tx.execute("CREATE TABLE inbox (event_id TEXT PRIMARY KEY)")
    unique = " UNIQUE" if implementation == "idempotent" else ""
    tx.execute(
        f"CREATE TABLE orders (event_id TEXT NOT NULL{unique}, cents INTEGER NOT NULL)"
    )


def handle(tx: Transaction, event: Event, implementation: str):
    if implementation == "inbox":
        inserted = tx.execute(
            "INSERT INTO inbox VALUES (?) ON CONFLICT DO NOTHING", (event.id,)
        )
        if inserted == 0:
            return
    sql = "INSERT INTO orders(event_id,cents) VALUES (?,?)"
    if implementation == "idempotent":
        sql += " ON CONFLICT (event_id) DO NOTHING"
    tx.execute(sql, (event.id, event.value))
