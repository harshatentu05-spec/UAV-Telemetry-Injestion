"""Validate the paired measurement artifact and summarize timing, without services."""

import argparse
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "file", nargs="?", type=Path, default=Path(__file__).with_name("live.jsonl")
)
args = parser.parse_args()
if not __debug__:
    parser.error("Run without -O to check assertions")
rows = [json.loads(line) for line in args.file.read_text().splitlines()]
points = [
    "normal",
    "duplicate",
    "crash-before-commit",
    "crash-after-commit",
    "crash-mid-ack",
]
sizes = [10, 100, 1000]
expected = {
    (n, scenario, policy, trial, tool)
    for n in sizes
    for scenario in points
    for policy in ("append", "unique", "inbox")
    for trial in range(2)
    for tool in (
        ["commitgap", "pytest"] if scenario == "crash-after-commit" else ["commitgap"]
    )
}
for row in rows:
    n, point, policy, trial, tool = key = tuple(
        row[k] for k in ("n", "scenario", "policy", "trial", "tool")
    )
    expected.remove(key)
    extra = (
        {"duplicate": 1, "crash-after-commit": 10, "crash-mid-ack": 5}.get(point, 0)
        if policy == "append"
        else 0
    )
    assert row["status"] == ("FAIL" if extra else "PASS") and row["actual"] == n + extra
    if tool == "commitgap":
        assert row["cleanup"] == "complete"
        assert (
            row["unexpected_effects"]
            == row["missing_effects"]
            == row["wrong_values"]
            == 0
        )
        assert row["redelivered"] == {
            "crash-mid-ack": 5,
            "crash-after-commit": 10,
            "crash-before-commit": 10,
        }.get(point, 0)
        assert row["published"] == row["acknowledged"] == n + int(point == "duplicate")
        assert row["unique_expected_seen"] == row["unique_submitted"] == n
        assert row["duplicate_excess"] == extra
        if point.startswith("crash-"):
            assert row["effects_at_exit"] == (
                0 if point == "crash-before-commit" else 10
            )
    else:
        assert row["missing_rows"] == 0 and row["extra_rows"] == extra
assert not expected
print("events tool wall_ms min_ms max_ms cpu_ms peak_MiB recovery_ms")
for n in sizes:
    for tool in ["pytest", "commitgap"]:
        group = [
            r
            for r in rows
            if r["scenario"] == "crash-after-commit"
            and r["n"] == n
            and r["tool"] == tool
        ]
        wall = [r["wall_ms"] for r in group]
        print(
            n,
            tool,
            round(median(wall), 1),
            min(wall),
            max(wall),
            median(r["cpu_ms"] for r in group),
            round(median(r["peak_kib"] for r in group) / 1024, 1),
            round(median(r["recovery_ms"] for r in group), 1)
            if tool == "commitgap"
            else "n/a",
        )
