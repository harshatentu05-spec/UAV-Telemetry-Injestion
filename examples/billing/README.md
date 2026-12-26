# Billing importer acceptance fixture

Start the local services as described in the [root README](../../README.md). Run from the repository root. To enable direct broker tests set `COMMITGAP_TEST_MODES=postgres,rabbitmq` via export in a POSIX shell or `$env:COMMITGAP_TEST_MODES="postgres,rabbitmq"` in PowerShell.

1. Run `python -m pytest -q examples/billing/test_conventional.py`. The None cases launch worker.py directly. The other cases use probe.py, a plain test callback. These two programs and the conventional test contain no CommitGap imports. The test provisions a fresh queue and schema for each trial.
2. Run `commitgap run --config examples/billing/external.yaml --scenario interrupt-worker --events 1000`. No callback or production edits are involved. The observer cannot identify which delivery or commit was interrupted.
3. Run `commitgap run --config examples/billing/commitgap.yaml --implementation append`. The instrumented.py wrapper passes the checkpoint function to the worker's observation seam. Expect an intentional FAIL with ten excess effects.
4. Rerun with --implementation unique or --implementation inbox. The first adds a database uniqueness constraint. The second inserts a processed ID in the same transaction before charging. Both reuse the same business code.
5. Run `python -m pytest --commitgap -q examples/billing/test_recovery.py` and inspect commitgap history. This test asserts the negative control and both fixes.

The importer drains batches of ten with Pika basic_get. It owns SQL DDL, the database connection, transaction scope, limited retries for deadlocks and serialization errors, manual ACKs, and shutdown. Tests exercise recovery, not forced database deadlocks. It has a single connection, no connection pool. This is a purpose-built service fixture with an existing observer callback. The application is not a downloaded third-party product.
