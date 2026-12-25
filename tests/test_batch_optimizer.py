"""Tests for multi-order batch CP-SAT optimizer, Bang-for-Buck Greedy, and sensitivity sweep."""

from __future__ import annotations

from src.data.leakage_audit import SHIPPING_MODE_RANK
from src.reasoning.optimizer import (
    COST_SCALE,
    run_penalty_sensitivity,
    solve_batch_optimization,
)


def test_batch_cpsat_respects_budget_capacity_and_beats_or_ties_strong_greedy():
    res = solve_batch_optimization(batch_size=30, total_budget=250.0, penalty_multiplier=0.15)
    assert res["status"] == "OPTIMAL"
    assert res["solver_metadata"]["cost_scale"] == COST_SCALE == 100

    cp = res["cp_sat"]
    bfb = res["bang_for_buck_greedy"]
    rf = res["risk_first_greedy"]
    assert cp is not None and bfb is not None and rf is not None

    # Exact budget and shared daily capacity enforcement
    assert cp["total_upgrade_cost_usd"] <= 250.0 + 1e-6
    for mode, used in cp["tier_usage"].items():
        assert used <= res["constraints"]["shared_capacities"][mode]

    # Exact CP-SAT must achieve <= total expected loss than both greedy baselines
    assert cp["total_expected_loss_usd"] <= bfb["total_expected_loss_usd"] + 0.05
    assert cp["total_expected_loss_usd"] <= rf["total_expected_loss_usd"] + 0.05

    # Upgrade-only constraint: zero downgrades allowed
    for alloc in res["allocations"]:
        assert SHIPPING_MODE_RANK[alloc["recommended_mode"]] >= SHIPPING_MODE_RANK[alloc["current_mode"]]


def test_zero_budget_is_feasible_via_keep_current_option():
    res = solve_batch_optimization(batch_size=20, total_budget=0.0, penalty_multiplier=0.15)
    assert res["status"] == "OPTIMAL"
    assert res["cp_sat"] is not None
    assert res["cp_sat"]["upgraded_orders"] == 0
    assert res["cp_sat"]["total_upgrade_cost_usd"] == 0.0


def test_penalty_sensitivity_returns_three_tiers(tmp_path):
    out_file = tmp_path / "sensitivity_test.json"
    rep = run_penalty_sensitivity(
        batch_size=25,
        total_budget=200.0,
        multipliers=(0.05, 0.15, 0.30),
        output_path=out_file,
    )
    assert out_file.exists()
    assert len(rep["scenarios"]) == 3
    mults = [s["penalty_multiplier"] for s in rep["scenarios"]]
    assert mults == [0.05, 0.15, 0.30]
    for s in rep["scenarios"]:
        assert s["status"] == "OPTIMAL"
        assert s["cp_sat_loss_usd"] <= s["bang_for_buck_loss_usd"] + 0.05


def test_mixed_tier_high_risk_strategy_respects_constraints():
    res = solve_batch_optimization(
        batch_size=30,
        total_budget=110.0,
        penalty_multiplier=0.30,
        selection_strategy="mixed_tier_high_risk",
    )
    assert res["status"] == "OPTIMAL"
    assert res["selection_strategy"] == "mixed_tier_high_risk"
    assert res["cp_sat"] is not None and res["bang_for_buck_greedy"] is not None
    assert res["cp_sat"]["total_upgrade_cost_usd"] <= 110.0 + 1e-6
    assert (
        res["cp_sat"]["total_expected_loss_usd"]
        <= res["bang_for_buck_greedy"]["total_expected_loss_usd"] + 0.05
    )


def test_four_constraint_families_cutoff_and_market_hub_cap():
    res = solve_batch_optimization(
        batch_size=30,
        total_budget=250.0,
        penalty_multiplier=0.30,
        enable_operational_constraints=True,
        same_day_cutoff_hour=12,
        market_express_cap=2,
    )
    assert res["status"] == "OPTIMAL"
    assert res["constraints"]["constraint_families_count"] == 4
    assert res["constraints"]["cutoff_blocked_candidates"] > 0
    assert res["cp_sat"] is not None
    # Every regional hub must respect market_express_cap <= 2
    for used in res["cp_sat"]["market_upgrade_usage"].values():
        assert used <= 2


def test_causal_ipw_and_aipw_audit_with_tmp_path(tmp_path):
    from src.ml.causal_ipw import run_causal_ipw_audit

    out = tmp_path / "causal_ipw.json"
    rep = run_causal_ipw_audit(n_bootstrap=40, output_path=out)
    assert out.exists()
    assert rep["test_orders_evaluated"] > 0
    assert len(rep["transitions"]) >= 2
    for tr in rep["transitions"]:
        lo, hi = tr["aipw_ci_95"]
        assert lo <= hi


def test_infeasible_capacity_returns_conflict_diagnosis():
    # Setting all tier capacities to 0 cannot hold even baseline orders (downgrades forbidden)
    res = solve_batch_optimization(
        batch_size=15,
        total_budget=250.0,
        capacity_overrides={
            "Standard Class": 0,
            "Second Class": 0,
            "First Class": 0,
            "Same Day": 0,
        },
    )
    assert res["status"] == "INFEASIBLE"
    assert res["cp_sat"] is None
    assert len(res["conflict_diagnosis"]) >= 1
