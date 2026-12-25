"""Save concise measurements. No published load or remote inputs."""

import argparse
import json
import platform
import sqlite3
import statistics
from pathlib import Path

from commitgap import __version__
from commitgap.config import Config
from commitgap.engine import run
from commitgap.services import database


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["local", "postgres", "rabbitmq"], default="local")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    cfg = Config(mode=a.mode)
    version = sqlite3.sqlite_version
    if a.mode != "local":
        with database(cfg, None, "pg_catalog") as (_, cur):
            cur.execute("SHOW server_version")
            version = cur.fetchone()[0]
    data = dict(
        version=__version__,
        mode=a.mode,
        db_version=version,
        python=platform.python_version(),
        machine=platform.machine(),
        os=platform.system(),
        seed=42,
        groups=[],
    )
    for n in [3, 100]:
        for scenario in (
            "normal",
            "crash-before-commit",
            "crash-after-commit",
            "crash-mid-ack",
            "duplicate",
        ):
            values = {"vulnerable": [], "idempotent": []}
            for rep in range(3):
                for impl in list(values)[:: 1 if rep % 2 == 0 else -1]:
                    r = run(
                        Config(
                            mode=a.mode,
                            events=n,
                            scenario=scenario,
                            implementation=impl,
                        )
                    )
                    if r["status"] not in ("PASS", "FAIL"):
                        raise RuntimeError(r["message"])
                    v = r["verification"]
                    excess = (
                        {
                            "crash-after-commit": n,
                            "crash-mid-ack": n - n // 2,
                            "duplicate": 1,
                        }.get(scenario, 0)
                        if impl == "vulnerable"
                        else 0
                    )
                    assert (
                        r["status"] == ("FAIL" if excess else "PASS")
                        and v["actual"] == n + excess
                        and v["duplicate_excess"] == excess
                    )
                    assert (
                        v["missing_events"]
                        == v["wrong_values"]
                        == v["unexpected_effects"]
                        == 0
                    )
                    values[impl].append(
                        [r["id"], v["actual"], r["duration_ms"], r["recovery_ms"]]
                    )
            for impl, observations in values.items():
                times = [o[2] for o in observations]
                data["groups"].append(
                    dict(
                        events=n,
                        scenario=scenario,
                        implementation=impl,
                        observations=observations,
                        median_ms=round(statistics.median(times), 1),
                        sample_sd_ms=round(statistics.stdev(times), 1),
                    )
                )
            print(n, scenario, flush=True)
    a.out.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
