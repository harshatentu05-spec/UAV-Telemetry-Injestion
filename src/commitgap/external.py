"""A cooperative hook plus a fixed loopback launch contract for batch workers."""

import os
import sys
import time
from pathlib import Path

from .services import queue
from .stage import EXIT, journal


def checkpoint(step: str, *, count: int = 0, redelivered: int | None = None):
    """Report application-owned observations. Inert outside an instrumented run."""
    root = os.getenv("COMMITGAP_TRACE_DIR")
    if not root:
        return
    if step not in {
        "received",
        "before-commit",
        "after-commit",
        "mid-ack",
        "acknowledged",
    }:
        raise ValueError("Unknown checkpoint")
    folder = Path(root)
    data = {}
    if type(count) is not int or not 0 <= count <= 1001:
        raise ValueError("Invalid count")
    if step == "received":
        data["count"] = count
        if redelivered is not None:
            if type(redelivered) is not int or not 0 <= redelivered <= count:
                raise ValueError("Invalid redelivery count")
            data["broker_replays"] = redelivered
    if step in {"acknowledged", "mid-ack"} and count:
        data["acks"] = count
    journal(folder, "application " + step, **data)
    if os.getenv("COMMITGAP_BREAK_AT") == step:
        journal(folder, "exit requested", boundary="crash-" + step)
        os._exit(EXIT)


def command(cfg, folder, source, first):
    """Pass only test endpoints and a minimal OS runtime environment."""
    keep = {
        "PATH",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LC_ALL",
        "APPDATA",
        "LOCALAPPDATA",
        "VIRTUAL_ENV",
        "LD_LIBRARY_PATH",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(
        PGHOST="127.0.0.1",
        PGHOSTADDR="127.0.0.1",
        PGPORT=str(cfg.db_port),
        PGUSER="commitgap",
        PGDATABASE=cfg.database,
        PGPASSWORD=os.environ["COMMITGAP_DB_PASSWORD"],
        PGOPTIONS="-c search_path="
        + folder.name
        + " -c statement_timeout=4000 -c lock_timeout=2000",
        AMQP_PORT=str(cfg.broker_port),
        AMQP_HOST="127.0.0.1",
        AMQP_USER="commitgap",
        AMQP_VHOST="commitgap_test",
        AMQP_PASSWORD=os.environ["COMMITGAP_BROKER_PASSWORD"],
        QUEUE_NAME=cfg.queue_prefix + "_" + folder.name,
        WRITE_POLICY=cfg.implementation,
    )
    if cfg.integration == "instrumented":
        env["COMMITGAP_TRACE_DIR"] = str(folder)
        if first and cfg.scenario.startswith("crash-"):
            env["COMMITGAP_BREAK_AT"] = cfg.scenario.removeprefix("crash-")
    return [sys.executable, str(source.resolve())], env


def watch(cfg, folder):
    """Independent broker observer. A ready-count change cannot locate commit."""
    name = cfg.queue_prefix + "_" + folder.name
    with queue(cfg, name) as ch:
        (folder / "armed").touch()
        while True:
            ready = ch.queue_declare(name, passive=True).method.message_count
            if ready < cfg.events:
                (folder / "tmp").write_text(str(ready))
                (folder / "tmp").replace(folder / "observed")
                return
            time.sleep(0.005)
