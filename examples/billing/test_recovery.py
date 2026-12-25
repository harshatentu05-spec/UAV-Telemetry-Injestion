import pytest


@pytest.mark.commitgap
@pytest.mark.parametrize("policy", ["append", "unique", "inbox"])
def test_recovery(commitgap, policy):
    result = commitgap.run(implementation=policy, scenario="crash-after-commit")
    if policy == "append":
        assert (
            result.status == "FAIL" and result.duplicates == 10 and result.missing == 0
        )
    else:
        result.assert_passed()
    assert result.report["redelivered"] == 10
    assert result.report["acknowledged"] == 100
