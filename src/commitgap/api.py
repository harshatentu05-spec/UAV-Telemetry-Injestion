from hashlib import sha256
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import store
from .cli import doctor
from .config import EXTERNAL, INSTRUMENTED, SCENARIOS, Config, read
from .engine import run


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    adapter: str
    implementation: str
    scenario: str
    seed: int
    events: int
    expected_effects: int
    timeout: int
    recovery_timeout: int


def create_app(profile=Config(), directory=Path("."), extra=(), policies=()):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    registered = {profile.adapter: profile}
    if profile.adapter != "orders":
        registered["orders"] = Config(
            mode=profile.mode,
            database=profile.database,
            db_port=profile.db_port,
            broker_port=profile.broker_port,
        )
    roots = {profile.adapter: directory}
    for path in extra:
        if not path.is_file():
            raise ValueError("Missing registration.")
        cfg = read(path, {})
        if cfg.adapter in registered or any(
            getattr(cfg, k) != getattr(profile, k)
            for k in ("mode", "db_port", "broker_port", "database")
        ):
            raise ValueError(
                "Use distinct script names on the same isolated environment."
            )
        registered[cfg.adapter] = cfg
        roots[cfg.adapter] = path.parent
    fingerprints = {}
    options = {}
    for name, cfg in registered.items():
        if name != "orders":
            script = roots[name] / name
            if (
                script.is_symlink()
                or not script.is_file()
                or script.stat().st_size > 256000
            ):
                raise ValueError("Missing or invalid registered worker.")
            fingerprints[name] = sha256(script.read_bytes()).hexdigest()
        allowed = (
            EXTERNAL
            if cfg.integration == "external"
            else INSTRUMENTED
            if cfg.integration == "instrumented"
            else set(SCENARIOS) - {"interrupt-worker"}
        )
        variants = (
            ["vulnerable", "idempotent", "inbox"]
            if name == "orders"
            else [cfg.implementation]
        )
        if cfg.integration != "adapter":
            for variant in policies:
                Config.model_validate(cfg.model_dump() | {"implementation": variant})
                if variant not in variants:
                    variants.append(variant)
        options[name] = {
            "scenarios": [
                s
                for s in SCENARIOS
                if s in allowed and (s != "database-locked" or cfg.mode == "local")
            ],
            "implementations": variants,
        }
    lock = Lock()
    current = {"report": None, "stop": None}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method != "GET" and (
            request.headers.get("x-commitgap") != "local"
            or request.headers.get("origin", str(request.base_url).rstrip("/"))
            != str(request.base_url).rstrip("/")
        ):
            return JSONResponse({"detail": "Local requests only."}, 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/api/settings")
    def settings():
        return {"profiles": registered, "scenarios": SCENARIOS, "options": options}

    @app.get("/api/doctor")
    def check():
        return doctor(profile)

    @app.get("/api/runs")
    def history():
        return store.history()

    @app.get("/api/current")
    def active():
        return current["report"]

    @app.get("/api/runs/{key}")
    def report(key: str, download: bool = False):
        try:
            data = store.load(key)
        except (OSError, ValueError):
            raise HTTPException(404, "Report unavailable.")
        if download:
            return JSONResponse(
                data,
                headers={
                    "Content-Disposition": f'attachment; filename="commitgap-{key}.json"'
                },
            )
        return data

    @app.post("/api/cancel")
    def cancel():
        with lock:
            if current["stop"]:
                current["stop"].set()
        return {"requested": True}

    @app.post("/api/runs", status_code=202)
    def start(selection: Selection):
        base = registered.get(selection.adapter)
        if not base or (
            selection.implementation not in options[base.adapter]["implementations"]
        ):
            raise HTTPException(422, "Unknown adapter or implementation.")
        if base.adapter != "orders":
            script = roots[base.adapter] / base.adapter
            if (
                script.is_symlink()
                or not script.is_file()
                or sha256(script.read_bytes()).hexdigest() != fingerprints[base.adapter]
            ):
                raise HTTPException(409, "Script changed. Restart and register again.")
        try:
            cfg = Config.model_validate(base.model_dump() | selection.model_dump())
        except ValidationError:
            raise HTTPException(
                422, "Invalid workload, checkpoint or verification settings."
            )
        with lock:
            if current["stop"]:
                raise HTTPException(409, "An experiment is running.")
            key = uuid4().hex
            stop = Event()
            initial = dict(
                id=key,
                status="RUNNING",
                phase="starting",
                config=cfg.model_dump(),
                timeline=[],
            )
            current.update(report=initial, stop=stop)

            def work():
                try:

                    def update(r):
                        current["report"] = r | {"status": "RUNNING"}

                    result = run(
                        cfg,
                        directory=roots.get(cfg.adapter, directory),
                        run_id=key,
                        cancel=stop,
                        progress=update,
                    )
                    store.save(result)
                    current["report"] = result
                except Exception:
                    current["report"] = initial | {
                        "status": "INFRASTRUCTURE ERROR",
                        "message": "Unable to persist report. Check local storage.",
                    }
                finally:
                    with lock:
                        current["stop"] = None

            Thread(target=work, daemon=False).start()
            return initial

    app.mount(
        "/", StaticFiles(directory=Path(__file__).parent / "dashboard", html=True)
    )
    return app
