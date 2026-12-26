# Handler-level adapter

For a worker that owns the commit and ACK, see [external execution](external.md).

Choose the smallest piece of business logic that accepts a transaction or database session. Run it against synthetic inputs in a disposable namespace. CommitGap provides lifecycle ownership in exchange for precise checkpoints. This exercises the integrated handler. It does not exercise your application's original connection pool, broker loop or retry policy.

## Integration in three functions

Save this trusted file as ledger.py alongside ledger.yaml. Use installed Python packages for your domain code. The adapter is copied alone into a temporary folder. Top-level code runs once per process. Do not connect to other services, spawn background processes, perform real payments, log secrets, or commit or roll back independently.

```python
from commitgap import Event, Transaction

def generate(index, rng):
    return rng.randint(1, 50)

def setup(tx: Transaction, implementation: str):
    tx.execute("CREATE TABLE credits (ref TEXT UNIQUE, units INTEGER NOT NULL)")

def handle(tx: Transaction, event: Event, implementation: str):
    tx.execute("INSERT INTO credits VALUES (?,?) ON CONFLICT (ref) DO NOTHING",
               (event.id, event.value))
```

```yaml
project: credits
adapter: ledger.py
implementation: v1
scenario: crash-after-commit
events: 100
seed: 42
mode: local
table: credits
event_key: ref
value_column: units
expected_effects: 1
timeout: 30
recovery_timeout: 10
```

Run `commitgap run --config ledger.yaml`. To exercise the same code in the dashboard use `commitgap dashboard --config ledger.yaml`. The dashboard permits only startup registrations and packaged orders. Restart the dashboard after changing the script. The displayed comparison tests matching inputs, not byte-identical code. Reports include the adapter source hash for external integrations.

- **generate** receives a zero-based index and a seeded random.Random. Return an integer between −2147483647 and 2147483647. Use a scaled integer for money. Use only the supplied RNG. Stable event IDs derive from project, seed and index. Reuse a project and seed only for logically corresponding events.
- **setup** creates tables, constraints and optional verification views. The target projection must start empty. Use unqualified identifiers within the private namespace. Never use explicit shared schemas.
- **handle** processes a single event in the batch transaction. The Event object contains id and value. Transaction.execute accepts a constant statement plus a tuple of values, and returns driver rowcount. Use ? exclusively for placeholders. The PostgreSQL adapter converts these to %s. Avoid literal question marks and driver-specific percent expressions. Transaction.postgres identifies the driver.
- For an existing schema, expose a **view** projecting one row per effect, a stable text ID and the expected integer value. Put its name in table. Do not aggregate away duplicates. Set value_column to null to disable value comparison. With expected_effects above one, each copy must have the same value. Use your own fixture and a separate projection for richer effects.

## Configuration reference

Unknown fields are rejected. Run commitgap init to see all defaults.

|Setting|Default|Constraint|
|---|---|---|
|project|orders|1–48 letters, digits, underscore or hyphen|
|adapter|orders|Built-in or a trusted Python file beside the explicit YAML, no paths or symlinks, up to 256000 bytes|
|implementation|idempotent|vulnerable, idempotent, inbox or your adapter's implementation label|
|mode|local|local, postgres or rabbitmq|
|events / seed|20 / 42|2–1000 / 0–2147483647|
|scenario|crash-after-commit|See commitgap scenarios|
|timeout / recovery_timeout|30 / 10|1–120 seconds each, whole-run deadline has priority|
|table / event_key / value_column|orders / event_id / cents|Lowercase SQL identifiers up to 40 characters, optional null value column|
|expected_effects|1|1–10 SQL rows per event|
|queue_prefix|events|Lowercase identifier. The runner appends the unique namespace|
|database|commitgap_test|Dedicated database beginning with commitgap_ and ending in test|
|db_port / broker_port|55432 / 55672|Loopback only, ports 1024–65535|

User commitgap, RabbitMQ vhost commitgap_test and loopback addresses are fixed. Set COMMITGAP_DB_PASSWORD and COMMITGAP_BROKER_PASSWORD in the caller environment. Credentials never belong in YAML. The Postgres role must be able to create a schema. An inherited database environment, a local port forward or a privileged adapter could bypass intended isolation. Use the supplied temporary stack in a dedicated account. The adapter executes with your machine's privileges and inherited environment. No Python sandbox is provided.
