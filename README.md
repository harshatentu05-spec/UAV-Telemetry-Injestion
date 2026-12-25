# CommitGap

**What happens when your SQL transaction commits and the consumer dies before RabbitMQ gets the ACK?** This regression lab runs the original SKYGRID consumer and a revised version against the same event manifest. It kills child processes at defined transaction boundaries and checks durable effects, including payload changes that a row count would miss.

[Experiment data](lab/example.json) · [22-way engineering review](RESEARCH.md) · [Original SKYGRID application instructions](SKYGRID.md)

## Measured results

100 distinct events, seed 42, three repetitions of each case per worker. Each cell shows the final row count in every repetition. The intended count is 100.

|Scenario|Original|Keyed|What happened|
|---|---:|---:|---|
|Clean|100|100|No fault|
|Exit before commit|100|100|Transaction abandoned, whole batch retried|
|Exit immediately after commit|200|100|All 100 writes replayed|
|Exit after 50 ACKs|150|100|Unacknowledged half replayed|
|One duplicate submission|101|100|Same logical ID sent twice|

**Scope.** These 30 trials used Python 3.12, SQLite 3.55.0 and modeled AMQP redelivery, with real process termination and SQL transactions. No missing projected records in these runs. A second 10-case run with n=3 checked the odd split. The runner's OK means the outcome matched the scenario, including expected duplicates in the original. Wall time includes process startup and recovery. Do not quote it as throughput or request latency.

Separate PostgreSQL 16.2 standalone check — applied the migration twice to the original schema. Two passes of 100 keyed inserts plus two legacy NULL-key rows yielded 102 total and 100 distinct non-null IDs. [SQL check](lab/migration_check.sql). Eleven lab tests and four existing gateway tests passed. The gateway tests use mocks. The Docker/PostgreSQL 15/RabbitMQ integration has **not been run** in the authoring environment. Docker was unavailable and socket creation was denied. No production, Render, power-loss, durability, throughput or exactly-once delivery claim follows.

## Quick start

From the checkout root on Windows with Python 3.12, use a disposable environment. No running broker, web server or GPU is required for the default path. The worker imports its normal client dependencies even in model mode.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r lab/requirements.txt
.\.venv\Scripts\python.exe -m unittest lab.test_lab
.\.venv\Scripts\python.exe -m lab.run --size 100 --repeat 3 --output result.json
```

On Linux or macOS use the same module commands with your virtual environment's python executable. Run from the root. Size is bounded to 2–100, repeats to 1–5. Each child has a 25-second watchdog. Reports contain one example mismatch for debugging. All generated data are synthetic.

### Integration target

Use Docker Desktop with Linux containers. Use only this isolated project. These commands build the image, run the comparison and remove its disposable volumes. No ports are published. The internal network, fixed service names, temporary schemas, private credentials and resource limits are deliberate. Avoid any shared production database or broker.

```powershell
docker compose -f compose.lab.yaml up --build --abort-on-container-exit --exit-code-from verify
docker compose -f compose.lab.yaml down -v
```

For a saved integration report use the following alternative after building the image. Copy the report before cleanup. An unsuccessful run or missing report must be investigated before claiming a result.

```powershell
docker compose -f compose.lab.yaml build verify
docker compose -f compose.lab.yaml run --name commitgap-report verify --size 100 --repeat 3 --output /tmp/live.json
docker cp commitgap-report:/tmp/live.json live.json
docker rm commitgap-report
docker compose -f compose.lab.yaml down -v
```

Live mode uses publisher confirms, a private expiring queue per trial, basic_get with manual ACKs and a synchronous channel round trip before mid-ACK exit. The parent waits for the child and the recovery consumer requires the broker redelivery flag. It verifies an empty queue after consumer close. The benchmark tests one consumer's flush and ACK path. It bypasses the HTTP route, startup loop, production prefetch, timer and DLQ. It is sensitive to delivery order in the mid-ACK case. PostgreSQL uses temporary storage here. Broker or database restarts are out of scope. Pin image digests before publishing cross-machine timing comparisons.

## Why the fix works

The original [worker](lab/original.py) commits before acknowledging. ACKing first creates a loss window. Keeping the order and making database writes idempotent lets the worker tolerate replay under a clear identity contract.

1. [Packet normalization](backend/packet.py) accepts a stable UUID event_id plus a numeric timestamp from a trusted producer. Retries must reuse the original ID, timestamp and payload. Server-generated keys protect broker redelivery. A fresh HTTP request without an ID gets a new key. The gateway returns the event ID on success and caps the publisher queue at 256 items.
2. [Migration](telemetry/init.sql) adds a nullable UUID and unique index. Legacy messages without IDs still work and can duplicate. The [worker](backend/worker.py) uses ON CONFLICT (event_id) DO NOTHING. It closes a failed connection and lets the consumer loop close its channel before retry. An ACK exception no longer triggers rejection of already committed delivery tags.
3. [Runner](lab/run.py) feeds deterministic data from [the existing generator](simulator/load_test.py) to both workers. It replaces the batch threshold with the number of deliveries per attempt so a short recovery batch flushes immediately. In model mode a SQLite adapter translates the bulk placeholder and replays the prescribed suffix. In live mode PostgreSQL executes the bulk SQL. Expected versus observed multisets use all five projected fields, plus UUID for the new schema. Unique fixture timestamps keep the baseline comparable.
4. The expected excess for an after-commit crash after k successful ACKs is n−k under the baseline and zero for the keyed worker. The checker compares the identities of excess and missing rows and validates the intermediate count. A duplicate plus a missing record cannot cancel each other out.

**Limitations.** First write wins. Two different payloads using one UUID can silently discard the second. Keys currently span the whole table and only protect retained rows. Require trusted globally unique keys. Before exposing to tenants, scope by authenticated producer and detect conflicting payloads. Permanent SQL errors can retry indefinitely. Add a retry budget and classify poison rows separately from outages before deployment. This does not make external side effects atomic.

## Migration and placement demo

- **First 7 days, 7–14 student hours.** Freeze the original worker and DDL, reproduce the duplicate, test the failure boundaries and explain commit ambiguity. These artifacts are included.
- **By day 14, 14–28 hours.** Add stable IDs, regression assertions and live adapter. Code is included. The first outstanding validation is an isolated Compose run. Record Docker versions and compare the live JSON against the model. Check the deployment branch separately before considering a merge.
- **By day 21, 21–42 hours.** Repeat with varied batch sizes and seeds, test conflicting payloads, quarantine and shutdown. For a local application migration, stop writers, back up data, apply telemetry/init.sql before the new worker, then restart the gateway. Existing volumes do not rerun initialization automatically. Index creation may block writes. Roll back code with the additive schema retained. Avoid merging until rollout tests pass.
- **By day 30, 30–60 hours.** Measure clean-run index overhead and recovery time with a persistent consumer, separate from the process harness. Add a second application adapter only if another developer can supply a concrete fixture. Potential extensions include a webhook receiver, minimal failing-trace reduction and a CI job. Confirm licensing before advertising an open-source release.

**Reuse accounting.** The worker, normalization function, SQL and payload factory retain 122/158, 106/107, 9/9 and 35/35 original lines respectively using line matching including blanks and comments. That is 272/309 in the selected source. Counting the new 252-line runner and current versions of those four pieces gives 272/578, about 47% of this core by lines. Excludes tests, archived baseline, UI, orchestration and unrelated gateway code. The review's 65% is estimated design reuse across producer, schema, worker, messaging and orchestration roles. No 60–80% whole-project code claim.

**Three-minute interview.** Point to the old commit and ACK loop. Predict 200 and 150 rows before starting the test. Run the model once, inspect the post-commit example, explain why an index fixes only one side effect, then describe the live test still required.

**Defensible résumé wording after studying and reproducing the work**

- Extended a Python telemetry consumer with stable event IDs and idempotent SQL writes. Evaluated five failure and retry scenarios in 30 SQLite trials with modeled redelivery and real worker process exits.
- Reproduced 100 excess rows after a post-commit crash on a 100-event batch and observed zero excess rows in the keyed variant across three repetitions.

Describe AI assistance accurately. Only claim the parts you can explain and reproduce. Use the original application documentation for dashboard operation. The lab does not depend on its frontend.
