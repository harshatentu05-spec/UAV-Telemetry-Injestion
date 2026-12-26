# Connecting an existing consumer

Use a disposable copy of a trusted Python script. It must be able to consume a finite queue and exit when drained. A long-running daemon needs a test entry point that runs its normal consumer in drain mode. CommitGap does not attach to arbitrary PIDs, manage your deployed service or force an application to use test credentials.

|Integration|What runs|Evidence|
|---|---|---|
|external|Your script directly, without CommitGap imports|Final SQL projection and queue drain, optional interruption after a queue depth change. ACK and redelivery counts remain unknown.|
|instrumented|Your script or test wrapper with optional callbacks|The same checks plus explicit checkpoint placement. Supply receipt and ACK observations to show those counts.|
|adapter|A handler invoked by the framework|Runner-owned transaction and ACK logic. Useful for narrow unit and batch experiments.|

## 1. Register a disposable test entry point

Put a trusted script next to a YAML file. No subpaths, symlinks, shell strings or remote URLs. The existing field named adapter holds the entry filename for application modes. The queue and schema are generated per run.

```yaml
project: billing
mode: rabbitmq
integration: external
adapter: worker.py
implementation: unique
scenario: normal
table: charges
event_key: reference
value_column: cents
events: 100
seed: 42
timeout: 60
recovery_timeout: 25
```

Register on the CLI with `commitgap run --config path/to/profile.yaml`. Review the [working example](../examples/billing/worker.py). Only the selected script is launched, using the same interpreter that runs CommitGap. Sibling modules are importable. The working directory remains the caller's. Install your own dependencies into that environment.

## 2. Route the real client libraries to the test resources

The application must honor the supplied variables. If its config uses other names, map these in a small test-only wrapper before importing the app.

- **PostgreSQL** receives PGHOST, PGHOSTADDR, PGPORT, PGDATABASE, PGUSER, PGPASSWORD and PGOPTIONS. The latter sets a fresh search path, a four-second statement limit and a two-second lock timeout. Plain psycopg2.connect("") uses these variables. Your own pool must honor them on every connection. Avoid explicit public schema names. Create the application tables and indexes on startup and commit the DDL separately.
- **RabbitMQ** receives AMQP_HOST, AMQP_PORT, AMQP_USER, AMQP_PASSWORD, AMQP_VHOST and QUEUE_NAME. Consume from the already declared queue with manual ACKs. Use passive declaration to check it. CommitGap publishes before startup using mandatory routing and publisher confirms. Restarted consumers must reconnect and read outstanding messages. The framework does not republish the recovery batch.
- **Implementation** is supplied as WRITE_POLICY. Your app may ignore this or map it to a known local test variant. The billing worker implements append, unique and inbox.
- **Wire data** defaults to a JSON object containing id (stable UUID string) and value (seeded integer, 100–50000). Use wire_id and wire_value to rename these two keys. For example, use requestId and amount. The SQL table or view should expose the same ID and integer. Set value_column to null for cardinality-only checks. For more complex messages use a test ingress adapter. Arbitrary nested event factories are outside this integration.
- **Scopes** include one private SQL schema, one expiring queue, one active worker and at most one replacement. Application batches may span many transactions. The instrumented event fires on the first matching call. Configure expected_effects for one or more rows per ID. The setup contract requires an initially empty projection.

## 3. Add only the checkpoints you need

For a precise post-commit interruption change integration to instrumented and scenario to crash-after-commit. With a normal blocking consumer, the simplest checkpoint is:

```python
from commitgap.external import checkpoint

connection.commit()
checkpoint("after-commit")
channel.basic_ack(delivery_tag=tag)
```

The hook is inert outside a registered instrumented worker. At the selected boundary it records evidence and calls os._exit(73). The recovery worker receives no active break instruction. The application must place the call correctly. The framework cannot independently infer which statement precedes a user-provided hook.

Other available calls:

- `checkpoint("received", count=len(batch), redelivered=replays)` records the number of actual broker redelivered flags in this batch.
- `checkpoint("before-commit")` belongs inside an open transaction before commit.
- `checkpoint("mid-ack", count=k)` follows a prefix of k ACKs. Prefer a synchronous RPC on the same channel before reporting ACKs.
- `checkpoint("acknowledged", count=m)` reports only newly acknowledged deliveries since the previous ACK hook. Avoid double counting.

Use consistent counters across all batches and restarts. Omitted counts are null, never assumed zero. A single boundary hook can validate SQL effects without independently proving redelivery. The billing worker exposes an existing observation callback, so [its wrapper](../examples/billing/instrumented.py) adds no production imports. Applications lacking such a callback need an explicit call or equivalent test seam.

## 4. Run and diagnose

Run doctor, then normal, duplicate, crash-before-commit, crash-after-commit and crash-mid-ack. External mode without hooks supports normal, duplicate, consumer-offline and interrupt-worker. Instrumented mode also supports those four. For the other checkpoints use the handler adapter. A stopped worker's precise SQL effect is read from a new connection where the projection is visible. Final verification checks table content after the replacement exits. An empty queue alone cannot prove correct processing.

To register multiple scripts, supply --config followed by one or more --register paths to the dashboard. All must use the same database, ports and mode. Filenames must differ. Additional --allow-policy values are shared by the registered application profiles. Browser requests cannot add new files. Changes to a registered entry script require restart. Review imported code too. See [security](../SECURITY.md).
