"""Comprehensive unit, strict-causality, hard-constraint, monotonicity, and Oracle
lower-bound tests for Chain-Copilot V3.2 Online Freight Capacity Allocation.
"""

from __future__ import annotations

import copy
import itertools
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from src.optimization.online_allocation import (
    ACCOUNTING_ORACLE_POLICY,
    ONLINE_POLICY_NAMES,
    PolicyConfig,
    build_historical_prior,
    compute_solver_objective,
    evaluate_policy_horizon,
    solve_day_online_policy,
)
from src.reasoning import forecast_ablation as fa
from src.reasoning import isolation_ablation_support as iso
from src.reasoning import remediation_ablation_support as rem


def _make_order(
    order_id: str,
    day: str,
    order_hour: int,
    *,
    selling_rate: float = 500.0,
    buying_rate: float = 380.0,
    cbm: float = 1.4,
    priority: str = "P3_STANDARD",
    mode: str = "Standard Class",
    base_delay_risk: float = 0.85,
) -> dict[str, Any]:
    etd_d = date.fromisoformat(day) + timedelta(days=1)
    eta_d = etd_d + timedelta(days=32)
    return {
        "order_id": order_id,
        "order_date": f"{day} {order_hour:02d}:15:00",
        "day": day,
        "order_hour": order_hour,
        "shipping_mode": mode,
        "scheduled_days": 4,
        "market": "Europe",
        "order_region": "Western Europe",
        "category_name": "Computers",
        "customer_segment": "Corporate" if priority != "P3_STANDARD" else "Consumer",
        "quantity": 2,
        "item_count": 2,
        "sales_usd": selling_rate,
        "cbm": cbm,
        "gross_weight_kg": round(cbm * 280.0, 1),
        "chargeable_weight_kg": round(cbm * 280.0, 1),
        "ocean_revenue_ton": cbm,
        "buying_rate": buying_rate,
        "selling_rate": selling_rate,
        "baseline_gross_profit": round(selling_rate - buying_rate, 2),
        "baseline_gross_margin_pct": round((selling_rate - buying_rate) / selling_rate * 100.0, 2),
        "etd": etd_d.isoformat(),
        "eta": eta_d.isoformat(),
        "original_eta": eta_d.isoformat(),
        "promised_transit_days": 32,
        "customer_priority": priority,
        "base_delay_risk": base_delay_risk,
        "lane": rem.LANE_NAME,
    }


def _make_synthetic_day(day: str, seed_offset: int = 0) -> list[dict[str, Any]]:
    """Build a realistic 30-order synthetic exception day spanning hours 0..23."""
    orders: list[dict[str, Any]] = []
    for k in range(30):
        hour = (k * 23) // 29
        mod = (k + seed_offset) % 6
        if mod == 0:
            prio, sell, buy, cbm = "P1_VIP", 1800.0, 1300.0, 2.2
        elif mod == 1:
            prio, sell, buy, cbm = "P2_CORPORATE", 950.0, 720.0, 1.8
        else:
            prio, sell, buy, cbm = "P3_STANDARD", 420.0 + 40.0 * mod, 310.0 + 25.0 * mod, 1.3 + 0.2 * mod
        orders.append(
            _make_order(
                f"{day}-ORD-{k:03d}",
                day,
                hour,
                selling_rate=sell,
                buying_rate=buy,
                cbm=round(cbm, 2),
                priority=prio,
                base_delay_risk=0.82,
            )
        )
    return orders


def _make_synthetic_history(n_days: int = 8) -> dict[str, list[dict[str, Any]]]:
    return {f"2020-01-{d + 1:02d}": _make_synthetic_day(f"2020-01-{d + 1:02d}", seed_offset=d) for d in range(n_days)}


def _early_decision_signature(result: dict[str, Any], cutoff_hour: int) -> dict[str, tuple[Any, ...]]:
    return {
        o["order_id"]: (
            o["status"],
            o["action_code"],
            o["extra_cost_usd"],
            o["sla_penalty_usd"],
            o["remediated_eta"],
        )
        for grp in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in result[grp]
        if int(o["order_hour"]) <= cutoff_hour
    }


# =============================================================================
# 1. Strict Causal Prefix Invariance Tests (Zero Future Leakage)
# =============================================================================


@pytest.mark.parametrize("policy_name", ONLINE_POLICY_NAMES)
def test_strict_causal_prefix_invariance_all_online_policies(policy_name: str):
    """Perturbing, deleting, duplicating, or revaluing all orders arriving after
    `cutoff_hour` MUST leave every decision at `order_hour <= cutoff_hour` 100% identical.
    """
    hist = _make_synthetic_history(6)
    test_day = "2020-01-15"
    orig_orders = _make_synthetic_day(test_day, seed_offset=2)
    cutoff_hour = 11

    early_only = [copy.deepcopy(o) for o in orig_orders if int(o["order_hour"]) <= cutoff_hour]
    late_orig = [copy.deepcopy(o) for o in orig_orders if int(o["order_hour"]) > cutoff_hour]

    # Extreme future perturbation: double count, 5x value, promote all to P1_VIP
    late_mutated: list[dict[str, Any]] = []
    for idx, o in enumerate(late_orig):
        m1 = copy.deepcopy(o)
        m1["selling_rate"] = round(float(m1["selling_rate"]) * 5.0, 2)
        m1["customer_priority"] = "P1_VIP"
        late_mutated.append(m1)
        m2 = copy.deepcopy(o)
        m2["order_id"] = f"{m2['order_id']}-DUP-{idx}"
        m2["selling_rate"] = round(float(m2["selling_rate"]) * 8.0, 2)
        m2["customer_priority"] = "P1_VIP"
        late_mutated.append(m2)

    e_buf = fa.fixed_standby_buffers(24)
    init_pools = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=900.0, sailing_cancelled=False
    )
    prior = build_historical_prior(hist, init_pools=init_pools, window_days=6)

    res_orig = solve_day_online_policy(
        test_day, orig_orders, policy=policy_name, prior=prior,
        prebooked_buffers=e_buf, budget_override_usd=900.0, reservation_cost_usd=192.0,
    )
    res_trunc = solve_day_online_policy(
        test_day, early_only, policy=policy_name, prior=prior,
        prebooked_buffers=e_buf, budget_override_usd=900.0, reservation_cost_usd=192.0,
    )
    res_mut = solve_day_online_policy(
        test_day, early_only + late_mutated, policy=policy_name, prior=prior,
        prebooked_buffers=e_buf, budget_override_usd=900.0, reservation_cost_usd=192.0,
    )

    sig_orig = _early_decision_signature(res_orig, cutoff_hour)
    sig_trunc = _early_decision_signature(res_trunc, cutoff_hour)
    sig_mut = _early_decision_signature(res_mut, cutoff_hour)

    assert len(sig_orig) == len(early_only) and len(sig_orig) > 0
    assert sig_orig == sig_trunc, f"{policy_name} leaked deleted future orders"
    assert sig_orig == sig_mut, f"{policy_name} leaked mutated/duplicated future orders"


@pytest.mark.parametrize("policy_name", ONLINE_POLICY_NAMES)
def test_strict_causal_prefix_invariance_under_v31_causal_surge(policy_name: str):
    """Under V3.1 causal demand surge (demand_multiplier=1.56), truncating raw arrivals
    at cutoff_hour BEFORE applying surge must yield identical prefix decisions.
    """
    hist = _make_synthetic_history(6)
    test_day = "2020-01-16"
    orig_orders = _make_synthetic_day(test_day, seed_offset=3)
    cutoff_hour = 11
    early_only = [copy.deepcopy(o) for o in orig_orders if int(o["order_hour"]) <= cutoff_hour]

    e_buf = fa.fixed_standby_buffers(24)
    init_pools = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=1200.0, sailing_cancelled=False
    )
    prior = build_historical_prior(hist, init_pools=init_pools, window_days=6)

    res_full = solve_day_online_policy(
        test_day,
        orig_orders,
        policy=policy_name,
        prior=prior,
        prebooked_buffers=e_buf,
        demand_multiplier=1.56,
        reservation_cost_usd=192.0,
    )
    res_trunc = solve_day_online_policy(
        test_day,
        early_only,
        policy=policy_name,
        prior=prior,
        prebooked_buffers=e_buf,
        demand_multiplier=1.56,
        reservation_cost_usd=192.0,
    )
    sig_full = _early_decision_signature(res_full, cutoff_hour)
    sig_trunc = _early_decision_signature(res_trunc, cutoff_hour)
    assert len(sig_full) > 0
    assert sig_full == sig_trunc, f"{policy_name} leaked future arrivals under demand_multiplier=1.56"


def test_cross_day_horizon_causality():
    """Mutating future day d+1 must never affect decisions on day d in multi-day rolling mode."""
    hist = _make_synthetic_history(5)
    eval_base = {
        "2020-01-10": _make_synthetic_day("2020-01-10", seed_offset=1),
        "2020-01-11": _make_synthetic_day("2020-01-11", seed_offset=2),
    }
    eval_pert = copy.deepcopy(eval_base)
    for o in eval_pert["2020-01-11"]:
        o["selling_rate"] = 9999.0
        o["customer_priority"] = "P1_VIP"

    e_buf = fa.fixed_standby_buffers(24)
    for pname in ONLINE_POLICY_NAMES:
        out1 = evaluate_policy_horizon(
            eval_base, hist, policy=pname, prebooked_buffers=e_buf, reservation_cost_usd=192.0
        )
        out2 = evaluate_policy_horizon(
            eval_pert, hist, policy=pname, prebooked_buffers=e_buf, reservation_cost_usd=192.0
        )
        assert out1["daily_rows"][0]["total_cost_usd"] == out2["daily_rows"][0]["total_cost_usd"]
        assert out1["daily_rows"][0]["solver_obj_total_usd"] == out2["daily_rows"][0]["solver_obj_total_usd"]
        assert out1["daily_rows"][0]["action_counts"] == out2["daily_rows"][0]["action_counts"]


# =============================================================================
# 2. Hard Constraint Zero-Violation & Determinism Tests
# =============================================================================


@pytest.mark.parametrize("policy_name", ONLINE_POLICY_NAMES)
@pytest.mark.parametrize(
    "regime_kw",
    [
        {"budget_override_usd": 1200.0},
        {"budget_override_usd": 600.0},
        {"budget_override_usd": 1200.0, "capacity_overrides": {"slot_multiplier": 0.50, "pool_multiplier": 0.50}},
        {"budget_override_usd": 1200.0, "sailing_cancelled": True},
        {"budget_override_usd": 1200.0, "demand_multiplier": 1.65},
    ],
)
def test_hard_constraints_zero_violations_across_regimes(policy_name: str, regime_kw: dict[str, Any]):
    """Zero budget, slot-pool, air-kg, approval, or accounting violations across all stress regimes."""
    hist = _make_synthetic_history(5)
    eval_days = {
        "2020-01-12": _make_synthetic_day("2020-01-12", seed_offset=0),
        "2020-01-13": _make_synthetic_day("2020-01-13", seed_offset=3),
    }
    e_buf = fa.fixed_standby_buffers(24)
    out = evaluate_policy_horizon(
        eval_days,
        hist,
        policy=policy_name,
        prebooked_buffers=e_buf,
        reservation_cost_usd=192.0,
        verify_constraints=True,
        **regime_kw,
    )
    assert out["summary"]["days_evaluated"] == 2
    assert out["summary"]["constraints_checked_days"] == 2


@pytest.mark.parametrize("policy_name", ONLINE_POLICY_NAMES)
def test_determinism_repeat_runs_bit_identical(policy_name: str):
    hist = _make_synthetic_history(5)
    day_orders = _make_synthetic_day("2020-01-20", seed_offset=1)
    e_buf = fa.fixed_standby_buffers(24)
    init_pools = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=None, sailing_cancelled=False
    )
    prior = build_historical_prior(hist, init_pools=init_pools, window_days=5)

    r1 = solve_day_online_policy(
        "2020-01-20", day_orders, policy=policy_name, prior=prior, prebooked_buffers=e_buf, reservation_cost_usd=192.0
    )
    r2 = solve_day_online_policy(
        "2020-01-20", day_orders, policy=policy_name, prior=prior, prebooked_buffers=e_buf, reservation_cost_usd=192.0
    )
    assert r1["accounting"] == r2["accounting"]
    assert r1["solver_obj_total_usd"] == r2["solver_obj_total_usd"]
    assert r1["action_counts"] == r2["action_counts"]


# =============================================================================
# 3. Edge Cases & Monotonicity Tests
# =============================================================================


@pytest.mark.parametrize("policy_name", ONLINE_POLICY_NAMES)
def test_edge_cases_empty_zero_budget_infinite_budget(policy_name: str):
    hist = _make_synthetic_history(4)
    e_buf = fa.fixed_standby_buffers(24)

    # Empty order day
    init_pools_nom = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=1200.0, sailing_cancelled=False
    )
    prior_nom = build_historical_prior(hist, init_pools=init_pools_nom, window_days=4)
    res_empty = solve_day_online_policy(
        "2020-01-20", [], policy=policy_name, prior=prior_nom, prebooked_buffers=e_buf, reservation_cost_usd=192.0
    )
    fa.check_day_result(res_empty)
    assert res_empty["accounting"]["total_orders"] == 0
    assert res_empty["accounting"]["total_cost_usd"] == 192.0

    # Zero budget -> zero remediation spend, all exception orders unresolved
    day_orders = _make_synthetic_day("2020-01-20", seed_offset=0)
    init_pools_zero = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=0.0, sailing_cancelled=False
    )
    prior_zero = build_historical_prior(hist, init_pools=init_pools_zero, window_days=4)
    res_zero = solve_day_online_policy(
        "2020-01-20", day_orders, policy=policy_name, prior=prior_zero,
        prebooked_buffers=e_buf, budget_override_usd=0.0, reservation_cost_usd=192.0,
    )
    fa.check_day_result(res_zero)
    assert res_zero["accounting"]["total_remediation_cost_usd"] == 0.0
    assert res_zero["accounting"]["remediated_count"] == 0

    # Abundant ("infinite") budget -> high fulfillment, zero premature budget depletion
    init_pools_inf = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=1e6, sailing_cancelled=False
    )
    prior_inf = build_historical_prior(hist, init_pools=init_pools_inf, window_days=4)
    res_inf = solve_day_online_policy(
        "2020-01-20", day_orders, policy=policy_name, prior=prior_inf,
        prebooked_buffers=e_buf, budget_override_usd=1e6, reservation_cost_usd=192.0,
    )
    fa.check_day_result(res_inf)
    assert res_inf["online_telemetry"]["premature_budget_depleted"] is False
    assert res_inf["accounting"]["remediated_count"] >= 25


def test_budget_monotonicity_and_vip_protection_under_scarcity():
    """Exact Oracle objective must be non-increasing in budget, and EMSR-b must protect
    late VIP orders better than Myopic Online when budget is tightly constrained.
    """
    hist = _make_synthetic_history(5)
    e_buf = fa.fixed_standby_buffers(24)

    # Monotonicity of exact offline oracle across budgets
    day_orders = _make_synthetic_day("2020-01-20", seed_offset=0)
    objs = []
    for b in (300.0, 600.0, 900.0, 1200.0, 2400.0):
        res = solve_day_online_policy(
            "2020-01-20", day_orders, policy="offline_clairvoyant_exact",
            prebooked_buffers=e_buf, budget_override_usd=b, reservation_cost_usd=192.0,
        )
        objs.append(res["solver_obj_total_usd"])
    for left, right in itertools.pairwise(objs):
        assert right <= left + 1e-3, f"Exact oracle objective increased with larger budget: {objs}"

    # Scarcity VIP protection: early cheap P3 orders followed by late high-value P1_VIP orders
    early_std = [
        _make_order(f"E-STD-{k}", "2020-01-21", 2, selling_rate=220.0, buying_rate=170.0, cbm=1.0, priority="P3_STANDARD")
        for k in range(10)
    ]
    late_vip = [
        _make_order(f"L-VIP-{k}", "2020-01-21", 16, selling_rate=2200.0, buying_rate=1500.0, cbm=1.0, priority="P1_VIP")
        for k in range(5)
    ]
    scarcity_day = early_std + late_vip
    tight_budget = 140.0
    pools_tight = rem._resolve_effective_pools(
        capacity_overrides=None, prebooked_buffers=e_buf, budget_override_usd=tight_budget, sailing_cancelled=False
    )
    prior_scarcity = build_historical_prior(hist, init_pools=pools_tight, window_days=5)

    res_myo = solve_day_online_policy(
        "2020-01-21", scarcity_day, policy="myopic_online", prior=prior_scarcity,
        prebooked_buffers=e_buf, budget_override_usd=tight_budget,
    )
    res_emsr = solve_day_online_policy(
        "2020-01-21", scarcity_day, policy="nested_protection_emsrb", prior=prior_scarcity,
        prebooked_buffers=e_buf, budget_override_usd=tight_budget,
    )
    assert res_emsr["vip_fulfilled_count"] > res_myo["vip_fulfilled_count"]
    assert res_emsr["accounting"]["total_cost_usd"] < res_myo["accounting"]["total_cost_usd"]


# =============================================================================
# 4. Oracle Lower Bound Validity Tests
# =============================================================================


@pytest.mark.parametrize("budget_usd", [400.0, 840.0, 1200.0, 2400.0])
def test_oracle_exact_lower_bound_holds_for_all_online_policies(budget_usd: float):
    """Every feasible online policy must have optimization objective >= Exact Offline Oracle
    on every evaluated day (within 1e-2 numerical tolerance).
    """
    hist = _make_synthetic_history(5)
    eval_days = {
        f"2020-01-{15 + k:02d}": _make_synthetic_day(f"2020-01-{15 + k:02d}", seed_offset=k)
        for k in range(3)
    }
    e_buf = fa.fixed_standby_buffers(24)

    ora = evaluate_policy_horizon(
        eval_days, hist, policy="offline_clairvoyant_exact",
        prebooked_buffers=e_buf, budget_override_usd=budget_usd, reservation_cost_usd=192.0,
    )
    ora_objs = [float(r["solver_obj_total_usd"]) for r in ora["daily_rows"]]

    for pname in ONLINE_POLICY_NAMES:
        out = evaluate_policy_horizon(
            eval_days, hist, policy=pname,
            prebooked_buffers=e_buf, budget_override_usd=budget_usd, reservation_cost_usd=192.0,
        )
        pol_objs = [float(r["solver_obj_total_usd"]) for r in out["daily_rows"]]
        for d_idx, (o_val, p_val) in enumerate(zip(ora_objs, pol_objs, strict=True)):
            assert p_val >= o_val - 1e-2, (
                f"Oracle lower bound violated for {pname} at budget={budget_usd} day={d_idx}: "
                f"online={p_val} < oracle={o_val}"
            )


@pytest.mark.parametrize("budget_usd", [400.0, 840.0, 1200.0])
def test_accounting_oracle_exact_lower_bound_and_null_batch_latencies(budget_usd: float):
    """Same-objective Offline Accounting Oracle (`offline_accounting_oracle`) must lower-bound
    realized accounting cost (`total_cost_usd`) for every online policy and risk-adjusted oracle,
    with exact zero optimality gap (`< 1e-8`) and `None` per-order latency for batch/oracle runs.
    """
    hist = _make_synthetic_history(5)
    eval_days = {
        f"2020-01-{15 + k:02d}": _make_synthetic_day(f"2020-01-{15 + k:02d}", seed_offset=k)
        for k in range(3)
    }
    e_buf = fa.fixed_standby_buffers(24)

    cash = evaluate_policy_horizon(
        eval_days,
        hist,
        policy=ACCOUNTING_ORACLE_POLICY,
        prebooked_buffers=e_buf,
        budget_override_usd=budget_usd,
        reservation_cost_usd=192.0,
    )
    assert cash["summary"]["decision_latency_p50_ms"] is None
    assert cash["summary"]["decision_latency_p95_ms"] is None
    assert cash["summary"]["nonzero_gap_days"] == 0
    assert (cash["summary"]["max_mip_gap"] or 0.0) < 1e-8
    cash_costs = [float(r["total_cost_usd"]) for r in cash["daily_rows"]]

    for pname in (*ONLINE_POLICY_NAMES, "offline_clairvoyant", "offline_clairvoyant_exact"):
        out = evaluate_policy_horizon(
            eval_days,
            hist,
            policy=pname,
            prebooked_buffers=e_buf,
            budget_override_usd=budget_usd,
            reservation_cost_usd=192.0,
        )
        if pname.startswith("offline_"):
            assert out["summary"]["decision_latency_p50_ms"] is None
            assert out["summary"]["decision_latency_p95_ms"] is None
        pol_costs = [float(r["total_cost_usd"]) for r in out["daily_rows"]]
        for d_idx, (c_val, p_val) in enumerate(zip(cash_costs, pol_costs, strict=True)):
            assert p_val >= c_val - 1e-2, (
                f"Accounting oracle lower bound violated for {pname} at budget={budget_usd} day={d_idx}: "
                f"{p_val} < {c_val}"
            )


def test_compute_solver_objective_consistency_and_invalid_inputs():
    day_orders = _make_synthetic_day("2020-01-22")
    res = solve_day_online_policy("2020-01-22", day_orders, policy="myopic_online")
    assert res["solver_obj_total_usd"] == compute_solver_objective(res)

    with pytest.raises(ValueError):
        solve_day_online_policy("2020-01-22", day_orders, policy="unknown_policy")
    with pytest.raises(ValueError):
        solve_day_online_policy("2020-01-22", day_orders, policy="online_dual_bid_price", prior=None)
    with pytest.raises(ValueError):
        evaluate_policy_horizon({"2020-01-10": day_orders}, {}, policy="online_dual_bid_price")


# =============================================================================
# 5. Optional Public DataCo Smoke Parity Test (runs when dataset env vars set)
# =============================================================================


def test_public_dataco_first_5_days_causal_and_oracle_lb():
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW for public DataCo integration test")

    lock = iso.lock_policy(Path(source), Path(raw), n_scenarios=64, backend="cp_sat")
    val_panel = iso.panel(lock["validation_frame"], lock["rates"])
    test_df = iso.interior(iso.read_split(Path(source), "test"))
    test_panel = iso.panel(test_df, lock["rates"])
    first_5 = {d: test_panel[d] for d in sorted(test_panel)[:5]}
    e_buf = fa.fixed_standby_buffers(24)

    ora = evaluate_policy_horizon(
        first_5, val_panel, policy="offline_clairvoyant_exact",
        prebooked_buffers=e_buf, reservation_cost_usd=192.0,
    )
    myo = evaluate_policy_horizon(
        first_5, val_panel, policy="myopic_online",
        prebooked_buffers=e_buf, reservation_cost_usd=192.0,
    )
    dual = evaluate_policy_horizon(
        first_5, val_panel, policy=PolicyConfig(name="online_dual_bid_price"),
        prebooked_buffers=e_buf, reservation_cost_usd=192.0,
    )
    # Dual beats myopic substantially on real DataCo test days and respects exact oracle lower bound
    assert dual["summary"]["mean_total_cost_usd"] < myo["summary"]["mean_total_cost_usd"]
    for r_o, r_d in zip(ora["daily_rows"], dual["daily_rows"], strict=True):
        assert r_d["solver_obj_total_usd"] >= r_o["solver_obj_total_usd"] - 1e-2
