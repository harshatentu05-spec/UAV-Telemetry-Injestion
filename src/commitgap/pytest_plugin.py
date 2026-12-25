"""Pytest bridge. No services start at collection or for unrelated tests."""

from pathlib import Path

import pytest

from . import store
from .config import read
from .engine import run


def pytest_addoption(parser):
    group = parser.getgroup("commitgap")
    group.addoption(
        "--commitgap", action="store_true", help="Include opt-in live CommitGap tests"
    )
    group.addoption(
        "--commitgap-config", metavar="PATH", help="Trusted local experiment profile"
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "commitgap: requires explicit --commitgap")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--commitgap"):
        for item in items:
            if item.get_closest_marker("commitgap"):
                item.add_marker(pytest.mark.skip(reason="Opt in with --commitgap"))


class Result:
    def __init__(self, data):
        self.report = data
        self.status = data["status"]
        v = data["verification"] or {}
        self.duplicates = v.get("duplicate_excess")
        self.missing = v.get("missing_events")

    def assert_passed(self):
        r = self.report
        if self.status != "PASS":
            pytest.fail(
                f"{self.status} {r['config']['scenario']} — {r['message']} "
                f"missing={self.missing} excess={self.duplicates} "
                f"sample={(r.get('verification') or {}).get('issues', [])[:1]} "
                f"· commitgap report {r['id']}",
                pytrace=False,
            )


class Runner:
    def __init__(self, path):
        self.path = path

    def run(self, **settings):
        cfg = read(self.path, settings)
        data = run(cfg, directory=self.path.parent)
        store.save(data)
        return Result(data)


@pytest.fixture
def commitgap(request):
    """Discover YAML in the test directory or pytest root, or use an explicit path."""
    explicit = request.config.getoption("--commitgap-config")
    path = Path(explicit) if explicit else request.path.with_name("commitgap.yaml")
    if not explicit and not path.exists():
        path = request.config.rootpath / "commitgap.yaml"
    if not path.is_file():
        pytest.fail("Provide commitgap.yaml or --commitgap-config PATH")
    return Runner(path)
