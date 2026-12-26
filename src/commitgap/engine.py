"""Bounded process supervisor and experiment evidence."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import Event
from uuid import uuid4

from . import __version__
from .external import command
from .stage import EXIT, LOCKED


class Stop(Exception):
    pass


def trace(folder):
    if not (folder / "trace").exists():
        return []
    records = []
    for line in (folder / "trace").read_text().splitlines():
        try:
            records.append(json.loads(line))
        except ValueError:
            break
    return records


def snapshot(r, folder, started):
    events = trace(folder)
    for item in events:
        item["ms"] = round(1000 * (item.pop("time") - started), 1)
    r["timeline"] = events
    for key in ["published", "submitted", "effects"]:
        r[key] = next((e[key] for e in reversed(events) if key in e), None)
    r["acknowledged"] = sum(e.get("acks", 0) for e in events)
    r["redelivered"] = max(
        (e["deliveries"] for e in events if e["step"] == "redelivered"), default=0
    )
    if r["config"]["integration"] != "adapter":
        for metric, field in (
            ("acknowledged", "acks"),
            ("redelivered", "broker_replays"),
        ):
            values = [e[field] for e in events if field in e]
            r[metric] = sum(values) if values else None
    r["duration_ms"] = round(1000 * (time.monotonic() - started), 1)
    r["failed_attempts"] = sum(
        e["step"] in ("process exit observed", "stage error") for e in events
    )


def note(folder, step, **data):
    from .stage import journal

    journal(folder, step, **data)


def run(cfg, *, directory=Path("."), cancel=None, progress=None, run_id=None):
    cancel = cancel or Event()
    started = time.monotonic()
    deadline = started + cfg.timeout
    key = run_id or uuid4().hex
    if len(key) != 32 or not key.isalnum():
        raise ValueError("Invalid experiment ID")
    r = dict(
        id=key,
        version=__version__,
        started=datetime.now(UTC).isoformat(),
        config=cfg.model_dump(),
        status="RUNNING",
        recovery_ms=None,
        verification=None,
        queue="RabbitMQ" if cfg.mode == "rabbitmq" else "modeled delivery",
        database="SQLite" if cfg.mode == "local" else "PostgreSQL",
        timeline=[],
        cleanup="pending",
    )
    application = cfg.integration != "adapter"
    interrupt = cfg.scenario == "interrupt-worker"
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / ("cg_" + key)
        folder.mkdir()
        (folder / "config").write_text(cfg.model_dump_json())

        def refresh():
            snapshot(r, folder, started)
            if progress:
                progress(dict(r))

        def launch(action, offset=0, expected=0):
            cleaning = action == "cleanup"
            limit = time.monotonic() + 6 if cleaning else deadline
            if not cleaning and cancel.is_set():
                raise Stop("CANCELLED", "Stopped by operator.")
            r["phase"] = action
            refresh()
            args = [
                sys.executable,
                "-m",
                "commitgap.stage",
                str(folder),
                action,
                str(offset),
            ]
            env = None
            observed = False
            if application and action in ("first", "recover"):
                if sha256(source.read_bytes()).hexdigest() != r["adapter_sha256"]:
                    raise Stop("INCONCLUSIVE", "Registered script changed.")
                args, env = command(cfg, folder, source, action == "first")

            def spawn(cmd, env=None):
                return subprocess.Popen(
                    cmd,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            def stop_child(child):
                if child.poll() is None:
                    child.kill()
                child.wait()

            with ExitStack() as stack:
                monitor = None
                if interrupt and action == "first":
                    monitor = spawn(
                        [
                            sys.executable,
                            "-m",
                            "commitgap.stage",
                            str(folder),
                            "watch",
                            "0",
                        ]
                    )
                    stack.callback(stop_child, monitor)
                    while not (folder / "armed").exists():
                        if cancel.is_set():
                            raise Stop("CANCELLED", "Stopped by operator.")
                        if time.monotonic() >= limit:
                            raise Stop("TIMEOUT", "Observer startup exceeded deadline.")
                        if monitor.poll() is not None:
                            raise Stop(
                                "INFRASTRUCTURE ERROR",
                                "Broker observer startup failed.",
                            )
                        time.sleep(0.01)
                proc = spawn(args, env)
                stack.callback(stop_child, proc)
                try:
                    while proc.poll() is None:
                        if not cleaning and cancel.is_set():
                            raise Stop("CANCELLED", "Stopped by operator.")
                        if time.monotonic() >= limit:
                            raise Stop("TIMEOUT", f"Deadline exceeded during {action}.")
                        if monitor and (
                            (folder / "observed").exists() or monitor.poll() is not None
                        ):
                            if monitor.returncode or not (folder / "observed").exists():
                                raise Stop("INCONCLUSIVE", "Broker observer failed.")
                            proc.kill()
                            proc.wait()
                            observed = proc.returncode == (
                                -9 if sys.platform != "win32" else 1
                            )
                            break
                        refresh()
                        time.sleep(0.005 if monitor else 0.03)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            refresh()
            if not cleaning and cancel.is_set():
                raise Stop("CANCELLED", "Stopped by operator.")
            if time.monotonic() >= limit:
                raise Stop("TIMEOUT", f"Deadline exceeded during {action}.")
            if monitor:
                if not observed:
                    raise Stop(
                        "INCONCLUSIVE",
                        "Worker finished before an interruption could be confirmed.",
                    )
                note(
                    folder,
                    "process exit observed",
                    ready=int((folder / "observed").read_text()),
                )
                return
            if proc.returncode != expected:
                if proc.returncode in (0, 75):
                    raise Stop(
                        "INCONCLUSIVE", f"Required evidence missing during {action}."
                    )
                raise Stop(
                    "INFRASTRUCTURE ERROR",
                    f"{action} exited with code {proc.returncode}. Check doctor, adapter and table mapping.",
                )
            if expected:
                marker = "database busy" if expected == LOCKED else "exit requested"
                last = r["timeline"][-1]
                if (
                    last["step"] != marker
                    or last.get("boundary", cfg.scenario) != cfg.scenario
                ):
                    raise Stop(
                        "INCONCLUSIVE", "The requested checkpoint was not observed."
                    )
                note(folder, "process exit observed", code=expected)

        try:
            if cfg.adapter != "orders":
                source = directory / cfg.adapter
                if (
                    source.is_symlink()
                    or not source.is_file()
                    or source.stat().st_size > 256000
                ):
                    raise Stop(
                        "INVALID CONFIGURATION",
                        "Provide a trusted adapter file beside the YAML.",
                    )
                data = source.read_bytes()
                r["adapter_sha256"] = sha256(data).hexdigest()
                if not application:
                    (folder / "adapter.py").write_bytes(data)
            launch("setup")
            messages = (folder / "messages").read_bytes()
            r["workload_sha256"] = sha256(messages).hexdigest()
            r["unique_submitted"] = len({p["id"] for p in json.loads(messages)})
            if cfg.scenario == "consumer-offline":
                note(folder, "consumer offline")
                refresh()
                if cancel.wait(min(1, max(0, deadline - time.monotonic()))):
                    raise Stop("CANCELLED", "Stopped by operator.")
                note(folder, "consumer available")
            if cfg.scenario == "database-locked":
                lock = sqlite3.connect(folder / "effects.sqlite")
                try:
                    lock.execute("BEGIN EXCLUSIVE")
                    note(folder, "exclusive lock acquired")
                    launch("first", expected=LOCKED)
                finally:
                    lock.close()
                note(folder, "lock released")
            else:
                launch(
                    "first", expected=EXIT if cfg.scenario.startswith("crash-") else 0
                )
            if (
                interrupt
                or cfg.scenario.startswith("crash-")
                or cfg.scenario == "database-locked"
            ):
                recovery = time.monotonic()
                deadline = min(deadline, recovery + cfg.recovery_timeout)
                launch("inspect")
                r["effects_at_exit"] = r["effects"]
                if r["effects_at_exit"] is None and not interrupt:
                    raise Stop(
                        "INCONCLUSIVE",
                        "Cannot inspect the application projection after interruption.",
                    )
                required = cfg.events // 2 if cfg.scenario == "crash-mid-ack" else 0
                if not application and r["acknowledged"] != required:
                    raise Stop(
                        "INCONCLUSIVE", "ACK prefix differs from requested checkpoint."
                    )
                note(folder, "replacement worker requested")
                launch("recover", offset=required)
                r["recovery_ms"] = round(1000 * (time.monotonic() - recovery), 1)
                if not application and r["redelivered"] != cfg.events - required:
                    raise Stop("INCONCLUSIVE", "Incomplete redelivery evidence.")
                deadline = started + cfg.timeout
            if (
                r["published"] != r["submitted"]
                or (not application and r["acknowledged"] != r["published"])
                or r["unique_submitted"] != cfg.events
            ):
                raise Stop("INCONCLUSIVE", "Publication or ACK accounting incomplete.")
            launch("verify")
            result = json.loads((folder / "result").read_text())
            if (
                not r["timeline"]
                or r["timeline"][-1]["step"] != "verification completed"
            ):
                raise Stop("INCONCLUSIVE", "Missing final observation.")
            r["verification"] = result
            if (
                cfg.scenario
                in (
                    "crash-before-commit",
                    "crash-mid-batch",
                    "database-locked",
                    "crash-before-processing",
                )
                and r.get("effects_at_exit") != 0
            ):
                raise Stop(
                    "FAIL",
                    "Effects persisted before the runner committed. Check adapter transaction ownership.",
                )
            if application and not result["issues"]:
                if (
                    r["acknowledged"] is not None
                    and r["acknowledged"] != r["published"]
                ):
                    raise Stop(
                        "INCONCLUSIVE",
                        "Application ACK observations disagree with publication.",
                    )
                if cfg.scenario.startswith("crash-") and r["redelivered"] == 0:
                    raise Stop(
                        "INCONCLUSIVE",
                        "No observed replay at the requested checkpoint.",
                    )
            r["status"] = "FAIL" if result["issues"] else "PASS"
            r["message"] = (
                "Database effects differ from the manifest."
                if result["issues"]
                else "All expected effects matched in this run."
            )
        except Stop as exc:
            r["status"], r["message"] = exc.args
        except (OSError, ValueError, sqlite3.Error, IndexError) as exc:
            r.update(
                status="INFRASTRUCTURE ERROR",
                message=f"Experiment error ({type(exc).__name__}).",
            )
        finally:
            if cfg.mode != "local" and r["status"] != "INVALID CONFIGURATION":
                try:
                    launch("cleanup")
                    r["cleanup"] = "complete"
                except (Stop, OSError):
                    r["cleanup"] = "unconfirmed"
                    if r["status"] == "PASS":
                        r.update(
                            status="INFRASTRUCTURE ERROR",
                            message="Cleanup could not be verified.",
                        )
            else:
                r["cleanup"] = "temporary directory"
            snapshot(r, folder, started)
            r["phase"] = "finished"
    return r
