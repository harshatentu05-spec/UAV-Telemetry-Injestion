# Contributing

Use a fresh Python 3.11+ environment. Install with `python -m pip install -e ".[test,live]"`. Run `python -m pytest -q`. Live tests require the dedicated services and explicit COMMITGAP_TEST_MODES opt-in described in docs/pytest.md. Avoid using an existing database or a publicly reachable broker.

For a new checkpoint include the expected worker exit, observable boundary, replay set, negative control and a test for incomplete observations. Keep synthetic workloads bounded. Include seed, versions, mode, full scenario and sanitized JSON with a bug report. Never attach passwords, production events or customer identifiers.

The UI ships as static assets inside the Python wheel. Exercise onboarding, keyboard navigation, narrow screens, cancellation and JSON export when editing it. A local package build uses `python -m pip wheel . --no-deps -w dist`. Do not upload packages during development.

Contributions are covered by the [MIT license](LICENSE).

For a full local check set COMMITGAP_TEST_MODES to postgres,rabbitmq, start the disposable stack and run `python -m pytest -q --commitgap`. The external worker must remain independent of the framework. Keep the conventional test and assisted test equivalent on payload, SQL policy, failure point and verification. Run the benchmark separately from CI correctness checks.
