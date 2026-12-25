import argparse
import json
import signal
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from threading import Event

import yaml
from pydantic import ValidationError

from . import store
from .config import EXIT_CODES, SCENARIOS, Config, read
from .engine import run
from .services import database, queue


def doctor(cfg):
    result = {"sqlite": "ready", "postgres": "disabled", "rabbitmq": "disabled"}
    try:
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE TABLE probe(x INT)")
            conn.commit()
    except sqlite3.Error:
        result["sqlite"] = "error"
    if cfg.mode != "local":
        try:
            with database(cfg, None, "pg_catalog") as (_, cur):
                cur.execute(
                    "SELECT has_database_privilege(current_database(), 'CREATE')"
                )
                result["postgres"] = "ready" if cur.fetchone()[0] else "missing CREATE"
        except Exception as exc:
            result["postgres"] = type(exc).__name__
    if cfg.mode == "rabbitmq":
        try:
            with queue(cfg, ""):
                result["rabbitmq"] = "ready"
        except Exception as exc:
            result["rabbitmq"] = type(exc).__name__
    result["ok"] = all(v in ("ready", "disabled") for v in result.values())
    return result


def describe(r):
    v = r.get("verification") or {}
    summary = f"{r['status']}  {r['id']}  {r['config']['implementation']}  {r['config']['scenario']}"
    if v:
        summary += f"  rows {v['actual']}/{v['expected']}  excess {v['duplicate_excess']}  missing {v['missing_effects']}  unexpected {v['unexpected_effects']}  mismatched {v['wrong_values']}"
    return summary


def main():
    parser = argparse.ArgumentParser(
        prog="commitgap", description="Local consumer crash tests"
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
    for name in (
        "init",
        "doctor",
        "scenarios",
        "run",
        "history",
        "report",
        "compare",
        "dashboard",
    ):
        sub = commands.add_parser(name)
        if name in ("init", "run", "doctor", "dashboard"):
            sub.add_argument("--config", type=Path)
        if name != "dashboard":
            sub.add_argument("--json", action="store_true")
        if name == "run":
            for param in (
                "scenario",
                "implementation",
                "mode",
                "events",
                "seed",
                "timeout",
                "recovery_timeout",
            ):
                sub.add_argument(
                    "--" + param.replace("_", "-"),
                    type=int
                    if param in ("events", "seed", "timeout", "recovery_timeout")
                    else str,
                )
        if name == "dashboard":
            sub.add_argument("--port", default=8765, type=int)
            sub.add_argument(
                "--register", action="append", type=Path, default=[], metavar="PROFILE"
            )
            sub.add_argument(
                "--allow-policy", action="append", default=[], metavar="NAME"
            )
        if name == "report":
            sub.add_argument("id")
        if name == "compare":
            sub.add_argument("ids", nargs=2)
    a = parser.parse_args()

    def out(data, human):
        print(json.dumps(data) if getattr(a, "json", False) else human)

    try:
        if a.cmd == "init":
            path = a.config or Path("commitgap.yaml")
            with path.open("x") as f:
                yaml.safe_dump(Config().model_dump(), f, sort_keys=False)
            out(
                {"created": str(path)},
                f"Created {path}. Run commitgap doctor, then commitgap run.",
            )
        elif a.cmd == "scenarios":
            out(SCENARIOS, "\n".join(f"{k:26} {v}" for k, v in SCENARIOS.items()))
        elif a.cmd == "history":
            rows = store.history()
            out(
                rows,
                "\n".join(map(describe, rows))
                or "No experiments yet. Try commitgap run.",
            )
        elif a.cmd == "report":
            r = store.load(a.id)
            out(r, describe(r) + "\n" + r["message"] + "\n" + json.dumps(r, indent=2))
        elif a.cmd == "compare":
            data = store.compare(*(store.load(x) for x in a.ids))
            out(
                data,
                (
                    "Matched inputs"
                    if data["equivalent_workload"]
                    else "Different or unverified inputs"
                )
                + "\n"
                + "\n".join(map(describe, data["runs"])),
            )
        else:
            path = a.config or Path("commitgap.yaml")
            if a.config and not path.is_file():
                raise ValueError("Configuration file missing.")
            cfg = read(
                path,
                {
                    k: v
                    for k, v in vars(a).items()
                    if k in Config.model_fields and v is not None
                },
            )
            if cfg.adapter != "orders" and not a.config:
                raise ValueError(
                    "Explicitly register trusted adapter code with --config PATH."
                )
            if a.cmd == "doctor":
                d = doctor(cfg)
                if cfg.adapter != "orders":
                    script = path.parent / cfg.adapter
                    d["script"] = (
                        "ready"
                        if script.is_file() and not script.is_symlink()
                        else "missing"
                    )
                    d["ok"] = d["ok"] and d["script"] == "ready"
                out(
                    d,
                    "  ".join(f"{k}={v}" for k, v in d.items())
                    + "\nCheck test credentials and local services if any checks fail.",
                )
                return 0 if d["ok"] else 5
            if a.cmd == "dashboard":
                import uvicorn

                from .api import create_app

                uvicorn.run(
                    create_app(cfg, path.parent, a.register, a.allow_policy),
                    host="127.0.0.1",
                    port=a.port,
                    access_log=False,
                )
            else:
                cancel = Event()
                signal.signal(signal.SIGINT, lambda *_: cancel.set())
                phase = None

                def show(row):
                    nonlocal phase
                    if phase != row["phase"] and not a.json:
                        print(
                            f"  {row['phase']} · {row['database']} / {row['queue']}",
                            file=sys.stderr,
                        )
                        phase = row["phase"]

                r = run(cfg, directory=path.parent, progress=show, cancel=cancel)
                store.save(r)
                out(
                    r,
                    describe(r)
                    + "\n"
                    + r["message"]
                    + "\nInspect with commitgap report "
                    + r["id"],
                )
                return EXIT_CODES[r["status"]]
    except (ValueError, OSError, yaml.YAMLError) as exc:
        msg = "Invalid input. Check file, experiment ID and YAML syntax."
        if isinstance(exc, ValidationError):
            msg = " / ".join(
                ".".join(map(str, e["loc"])) + " " + e["msg"] for e in exc.errors()
            )
        elif isinstance(exc, FileExistsError):
            msg = "Configuration exists. Choose another path using --config."
        elif isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            msg = str(exc)
        out({"status": "INVALID CONFIGURATION", "message": msg}, msg)
        return 2
    return 0
