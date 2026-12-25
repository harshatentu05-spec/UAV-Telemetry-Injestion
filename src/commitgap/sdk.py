"""Consumer hooks use a runner-owned transaction for precise failure placement."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    id: str
    value: int


class Transaction:
    """Execute constant SQL with bound values. The runner owns commit and ACK."""

    def __init__(self, cursor, postgres):
        self._cursor = cursor
        self.postgres = postgres

    def execute(self, statement: str, values: tuple = ()) -> int:
        # Use ? exclusively for parameters. Never interpolate payloads.
        if self.postgres:
            statement = statement.replace("?", "%s")
        self._cursor.execute(statement, values)
        return self._cursor.rowcount
