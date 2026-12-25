from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

EXTERNAL = {"normal", "duplicate", "interrupt-worker", "consumer-offline"}
INSTRUMENTED = EXTERNAL | {"crash-before-commit", "crash-after-commit", "crash-mid-ack"}
SCENARIOS = {
    "interrupt-worker": "Stop a registered worker after the ready count declines. Commit placement is unknown.",
    "normal": "Commit one batch and acknowledge every delivery.",
    "crash-before-processing": "Exit after receipt, before opening the transaction.",
    "crash-mid-batch": "Exit halfway through writing the uncommitted batch.",
    "crash-before-commit": "Exit after the last handler returns, before commit.",
    "crash-after-commit": "Exit after commit returns, before the first ACK.",
    "crash-mid-ack": "Exit after acknowledging half of the committed batch.",
    "duplicate": "Submit a second copy of the first event without a crash.",
    "consumer-offline": "Keep the consumer offline for one second after publication.",
    "database-locked": "Hold an exclusive SQLite lock for the first write attempt.",
}
EXIT_CODES = {
    "PASS": 0,
    "FAIL": 1,
    "INVALID CONFIGURATION": 2,
    "INCONCLUSIVE": 3,
    "TIMEOUT": 4,
    "INFRASTRUCTURE ERROR": 5,
    "CANCELLED": 6,
}
IDENT = r"^[a-z][a-z0-9_]{0,39}$"


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    project: str = Field("orders", pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    adapter: str = Field("orders", pattern=r"^(orders|[a-zA-Z][a-zA-Z0-9_]{0,50}\.py)$")
    implementation: str = Field("idempotent", pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    integration: Literal["adapter", "external", "instrumented"] = "adapter"
    mode: Literal["local", "postgres", "rabbitmq"] = "local"
    scenario: str = "crash-after-commit"
    events: int = Field(20, ge=2, le=1000)
    seed: int = Field(42, ge=0, le=2147483647)
    timeout: int = Field(30, ge=1, le=120)
    recovery_timeout: int = Field(10, ge=1, le=120)
    expected_effects: int = Field(1, ge=1, le=10)
    table: str = Field("orders", pattern=IDENT)
    event_key: str = Field("event_id", pattern=IDENT)
    value_column: str | None = Field("cents", pattern=IDENT)
    wire_id: str = Field("id", pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,49}$")
    wire_value: str = Field("value", pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,49}$")
    queue_prefix: str = Field("events", pattern=IDENT)
    database: str = Field("commitgap_test", pattern=r"^commitgap_[a-z0-9_]{0,20}test$")
    db_port: int = Field(55432, ge=1024, le=65535)
    broker_port: int = Field(55672, ge=1024, le=65535)

    @model_validator(mode="after")
    def check(self):
        if self.wire_id == self.wire_value or (
            self.integration == "adapter"
            and (self.wire_id, self.wire_value) != ("id", "value")
        ):
            raise ValueError(
                "Use separate wire fields only for registered applications."
            )
        if self.integration != "adapter":
            if self.mode != "rabbitmq" or self.adapter == "orders":
                raise ValueError(
                    "Register a trusted worker script and use rabbitmq mode."
                )
            if self.scenario not in (
                EXTERNAL if self.integration == "external" else INSTRUMENTED
            ):
                raise ValueError("Unsupported checkpoint for selected integration.")
        elif self.scenario == "interrupt-worker":
            raise ValueError("Requires an external worker.")
        if self.scenario not in SCENARIOS:
            raise ValueError("Unknown scenario. Run commitgap scenarios.")
        if self.scenario == "database-locked" and self.mode != "local":
            raise ValueError("database-locked requires local SQLite.")
        if self.adapter == "orders" and self.implementation not in (
            "vulnerable",
            "idempotent",
            "inbox",
        ):
            raise ValueError("Choose vulnerable, idempotent or inbox.")
        if self.event_key == self.value_column:
            raise ValueError("Use separate verification columns.")
        return self


def read(path: Path, overrides: dict):
    data = yaml.safe_load(path.read_text()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("Use a YAML mapping.")
    return Config.model_validate({**data, **overrides})
