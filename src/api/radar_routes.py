"""Standalone FastAPI router for Freight Operations, Carrier Slot Radar & Demo Scenarios.

Exports:
    router = APIRouter(prefix="/api/v1/freight", tags=["Freight Operations & Slot Radar"])

Endpoints:
- GET  /api/v1/freight/workflow
- GET  /api/v1/freight/radar/feed
- POST /api/v1/freight/radar/evaluate
- GET  /api/v1/freight/scenarios
- GET  /api/v1/freight/scenarios/{scenario_id}
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.reasoning.carrier_slot_radar import (
    MonitorTaskConfig,
    SailingState,
    SlotSnapshot,
    SlotStatus,
    evaluate_slot_snapshots,
    get_demo_scenario,
    get_demo_scenarios,
    get_freight_workflow,
    get_synthetic_radar_feed,
)

router = APIRouter(prefix="/api/v1/freight", tags=["Freight Operations & Slot Radar"])


class SlotSnapshotInput(BaseModel):
    """Standardized carrier slot snapshot payload (Browser Extension / EDI contract)."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "carrier_code": "OCEAN-BETA",
                "carrier_name": "EuroBridge Maritime",
                "service_loop": "EU-EXPRESS-2",
                "vessel": "MV HANSEATIC CREST",
                "voyage": "219W",
                "origin": "CNTXG",
                "destination": "DEHAM",
                "etd": "2027-01-05",
                "eta": "2027-02-08",
                "equipment_type": "40HQ",
                "remaining_teu": 7,
                "rate_usd": 2690.0,
                "availability_flag": True,
                "sailing_status": "OPEN",
                "transit_days": 34,
                "reliability_score": 0.91,
                "rate_type": "CONTRACT",
                "captured_at": "2026-12-28T10:15:00+08:00",
            }
        }
    )

    carrier_code: str = Field(..., min_length=2, max_length=40)
    carrier_name: str = Field(..., min_length=2, max_length=100)
    service_loop: str = Field(default="MAIN-LOOP", max_length=60)
    vessel: str = Field(..., min_length=1, max_length=100)
    voyage: str = Field(..., min_length=1, max_length=40)
    origin: str = Field(..., min_length=2, max_length=60)
    destination: str = Field(..., min_length=2, max_length=60)
    etd: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    eta: str = Field(default="TBD", max_length=20)
    equipment_type: str = Field(..., min_length=2, max_length=40)
    remaining_teu: int | None = Field(default=None, ge=0, le=50000)
    rate_usd: float | None = Field(default=None, ge=0.0, le=500000.0)
    availability_flag: bool = True
    sailing_status: str = Field(default="OPEN", max_length=30)
    transit_days: int = Field(default=34, ge=1, le=120)
    reliability_score: float = Field(default=0.85, ge=0.0, le=1.0)
    rate_type: Literal["CONTRACT", "SPOT", "RESTRICTED"] = "CONTRACT"
    captured_at: str = Field(default="2026-12-28T10:15:00+08:00", max_length=40)
    source_channel: str = Field(default="browser_extension_schema_v1", max_length=60)


class MonitorTaskInput(BaseModel):
    """Monitoring task rules for lane, ETD window, thresholds, and cooldown."""

    task_id: str = Field(default="RADAR-CUSTOM", min_length=1, max_length=60)
    name: str = Field(default="Custom Lane Slot Watch", min_length=1, max_length=120)
    origin: str = Field(..., min_length=2, max_length=60)
    destination: str = Field(..., min_length=2, max_length=60)
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    equipment_types: list[str] = Field(default_factory=lambda: ["40HQ"], min_length=1)
    required_quantities: dict[str, int] = Field(default_factory=lambda: {"40HQ": 4})
    delta_threshold: int = Field(default=2, ge=1, le=500)
    low_stock_threshold: int = Field(default=3, ge=1, le=500)
    max_rate_usd: float | None = Field(default=None, gt=0.0, le=500000.0)
    allow_unknown_available: bool = False
    cooldown_minutes: int = Field(default=30, ge=0, le=1440)
    poll_interval_minutes: int = Field(default=5, ge=3, le=1440)
    quiet_hours_enabled: bool = True
    quiet_start_hhmm: str = Field(default="22:00", pattern=r"^\d{2}:\d{2}$")
    quiet_end_hhmm: str = Field(default="08:00", pattern=r"^\d{2}:\d{2}$")
    muted: bool = False

    @field_validator("required_quantities")
    @classmethod
    def _validate_quantities(cls, value: dict[str, int]) -> dict[str, int]:
        if not value:
            raise ValueError("required_quantities must include at least one equipment entry.")
        for k, qty in value.items():
            if qty < 1:
                raise ValueError(f"Required quantity for '{k}' must be >= 1.")
        return value


class PreviousStateInput(BaseModel):
    """Optional prior per-sailing state for transition & cooldown evaluation."""

    sailing_key: str = Field(..., min_length=3, max_length=240)
    status: SlotStatus
    remaining_teu: int | None = Field(default=None, ge=0, le=50000)
    reference_teu: int | None = Field(default=None, ge=0, le=50000)
    last_rate_usd: float | None = Field(default=None, ge=0.0, le=500000.0)
    last_alert_at: str | None = None
    last_alert_severity: Literal["critical", "high", "medium", "info"] | None = None
    etd: str = ""


class RadarEvaluateRequest(BaseModel):
    """Request body for POST /api/v1/freight/radar/evaluate."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "task": {
                    "task_id": "RADAR-CNTXG-DEHAM",
                    "name": "Tianjin -> Hamburg 40HQ Watch",
                    "origin": "CNTXG",
                    "destination": "DEHAM",
                    "start_date": "2027-01-01",
                    "end_date": "2027-01-20",
                    "equipment_types": ["40HQ"],
                    "required_quantities": {"40HQ": 4},
                    "delta_threshold": 2,
                    "low_stock_threshold": 3,
                    "cooldown_minutes": 30,
                },
                "previous_states": [
                    {
                        "sailing_key": "OCEAN-BETA|MV HANSEATIC CREST|219W|2027-01-05|40HQ",
                        "status": "SOLD_OUT",
                        "remaining_teu": 0,
                        "reference_teu": 0,
                        "last_rate_usd": 2690.0,
                        "etd": "2027-01-05",
                    }
                ],
                "current_snapshots": [
                    {
                        "carrier_code": "OCEAN-BETA",
                        "carrier_name": "EuroBridge Maritime",
                        "service_loop": "EU-EXPRESS-2",
                        "vessel": "MV HANSEATIC CREST",
                        "voyage": "219W",
                        "origin": "CNTXG",
                        "destination": "DEHAM",
                        "etd": "2027-01-05",
                        "eta": "2027-02-08",
                        "equipment_type": "40HQ",
                        "remaining_teu": 7,
                        "rate_usd": 2690.0,
                        "availability_flag": True,
                        "sailing_status": "OPEN",
                        "transit_days": 34,
                        "reliability_score": 0.91,
                        "rate_type": "CONTRACT",
                    }
                ],
                "evaluated_at_iso": "2026-12-28T10:15:00+08:00",
                "benchmark_rate_usd": 2480.0,
            }
        }
    )

    task: MonitorTaskInput
    previous_states: list[PreviousStateInput] = Field(default_factory=list)
    current_snapshots: list[SlotSnapshotInput] = Field(..., min_length=1, max_length=200)
    evaluated_at_iso: str = Field(default="2026-12-28T10:15:00+08:00", max_length=40)
    benchmark_rate_usd: float = Field(default=2480.0, gt=0.0, le=500000.0)


@router.get(
    "/workflow",
    summary="Get 10-step freight forwarding workflow and ChainCopilot module mapping",
)
def read_freight_workflow() -> dict[str, Any]:
    """Return the 10-step end-to-end freight workflow with inputs, modules, and human boundaries."""
    return get_freight_workflow()


@router.get(
    "/radar/feed",
    summary="Get synthetic Carrier Capacity & Slot Radar feed with alerts and alternate carriers",
)
def read_radar_feed(
    lane: str = Query(
        default="CNTXG-DEHAM",
        description="Synthetic lane selector: CNTXG-DEHAM or CNTXG-NLRTM",
    ),
    equipment_type: str | None = Query(
        default=None,
        description="Optional equipment filter: 20GP, 40GP, 40HQ, 45HQ, or ANY",
    ),
    max_rate_usd: float | None = Query(
        default=None,
        gt=0.0,
        le=500000.0,
        description="Optional maximum freight rate ceiling in USD",
    ),
) -> dict[str, Any]:
    """Return synthetic real-time slot view, state-transition alerts, and alternate carrier routing."""
    try:
        return get_synthetic_radar_feed(
            lane_filter=lane,
            equipment_type=equipment_type,
            max_rate_usd=max_rate_usd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid request parameters.") from exc


@router.post(
    "/radar/evaluate",
    summary="Evaluate carrier slot snapshots for state transitions and alternate carrier ranking",
)
def evaluate_radar_snapshots(payload: RadarEvaluateRequest) -> dict[str, Any]:
    """Run stateful slot-transition detection, cooldown dedup, and alternate carrier ranking."""
    task_cfg = MonitorTaskConfig(
        task_id=payload.task.task_id,
        name=payload.task.name,
        origin=payload.task.origin,
        destination=payload.task.destination,
        start_date=payload.task.start_date,
        end_date=payload.task.end_date,
        equipment_types=tuple(payload.task.equipment_types),
        required_quantities=dict(payload.task.required_quantities),
        delta_threshold=payload.task.delta_threshold,
        low_stock_threshold=payload.task.low_stock_threshold,
        max_rate_usd=payload.task.max_rate_usd,
        allow_unknown_available=payload.task.allow_unknown_available,
        cooldown_minutes=payload.task.cooldown_minutes,
        poll_interval_minutes=payload.task.poll_interval_minutes,
        quiet_hours_enabled=payload.task.quiet_hours_enabled,
        quiet_start_hhmm=payload.task.quiet_start_hhmm,
        quiet_end_hhmm=payload.task.quiet_end_hhmm,
        muted=payload.task.muted,
    )
    prev_map = {
        item.sailing_key: SailingState(
            sailing_key=item.sailing_key,
            status=item.status,
            remaining_teu=item.remaining_teu,
            reference_teu=item.reference_teu,
            last_rate_usd=item.last_rate_usd,
            last_alert_at=item.last_alert_at,
            last_alert_severity=item.last_alert_severity,
            etd=item.etd,
        )
        for item in payload.previous_states
    }
    snapshots = [
        SlotSnapshot(
            carrier_code=s.carrier_code,
            carrier_name=s.carrier_name,
            service_loop=s.service_loop,
            vessel=s.vessel,
            voyage=s.voyage,
            origin=s.origin,
            destination=s.destination,
            etd=s.etd,
            eta=s.eta,
            equipment_type=s.equipment_type,
            remaining_teu=s.remaining_teu,
            rate_usd=s.rate_usd,
            availability_flag=s.availability_flag,
            sailing_status=s.sailing_status,
            transit_days=s.transit_days,
            reliability_score=s.reliability_score,
            rate_type=s.rate_type,
            captured_at=s.captured_at,
            source_channel=s.source_channel,
        )
        for s in payload.current_snapshots
    ]
    try:
        return evaluate_slot_snapshots(
            task=task_cfg,
            previous_states=prev_map,
            snapshots=snapshots,
            evaluated_at_iso=payload.evaluated_at_iso,
            benchmark_rate_usd=payload.benchmark_rate_usd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid request parameters.") from exc


@router.get(
    "/scenarios",
    summary="List all 3 one-click freight disruption demo scenarios (5-part decision packets)",
)
def list_demo_scenarios() -> dict[str, Any]:
    """Return all 3 structured 5-part demo scenarios (Capacity Shortage, Demand Surge, Cancellation)."""
    scenarios = get_demo_scenarios()
    return {
        "version": "v2.6",
        "count": len(scenarios),
        "scenario_ids": [s["scenario_id"] for s in scenarios],
        "scenarios": scenarios,
    }


@router.get(
    "/scenarios/{scenario_id}",
    summary="Get a specific one-click demo scenario by ID",
)
def read_demo_scenario(scenario_id: str) -> dict[str, Any]:
    """Return the complete 5-part structured decision packet for a single scenario ID."""
    scenario = get_demo_scenario(scenario_id)
    if scenario is None:
        valid_ids = [s["scenario_id"] for s in get_demo_scenarios()]
        raise HTTPException(
            status_code=404,
            detail=f"Unknown scenario_id. Valid IDs: {', '.join(valid_ids)}",
        )
    return scenario
