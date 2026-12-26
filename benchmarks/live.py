"""Run on dedicated services from the checkout root. Never substitute modeled data."""

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

import psutil

from commitgap.pytest_plugin import Runner

APP = Path(__file__).resolve().parents[1] / "examples/billing"
sys.path.insert(0, str(APP))
from test_conventional import exercise


def measure(call):
    proc = psutil.Process()
    stopped = Event()
    peak = [0]

    def sample():
        while not stopped.wait(0.025):
            try:
                rss = sum(
                    p.memory_info().rss for p in [proc, *proc.children(recursive=True)]
                )
                peak[0] = max(peak[0], rss)
            except psutil.Error:
                pass

    def cpu():
        t = os.times()
        return t.user + t.system + t.children_user + t.children_system

    sampler = Thread(target=sample)
    sampler.start()
    start = time.monotonic()
    before = cpu()
    try:
        data = call()
    except Exception as e:
        data = {"status": "ERROR", "kind": type(e).__name__}
    finally:
        elapsed = time.monotonic() - start
        stopped.set()
        sampler.join()
    return dict(
        data,
        wall_ms=round(elapsed * 1000, 1),
        cpu_ms=round((cpu() - before) * 1000, 1),
        peak_kib=peak[0] // 1024,
    )


def conventional(policy, n):
    with TemporaryDirectory() as d:
        rows, want, _ = exercise(policy, n, "after-commit", Path(d))
        extra = Counter(rows) - Counter(want)
        missing = Counter(want) - Counter(rows)
        return dict(
            status="FAIL" if extra or missing else "PASS",
            actual=len(rows),
            extra_rows=sum(extra.values()),
            missing_rows=sum(missing.values()),
        )


def assisted(policy, n, scenario):
    r = (
        Runner(APP / "commitgap.yaml")
        .run(implementation=policy, events=n, scenario=scenario)
        .report
    )
    v = (r["verification"] or {}).copy()
    v.pop("issues", None)
    return {
        k: r.get(k)
        for k in (
            "status",
            "id",
            "effects_at_exit",
            "published",
            "unique_submitted",
            "redelivered",
            "acknowledged",
            "recovery_ms",
            "cleanup",
            "message",
        )
    } | v


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    a = p.parse_args()
    errors = 0
    with a.output.open("x") as out:
        for n in (10, 100, 1000):
            for scenario in (
                "crash-after-commit",
                "normal",
                "duplicate",
                "crash-before-commit",
                "crash-mid-ack",
            ):
                for policy in ("append", "unique", "inbox"):
                    for trial in range(2):
                        funcs = [("commitgap", lambda: assisted(policy, n, scenario))]
                        if scenario == "crash-after-commit":
                            funcs.append(("pytest", lambda: conventional(policy, n)))
                        for tool, call in funcs[:: 1 if trial == 0 else -1]:
                            data = measure(call)
                            row = dict(
                                n=n,
                                scenario=scenario,
                                policy=policy,
                                trial=trial,
                                tool=tool,
                                **data,
                            )
                            print(json.dumps(row), file=out, flush=True)
                            excess = (
                                {
                                    "crash-after-commit": 10,
                                    "crash-mid-ack": 5,
                                    "duplicate": 1,
                                }.get(scenario, 0)
                                if policy == "append"
                                else 0
                            )
                            if (
                                data["status"] != ("FAIL" if excess else "PASS")
                                or data.get("actual") != n + excess
                            ):
                                print("unexpected", row, flush=True)
                                errors += 1
                print(n, scenario, flush=True)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
