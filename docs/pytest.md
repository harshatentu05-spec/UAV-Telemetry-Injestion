# Pytest plugin

Install `python -m pip install -e ".[live,test]"` from the checkout in the interpreter used by the application's tests. The pytest11 entry point registers a function-scoped commitgap fixture. It starts no services during collection.

```python
import pytest

@pytest.mark.commitgap
def test_consumer_survives_commit_gap(commitgap):
    result = commitgap.run(scenario="crash-after-commit", events=100)
    result.assert_passed()
    assert result.duplicates == 0
    assert result.missing == 0
```

Use `python -m pytest --commitgap tests/test_recovery.py`. A marked test skips unless the flag is present. Tests using the fixture without the marker run normally. The flag does not synthesize tests or install RabbitMQ. The test author must call assert_passed() or assert the intended verdict. A negative control may legitimately assert FAIL. Pytest's normal exit codes apply.

The fixture loads --commitgap-config PATH, otherwise commitgap.yaml beside the test, then at pytest root. Use trusted configuration only. Each call creates a new namespace, supervises worker cleanup and saves a JSON report under .commitgap/runs or COMMITGAP_HOME/runs. The report ID appears in assertion failures. Missing or duplicate counts are None without a verification. The complete record is available in result.report.

For the reference repository enable the disposable stack and set COMMITGAP_TEST_MODES to postgres,rabbitmq before running `python -m pytest -q --commitgap`. This extra allowlist controls the repository's service tests. Your own marked tests only require the flag and an available environment. When plugin autoload is disabled, pass `-p commitgap.pytest_plugin` explicitly. See [CI](../.github/workflows/recovery.yml).
