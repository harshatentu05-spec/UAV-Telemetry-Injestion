# CommitGap

Crash a Python message consumer at the SQL commit boundary. Replay outstanding deliveries. Check exactly which database effects survived.

**Local developer preview · Python 3.11+ · MIT**
[Adapter guide](docs/adapters.md) · [Checkpoints and verification](docs/engine.md) · [Measurements](benchmarks/README.md) · [Contributing](CONTRIBUTING.md)

![Two measured order runs showing 20 vs 40 rows after recovery](docs/comparison.png)

## Run your first experiment

From the checkout root in PowerShell, create a fresh virtual environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
commitgap init
commitgap doctor
commitgap dashboard
```

On macOS or Linux use `python3 -m venv .venv` and `source .venv/bin/activate`, then the same install and CLI commands. If PowerShell blocks activation, use the executables in .venv\Scripts directly.

Open [127.0.0.1:8765](http://127.0.0.1:8765). Click **Run vulnerable consumer**, expand a duplicate ID, then start the idempotent consumer from Overview. Open Compare. With the default batch of 20, the first implementation commits twice after replay. The corrected one keeps 20 rows. Both process the same deliveries.

[Overview](docs/overview.png) · [Detailed report](docs/report.png) · [Mobile history](docs/mobile.png)

## Use the terminal

```sh
commitgap scenarios
commitgap run --implementation vulnerable --scenario crash-after-commit
commitgap run --implementation idempotent --scenario crash-after-commit
commitgap run --implementation inbox --scenario duplicate --json
commitgap history
commitgap run --config examples/inventory.yaml
```

The vulnerable example intentionally exits 1 on a duplicate. Use the full IDs from history with `commitgap report ID` and `commitgap compare ID_A ID_B`. Append `--json` for machine output. The default configuration is used when commitgap.yaml is absent. Init never overwrites a file. CLI flags override YAML. History lives under .commitgap/runs in the working directory. Set COMMITGAP_HOME to share a local history directory. Treat reports as test data. They include sample IDs, mismatched values and configuration, without connection passwords.

|Exit|Verdict|Meaning|
|---:|---|---|
|0|PASS|Observed SQL effects matched this run's manifest|
|1|FAIL|Verified discrepancy or premature persistence|
|2|INVALID CONFIGURATION|Input or local registration error|
|3|INCONCLUSIVE|Missing required evidence or violated isolation precondition|
|4|TIMEOUT|Run or recovery deadline exceeded|
|5|INFRASTRUCTURE ERROR|Worker, storage or service error prevented reliable completion|
|6|CANCELLED|Operator interrupted the run|

For CI, install the checkout, run `commitgap run --scenario crash-after-commit --json` and preserve stdout even for nonzero exits. Gate on the command exit code. Report and compare are read commands. A comparison marks whether manifest hashes and control settings agree.

## Choose the test environment

|Mode|Database|Transport|Validation here|
|---|---|---|---|
|local (default)|Temporary SQLite file|Modeled outstanding deliveries|Tested|
|postgres|Dedicated loopback PostgreSQL|Modeled outstanding deliveries|Tested on PostgreSQL 16.2|
|rabbitmq|Dedicated loopback PostgreSQL|RabbitMQ with confirms, manual ACKs and redelivery checks|Integration provided, awaiting live verification|

All three modes use real child processes. Only rabbitmq mode speaks AMQP. SQLite tests need no Docker or network services. No experiment restarts a database, operating system or remote service. The example stack targets PostgreSQL 15 and RabbitMQ 4. The exact Compose stack was not available for the recorded validation.

### Local Docker services

Use a disposable environment. The CLI and dashboard run on the host. Set both variables in the same shell used for Compose and the CLI. PowerShell example:

```powershell
python -m pip install ".[live,test]"
$env:COMMITGAP_DB_PASSWORD = [guid]::NewGuid().ToString("N")
$env:COMMITGAP_BROKER_PASSWORD = [guid]::NewGuid().ToString("N")
docker compose up -d --wait
commitgap doctor --config examples/live.yaml
commitgap run --config examples/live.yaml --implementation vulnerable
commitgap run --config examples/live.yaml --implementation idempotent
$env:COMMITGAP_TEST_MODES = "postgres,rabbitmq"
python -m pytest -q
docker compose down -v
```

Use `commitgap dashboard --config examples/live.yaml` for this mode. Stop the dashboard before cleanup. Compose binds only 127.0.0.1 on ports 55432 and 55672. The database is temporary and the broker uses a dedicated test vhost. The cleanup command removes this Compose project's disposable volumes. Never point the tool at a shared DB or tunnel the dashboard. No public deployment, Docker socket, shell command endpoint or arbitrary process targeting is included.

## What can I test?

Wrap a synchronous, trusted Python handler that uses the supplied SQL transaction. Choose a table or verification view and identity column. The adapter supplies order-like events with stable IDs and integer values. See the [independent stock ledger](examples/inventory.py) and [configuration](examples/inventory.yaml). Register it in the UI with `commitgap dashboard --config examples/inventory.yaml`.

The runner owns delivery, transaction boundaries and ACKs. Existing applications need an adapter. An opaque deployed API, a handler that privately commits on another connection, non-SQL side effects and arbitrary untrusted code are outside the contract. A passing run cannot establish exactly-once behavior or permanent loss.

## Three-minute demo

1. Show [the consumer](src/commitgap/orders.py). Ask how many rows remain if the worker exits after commit.
2. Compare the two order runs. Inspect the checkpoint, intermediate row count, replay count and excess IDs.
3. Switch to crash-mid-ack with five events. Predict eight vulnerable rows and five idempotent rows. Explain why the three replayed deliveries are legitimate.
4. Show the inventory adapter and the difference between modeled and observed delivery.

See [engineering notes](docs/review.md) for the repository audit, prior art and upgrade path.
