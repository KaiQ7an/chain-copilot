"""Unit & API contract tests for V2.6 Carrier Capacity & Slot Radar + 10-Step Workflow + 3 Scenarios."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.radar_routes import router
from src.reasoning.carrier_slot_radar import (
    MonitorTaskConfig,
    SailingState,
    SlotSnapshot,
    canonicalize_equipment,
    classify_slot_status,
    compute_backoff_policy,
    evaluate_slot_snapshots,
    get_demo_scenario,
    get_demo_scenarios,
    get_freight_workflow,
    get_synthetic_radar_feed,
    is_sound_silenced,
    normalize_port,
    parse_rate_usd,
    summarize_release_windows,
)

# Mount the standalone router onto a local test app without modifying src/api/main.py
_test_app = FastAPI()
_test_app.include_router(router)
client = TestClient(_test_app)


def _sample_task(**overrides) -> MonitorTaskConfig:
    defaults = {
        "task_id": "RADAR-TEST",
        "name": "Tianjin -> Hamburg 40HQ Test",
        "origin": "CNTXG",
        "destination": "DEHAM",
        "start_date": "2027-01-01",
        "end_date": "2027-01-20",
        "equipment_types": ("40HQ",),
        "required_quantities": {"40HQ": 4},
        "delta_threshold": 2,
        "low_stock_threshold": 3,
        "max_rate_usd": None,
        "allow_unknown_available": False,
        "cooldown_minutes": 30,
        "quiet_hours_enabled": True,
        "quiet_start_hhmm": "22:00",
        "quiet_end_hhmm": "08:00",
        "muted": False,
    }
    defaults.update(overrides)
    return MonitorTaskConfig(**defaults)


def _sample_snapshot(**overrides) -> SlotSnapshot:
    defaults = {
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
    defaults.update(overrides)
    return SlotSnapshot(**defaults)


# =============================================================================
# 1. Normalization, Classification & Backoff Tests
# =============================================================================


def test_port_and_equipment_normalization():
    assert normalize_port("天津新港") == "CNTXG"
    assert normalize_port("Rotterdam (NLRTM)") == "NLRTM"
    assert normalize_port("Hamburg, Germany") == "DEHAM"
    assert normalize_port("CNSHA - Shanghai") == "CNSHA"
    with pytest.raises(ValueError, match="Unknown port"):
        normalize_port("Atlantis Port Unknown")

    assert canonicalize_equipment("40ft High Cube") == "40HQ"
    assert canonicalize_equipment("40HC") == "40HQ"
    assert canonicalize_equipment("20 Dry Standard") == "20GP"
    assert canonicalize_equipment("ANY") == "ANY"
    with pytest.raises(ValueError, match="Unsupported container"):
        canonicalize_equipment("60FT-UNKNOWN")

    assert parse_rate_usd("2,690.50 USD") == 2690.5
    assert parse_rate_usd("Contract C-99 (Price Restricted)") is None
    assert parse_rate_usd(None) is None


def test_slot_status_classification_and_backoff_policy():
    assert classify_slot_status(0, True, "OPEN", required_teu=4) == "SOLD_OUT"
    assert classify_slot_status(5, False, "OPEN", required_teu=4) == "SOLD_OUT"
    assert classify_slot_status(5, True, "NOT_OFFERED", required_teu=4) == "SOLD_OUT"
    assert classify_slot_status(0, False, "CANCELLED", required_teu=4) == "CANCELLED"
    assert classify_slot_status(None, True, "OPEN", required_teu=4) == "UNKNOWN_AVAILABLE"
    assert classify_slot_status(2, True, "OPEN", required_teu=4, low_stock_threshold=3) == "LOW_STOCK"
    assert classify_slot_status(4, True, "OPEN", required_teu=4, low_stock_threshold=3) == "AVAILABLE"

    b1 = compute_backoff_policy(consecutive_429=1)
    assert b1["action"] == "BACKOFF_429"
    assert b1["task_cooldown_seconds"] == 180
    assert b1["global_cooldown_seconds"] == 120

    b5 = compute_backoff_policy(consecutive_429=5)
    assert b5["action"] == "PAUSE_TASK"
    assert b5["requires_human_resume"] is True

    rt = compute_backoff_policy(transient_failures=3)
    assert rt["action"] == "EXPONENTIAL_RETRY"
    assert rt["task_cooldown_seconds"] == 480


def test_quiet_hours_and_30day_release_window_trends():
    tz8 = timezone(timedelta(hours=8))
    assert is_sound_silenced(datetime(2026, 12, 28, 23, 15, tzinfo=tz8)) is True
    assert is_sound_silenced(datetime(2026, 12, 28, 6, 30, tzinfo=tz8)) is True
    assert is_sound_silenced(datetime(2026, 12, 28, 10, 15, tzinfo=tz8)) is False
    assert is_sound_silenced(datetime(2026, 12, 28, 10, 15, tzinfo=tz8), muted=True) is True

    trends = summarize_release_windows(
        hourly_buckets={
            "2026-11-01T10": (10, 9),  # Expired (> 30 days)
            "2026-12-20T10": (10, 6),
            "2026-12-27T10": (10, 4),
            "2026-12-27T15": (20, 3),
        },
        reference_iso="2026-12-28T10:00:00+08:00",
    )
    assert len(trends) == 2
    assert trends[0]["hour_utc8"] == 10
    assert trends[0]["observations"] == 20
    assert trends[0]["release_hits"] == 10
    assert trends[0]["hit_rate_pct"] == 50.0


# =============================================================================
# 2. State Machine Transitions, Cooldown Dedup & Carrier Ranking Tests
# =============================================================================


def test_slot_state_transitions_and_reference_threshold():
    task = _sample_task(delta_threshold=2, required_quantities={"40HQ": 4})
    snap_beta = _sample_snapshot(remaining_teu=7)
    key = snap_beta.sailing_key()

    # SOLD_OUT -> AVAILABLE triggers SLOT_RELEASED_SUFFICIENT
    prev = {
        key: SailingState(
            sailing_key=key,
            status="SOLD_OUT",
            remaining_teu=0,
            reference_teu=0,
            etd="2027-01-05",
        )
    }
    res1 = evaluate_slot_snapshots(task, prev, [snap_beta], "2026-12-28T10:00:00+08:00")
    assert len(res1["alerts"]) == 1
    assert res1["alerts"][0]["transition_type"] == "SLOT_RELEASED_SUFFICIENT"
    assert res1["alerts"][0]["severity"] == "high"
    assert res1["alerts"][0]["suppressed_by_cooldown"] is False

    # Small delta (+1 TEU < threshold 2) emits ZERO alerts and keeps reference=7
    next_state = {
        k: SailingState(**v) for k, v in res1["next_states"].items()
    }
    res2 = evaluate_slot_snapshots(
        task, next_state, [_sample_snapshot(remaining_teu=8)], "2026-12-28T10:10:00+08:00"
    )
    assert len(res2["alerts"]) == 0
    assert res2["next_states"][key]["reference_teu"] == 7

    # Cumulative delta (+2 TEU from reference 7 -> 9) within 30m cooldown is suppressed!
    next_state2 = {k: SailingState(**v) for k, v in res2["next_states"].items()}
    res3 = evaluate_slot_snapshots(
        task, next_state2, [_sample_snapshot(remaining_teu=9)], "2026-12-28T10:15:00+08:00"
    )
    assert len(res3["alerts"]) == 1
    assert res3["alerts"][0]["transition_type"] == "ALLOCATION_DELTA_CHANGED"
    assert res3["alerts"][0]["suppressed_by_cooldown"] is True
    assert res3["summary"]["active_alerts"] == 0
    assert res3["summary"]["suppressed_by_cooldown"] == 1

    # After 30m cooldown passes (10:35), delta alert fires actively
    res4 = evaluate_slot_snapshots(
        task, next_state2, [_sample_snapshot(remaining_teu=9)], "2026-12-28T10:35:00+08:00"
    )
    assert res4["alerts"][0]["suppressed_by_cooldown"] is False
    assert res4["summary"]["active_alerts"] == 1

    # Urgent depletion (AVAILABLE -> SOLD_OUT) bypasses cooldown immediately!
    next_state4 = {k: SailingState(**v) for k, v in res4["next_states"].items()}
    res5 = evaluate_slot_snapshots(
        task,
        next_state4,
        [_sample_snapshot(remaining_teu=0, availability_flag=False)],
        "2026-12-28T10:40:00+08:00",
    )
    assert res5["alerts"][0]["transition_type"] == "SLOT_DEPLETED"
    assert res5["alerts"][0]["severity"] == "critical"
    assert res5["alerts"][0]["suppressed_by_cooldown"] is False


def test_partial_release_unknown_available_pruning_and_max_rate():
    task = _sample_task(max_rate_usd=3000.0, allow_unknown_available=False)
    expired_key = "OCEAN-OLD|MV OLD|001W|2026-12-15|40HQ"
    partial_snap = _sample_snapshot(carrier_code="OCEAN-GAMMA", voyage="804W", remaining_teu=2, rate_usd=2800.0)
    overpriced_snap = _sample_snapshot(carrier_code="OCEAN-SPOT", voyage="999W", remaining_teu=10, rate_usd=3500.0)
    unknown_snap = _sample_snapshot(carrier_code="OCEAN-UNK", voyage="111W", remaining_teu=None, rate_usd=2500.0)

    prev = {
        expired_key: SailingState(
            sailing_key=expired_key,
            status="SOLD_OUT",
            remaining_teu=0,
            reference_teu=0,
            etd="2026-12-15",
        ),
        partial_snap.sailing_key(): SailingState(
            sailing_key=partial_snap.sailing_key(),
            status="SOLD_OUT",
            remaining_teu=0,
            reference_teu=0,
            etd="2027-01-05",
        ),
    }

    res = evaluate_slot_snapshots(task, prev, [partial_snap, overpriced_snap, unknown_snap])
    assert res["summary"]["pruned_expired_states"] == 1
    assert expired_key not in res["next_states"]
    assert res["summary"]["filtered_out"] == 1  # overpriced_snap skipped
    assert res["summary"]["monitored_sailings"] == 2
    # Partial release SOLD_OUT -> LOW_STOCK triggers, unknown does not when allow_unknown_available=False
    assert len(res["alerts"]) == 1
    assert res["alerts"][0]["transition_type"] == "PARTIAL_RELEASE_LOW_STOCK"


def test_alternative_carrier_ranking_order():
    feed = get_synthetic_radar_feed(lane_filter="CNTXG-DEHAM")
    alts = feed["alternative_carriers"]
    assert len(alts) >= 3
    scores = [a["composite_score"] for a in alts]
    assert scores == sorted(scores, reverse=True)
    # OCEAN-BETA (contract, 7 TEU, 91% reliability, +210 delta) should beat OCEAN-GAMMA spot (+670 delta)
    codes = [a["carrier_code"] for a in alts]
    assert codes.index("OCEAN-BETA") < codes.index("OCEAN-GAMMA")
    # Sold-out OCEAN-ALPHA 40HQ must not be recommended as an open alternate for 40HQ
    assert not any(
        a["carrier_code"] == "OCEAN-ALPHA" and a["equipment_type"] == "40HQ" for a in alts
    )


# =============================================================================
# 3. 10-Step Workflow & 3 Demo Scenarios Integrity Tests
# =============================================================================


def test_ten_step_freight_workflow_exact_order():
    wf = get_freight_workflow()
    assert wf["total_steps"] == 10
    expected_names = [
        "Customer Inquiry",
        "Quotation & Pricing",
        "Booking Confirmation",
        "Carrier Capacity Check",
        "Cargo Consolidation",
        "Risk Prediction",
        "Exception Management",
        "Optimization",
        "Human Approval",
        "Post-Shipment Review",
    ]
    steps = wf["steps"]
    assert [s["name"] for s in steps] == expected_names
    assert [s["step_number"] for s in steps] == list(range(1, 11))
    for s in steps:
        assert s["input_documents"]
        assert s["chain_copilot_modules"]
        assert s["automated_actions"]
        assert s["human_approval_boundary"].strip()


def test_three_demo_scenarios_five_part_structure_and_audit_honesty():
    scenarios = get_demo_scenarios()
    assert len(scenarios) == 3
    ids = {s["scenario_id"] for s in scenarios}
    assert ids == {
        "scenario_01_capacity_shortage",
        "scenario_02_demand_surge",
        "scenario_03_sailing_cancellation",
    }

    for sc in scenarios:
        # Mandatory 5 sections all populated
        assert sc["what_happened"]["headline"].strip()
        assert sc["what_happened"]["summary"].strip()
        assert len(sc["options"]) >= 4
        assert sc["why_recommended"]["rationale_points"]
        assert len(sc["risks_borne"]) >= 2
        assert len(sc["human_approvals"]) >= 2

        # Exactly one recommended option matching why_recommended
        rec_opts = [o for o in sc["options"] if o["recommended"]]
        assert len(rec_opts) == 1
        assert rec_opts[0]["option_id"] == sc["why_recommended"]["recommended_option_id"]

        # Numerical sanity & non-zero governance checks
        for opt in sc["options"]:
            assert opt["estimated_cost_usd"] > 0
            assert 0.0 <= opt["expected_fulfillment_pct"] <= 100.0
            assert opt["cvar95_risk_usd"] >= opt["estimated_cost_usd"]
        for apr in sc["human_approvals"]:
            assert apr["cannot_auto_execute"] is True
            assert apr["role"].strip()

    # Scenario 02 preserves negative demand-surge net margin finding
    s2 = get_demo_scenario("scenario_02_demand_surge")
    assert s2 is not None
    rec_s2 = next(o for o in s2["options"] if o["recommended"])
    assert rec_s2["expected_margin_pct"] < 0
    assert any("negative" in r.lower() for r in s2["risks_borne"])

    # Scenario 03 preserves blank-sailing standby structural failure finding
    s3 = get_demo_scenario("scenario_03_sailing_cancellation")
    assert s3 is not None
    standby_ref = next(o for o in s3["options"] if o["action_code"] == "STANDBY_REF")
    rec_s3 = next(o for o in s3["options"] if o["recommended"])
    assert standby_ref["estimated_cost_usd"] > rec_s3["estimated_cost_usd"]
    assert standby_ref["cvar95_risk_usd"] > rec_s3["cvar95_risk_usd"]
    assert any("standby" in r.lower() for r in s3["risks_borne"])


# =============================================================================
# 4. FastAPI Router TestClient Endpoints (200 / 404 / 422)
# =============================================================================


def test_api_workflow_and_scenarios_endpoints():
    res_wf = client.get("/api/v1/freight/workflow")
    assert res_wf.status_code == 200
    assert res_wf.json()["total_steps"] == 10

    res_list = client.get("/api/v1/freight/scenarios")
    assert res_list.status_code == 200
    body = res_list.json()
    assert body["count"] == 3
    assert len(body["scenarios"]) == 3

    res_one = client.get("/api/v1/freight/scenarios/scenario_03_sailing_cancellation")
    assert res_one.status_code == 200
    assert res_one.json()["code"] == "SCENARIO-03"

    res_404 = client.get("/api/v1/freight/scenarios/unknown_scenario_xyz")
    assert res_404.status_code == 404
    assert "Unknown scenario_id" in res_404.json()["detail"]


def test_api_radar_feed_and_evaluate_endpoints():
    res_feed = client.get("/api/v1/freight/radar/feed?lane=CNTXG-DEHAM")
    assert res_feed.status_code == 200
    data = res_feed.json()
    assert data["read_only_monitoring"] is True
    assert data["auto_booking_enabled"] is False
    assert data["summary"]["monitored_sailings"] == 5
    assert len(data["alerts"]) >= 2

    res_bad_lane = client.get("/api/v1/freight/radar/feed?lane=INVALID-LANE")
    assert res_bad_lane.status_code == 422

    # Valid POST /radar/evaluate
    eval_payload = {
        "task": {
            "task_id": "RADAR-API-TEST",
            "name": "API Slot Transition Test",
            "origin": "Tianjin Xingang",
            "destination": "Hamburg (DEHAM)",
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
                "equipment_type": "40HC",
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
    res_eval = client.post("/api/v1/freight/radar/evaluate", json=eval_payload)
    assert res_eval.status_code == 200
    eval_data = res_eval.json()
    assert eval_data["lane"] == "CNTXG -> DEHAM"
    assert eval_data["alerts"][0]["transition_type"] == "SLOT_RELEASED_SUFFICIENT"
    assert eval_data["alternative_carriers"][0]["carrier_code"] == "OCEAN-BETA"

    # Mismatched snapshot lane returns 422
    bad_payload = dict(eval_payload)
    bad_payload["current_snapshots"] = [
        {**eval_payload["current_snapshots"][0], "destination": "USLAX"}
    ]
    res_422_lane = client.post("/api/v1/freight/radar/evaluate", json=bad_payload)
    assert res_422_lane.status_code == 422

    # Negative remaining_teu rejected by Pydantic with 422
    bad_teu = dict(eval_payload)
    bad_teu["current_snapshots"] = [
        {**eval_payload["current_snapshots"][0], "remaining_teu": -3}
    ]
    res_422_teu = client.post("/api/v1/freight/radar/evaluate", json=bad_teu)
    assert res_422_teu.status_code == 422
