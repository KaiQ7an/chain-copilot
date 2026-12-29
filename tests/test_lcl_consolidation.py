"""Tests for V2.6 LCL Container Consolidation engine and FastAPI router.

Covers:
- 3D non-overlap AABB collision geometry across all presets & strategies
- Container inner boundary & rear-door aperture checks (including tall cargo in 40HQ vs 20GP/40GP)
- Physical support, non-stackable, fragile base, max_load_above_kg, and max_stack_layers rules
- Overweight & Center-of-Gravity imbalance warnings
- Deterministic reproducibility
- LCL vs FCL economic comparison & breakeven thresholds
- Zero corporate-branding / real-customer data compliance check
- Standalone FastAPI TestClient valid and 422 validation error paths
"""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.lcl_routes import router as lcl_router
from src.reasoning.lcl_consolidation import (
    CONTAINER_SPECS,
    DEFAULT_TARIFF,
    CargoItem,
    compare_lcl_vs_fcl,
    get_lcl_presets,
    plan_lcl_consolidation,
)

app = FastAPI()
app.include_router(lcl_router)
client = TestClient(app)


def _overlap_1d(a1: float, a2: float, b1: float, b2: float) -> float:
    return max(0.0, min(a2, b2) - max(a1, b1))


def _assert_valid_3d_geometry(plan: dict) -> None:
    """Assert zero 3D AABB overlaps, strict inner/door bounds, and valid gravity support."""
    container = plan["container"]
    L = container["inner_length_cm"]
    W = container["inner_width_cm"]
    H = container["inner_height_cm"]
    door_w = container["door_width_cm"]
    door_h = container["door_height_cm"]
    min_support = plan["parameters"]["min_support_ratio"]
    placements = plan["placements"]
    eps = 1e-3

    for b in placements:
        assert b["x"] >= -eps
        assert b["y"] >= -eps
        assert b["z"] >= -eps
        assert b["x"] + b["l"] <= L + eps
        assert b["y"] + b["w"] <= W + eps
        assert b["z"] + b["h"] <= H + eps
        assert b["w"] <= door_w + eps
        assert b["h"] <= door_h + eps

    # Pairwise non-overlap AABB check
    for i in range(len(placements)):
        a = placements[i]
        for j in range(i + 1, len(placements)):
            b = placements[j]
            ox = _overlap_1d(a["x"], a["x"] + a["l"], b["x"], b["x"] + b["l"])
            oy = _overlap_1d(a["y"], a["y"] + a["w"], b["y"], b["y"] + b["w"])
            oz = _overlap_1d(a["z"], a["z"] + a["h"], b["z"], b["z"] + b["h"])
            assert not (ox > 0.05 and oy > 0.05 and oz > 0.05), (
                f"3D overlap detected between {a['box_id']} and {b['box_id']}: "
                f"ox={ox:.2f}, oy={oy:.2f}, oz={oz:.2f}"
            )

    # Gravity support & topological step order check
    by_id = {b["box_id"]: b for b in placements}
    for upper in placements:
        if upper["z"] <= 0.5:
            continue
        footprint = upper["l"] * upper["w"]
        supported_area = 0.0
        for lower in placements:
            if lower["box_id"] == upper["box_id"]:
                continue
            if abs((lower["z"] + lower["h"]) - upper["z"]) < 0.8:
                ox = _overlap_1d(
                    upper["x"], upper["x"] + upper["l"], lower["x"], lower["x"] + lower["l"]
                )
                oy = _overlap_1d(
                    upper["y"], upper["y"] + upper["w"], lower["y"], lower["y"] + lower["w"]
                )
                if ox > 0.5 and oy > 0.5:
                    supported_area += ox * oy
                    assert lower["stackability"] not in ("non-stackable", "floor-no-load")
        assert supported_area / footprint >= min_support - 0.02, (
            f"Floating box {upper['box_id']} at z={upper['z']}: "
            f"support ratio {supported_area / footprint:.3f} < {min_support}"
        )
        for sup_id in upper["supported_by"]:
            assert by_id[sup_id]["step_number"] <= upper["step_number"]

    assert plan["summary"]["support_violation_count"] == 0


def _preset_to_cargo_items(preset: dict) -> list[CargoItem]:
    return [
        CargoItem(
            item_id=it["item_id"],
            name=it["name"],
            length_cm=it["length_cm"],
            width_cm=it["width_cm"],
            height_cm=it["height_cm"],
            quantity=it["quantity"],
            unit_weight_kg=it["unit_weight_kg"],
            package_type=it["package_type"],
            stackable=it["stackable"],
            stackability=it.get("stackability"),
            max_stack_layers=it["max_stack_layers"],
            max_load_above_kg=it.get("max_load_above_kg"),
            fragile=it["fragile"],
            allow_rotation=it["allow_rotation"],
            keep_upright=it["keep_upright"],
            priority=it["priority"],
            destination_port=it["destination_port"],
            color=it.get("color"),
        )
        for it in preset["items"]
    ]


@pytest.mark.parametrize("strategy", ["space", "safety", "efficiency"])
def test_all_presets_geometry_and_support_invariants(strategy: str) -> None:
    presets = get_lcl_presets()
    assert len(presets) == 3

    for preset in presets:
        items = _preset_to_cargo_items(preset)
        plan = plan_lcl_consolidation(
            items=items,
            container_type=preset["recommended_container_type"],
            strategy=strategy,  # type: ignore[arg-type]
        )
        _assert_valid_3d_geometry(plan)
        assert plan["summary"]["placed_units"] > 0
        assert 0.0 < plan["summary"]["volume_utilization_pct"] <= 100.0
        assert 0.0 < plan["summary"]["weight_utilization_pct"] <= 100.0


def test_door_height_aperture_rejects_tall_cargo_in_20gp_and_accepts_in_40hq() -> None:
    tall_rack = CargoItem(
        item_id="TALL-01",
        name="Tall Equipment Frame",
        length_cm=120,
        width_cm=100,
        height_cm=236,  # Exceeds 20GP/40GP door height (228 cm), fits 40HQ door (258 cm)
        quantity=2,
        unit_weight_kg=300.0,
        package_type="W/C",
        stackable=False,
        keep_upright=True,
    )

    plan_20gp = plan_lcl_consolidation([tall_rack], container_type="20GP")
    assert plan_20gp["summary"]["placed_units"] == 0
    assert plan_20gp["summary"]["unplaced_units"] == 2
    assert plan_20gp["unplaced_items"][0]["reason_code"] == "exceeds_door_height"

    plan_40hq = plan_lcl_consolidation([tall_rack], container_type="40HQ")
    _assert_valid_3d_geometry(plan_40hq)
    assert plan_40hq["summary"]["placed_units"] == 2
    assert plan_40hq["summary"]["unplaced_units"] == 0


def test_non_stackable_fragile_and_max_load_constraints() -> None:
    # Fill container width with non-stackable base units and verify nothing stacks on top of them
    items = [
        CargoItem(
            item_id="NONSTK-01",
            name="Non-Stackable Skid",
            length_cm=290,
            width_cm=230,
            height_cm=100,
            quantity=2,
            unit_weight_kg=800.0,
            package_type="W/C",
            stackable=False,
            max_stack_layers=1,
            allow_rotation=False,
        ),
        CargoItem(
            item_id="TOP-CTN-01",
            name="Extra Carton",
            length_cm=60,
            width_cm=50,
            height_cm=40,
            quantity=4,
            unit_weight_kg=10.0,
            package_type="CTN",
            stackable=True,
            max_stack_layers=3,
        ),
    ]
    plan = plan_lcl_consolidation(items, container_type="20GP", clearance_cm=0.0)
    _assert_valid_3d_geometry(plan)

    nonstk_boxes = [b for b in plan["placements"] if b["item_id"] == "NONSTK-01"]
    assert len(nonstk_boxes) == 2
    for base in nonstk_boxes:
        assert base["z"] == 0.0
        for other in plan["placements"]:
            if other["box_id"] == base["box_id"]:
                continue
            assert base["box_id"] not in other["supported_by"]

    # Fragile base should reject heavy crate above, while max_load_above_kg caps cumulative light load
    fragile_items = [
        CargoItem(
            item_id="FRG-BASE",
            name="Fragile Display Cabinet",
            length_cm=290,
            width_cm=230,
            height_cm=100,
            quantity=2,
            unit_weight_kg=200.0,
            package_type="W/C",
            stackable=True,
            max_stack_layers=1,
            max_load_above_kg=30.0,
            fragile=True,
            allow_rotation=False,
        ),
        CargoItem(
            item_id="HVY-TOP",
            name="Heavy Metal Box",
            length_cm=80,
            width_cm=80,
            height_cm=50,
            quantity=2,
            unit_weight_kg=90.0,
            package_type="W/C",
            stackable=True,
            max_stack_layers=2,
        ),
        CargoItem(
            item_id="LGT-TOP",
            name="Light Sensor Carton",
            length_cm=60,
            width_cm=50,
            height_cm=40,
            quantity=5,
            unit_weight_kg=12.0,
            package_type="CTN",
            stackable=True,
            max_stack_layers=2,
        ),
    ]
    plan_frg = plan_lcl_consolidation(fragile_items, container_type="20GP", clearance_cm=0.0)
    _assert_valid_3d_geometry(plan_frg)
    # Heavy crate cannot rest on fragile cabinet (only 2 cabinets fill entire 580x230 floor)
    assert all(b["item_id"] != "HVY-TOP" for b in plan_frg["placements"])
    # Each fragile cabinet allows at most 30 kg above -> max 2 light 12 kg cartons per cabinet (24 kg <= 30 kg)
    light_placed = [b for b in plan_frg["placements"] if b["item_id"] == "LGT-TOP"]
    assert len(light_placed) <= 4


def test_overweight_and_cog_imbalance_warnings() -> None:
    # 1. Overweight request
    overweight_items = [
        CargoItem(
            item_id="STEEL-COIL",
            name="Dense Steel Coils",
            length_cm=110,
            width_cm=110,
            height_cm=90,
            quantity=6,
            unit_weight_kg=5000.0,  # 30,000 kg > 20GP max payload (21,700 kg)
            package_type="W/C",
            stackable=False,
        )
    ]
    plan_wt = plan_lcl_consolidation(overweight_items, container_type="20GP")
    _assert_valid_3d_geometry(plan_wt)
    assert plan_wt["summary"]["is_overweight_request"] is True
    assert plan_wt["summary"]["placed_weight_kg"] <= CONTAINER_SPECS["20GP"].max_payload_kg
    assert plan_wt["summary"]["placed_units"] == 4
    assert plan_wt["summary"]["unplaced_units"] == 2
    assert plan_wt["unplaced_items"][0]["reason_code"] == "overweight"
    assert any("payload cap" in w for w in plan_wt["weight_balance"]["warnings"])

    # 2. Severely off-center longitudinal & lateral CoG (single heavy block pinned at nose-left corner)
    skewed_items = [
        CargoItem(
            item_id="SKEW-01",
            name="Single Heavy Transformer",
            length_cm=110,
            width_cm=100,
            height_cm=100,
            quantity=1,
            unit_weight_kg=4500.0,
            package_type="W/C",
            stackable=False,
        )
    ]
    plan_skew = plan_lcl_consolidation(skewed_items, container_type="40GP", strategy="space")
    _assert_valid_3d_geometry(plan_skew)
    assert plan_skew["weight_balance"]["is_longitudinal_balanced"] is False
    assert plan_skew["weight_balance"]["is_balanced"] is False
    assert any("Longitudinal CoG offset" in w for w in plan_skew["weight_balance"]["warnings"])


def test_deterministic_reproducibility() -> None:
    preset = get_lcl_presets()[0]
    items = _preset_to_cargo_items(preset)
    run1 = plan_lcl_consolidation(items, container_type="20GP", strategy="safety", clearance_cm=1.5)
    run2 = plan_lcl_consolidation(items, container_type="20GP", strategy="safety", clearance_cm=1.5)
    assert json.dumps(run1, sort_keys=True) == json.dumps(run2, sort_keys=True)

    cmp1 = compare_lcl_vs_fcl(items, strategy="safety", clearance_cm=1.5)
    cmp2 = compare_lcl_vs_fcl(items, strategy="safety", clearance_cm=1.5)
    assert json.dumps(cmp1, sort_keys=True) == json.dumps(cmp2, sort_keys=True)


def test_lcl_vs_fcl_economics_and_breakeven() -> None:
    # Small 3.6 CBM shipment -> LCL should beat 20GP FCL
    small_cargo = [
        CargoItem(
            item_id="SMALL-01",
            name="Small Export Pallets",
            length_cm=120,
            width_cm=100,
            height_cm=100,
            quantity=3,
            unit_weight_kg=300.0,
            package_type="PLT",
        )
    ]
    cmp_small = compare_lcl_vs_fcl(small_cargo)
    assert cmp_small["rate_basis"] == "synthetic_demo_rates"
    assert cmp_small["recommendation"]["mode"] == "LCL"
    expected_be_20gp = round(
        (DEFAULT_TARIFF.fcl_20gp_usd - DEFAULT_TARIFF.lcl_fixed_fee_usd)
        / (DEFAULT_TARIFF.lcl_rate_per_wm_usd + DEFAULT_TARIFF.lcl_var_cfs_per_wm_usd),
        2,
    )
    assert cmp_small["breakeven_wm_thresholds"]["20GP"] == expected_be_20gp

    # ~21.6 CBM shipment -> 20GP FCL should beat LCL
    medium_cargo = [
        CargoItem(
            item_id="MED-01",
            name="Medium Export Pallets",
            length_cm=120,
            width_cm=100,
            height_cm=100,
            quantity=18,
            unit_weight_kg=300.0,
            package_type="PLT",
            stackable=True,
            max_stack_layers=2,
        )
    ]
    cmp_med = compare_lcl_vs_fcl(medium_cargo)
    assert cmp_med["recommendation"]["mode"] == "20GP"
    assert cmp_med["recommendation"]["savings_vs_lcl_usd"] > 0


def test_debranding_and_synthetic_data_compliance() -> None:
    presets = get_lcl_presets()
    blob = json.dumps(presets).lower()
    forbidden_terms = (
        "dsv",
        "cornelius",
        "eldeco",
        "baimtec",
        "ossur",
        "chongmeng",
        "ketting",
        "metso",
        "ceva",
        "hapag",
        "sraf07",
        "tjn1091202",
        "ftau2936112",
        "snow xue",
        "princecastle",
    )
    for term in forbidden_terms:
        assert term not in blob, f"Forbidden corporate/legacy term '{term}' leaked into presets!"


def test_fastapi_routes_success_and_validation_errors() -> None:
    # 1. GET /api/v1/lcl/presets
    res_presets = client.get("/api/v1/lcl/presets")
    assert res_presets.status_code == 200
    presets_data = res_presets.json()
    assert presets_data["data_source"] == "synthetic_demo_data"
    assert set(presets_data["containers"].keys()) == {"20GP", "40GP", "40HQ"}
    assert len(presets_data["presets"]) == 3

    sample_items = presets_data["presets"][0]["items"]

    # 2. POST /api/v1/lcl/plan (valid)
    res_plan = client.post(
        "/api/v1/lcl/plan",
        json={
            "container_type": "20GP",
            "strategy": "safety",
            "clearance_cm": 1.0,
            "items": sample_items,
        },
    )
    assert res_plan.status_code == 200
    plan_data = res_plan.json()
    _assert_valid_3d_geometry(plan_data)
    assert plan_data["summary"]["placed_units"] > 0

    # 3. POST /api/v1/lcl/compare-fcl (valid)
    res_cmp = client.post(
        "/api/v1/lcl/compare-fcl",
        json={"strategy": "space", "items": sample_items},
    )
    assert res_cmp.status_code == 200
    cmp_data = res_cmp.json()
    assert cmp_data["rate_basis"] == "synthetic_demo_rates"
    assert len(cmp_data["fcl_options"]) == 3
    assert cmp_data["recommendation"]["mode"] in {"LCL", "20GP", "40GP", "40HQ"}

    # 4. 422 Validation failures
    invalid_payloads = [
        # Empty items
        {"container_type": "20GP", "items": []},
        # Negative dimension
        {
            "container_type": "20GP",
            "items": [
                {
                    "item_id": "BAD-1",
                    "name": "Bad Length",
                    "length_cm": -10,
                    "width_cm": 50,
                    "height_cm": 50,
                    "quantity": 1,
                    "unit_weight_kg": 10,
                }
            ],
        },
        # Zero weight
        {
            "container_type": "20GP",
            "items": [
                {
                    "item_id": "BAD-2",
                    "name": "Zero Weight",
                    "length_cm": 50,
                    "width_cm": 50,
                    "height_cm": 50,
                    "quantity": 1,
                    "unit_weight_kg": 0,
                }
            ],
        },
        # Invalid container type
        {"container_type": "99XX", "items": sample_items},
        # Duplicate item_id
        {"container_type": "20GP", "items": [sample_items[0], sample_items[0]]},
    ]
    for bad in invalid_payloads:
        resp = client.post("/api/v1/lcl/plan", json=bad)
        assert resp.status_code == 422, f"Expected 422 for payload {bad}, got {resp.status_code}"

    # Invalid compare-fcl negative tariff
    resp_bad_tariff = client.post(
        "/api/v1/lcl/compare-fcl",
        json={"items": sample_items, "tariff": {"lcl_rate_per_wm_usd": -5}},
    )
    assert resp_bad_tariff.status_code == 422
