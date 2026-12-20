"""Run with python -m pytest telemetry/test_gateway.py from the repo root."""
import sys
from pathlib import Path
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import main
import worker


@pytest.fixture
def client(monkeypatch):
    # No startup threads. Exercise the real routes and socket manager.
    monkeypatch.setattr(main, "external_states", {})
    monkeypatch.setattr(main, "telemetry_mode", "mixed")
    monkeypatch.setattr(main, "publish_to_rabbitmq", Mock(return_value=True))
    return TestClient(main.app)


def sample():
    return dict(device_id="PX4-001", source_type="px4",
                location=dict(lat=12.9, lng=80.1, altitude_m=10),
                telemetry=dict(battery_pct=88, speed_mps=2))


def test_root(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "dashboard", tmp_path)
    assert client.get("/", follow_redirects=False).headers["location"] == "/docs"
    (tmp_path / "index.html").write_text("SKYGRID")
    assert client.get("/").text == "SKYGRID"
    assert client.get("/health").json()["telemetry_mode"] == "mixed"


def test_stream(client):
    assert "target_lat" in client.get("/drones").json()["UAV-01"]
    with client.websocket_connect("/ws/telemetry") as socket:
        assert client.post("/ingest", json=sample()).status_code == 200
        assert socket.receive_json() == main.publish_to_rabbitmq.call_args.args[0]
    assert client.get("/drones").json()["PX4-001"]["altitude_m"] == 10
    main.external_states["PX4-001"] = (main.time.monotonic()-20, {})
    assert "PX4-001" not in client.get("/drones").json()


def test_modes(client, monkeypatch):
    monkeypatch.setattr(main, "telemetry_mode", "simulator")
    assert client.post("/ingest", json=sample()).status_code == 409
    monkeypatch.setattr(main, "telemetry_mode", "external")
    main.publish_to_rabbitmq.side_effect = RuntimeError()
    assert client.post("/ingest", json=sample()).status_code == 503
    assert client.get("/drones").json() == {}
    bad = sample()
    bad["location"]["lat"] = 999
    assert client.post("/ingest", json=bad).status_code == 422


def test_flush(monkeypatch):
    connection, channel, flush = Mock(), Mock(), Mock()
    monkeypatch.setattr(worker, "flush_buffer_to_db", flush)
    worker.schedule_flush(connection, channel)
    delay, callback = connection.call_later.call_args.args
    assert delay == 2
    callback()
    flush.assert_called_once_with(channel)
    assert connection.call_later.call_count == 2
