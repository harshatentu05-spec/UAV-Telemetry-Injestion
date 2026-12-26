# CommitGap

Test what your Python consumer actually writes when it dies between PostgreSQL commit and RabbitMQ acknowledgement. CommitGap starts a disposable copy of your worker on your machine, replays a seeded workload, inspects SQL effects and saves the evidence.

**0.3 developer preview · MIT · Python 3.11+**

[Bring your worker](docs/external.md) · [pytest](docs/pytest.md) · [CLI](docs/cli.md) · [Live results](benchmarks/README.md) · [Architecture](docs/engine.md) · [Limitations](SECURITY.md)

![Two real RabbitMQ runs with 100 submitted charges and 10 redeliveries each](docs/billing-compare.png)

## What the experiment found

A [standalone billing importer](examples/billing/worker.py) processes ten charges per transaction. We stopped it after the first commit and before its first ACK. RabbitMQ redelivered ten messages. The append policy left 110 rows for 100 charges. A unique constraint and a transactional inbox each left 100. The importer owned its own Pika connection, SQL, retry logic, commit and ACK loop throughout. It was built for this evaluation and has a callback seam. This is not third-party adoption evidence.

## Install from this branch

Use a fresh virtual environment in the checkout. There is no PyPI release.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install ".[live,test]"
$env:COMMITGAP_DB_PASSWORD = [guid]::NewGuid().ToString("N")
$env:COMMITGAP_BROKER_PASSWORD = [guid]::NewGuid().ToString("N")
```

If activation is blocked, use the executables in .venv\Scripts directly. Use Docker Desktop in Linux container mode for the disposable services.

**Linux or macOS**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[live,test]"
export COMMITGAP_DB_PASSWORD="$(python -c 'import secrets;print(secrets.token_hex(24))')"
export COMMITGAP_BROKER_PASSWORD="$(python -c 'import secrets;print(secrets.token_hex(24))')"
```

### Run the application test

Keep the same shell and use Docker Compose v2. The CLI runs on the host. Use only dedicated test services. Ports 55432 and 55672 bind to loopback.

```sh
docker compose up -d --wait
commitgap doctor --config examples/billing/commitgap.yaml
commitgap run --config examples/billing/commitgap.yaml --implementation append
commitgap run --config examples/billing/commitgap.yaml --implementation unique
commitgap run --config examples/billing/commitgap.yaml --implementation inbox
python -m pytest --commitgap -q examples/billing/test_recovery.py
```

The append command deliberately returns **FAIL (exit 1)**. Run each command separately. The pytest test asserts that both the defect and the two fixes are recognized. For a worker with no checkpoint calls, try:

```sh
commitgap run --config examples/billing/external.yaml --events 1000 --scenario interrupt-worker
```

This stops a child after the queue ready count drops. The exact SQL boundary and ACK and redelivery counts are unknown. A race where the worker finishes first returns INCONCLUSIVE.

### Inspect evidence

```sh
commitgap dashboard --config examples/billing/commitgap.yaml --register examples/billing/external.yaml --allow-policy append --allow-policy inbox
```

Open [localhost](http://127.0.0.1:8765). Choose **New experiment** and select the registered worker. The browser cannot upload code or choose a process to kill. Select a report, open an affected ID, export JSON or compare runs using the same manifest. See the [live report screenshot](docs/billing-report.png). Stop the dashboard with Ctrl+C before removing this disposable stack using `docker compose down -v`. Keep it separate from unrelated databases and queues.

### Try it without services

```sh
python -m pip install .
commitgap init
commitgap doctor
commitgap run
commitgap dashboard
```

This path runs real worker processes and SQLite transactions with **modeled delivery**. It does not test your own broker. A separate [handler adapter](docs/adapters.md) works with local, postgres and rabbitmq modes. Only rabbitmq mode uses AMQP.

## Three-minute walkthrough

1. **0–40 seconds.** Open the billing worker's transaction and ACK loop. Show how a ten-row commit leaves ten unacknowledged deliveries.
2. **40–100 seconds.** Run the append policy with the post-commit checkpoint. Inspect 10 rows at interruption and 110 at verification. Locate a repeated ID.
3. **100–150 seconds.** Rerun with the unique policy. Compare 100 rows despite the same ten redeliveries. Repeat with the inbox if desired.
4. **150–180 seconds.** Show [the pytest fixture](examples/billing/test_recovery.py) and explain why a SQL-only pass cannot certify an email or external payment.

See [research and audit](docs/review.md), [security](SECURITY.md), [contributing](CONTRIBUTING.md) and [changes](CHANGELOG.md). No hosted execution or source upload is required.
