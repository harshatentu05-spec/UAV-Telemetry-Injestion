"""Opt in only with the dedicated local services running."""

import os

import pytest

from commitgap.cli import doctor
from commitgap.config import Config
from commitgap.engine import run


@pytest.mark.parametrize("mode", ["postgres", "rabbitmq"])
@pytest.mark.parametrize(
    "scenario",
    [
        "normal",
        "crash-before-commit",
        "crash-after-commit",
        "duplicate",
        "crash-mid-ack",
    ],
)
def test_services(mode, scenario):
    if mode not in os.getenv("COMMITGAP_TEST_MODES", "").split(","):
        pytest.skip("Set COMMITGAP_TEST_MODES to opt into dedicated services.")
    assert doctor(Config(mode=mode))["ok"]
    for implementation in ["vulnerable", "idempotent", "inbox"]:
        r = run(
            Config(
                mode=mode, scenario=scenario, implementation=implementation, events=7
            )
        )
        excess = (
            {"crash-after-commit": 7, "crash-mid-ack": 4, "duplicate": 1}.get(
                scenario, 0
            )
            if implementation == "vulnerable"
            else 0
        )
        assert r["status"] == ("FAIL" if excess else "PASS"), r
        assert r["verification"]["duplicate_excess"] == excess
        assert r["cleanup"] == "complete"
