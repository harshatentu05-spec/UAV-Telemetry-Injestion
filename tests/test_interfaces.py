import json
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

from commitgap.api import Selection, create_app
from commitgap.config import Config


def cli(tmp_path, *args, code=0):
    p = subprocess.run(
        [
            sys.executable,
            "-c",
            "from commitgap.cli import main;raise SystemExit(main())",
            *args,
            "--json",
        ],
        cwd=tmp_path,
        timeout=20,
        capture_output=True,
        text=True,
    )
    assert p.returncode == code, p.stderr
    return json.loads(p.stdout)


def test_commands(tmp_path):
    cli(tmp_path, "init")
    cli(tmp_path, "init", code=2)
    assert cli(tmp_path, "doctor")["ok"]
    assert "duplicate" in cli(tmp_path, "scenarios")
    assert (
        cli(tmp_path, "run", "--events", "2000", code=2)["status"]
        == "INVALID CONFIGURATION"
    )
    a = cli(tmp_path, "run", "--implementation", "vulnerable", code=1)
    b = cli(tmp_path, "run")
    assert cli(tmp_path, "report", a["id"]) == a
    assert cli(tmp_path, "compare", a["id"], b["id"])["equivalent_workload"]
    assert len(cli(tmp_path, "history")) == 2
    cli(tmp_path, "report", "../x", code=2)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMITGAP_HOME", str(tmp_path))
    with TestClient(
        create_app(), base_url="http://127.0.0.1", headers={"x-commitgap": "local"}
    ) as c:
        yield c


def selection():
    return {
        k: v for k, v in Config().model_dump().items() if k in Selection.model_fields
    }


def wait(client):
    for _ in range(200):
        r = client.get("/api/current").json()
        if r["status"] != "RUNNING":
            return r
        time.sleep(0.05)
    pytest.fail("Experiment failed to finish")


def test_api(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/doctor").json()["ok"]
    assert client.post("/api/runs", json=selection()).status_code == 202
    r = wait(client)
    assert r["status"] == "PASS"
    assert client.get("/api/runs").json()[0]["id"] == r["id"]
    res = client.get("/api/runs/" + r["id"] + "?download=true")
    assert "attachment" in res.headers["content-disposition"] and res.json() == r


def test_local_only(client):
    assert client.get("/", headers={"host": "not-local.invalid"}).status_code == 400
    assert (
        client.post(
            "/api/runs",
            json=selection(),
            headers={"origin": "https://untrusted.invalid"},
        ).status_code
        == 403
    )
    for change in (
        {"adapter": "x.py"},
        {"cmd": "run"},
        {"events": 4000},
        {"table": "private"},
    ):
        assert client.post("/api/runs", json=selection() | change).status_code == 422


def test_concurrency_and_cancel(client):
    data = selection() | {"scenario": "consumer-offline"}
    assert client.post("/api/runs", json=data).status_code == 202
    assert client.post("/api/runs", json=data).status_code == 409
    client.post("/api/cancel")
    assert wait(client)["status"] == "CANCELLED"
