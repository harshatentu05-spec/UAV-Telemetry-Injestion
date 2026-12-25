import json
import os
import re
from pathlib import Path
from uuid import uuid4


def root():
    return Path(os.environ.get("COMMITGAP_HOME", ".commitgap")) / "runs"


def save(report):
    path = root()
    path.mkdir(exist_ok=True, parents=True)
    tmp = path / (uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(report, indent=2))
    tmp.replace(path / (report["id"] + ".json"))


def load(key):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Use a full experiment ID.")
    return json.loads((root() / (key + ".json")).read_text())


def history():
    results = []
    for path in root().glob("*.json"):
        try:
            r = load(path.stem)
            results.append(
                {k: v for k, v in r.items() if k not in ("timeline", "verification")}
                | {
                    "verification": {
                        k: v
                        for k, v in (r["verification"] or {}).items()
                        if k != "issues"
                    }
                }
            )
        except (ValueError, KeyError, OSError):
            continue
    return sorted(results, key=lambda r: r["started"], reverse=True)


def compare(a, b):
    ignore = {"implementation", "adapter"}
    same = (
        a.get("workload_sha256")
        and a.get("workload_sha256") == b.get("workload_sha256")
        and all(
            a["config"][k] == b["config"].get(k) for k in a["config"] if k not in ignore
        )
    )
    return dict(equivalent_workload=bool(same), runs=[a, b])
