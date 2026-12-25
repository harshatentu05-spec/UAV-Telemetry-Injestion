"""Independent consumer adapter for a stock movement ledger."""

from commitgap import Event, Transaction


def generate(index, rng):
    return -rng.randint(1, 8)


def setup(tx: Transaction, implementation: str):
    tx.execute("CREATE TABLE movements (reference TEXT UNIQUE, delta INTEGER NOT NULL)")


def reserve_stock(tx, reference, quantity):
    tx.execute(
        "INSERT INTO movements VALUES (?,?) ON CONFLICT (reference) DO NOTHING",
        (reference, quantity),
    )


def handle(tx: Transaction, event: Event, implementation: str):
    reserve_stock(tx, event.id, event.value)
