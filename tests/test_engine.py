import json
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from commitgap import orders, stage, store
from commitgap.config import Config, read
from commitgap.engine import run
from commitgap.verify import verify

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "bad",
    [
        {"events": 1},
        {"events": 1001},
        {"seed": "1"},
        {"timeout": 0},
        {"scenario": "other"},
        {"mode": "remote"},
        {"table": "a;drop"},
        {"adapter": "../foreign.py"},
        {"database": "production"},
        {"mode": "rabbitmq", "scenario": "database-locked"},
        {"broker_url": "amqp://foo"},
    ],
)
def test_bounds(bad):
    with pytest.raises(ValueError):
        Config(**bad)


def test_equal_totals_hide_corruption():
    m = [{"id": "a", "value": 2}, {"id": "b", "value": 3}, {"id": "c", "value": 4}]
    v = verify(m, [("a", 2), ("a", 5), ("z", 9)])
    assert v["expected"] == v["actual"] == 3
    assert v["duplicate_excess"] == 1 and v["missing_events"] == 2
    assert v["wrong_values"] == 1 and v["unexpected_effects"] == 1
    with pytest.raises(ValueError):
        verify(m + m, [])


def test_multi_effect_deficit():
    v = verify([dict(id="a", value=7)], [("a",)], 2, False)
    assert v["missing_effects"] == 1 and v["missing_events"] == 0


def test_publish_confirm_failure(tmp_path):
    cfg = Config(scenario="duplicate", events=3)
    manifest = stage.make_manifest(cfg, orders)
    ch = Mock()
    result = stage.publish(tmp_path, cfg, "q", manifest, ch)
    assert result[0] == result[-1] and ch.basic_publish.call_count == 4
    assert ch.basic_publish.call_args.kwargs["mandatory"]
    ch.basic_publish.side_effect = RuntimeError()
    with pytest.raises(RuntimeError):
        stage.publish(tmp_path, cfg, "q", manifest, ch)


@pytest.mark.parametrize(
    "scenario,excess,redelivery",
    [
        ("normal", 0, 0),
        ("crash-before-processing", 0, 5),
        ("crash-mid-batch", 0, 5),
        ("crash-before-commit", 0, 5),
        ("crash-after-commit", 5, 5),
        ("duplicate", 1, 0),
        ("crash-mid-ack", 3, 3),
        ("database-locked", 0, 5),
        ("consumer-offline", 0, 0),
    ],
)
@pytest.mark.parametrize("implementation", ["vulnerable", "idempotent"])
def test_matrix(scenario, excess, redelivery, implementation):
    r = run(Config(scenario=scenario, events=5, implementation=implementation))
    if implementation == "idempotent":
        excess = 0
    assert r["status"] == ("FAIL" if excess else "PASS"), r
    assert r["acknowledged"] == r["published"] == 5 + (scenario == "duplicate")
    assert r["redelivered"] == redelivery
    assert r["verification"]["duplicate_excess"] == excess
    if redelivery:
        assert r["recovery_ms"] > 0 and r["failed_attempts"] == 1
        assert r["effects_at_exit"] == (
            5 if scenario in ("crash-after-commit", "crash-mid-ack") else 0
        )


def test_public_integration():
    p = ROOT / "examples/inventory.yaml"
    r = run(read(p, {}), directory=p.parent)
    assert r["status"] == "PASS" and r["redelivered"] == 25


def test_reproducible_isolated():
    a, b = [run(Config(seed=8, events=2)) for i in range(2)]
    assert a["id"] != b["id"] and store.compare(a, b)["equivalent_workload"]
    assert a["verification"] == b["verification"]
    assert not store.compare(a, run(Config(seed=9, events=2)))["equivalent_workload"]


def test_missing_infrastructure(monkeypatch):
    monkeypatch.delenv("COMMITGAP_DB_PASSWORD", raising=False)
    r = run(Config(mode="postgres"))
    assert r["status"] == "INFRASTRUCTURE ERROR" and r["verification"] is None


def test_timeout(tmp_path):
    (tmp_path / "slow.py").write_text("import time\ntime.sleep(8)")
    r = run(Config(adapter="slow.py", timeout=1), directory=tmp_path)
    assert r["status"] == "TIMEOUT" and r["duration_ms"] < 5000


def test_incomplete(tmp_path):
    (tmp_path / "seeded.py").write_text("""from commitgap.orders import generate,handle
def setup(tx,impl):
    tx.execute('CREATE TABLE orders (event_id TEXT, cents INTEGER)')
    tx.execute("INSERT INTO orders VALUES ('old', 1)")
""")
    assert (
        run(Config(adapter="seeded.py"), directory=tmp_path)["status"] == "INCONCLUSIVE"
    )


def test_cancel_running():
    stop = Event()

    def cancel(row):
        if row["phase"] == "first":
            stop.set()

    assert run(Config(), cancel=stop, progress=cancel)["status"] == "CANCELLED"


def test_secrets_omitted(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMITGAP_DB_PASSWORD", "secret-canary")
    (tmp_path / "broken.py").write_text(
        "import os\nraise ValueError(os.environ['COMMITGAP_DB_PASSWORD'])"
    )
    r = run(Config(adapter="broken.py"), directory=tmp_path)
    assert r["status"] == "INFRASTRUCTURE ERROR" and "secret-canary" not in json.dumps(
        r
    )


@pytest.mark.parametrize(
    "scenario", ["duplicate", "crash-after-commit", "crash-mid-batch"]
)
def test_transactional_inbox(scenario):
    r = run(Config(implementation="inbox", scenario=scenario))
    assert r["status"] == "PASS" and r["verification"]["actual"] == 20


def test_missing_committed_event(tmp_path):
    (tmp_path / "noop.py").write_text(
        "from commitgap.orders import generate,setup\ndef handle(*args):pass"
    )
    r = run(Config(adapter="noop.py", events=4), directory=tmp_path)
    assert r["status"] == "FAIL" and r["verification"]["missing_events"] == 4
