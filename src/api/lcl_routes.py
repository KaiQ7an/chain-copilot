"""Standalone FastAPI router for LCL Container Consolidation Studio.

Exports ``router`` (prefix ``/api/v1/lcl``) so it can be mounted cleanly into
the main FastAPI application without modifying ``src/api/main.py`` during
parallel module development.

Endpoints:
- GET  /api/v1/lcl/presets
- POST /api/v1/lcl/plan
- POST /api/v1/lcl/compare-fcl
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.reasoning.lcl_consolidation import (
    CONTAINER_SPECS,
    DEFAULT_TARIFF,
    SYNTHETIC_DATA_TAG,
    CargoItem,
    ContainerType,
    LoadingStrategy,
    PackageType,
    StackabilityMode,
    TariffConfig,
    compare_lcl_vs_fcl,
    get_lcl_presets,
    plan_lcl_consolidation,
)

router = APIRouter(prefix="/api/v1/lcl", tags=["LCL Consolidation"])


class LclCargoItemModel(BaseModel):
    """Single cargo SKU entry with physical dimensions, weight, and stacking rules."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "item_id": "SYN-SKU-01",
                    "name": "Wrapped Industrial Pallet",
                    "length_cm": 120.0,
                    "width_cm": 100.0,
                    "height_cm": 135.0,
                    "quantity": 4,
                    "unit_weight_kg": 260.0,
                    "package_type": "PLT",
                    "stackable": True,
                    "max_stack_layers": 2,
                    "max_load_above_kg": 200.0,
                    "fragile": False,
                    "allow_rotation": True,
                    "keep_upright": True,
                    "priority": 4,
                    "destination_port": "DEHAM",
                }
            ]
        }
    )

    item_id: str = Field(..., min_length=1, max_length=64, description="Unique SKU or shipment ID")
    name: str = Field(..., min_length=1, max_length=120, description="Cargo commodity description")
    length_cm: float = Field(..., gt=0.0, le=1500.0, allow_inf_nan=False)
    width_cm: float = Field(..., gt=0.0, le=400.0, allow_inf_nan=False)
    height_cm: float = Field(..., gt=0.0, le=400.0, allow_inf_nan=False)
    quantity: int = Field(..., ge=1, le=500)
    unit_weight_kg: float = Field(..., gt=0.0, le=35000.0, allow_inf_nan=False)
    package_type: PackageType = Field(default="CTN")
    stackable: bool = Field(default=True)
    stackability: StackabilityMode | None = Field(default=None)
    max_stack_layers: int = Field(default=3, ge=1, le=12)
    max_load_above_kg: float | None = Field(
        default=None, ge=0.0, le=35000.0, allow_inf_nan=False
    )
    fragile: bool = Field(default=False)
    allow_rotation: bool = Field(default=True)
    keep_upright: bool = Field(default=True)
    priority: int = Field(default=3, ge=1, le=5, description="1=unload first (near door), 5=front")
    destination_port: str = Field(default="NLRTM", min_length=2, max_length=32)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("item_id", "name", "destination_port")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must contain non-whitespace characters.")
        return cleaned

    def to_cargo_item(self) -> CargoItem:
        return CargoItem(
            item_id=self.item_id,
            name=self.name,
            length_cm=self.length_cm,
            width_cm=self.width_cm,
            height_cm=self.height_cm,
            quantity=self.quantity,
            unit_weight_kg=self.unit_weight_kg,
            package_type=self.package_type,
            stackable=self.stackable,
            stackability=self.stackability,
            max_stack_layers=self.max_stack_layers,
            max_load_above_kg=self.max_load_above_kg,
            fragile=self.fragile,
            allow_rotation=self.allow_rotation,
            keep_upright=self.keep_upright,
            priority=self.priority,
            destination_port=self.destination_port,
            color=self.color,
        )


class LclTariffOverrideModel(BaseModel):
    """Optional synthetic tariff overrides for LCL vs FCL comparison."""

    lcl_rate_per_wm_usd: float = Field(default=95.0, gt=0.0, le=5000.0, allow_inf_nan=False)
    lcl_fixed_fee_usd: float = Field(default=285.0, ge=0.0, le=10000.0, allow_inf_nan=False)
    lcl_var_cfs_per_wm_usd: float = Field(default=18.0, ge=0.0, le=1000.0, allow_inf_nan=False)
    lcl_min_wm: float = Field(default=1.0, gt=0.0, le=50.0, allow_inf_nan=False)
    fcl_20gp_usd: float = Field(default=1850.0, gt=0.0, le=50000.0, allow_inf_nan=False)
    fcl_40gp_usd: float = Field(default=3100.0, gt=0.0, le=50000.0, allow_inf_nan=False)
    fcl_40hq_usd: float = Field(default=3350.0, gt=0.0, le=50000.0, allow_inf_nan=False)

    def to_tariff_config(self) -> TariffConfig:
        return TariffConfig(
            lcl_rate_per_wm_usd=self.lcl_rate_per_wm_usd,
            lcl_fixed_fee_usd=self.lcl_fixed_fee_usd,
            lcl_var_cfs_per_wm_usd=self.lcl_var_cfs_per_wm_usd,
            lcl_min_wm=self.lcl_min_wm,
            fcl_20gp_usd=self.fcl_20gp_usd,
            fcl_40gp_usd=self.fcl_40gp_usd,
            fcl_40hq_usd=self.fcl_40hq_usd,
        )


class LclPlanRequest(BaseModel):
    """Request payload for deterministic 3D LCL container packing."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "container_type": "20GP",
                    "strategy": "safety",
                    "clearance_cm": 1.0,
                    "min_support_ratio": 0.72,
                    "items": [
                        {
                            "item_id": "SYN-CRATE-01",
                            "name": "Gearbox Wooden Crate",
                            "length_cm": 105,
                            "width_cm": 90,
                            "height_cm": 60,
                            "quantity": 4,
                            "unit_weight_kg": 620.0,
                            "package_type": "W/C",
                            "stackable": True,
                            "max_stack_layers": 2,
                            "allow_rotation": True,
                            "priority": 5,
                            "destination_port": "DEHAM",
                        },
                        {
                            "item_id": "SYN-CTN-02",
                            "name": "Sensor Cartons",
                            "length_cm": 60,
                            "width_cm": 50,
                            "height_cm": 45,
                            "quantity": 16,
                            "unit_weight_kg": 9.5,
                            "package_type": "CTN",
                            "stackable": True,
                            "fragile": True,
                            "max_stack_layers": 4,
                            "allow_rotation": True,
                            "priority": 2,
                            "destination_port": "DEHAM",
                        },
                    ],
                }
            ]
        }
    )

    container_type: ContainerType = Field(default="20GP")
    strategy: LoadingStrategy = Field(default="space")
    clearance_cm: float = Field(default=1.0, ge=0.0, le=10.0, allow_inf_nan=False)
    max_payload_kg: float | None = Field(default=None, gt=0.0, le=35000.0, allow_inf_nan=False)
    min_support_ratio: float = Field(default=0.72, ge=0.5, le=1.0, allow_inf_nan=False)
    items: list[LclCargoItemModel] = Field(..., min_length=1, max_length=100)


class LclCompareFclRequest(BaseModel):
    """Request payload for LCL vs FCL (20GP / 40GP / 40HQ) economic & packing comparison."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "strategy": "space",
                    "clearance_cm": 1.0,
                    "items": [
                        {
                            "item_id": "SYN-PLT-01",
                            "name": "Standard ISO Pallet",
                            "length_cm": 120,
                            "width_cm": 100,
                            "height_cm": 125,
                            "quantity": 10,
                            "unit_weight_kg": 350.0,
                            "package_type": "PLT",
                            "stackable": True,
                            "max_stack_layers": 2,
                            "allow_rotation": True,
                            "priority": 3,
                            "destination_port": "NLRTM",
                        }
                    ],
                }
            ]
        }
    )

    strategy: LoadingStrategy = Field(default="space")
    clearance_cm: float = Field(default=1.0, ge=0.0, le=10.0, allow_inf_nan=False)
    max_payload_kg: float | None = Field(default=None, gt=0.0, le=35000.0, allow_inf_nan=False)
    min_support_ratio: float = Field(default=0.72, ge=0.5, le=1.0, allow_inf_nan=False)
    tariff: LclTariffOverrideModel | None = Field(default=None)
    items: list[LclCargoItemModel] = Field(..., min_length=1, max_length=100)


class LclPresetsResponse(BaseModel):
    data_source: Literal["synthetic_demo_data"]
    containers: dict[str, dict[str, Any]]
    default_tariff: dict[str, Any]
    presets: list[dict[str, Any]]


@router.get(
    "/presets",
    response_model=LclPresetsResponse,
    summary="List synthetic LCL consolidation presets and ISO container specifications",
)
def list_lcl_presets() -> dict[str, Any]:
    """Return 3 synthetic ocean-export consolidation presets, container specs, and demo tariffs."""
    return {
        "data_source": SYNTHETIC_DATA_TAG,
        "containers": {k: v.to_dict() for k, v in CONTAINER_SPECS.items()},
        "default_tariff": DEFAULT_TARIFF.to_dict(),
        "presets": get_lcl_presets(),
    }


@router.post(
    "/plan",
    summary="Generate deterministic 3D LCL container loading plan with balance & constraint checks",
)
def create_lcl_plan(req: LclPlanRequest) -> dict[str, Any]:
    """Pack cargo items into the requested ISO container and return 3D placements and KPIs."""
    cargo_items = [item.to_cargo_item() for item in req.items]
    try:
        return plan_lcl_consolidation(
            items=cargo_items,
            container_type=req.container_type,
            strategy=req.strategy,
            clearance_cm=req.clearance_cm,
            max_payload_kg=req.max_payload_kg,
            min_support_ratio=req.min_support_ratio,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid request parameters.") from exc


@router.post(
    "/compare-fcl",
    summary="Compare LCL consolidation cost against 20GP / 40GP / 40HQ FCL container options",
)
def compare_lcl_fcl(req: LclCompareFclRequest) -> dict[str, Any]:
    """Evaluate LCL vs FCL costs, breakeven W/M thresholds, and 3D packing fit across box sizes."""
    cargo_items = [item.to_cargo_item() for item in req.items]
    tariff = req.tariff.to_tariff_config() if req.tariff is not None else DEFAULT_TARIFF
    try:
        return compare_lcl_vs_fcl(
            items=cargo_items,
            strategy=req.strategy,
            clearance_cm=req.clearance_cm,
            max_payload_kg=req.max_payload_kg,
            min_support_ratio=req.min_support_ratio,
            tariff=tariff,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid request parameters.") from exc
