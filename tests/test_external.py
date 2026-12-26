import os
from pathlib import Path

import pytest

from commitgap.config import Config, read
from commitgap.engine import run
from commitgap.external import checkpoint
from commitgap.pytest_plugin import Result

HERE = Path(__file__).resolve().parents[1] / "examples/billing"


def test_safe_registration():
    for bad in [
        dict(mode="local"),
        dict(scenario="crash-after-commit"),
        dict(adapter="../app.py"),
    ]:
        with pytest.raises(ValueError):
            read(HERE / "external.yaml", bad)


def test_hook_inert(monkeypatch):
    monkeypatch.delenv("COMMITGAP_TRACE_DIR", raising=False)
    checkpoint("after-commit")


def test_diagnostics():
    r = Result(run(Config(implementation="vulnerable", events=3)))
    with pytest.raises(pytest.fail.Exception, match="excess=3"):
        r.assert_passed()


@pytest.mark.skipif(
    "rabbitmq" not in os.getenv("COMMITGAP_TEST_MODES", ""), reason="live only"
)
@pytest.mark.parametrize("scenario", ["normal", "duplicate", "consumer-offline"])
def test_uninstrumented(scenario):
    r = run(read(HERE / "external.yaml", {"scenario": scenario}), directory=HERE)
    assert r["status"] == "PASS", r
    assert r["redelivered"] is None and r["acknowledged"] is None


@pytest.mark.skipif(
    "rabbitmq" not in os.getenv("COMMITGAP_TEST_MODES", ""), reason="live only"
)
@pytest.mark.parametrize(
    "scenario,expected,replayed",
    [
        ("crash-before-commit", 100, 10),
        ("crash-mid-ack", 105, 5),
        ("crash-after-commit", 110, 10),
    ],
)
def test_real_batches(scenario, expected, replayed):
    r = run(
        read(
            HERE / "commitgap.yaml", {"scenario": scenario, "implementation": "append"}
        ),
        directory=HERE,
    )
    assert r["verification"]["actual"] == expected and r["redelivered"] == replayed
    assert r["effects_at_exit"] == (0 if scenario == "crash-before-commit" else 10)


def test_wire_mapping(tmp_path):
    import json
    from unittest.mock import Mock

    from commitgap.stage import publish

    c = read(HERE / "external.yaml", {"wire_id": "requestId", "wire_value": "amount"})
    ch = Mock()
    publish(tmp_path, c, "local", [{"id": "one", "value": 17}], ch)
    assert json.loads(ch.basic_publish.call_args.args[2]) == {
        "requestId": "one",
        "amount": 17,
    }


def test_registered_profile_api(tmp_path):
    from fastapi.testclient import TestClient

    from commitgap.api import create_app

    worker = tmp_path / "worker.py"
    worker.write_text("pass")
    config = read(HERE / "external.yaml", {})
    app = create_app(config, tmp_path)
    with TestClient(
        app, base_url="http://localhost", headers={"x-commitgap": "local"}
    ) as client:
        options = client.get("/api/settings").json()["options"]["worker.py"]
        assert "interrupt-worker" in options["scenarios"]
        assert "crash-after-commit" not in options["scenarios"]
        selection = config.model_dump(
            include={
                "adapter",
                "implementation",
                "scenario",
                "events",
                "seed",
                "expected_effects",
                "timeout",
                "recovery_timeout",
            }
        )
        assert (
            client.post(
                "/api/runs", json=selection | {"implementation": "other"}
            ).status_code
            == 422
        )
        worker.write_text("raise Exception()")
        assert client.post("/api/runs", json=selection).status_code == 409


@pytest.mark.skipif(
    "rabbitmq" not in os.getenv("COMMITGAP_TEST_MODES", ""), reason="live only"
)
def test_observed_interruption():
    cfg = read(HERE / "external.yaml", {"scenario": "interrupt-worker", "events": 1000})
    r = run(cfg, directory=HERE)
    assert r["status"] == "PASS", r["message"]
    assert r["redelivered"] is None and r["acknowledged"] is None
    assert r["effects_at_exit"] == next(
        e["effects"] for e in r["timeline"] if e["step"] == "effects after interruption"
    )
    assert any(e.get("ready", 1000) < 1000 for e in r["timeline"])
