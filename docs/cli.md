# CLI and troubleshooting

Use the [installation instructions](../README.md) from a Python virtual environment. All commands except dashboard accept --json. For automation pass an explicit reviewed file and use the command exit status. The CLI runs in the current working directory.

|Command|Purpose|
|---|---|
|commitgap init|Write an editable local-mode commitgap.yaml without replacing an existing file|
|commitgap doctor --config examples/billing/commitgap.yaml|Probe selected backends, schema creation privilege and registration file existence|
|commitgap scenarios|Describe the available injection points across modes|
|commitgap run --config examples/billing/commitgap.yaml --scenario crash-after-commit --implementation unique|Run a live experiment using your registered script|
|commitgap history|List local reports with the most recent first|
|commitgap report ID|Show a complete report by full 32-character run identifier|
|commitgap compare ID_A ID_B|Compare verdicts and whether workload and controls agree|
|commitgap dashboard --port 8765|Serve locally with a single active run, progress polling, cancellation, history and JSON downloads|

Run overrides include --mode, --implementation, --scenario, --events, --seed, --timeout and --recovery-timeout. Register your file with --config, even if named commitgap.yaml. Without this flag a built-in profile may use the default file. With no file, run uses the local demo.

Dashboard registration uses command-line profiles for safety. Use --register for additional reviewed profiles in the same environment and --allow-policy to enable additional implementation names in the form. Restart to pick up configuration changes. Rerun uses the stored settings with the currently registered program. A matching comparison checks the manifest hash and controls excluding adapter filename and implementation. It cannot establish identical code or dependencies.

## Verdicts

|Exit|Status|Meaning|
|---|---|---|
|0|PASS|SQL projection matched the manifest in this experiment|
|1|FAIL|Database discrepancy or visible persistence before the declared commit|
|2|INVALID CONFIGURATION|Invalid profile, input or registration|
|3|INCONCLUSIVE|Required evidence absent, invalid initial state, worker finished before interruption, or queue failed to drain|
|4|TIMEOUT|Run or recovery deadline expired|
|5|INFRASTRUCTURE ERROR|Setup, worker, verification or service failure|
|6|CANCELLED|Operator interruption|

Report and compare are read commands. To gate a deployment use run or pytest assertions. An intentionally failing control should exit 1. For example, store JSON stdout from `commitgap run --config examples/billing/commitgap.yaml --json`. A CLI argument parsing error can still print argparse usage to stderr. Ctrl+C stops an active run. History is stored in .commitgap/runs or COMMITGAP_HOME/runs.

## Troubleshooting

- **Unknown command or fixture** — Run python -m pip show commitgap and python -m pytest --fixtures from the same virtual environment. Check that the checkout was installed after changing entry points.
- **Doctor fails** — Check docker compose ps, both passwords in this shell, ports 55432 and 55672 and the test vhost. Doctor does not execute application code or certify its SQL. Compose creates credentials at initialization. Recreate only the isolated project if its disposable credentials changed.
- **Setup fails on newer RabbitMQ** — Use the durable, expiring queue declaration included in 0.3. Older nonexclusive transient declarations caused broker error 541 in CI. Do not turn off the broker restriction.
- **No observed checkpoint** — Check spelling, integration mode, callback placement and worker exit behavior. Use external mode for a worker without hooks. A fast worker can outrun observation. Increase the number of events within the cap, or place a hook.
- **No progress** — Check that your consumer exits when the queue drains. A daemon that waits for the next event will time out. Test the same script independently with synthetic data. Worker stdout and stderr are suppressed to reduce credential leakage.
- **Inconsistent data** — Verify that the app uses PGOPTIONS, consumes QUEUE_NAME, keeps the same event ID through retries and uses a nonaggregating verification view. Check incorrect values separately from missing and duplicate counts.
- **Cleanup unconfirmed** — Inspect the dedicated environment before retry. Use docker compose down -v only in the disposable project.
