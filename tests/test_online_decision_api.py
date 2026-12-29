"""API contract, validation, graceful degradation, and zero-path-leak tests for
Chain-Copilot V3.2 Online Decision Lab endpoints.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import online_decision_routes as odr
from src.api.main import app

client = TestClient(app)


def _has_local_dataco() -> bool:
    proc, raw = odr._resolve_dataco_paths()
    return proc is not None and raw is not None


def _assert_replay_provenance(
    prov: dict[str, object],
    *,
    is_stress: bool,
    has_dataco: bool | None = None,
) -> None:
    """Strictly validate replay provenance against local DataCo availability."""
    expected_historical = _has_local_dataco() if has_dataco is None else has_dataco
    assert prov["is_stress_counterfactual"] is is_stress
    if expected_historical:
        assert prov["replay_data_source"] == "historical_reanalysis_dataco_147d"
        assert prov["is_synthetic"] is False
        if is_stress:
            assert prov["mode"] == "historical_stress_counterfactual"
            assert str(prov["label"]).startswith("Historical Stress Counterfactual")
        else:
            assert prov["mode"] == "historical_reanalysis"
            assert prov["label"] == "Historical Reanalysis (147-day DataCo)"
    else:
        assert prov["replay_data_source"] == "synthetic_fallback_panel"
        assert prov["is_synthetic"] is True
        assert prov["mode"] == "synthetic_fallback_simulation"
        assert "Historical Reanalysis (147-day DataCo)" not in str(prov["label"])
        if is_stress:
            assert str(prov["label"]).startswith("Synthetic Fallback Stress Simulation")
        else:
            assert "Synthetic" in str(prov["label"])


def test_get_online_decision_study_contract_and_provenance():
    res = client.get("/api/v1/online-decision/study")
    assert res.status_code == 200
    body = res.json()
    raw_text = json.dumps(body)

    assert "/Users/" not in raw_text
    assert "kaiq7an" not in raw_text.lower()
    assert body["status"] == "ok"
    assert body["data_available"] is True

    prov = body["provenance"]
    assert prov["mode"] == "historical_reanalysis"
    assert "147" in prov["label"]
    assert prov["days_evaluated"] == 147
    assert prov["causal_prefix_invariance_passed"] is True
    assert prov["oracle_lower_bound_passed"] is True
    assert prov["v26_parity_exact"] is True
    has_dataco = _has_local_dataco()
    assert prov["replay_is_synthetic"] is (not has_dataco)
    assert prov["replay_data_source"] == (
        "historical_reanalysis_dataco_147d" if has_dataco else "synthetic_fallback_panel"
    )
    assert prov["replay_mode"] == (
        "historical_reanalysis" if has_dataco else "synthetic_fallback_simulation"
    )

    policy_ids = [p["policy_id"] for p in body["policies"]]
    for required in (
        "myopic_online",
        "dynamic_budget_pacing",
        "nested_protection_emsrb",
        "online_dual_bid_price",
        "rolling_horizon_mpc",
        "offline_clairvoyant",
        "offline_accounting_oracle",
    ):
        assert required in policy_ids

    by_id = {p["policy_id"]: p for p in body["policies"]}
    # Verify same-objective accounting recovery is primary (74.33%–77.21%) vs cross-objective CP-SAT ref (92.10%–95.67%)
    for challenger in (
        "dynamic_budget_pacing",
        "nested_protection_emsrb",
        "online_dual_bid_price",
        "rolling_horizon_mpc",
        "hybrid_dual_protection",
    ):
        rec = by_id[challenger]["same_objective_accounting_recovery_pct"]
        cross = by_id[challenger]["cross_objective_risk_ref_gap_closure_pct"]
        assert 70.0 <= rec <= 80.0, f"Unexpected same-objective recovery for {challenger}: {rec}"
        assert 90.0 <= cross <= 98.0, f"Unexpected cross-objective ref for {challenger}: {cross}"
        assert by_id[challenger]["gap_closure_cost_pct"] == rec
        assert by_id[challenger]["block_bootstrap_ci95_vs_myopic"] is not None

    # Oracle/batch rows emit None (not 0.0) for per-order decision latency
    assert by_id["offline_clairvoyant"]["decision_latency_p95_ms"] is None
    assert by_id["offline_accounting_oracle"]["decision_latency_p95_ms"] is None
    assert abs(by_id["offline_accounting_oracle"]["mean_daily_cost_usd"] - 18711.46) <= 0.05

    # Solver gap disclosure (CP-SAT 135 OPTIMAL / 12 FEASIBLE + HiGHS 11 non-zero gap days)
    sgd = body["solver_gap_disclosure"]
    assert sgd["offline_clairvoyant_cp_sat"]["feasible_day_count"] == 12
    assert sgd["offline_clairvoyant_highs_default"]["nonzero_gap_days"] == 11
    assert sgd["offline_accounting_oracle_highs_strict"]["nonzero_gap_days"] == 0

    # 3-way attribution ablation & 6-scenario V3.1 causal joint comparison
    ab_nom = body["three_way_attribution_ablation"]["scenarios"]["nominal"]
    assert abs(ab_nom["threshold_pacing_usd_day"][0] - 2169.91) <= 0.05
    assert abs(ab_nom["rolling_forecast_usd_day"][0] - 93.37) <= 0.05
    assert abs(ab_nom["shadow_price_usd_day"][0] - 338.55) <= 0.05
    assert len(body["six_scenario_joint_comparison"]["scenarios"]) == 6

    for row in body["policies"]:
        for key in (
            "mean_daily_cost_usd",
            "same_objective_accounting_recovery_pct",
            "cross_objective_risk_ref_gap_closure_pct",
            "gap_closure_cost_pct",
            "empirical_accounting_cost_ratio",
            "fulfillment_rate_pct",
            "vip_fulfillment_rate_pct",
            "early_exhaustion_rate_pct",
            "decision_latency_p95_ms",
            "constraint_violations",
        ):
            assert key in row
        assert row["constraint_violations"] == 0

    assert len(body["regime_sweep"]) == 10
    assert len(body["available_days"]) == 147
    assert len(body["honest_negative_findings"]) >= 3


def test_get_study_graceful_degradation_when_json_missing(monkeypatch, tmp_path: Path):
    missing = tmp_path / "does_not_exist.json"
    monkeypatch.setattr(odr, "STUDY_JSON_PATH", missing)

    res = client.get("/api/v1/online-decision/study")
    assert res.status_code == 200
    body = res.json()
    raw_text = json.dumps(body)
    assert body["status"] == "degraded_fallback"
    assert body["data_available"] is False
    assert body["provenance"]["mode"] == "historical_reanalysis"
    assert "/Users/" not in raw_text
    assert str(tmp_path) not in raw_text


@pytest.mark.parametrize(
    ("policy", "compare_policy"),
    [
        ("online_dual_bid_price", "myopic_online"),
        ("dynamic_budget_pacing", "greedy"),
        ("priority_reservation", "shadow_price"),
        ("mpc", "oracle"),
        ("hybrid_dual_protection", "myopic_online"),
    ],
)
def test_post_replay_live_policies_and_counterfactuals(policy: str, compare_policy: str):
    res = client.post(
        "/api/v1/online-decision/replay",
        json={
            "day_index": 5,
            "policy": policy,
            "compare_policy": compare_policy,
            "budget_scale": 0.85,
            "capacity_scale": 1.0,
        },
    )
    assert res.status_code == 200
    body = res.json()
    raw_text = json.dumps(body)
    assert "/Users/" not in raw_text
    _assert_replay_provenance(body["provenance"], is_stress=True)
    assert len(body["hourly_timeline"]) == 24
    assert body["summary"]["exception_count"] == len(body["steps"])
    assert len(body["steps"]) > 0

    first_step = body["steps"][0]
    for field in (
        "order_id",
        "priority_tier",
        "deadline_eta",
        "candidate_actions",
        "recommended_action",
        "estimated_cost_usd",
        "opportunity_cost_usd",
        "shadow_price_budget",
        "approval_required",
        "rationale_code",
        "rationale_en",
        "counterfactual",
    ):
        assert field in first_step
    assert first_step["priority_tier"] in ("P1", "P2", "P3", "P4")
    assert first_step["counterfactual"] is not None
    assert "cost_delta_usd" in first_step["counterfactual"]


def test_post_replay_date_lookup_and_error_validation():
    # Valid date lookup
    study = client.get("/api/v1/online-decision/study").json()
    valid_date = study["available_days"][0]["date"]
    ok = client.post(
        "/api/v1/online-decision/replay",
        json={"date": valid_date, "policy": "shadow_price", "compare_policy": "greedy"},
    )
    assert ok.status_code == 200
    assert ok.json()["request"]["date"] == valid_date
    _assert_replay_provenance(ok.json()["provenance"], is_stress=False)

    # Invalid policy -> 422
    bad_pol = client.post(
        "/api/v1/online-decision/replay",
        json={"day_index": 0, "policy": "nonexistent_algo"},
    )
    assert bad_pol.status_code == 422
    assert "/Users/" not in bad_pol.text

    # Invalid compare_policy -> 422
    bad_cmp = client.post(
        "/api/v1/online-decision/replay",
        json={"day_index": 0, "policy": "greedy", "compare_policy": "bad_algo"},
    )
    assert bad_cmp.status_code == 422

    # Out-of-bounds day_index -> 422
    bad_idx = client.post(
        "/api/v1/online-decision/replay",
        json={"day_index": 999, "policy": "greedy"},
    )
    assert bad_idx.status_code == 422

    bad_neg = client.post(
        "/api/v1/online-decision/replay",
        json={"day_index": -1, "policy": "greedy"},
    )
    assert bad_neg.status_code == 422

    # Unknown date outside 147-day horizon -> 404
    bad_date = client.post(
        "/api/v1/online-decision/replay",
        json={"date": "2099-01-01", "policy": "greedy"},
    )
    assert bad_date.status_code == 404
    assert "/Users/" not in bad_date.text

    # Out-of-bounds budget_scale -> 422
    bad_scale = client.post(
        "/api/v1/online-decision/replay",
        json={"day_index": 0, "budget_scale": 10.0},
    )
    assert bad_scale.status_code == 422


def test_stratified_and_regime_denominators_separate_accounting_vs_risk_ref():
    """Verify stratified_summary and regime_sweep use same-objective offline_accounting_oracle
    for oracle_cost_usd and keep CP-SAT risk_ref_cost_usd strictly separate.
    """
    res = client.get("/api/v1/online-decision/study")
    assert res.status_code == 200
    body = res.json()

    expected_strat = {
        "regular_days": (17275.89, 17861.27),
        "high_demand_pressure_days": (22979.38, 23485.63),
        "pre_shift_sep2017": (57339.06, 58340.28),
        "post_shift_oct2017_jan2018": (10795.97, 11272.14),
    }
    strat = body["stratified_summary"]
    for key, (acct_usd, risk_usd) in expected_strat.items():
        assert abs(strat[key]["oracle_cost_usd"] - acct_usd) <= 0.02
        assert abs(strat[key]["risk_ref_cost_usd"] - risk_usd) <= 0.02
        assert strat[key]["oracle_cost_usd"] < strat[key]["risk_ref_cost_usd"]

    # Dynamic per-regime denominators (demand_surge_1.65x vs nominal)
    regimes = {r["regime_id"]: r for r in body["regime_sweep"]}
    assert abs(regimes["budget_1.00x"]["oracle_cost_usd"] - 18711.46) <= 0.02
    assert abs(regimes["budget_1.00x"]["risk_ref_cost_usd"] - 19276.92) <= 0.02
    assert abs(regimes["demand_surge_1.65x"]["oracle_cost_usd"] - 34377.26) <= 0.02
    assert abs(regimes["demand_surge_1.65x"]["risk_ref_cost_usd"] - 35678.89) <= 0.02


def test_replay_separates_accounting_oracle_from_risk_reference_and_labels_stress():
    """Single-day replay must return exact accounting lower bound <= CP-SAT risk reference
    on day_index=0 and day_index=5, and distinguish stress counterfactual provenance.
    """
    for idx in (0, 5):
        res = client.post(
            "/api/v1/online-decision/replay",
            json={
                "day_index": idx,
                "policy": "offline_accounting_oracle",
                "compare_policy": "offline_clairvoyant",
                "budget_scale": 1.0,
                "capacity_scale": 1.0,
            },
        )
        assert res.status_code == 200
        body = res.json()
        s = body["summary"]
        acct = s["offline_accounting_oracle"]
        risk = s["offline_risk_reference"]
        assert acct["objective_basis"] == "accounting_cost_min"
        assert risk["objective_basis"] == "risk_adjusted_j_min"
        assert s["offline_oracle"]["total_cost_usd"] == acct["total_cost_usd"]
        assert acct["total_cost_usd"] <= risk["total_cost_usd"] + 1e-6
        assert acct["total_cost_usd"] <= s["policy"]["total_cost_usd"] + 1e-6
        _assert_replay_provenance(body["provenance"], is_stress=False)

    # Stress counterfactual provenance when budget_scale != 1.0
    stress = client.post(
        "/api/v1/online-decision/replay",
        json={
            "day_index": 5,
            "policy": "online_dual_bid_price",
            "compare_policy": "myopic_online",
            "budget_scale": 0.70,
            "capacity_scale": 1.0,
        },
    )
    assert stress.status_code == 200
    prov = stress.json()["provenance"]
    _assert_replay_provenance(prov, is_stress=True)
    assert prov["label"] != "Historical Reanalysis (147-day DataCo)"


def test_synthetic_fallback_replay_never_claims_historical_reanalysis(monkeypatch):
    """When DataCo CSV paths are absent, replay must label itself synthetic_fallback_simulation."""
    monkeypatch.setattr(odr, "_resolve_dataco_paths", lambda: (None, None))
    odr._load_replay_panels_cached.cache_clear()
    try:
        study_res = client.get("/api/v1/online-decision/study")
        assert study_res.status_code == 200
        s_prov = study_res.json()["provenance"]
        assert s_prov["replay_data_source"] == "synthetic_fallback_panel"
        assert s_prov["replay_mode"] == "synthetic_fallback_simulation"
        assert s_prov["replay_is_synthetic"] is True

        replay_res = client.post(
            "/api/v1/online-decision/replay",
            json={"day_index": 5, "policy": "online_dual_bid_price", "compare_policy": "myopic_online"},
        )
        assert replay_res.status_code == 200
        _assert_replay_provenance(replay_res.json()["provenance"], is_stress=False, has_dataco=False)

        stress_res = client.post(
            "/api/v1/online-decision/replay",
            json={
                "day_index": 5,
                "policy": "online_dual_bid_price",
                "compare_policy": "myopic_online",
                "budget_scale": 0.85,
                "capacity_scale": 1.0,
            },
        )
        assert stress_res.status_code == 200
        _assert_replay_provenance(stress_res.json()["provenance"], is_stress=True, has_dataco=False)
    finally:
        odr._load_replay_panels_cached.cache_clear()


def test_compute_recovery_pct_never_conflates_missing_accounting_oracle():
    """When offline_accounting_oracle is missing from a legacy summary dict, same-objective
    recovery must return None instead of silently copying CP-SAT cross-objective recovery.
    """
    legacy_summary = {
        "myopic_online": {"mean_total_cost_usd": 21642.66},
        "offline_clairvoyant": {"mean_total_cost_usd": 19276.92},
        "dynamic_budget_pacing": {"mean_total_cost_usd": 19379.38, "gap_closure_cost_pct": 95.67},
    }
    same_rec = odr._compute_recovery_pct(
        legacy_summary,
        "dynamic_budget_pacing",
        explicit_key="same_objective_accounting_recovery_pct",
        oracle_key="offline_accounting_oracle",
    )
    cross_ref = odr._compute_recovery_pct(
        legacy_summary,
        "dynamic_budget_pacing",
        explicit_key="cross_objective_risk_ref_gap_closure_pct",
        oracle_key="offline_clairvoyant",
    )
    assert same_rec is None
    assert cross_ref == 95.67


def test_study_api_surge_description_and_missing_joint_ablation_null_safety(monkeypatch, tmp_path: Path):
    """Verify API serves updated PCG64 stochastic surge description + strict_recheck_verified,
    and verify study Markdown rendering handles missing joint ablation JSON (None strict diffs) cleanly.
    """
    res = client.get("/api/v1/online-decision/study")
    assert res.status_code == 200
    body = res.json()
    regimes = {r["regime_id"]: r for r in body["regime_sweep"]}
    surge_desc = regimes["demand_surge_1.65x"]["description"]
    assert "PCG64" in surge_desc
    assert "117d at 1.56x" in surge_desc
    assert "30d at 2.20x" in surge_desc
    assert "1.6924x" in surge_desc
    assert "every 7th day" not in surge_desc
    assert body["solver_gap_disclosure"]["offline_clairvoyant_highs_default"]["strict_recheck_verified"] is True

    # Simulate missing joint ablation JSON -> None strict diffs must render cleanly without TypeError
    import copy

    from scripts import run_v32_online_allocation_study as study_mod

    monkeypatch.setattr(study_mod, "JOINT_ABLATION_JSON_PATH", tmp_path / "missing_joint.json")
    three_way, six_scen, strict_chk = study_mod._load_joint_ablation_sections()
    assert three_way == {} and six_scen == {} and strict_chk == {}

    raw_report = json.loads(odr.STUDY_JSON_PATH.read_text(encoding="utf-8"))
    degraded = copy.deepcopy(raw_report)
    hi_blk = degraded["solver_gap_disclosure"]["offline_clairvoyant_highs_default"]
    hi_blk["strict_recheck_verified"] = False
    hi_blk["max_abs_obj_diff_vs_strict_usd"] = None
    for row in hi_blk["nonzero_gap_day_details"]:
        row["abs_obj_diff_usd"] = None

    rendered_md = study_mod.render_markdown_audit(degraded)
    assert "未核查" in rendered_md
    assert "None" not in rendered_md
