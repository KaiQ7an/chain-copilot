"""Read-only operations snapshots and stateless numeric drift checks."""

import sqlite3
from contextlib import closing
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.config import settings
from src.ml.predict import model_state
from src.ops.drift_monitor import check_drift
from src.ops.model_registry import RISK_MODEL, inventory
from src.ops.structured_logging import counts
from src.rag.index import has_valid_openai_key

TAG = "Operations & Reliability"
router = APIRouter(prefix="/api/v1/ops", tags=[TAG])
Sample = Annotated[float, Field(strict=True, ge=-1e12, le=1e12, allow_inf_nan=False)]
Series = Annotated[list[Sample | None], Field(min_length=1, max_length=4096)]
Feature = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,63}$")]
Panel = Annotated[dict[Feature, Series], Field(min_length=1, max_length=32)]
Level = Literal["ok", "warning", "critical"]


class DriftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: Panel | None = None
    current: Panel | None = None

    @model_validator(mode="after")
    def validate_panels(self):
        if self.model_fields_set and (
            not self.reference
            or not self.current
            or self.reference.keys() != self.current.keys()
            or any(all(x is None for x in values) for values in self.reference.values())
        ):
            raise ValueError("Provide matching features with observed reference samples")
        return self


class FeatureReport(BaseModel):
    level: Level
    psi: float | None
    mean_shift: float | None
    std_shift: float | None
    missing_delta: float
    out_of_range: float | None
    alerts: list[str]


class DriftReport(BaseModel):
    level: Level
    features: dict[str, FeatureReport]
    self_check: bool


@router.post("/drift-check", response_model=DriftReport)
def drift_check(payload: DriftRequest):
    """Send {} for a stable baseline check. Use null for missing observations."""
    baseline = {"scheduled_days": [0, 1, 2, 4] * 25}
    return dict(
        self_check=payload.reference is None,
        **check_drift(payload.reference or baseline, payload.current or baseline),
    )


def database_ready():
    try:
        with closing(
            sqlite3.connect(settings.db_path.as_uri() + "?mode=ro", uri=True, timeout=0.1)
        ) as conn:
            return conn.execute("SELECT 1 FROM orders LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return False


class Artifact(BaseModel):
    version: str
    exists: bool
    sha256: str | None
    degraded: bool


class Reliability(BaseModel):
    version: str
    release: str
    status: Literal["ok", "degraded"]
    items: dict[str, Artifact]
    capabilities: dict[str, str]
    audit: dict[str, int]


@router.get("/reliability", response_model=Reliability)
def reliability(request: Request):
    """Hash local artifacts and probe SQLite read-only. Counts exclude this request."""
    report = inventory()
    db = database_ready()
    model = report["items"][RISK_MODEL]
    state = model_state(None if model["degraded"] else model["sha256"])
    model["degraded"] = state == "unavailable"
    if not db or model["degraded"]:
        report["status"] = "degraded"
    request.state.degraded = report["status"] == "degraded"
    ready = db and not model["degraded"]
    online = settings.llm_provider == "openai" and has_valid_openai_key()
    return dict(
        version=request.app.version,
        release="3.6",
        **report,
        audit=counts(),
        capabilities={
            "database": "ready" if db else "unavailable",
            "order_scoring": "ready" if ready else "unavailable",
            "risk_model": state,
            "copilot_provider": "openai" if online else "offline",
            "online_replay": "local"
            if settings.raw_dataco_path.is_file()
            else "synthetic_fallback",
        },
    )
