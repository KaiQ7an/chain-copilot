"""Multi-Order Batch CP-SAT Optimizer + Strong Bang-for-Buck Greedy + Sensitivity Analysis.

Formulation (integerized to cents via COST_SCALE = 100):
    min  sum_{i, c} round(100 * (UpgradeCost_{i,c} + p_cal_{i,c} * Penalty_i)) * x_{i,c}
    s.t. sum_c x_{i,c} == 1                                 (every order selects 1 option)
         x_{i,c} == 0  for all downgrade options            (upgrade-only + keep-current)
         sum_i x_{i,c} <= Cap_c                             (shared daily tier capacity)
         sum_{i,c} round(100 * UpgradeCost_{i,c}) * x_{i,c} <= round(100 * B_max)

Key guardrails:
- Always includes "keep current Shipping Mode" with UpgradeCost = 0 so B_max = 0 is feasible
  whenever baseline tier capacities hold; true INFEASIBLE occurs only when capacity cannot
  even accommodate baseline allocations.
- Strictly prohibits downgrading (e.g., First Class -> Standard Class).
- Bang-for-Buck Greedy excludes UpgradeCost == 0 from ratio ranking (no division by zero).
"""

from __future__ import annotations

import json
import math
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ortools.sat.python import cp_model

from src.config import settings
from src.data.leakage_audit import (
    DERIVED_ACTIONABLE_FEATURE,
    PRIMARY_ACTIONABLE_FEATURE,
    SHIPPING_MODE_RANK,
    SHIPPING_MODE_TIERS,
    is_valid_upgrade,
    load_scheduled_days_map,
)
from src.ml.predict import ASSOCIATIONAL_CAVEAT, get_predictor

COST_SCALE = 100  # Exact cents integerization for CP-SAT

# Operational Constraint Family #3: Carrier cut-off hours (local order_hour 0..23)
DEFAULT_CUTOFF_HOURS: dict[str, int] = {
    "Standard Class": 23,
    "Second Class": 21,
    "First Class": 18,
    "Same Day": 14,
}

# Operational Constraint Family #4: Regional hub daily express upgrade handling cap per Market
DEFAULT_MARKET_EXPRESS_CAP = 3


def load_shipping_options() -> list[dict[str, Any]]:
    if not settings.db_path.exists():
        raise FileNotFoundError(
            f"SQLite DB not found at {settings.db_path}. Run `python -m src.data.prepare_dataco` first."
        )
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM shipping_options ORDER BY tier_rank ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_batch_orders(
    batch_size: int = 30,
    selection_strategy: str = "top_risk",
) -> list[dict[str, Any]]:
    """Select `batch_size` operational orders from SQLite using the requested batch strategy.

    Strategies:
    - `top_risk`: Top-N highest calibrated risk & sales orders (in real DataCo, mostly First Class
      with homogeneous upgrade fees, where Bang-for-Buck Greedy ties exact CP-SAT).
    - `mixed_tier_high_risk`: Balanced high-risk cohort across Standard / Second / First Class
      (heterogeneous upgrade costs where tight capacity/budget regimes expose combinatorial gains).
    """
    if not settings.db_path.exists():
        raise FileNotFoundError(
            f"SQLite DB not found at {settings.db_path}. Run `python -m src.data.prepare_dataco` first."
        )
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM orders").fetchall()]
    finally:
        conn.close()

    predictor = get_predictor()
    probs = predictor.predict_batch_calibrated(rows)
    for row, (raw_p, cal_p) in zip(rows, probs, strict=True):
        row["raw_late_prob"] = raw_p
        row["calibrated_late_prob"] = cal_p

    rows.sort(key=lambda r: (r["calibrated_late_prob"], r["Sales"]), reverse=True)
    if selection_strategy != "mixed_tier_high_risk":
        return rows[:batch_size]

    # Round-robin high-risk orders across upgradeable tiers (Standard / Second / First Class)
    tier_buckets: dict[str, list[dict[str, Any]]] = {
        "Standard Class": [],
        "Second Class": [],
        "First Class": [],
    }
    for r in rows:
        mode = str(r[PRIMARY_ACTIONABLE_FEATURE])
        if mode in tier_buckets:
            tier_buckets[mode].append(r)

    selected: list[dict[str, Any]] = []
    tier_order = ["Standard Class", "Second Class", "First Class"]
    idx = 0
    while len(selected) < batch_size:
        added_any = False
        for t in tier_order:
            if idx < len(tier_buckets[t]) and len(selected) < batch_size:
                selected.append(tier_buckets[t][idx])
                added_any = True
        if not added_any:
            break
        idx += 1

    if len(selected) < batch_size:
        seen = {r["order_id"] for r in selected}
        for r in rows:
            if r["order_id"] not in seen and len(selected) < batch_size:
                selected.append(r)
    return selected


def _build_option_matrix(
    orders: list[dict[str, Any]],
    shipping_options: list[dict[str, Any]],
    penalty_multiplier: float,
    cutoff_hours: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Precompute calibrated associational probabilities & upgrade costs for all (order, tier) pairs.

    Enforces:
    - Upgrade-only transitions (no downgrades)
    - Carrier cut-off hours (`order_hour <= cutoff_hours[mode]` for upgrades; keep-current always allowed)
    """
    predictor = get_predictor()
    schedule_map = load_scheduled_days_map(settings.artifacts_path)
    tier_cost_map = {
        opt["shipping_mode"]: float(opt["base_upgrade_cost_usd"]) for opt in shipping_options
    }

    eval_records: list[dict[str, Any]] = []
    meta_index: list[tuple[int, str, float]] = []
    cutoff_blocked = 0

    for i, order in enumerate(orders):
        cur_mode = str(order[PRIMARY_ACTIONABLE_FEATURE])
        cur_base_cost = tier_cost_map[cur_mode]
        order_hour = int(order.get("order_hour", 12))
        for mode in SHIPPING_MODE_TIERS:
            if not is_valid_upgrade(cur_mode, mode):
                continue
            is_upgrade = mode != cur_mode
            if is_upgrade and cutoff_hours is not None and order_hour > cutoff_hours.get(mode, 23):
                cutoff_blocked += 1
                continue
            upgrade_cost = round(tier_cost_map[mode] - cur_base_cost, 2)
            if is_upgrade and (not math.isfinite(upgrade_cost) or upgrade_cost <= 0):
                raise ValueError("Tier prices must strictly increase in cents")
            rec = dict(order)
            rec[PRIMARY_ACTIONABLE_FEATURE] = mode
            rec[DERIVED_ACTIONABLE_FEATURE] = (
                order[DERIVED_ACTIONABLE_FEATURE] if not is_upgrade else schedule_map[mode]
            )
            eval_records.append(rec)
            meta_index.append((i, mode, upgrade_cost))

    scored = predictor.predict_batch_calibrated(eval_records)

    per_order: list[dict[str, Any]] = [
        {
            "order": o,
            "market": str(o.get("Market", "Unknown")),
            "penalty_usd": round(float(o["Sales"]) * penalty_multiplier, 2),
            "current_mode": str(o[PRIMARY_ACTIONABLE_FEATURE]),
            "options": {},
        }
        for o in orders
    ]

    for (order_idx, mode, upgrade_cost), (_raw_p, cal_p) in zip(meta_index, scored, strict=True):
        entry = per_order[order_idx]
        penalty = entry["penalty_usd"]
        exp_loss = upgrade_cost + cal_p * penalty
        entry["options"][mode] = {
            "shipping_mode": mode,
            "is_upgrade": mode != entry["current_mode"],
            "upgrade_cost_usd": upgrade_cost,
            "calibrated_prob": cal_p,
            "expected_loss_usd": round(exp_loss, 4),
            "expected_loss_cents": round(COST_SCALE * exp_loss),
            "upgrade_cost_cents": round(COST_SCALE * upgrade_cost),
        }

    return per_order, cutoff_blocked


def _summarize_plan(
    name: str,
    per_order: list[dict[str, Any]],
    chosen_modes: list[str],
    baseline_total_loss: float,
) -> dict[str, Any]:
    total_loss = 0
    total_upgrade_cost = 0.0
    upgraded_count = 0
    tier_usage = {m: 0 for m in SHIPPING_MODE_TIERS}
    market_upgrade_usage: dict[str, int] = {}

    for entry, mode in zip(per_order, chosen_modes, strict=True):
        opt = entry["options"][mode]
        total_loss += opt["expected_loss_cents"]
        total_upgrade_cost += opt["upgrade_cost_usd"]
        if opt["is_upgrade"]:
            upgraded_count += 1
            mkt = entry["market"]
            market_upgrade_usage[mkt] = market_upgrade_usage.get(mkt, 0) + 1
        tier_usage[mode] += 1

    total_loss /= COST_SCALE
    savings = baseline_total_loss - total_loss
    return {
        "strategy": name,
        "mean_late_probability": round(
            sum(
                e["options"][m]["calibrated_prob"]
                for e, m in zip(per_order, chosen_modes, strict=True)
            )
            / len(per_order),
            6,
        ),
        "total_expected_loss_usd": round(total_loss, 2),
        "total_upgrade_cost_usd": round(total_upgrade_cost, 2),
        "expected_savings_usd": round(savings, 2),
        "upgraded_orders": upgraded_count,
        "reroute_rate_pct": round(upgraded_count / max(1, len(per_order)) * 100, 1),
        "tier_usage": tier_usage,
        "market_upgrade_usage": market_upgrade_usage,
    }


def _limit(cap, market):
    return cap[market] if isinstance(cap, dict) else cap


def _solve_bang_for_buck_greedy(
    per_order: list[dict[str, Any]],
    capacities: dict[str, int],
    total_budget: float,
    market_express_cap: int | dict[str, int] | None = None,
) -> list[str]:
    """Strong baseline: rank strictly positive-cost upgrades by delta_expected_penalty / upgrade_cost.

    Enforces identical 4 constraint families as CP-SAT (tier cap, budget, cut-off, regional hub cap).
    Explicitly excludes UpgradeCost == 0 ('keep current') to prevent division by zero.
    """
    chosen = [e["current_mode"] for e in per_order]
    usage = {m: 0 for m in SHIPPING_MODE_TIERS}
    for m in chosen:
        usage[m] += 1
    market_usage: dict[str, int] = {}

    candidates: list[tuple[float, float, int, str, float]] = []
    for i, entry in enumerate(per_order):
        base_opt = entry["options"][entry["current_mode"]]
        base_loss = base_opt["expected_loss_cents"]
        for mode, opt in entry["options"].items():
            cost = opt["upgrade_cost_cents"]
            if not opt["is_upgrade"] or cost <= 0.0:
                continue
            net_savings = base_loss - opt["expected_loss_cents"]
            if net_savings <= 0.0:
                continue
            ratio = 1 + net_savings / cost
            candidates.append((ratio, net_savings, i, mode, cost))

    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)

    rem_budget = round(total_budget * COST_SCALE)
    upgraded: set[int] = set()
    for _ratio, _net, idx, mode, cost in candidates:
        if idx in upgraded:
            continue
        if cost > rem_budget:
            continue
        if usage[mode] + 1 > capacities[mode]:
            continue
        mkt = per_order[idx]["market"]
        if market_express_cap is not None and market_usage.get(mkt, 0) + 1 > _limit(
            market_express_cap, mkt
        ):
            continue
        old_mode = chosen[idx]
        usage[old_mode] -= 1
        usage[mode] += 1
        market_usage[mkt] = market_usage.get(mkt, 0) + 1
        chosen[idx] = mode
        rem_budget -= cost
        upgraded.add(idx)

    return chosen


def _solve_risk_first_greedy(
    per_order: list[dict[str, Any]],
    capacities: dict[str, int],
    total_budget: float,
    market_express_cap: int | dict[str, int] | None = None,
) -> list[str]:
    """Naive baseline: process highest baseline-risk orders first, taking best net-saving upgrade."""
    chosen = [e["current_mode"] for e in per_order]
    usage = {m: 0 for m in SHIPPING_MODE_TIERS}
    for m in chosen:
        usage[m] += 1
    market_usage: dict[str, int] = {}

    order_indices = sorted(
        range(len(per_order)),
        key=lambda i: per_order[i]["options"][per_order[i]["current_mode"]]["calibrated_prob"],
        reverse=True,
    )

    rem_budget = round(total_budget * COST_SCALE)
    for idx in order_indices:
        entry = per_order[idx]
        mkt = entry["market"]
        if market_express_cap is not None and market_usage.get(mkt, 0) >= _limit(
            market_express_cap, mkt
        ):
            continue
        cur_mode = entry["current_mode"]
        base_loss = entry["options"][cur_mode]["expected_loss_cents"]
        best_mode = None
        best_savings = 0.0
        best_cost = 0.0
        for mode, opt in entry["options"].items():
            if not opt["is_upgrade"]:
                continue
            cost = opt["upgrade_cost_cents"]
            if cost > rem_budget or usage[mode] + 1 > capacities[mode]:
                continue
            savings = base_loss - opt["expected_loss_cents"]
            if savings > best_savings:
                best_savings = savings
                best_mode = mode
                best_cost = cost
        if best_mode is not None:
            usage[cur_mode] -= 1
            usage[best_mode] += 1
            market_usage[mkt] = market_usage.get(mkt, 0) + 1
            chosen[idx] = best_mode
            rem_budget -= best_cost

    return chosen


def solve_batch_optimization(
    batch_size: int = 30,
    total_budget: float = 250.0,
    penalty_multiplier: float = 0.15,
    capacity_overrides: dict[str, int] | None = None,
    orders: list[dict[str, Any]] | None = None,
    selection_strategy: str = "top_risk",
    enable_operational_constraints: bool = True,
    same_day_cutoff_hour: int = 14,
    market_express_cap: int = DEFAULT_MARKET_EXPRESS_CAP,
) -> dict[str, Any]:
    """Solve multi-order shared-capacity & total-budget batch optimization with CP-SAT vs baselines."""
    if not math.isfinite(total_budget) or total_budget < 0 or not 0 <= penalty_multiplier <= 1:
        raise ValueError("Invalid budget or penalty")
    total_budget = round(total_budget * COST_SCALE) / COST_SCALE
    options_catalog = load_shipping_options()
    capacities = {o["shipping_mode"]: int(o["daily_capacity"]) for o in options_catalog}
    if capacity_overrides:
        for k, v in capacity_overrides.items():
            if k in capacities:
                if int(v) != v or v < 0:
                    raise ValueError("Capacity must be a non-negative integer")
                capacities[k] = int(v)
            else:
                raise ValueError("Unknown capacity tier")

    batch_orders = (
        orders
        if orders is not None
        else load_batch_orders(batch_size=batch_size, selection_strategy=selection_strategy)
    )
    cutoff_hours = (
        {**DEFAULT_CUTOFF_HOURS, "Same Day": max(0, min(23, int(same_day_cutoff_hour)))}
        if enable_operational_constraints
        else None
    )
    eff_market_cap = max(0, int(market_express_cap)) if enable_operational_constraints else None

    if not batch_orders or len({r["order_id"] for r in batch_orders}) != len(batch_orders):
        raise ValueError("A non-empty batch with unique order IDs is required")
    for row in batch_orders:
        if not 0 <= float(row["Sales"]) <= 1e10 or row["order_hour"] not in range(24):
            raise ValueError("Invalid sales or hour")
    per_order, cutoff_blocked = _build_option_matrix(
        batch_orders,
        options_catalog,
        penalty_multiplier,
        cutoff_hours=cutoff_hours,
    )

    return solve_options(
        per_order,
        capacities,
        total_budget,
        eff_market_cap,
        penalty_multiplier,
        cutoff_hours,
        cutoff_blocked,
        selection_strategy,
    )


def solve_options(
    per_order,
    capacities,
    total_budget,
    eff_market_cap,
    penalty_multiplier,
    cutoff_hours,
    cutoff_blocked,
    selection_strategy,
):
    """Solve the same option matrix with global or residual per-market limits."""
    enable_operational_constraints = cutoff_hours is not None
    # Baseline (keep all orders on their current Shipping Mode)
    baseline_modes = [e["current_mode"] for e in per_order]
    baseline_total_loss = (
        sum(e["options"][e["current_mode"]]["expected_loss_cents"] for e in per_order) / COST_SCALE
    )
    baseline_summary = _summarize_plan(
        "Baseline (No Upgrade)", per_order, baseline_modes, baseline_total_loss
    )

    # Check if baseline tier capacities themselves are feasible (true infeasibility diagnosis)
    baseline_counts = {m: 0 for m in SHIPPING_MODE_TIERS}
    for m in baseline_modes:
        baseline_counts[m] += 1

    def check(summary):
        errors = [
            f"{k}: {v} > {capacities[k]}"
            for k, v in summary["tier_usage"].items()
            if v > capacities[k]
        ]
        if summary["total_upgrade_cost_usd"] > total_budget:
            errors.append("Budget exceeded")
        if eff_market_cap is not None and any(
            v > _limit(eff_market_cap, k) for k, v in summary["market_upgrade_usage"].items()
        ):
            errors.append("Regional cap exceeded")
        summary.update(feasible=not errors, violations=errors)

    check(baseline_summary)

    def heuristic(fn, name):
        start = time.perf_counter()
        modes = fn(per_order, capacities, total_budget, eff_market_cap)
        ms = round((time.perf_counter() - start) * 1000, 4)
        plan = _summarize_plan(name, per_order, modes, baseline_total_loss)
        check(plan)
        plan.update(runtime_ms=ms, status="FEASIBLE" if plan["feasible"] else "NO_FEASIBLE_PLAN")
        return modes, plan

    bfb_modes, bfb_summary = heuristic(_solve_bang_for_buck_greedy, "Bang-for-Buck")
    rf_modes, rf_summary = heuristic(_solve_risk_first_greedy, "Risk-First")
    constraints = {
        "total_budget_usd": total_budget,
        "penalty_multiplier": penalty_multiplier,
        "shared_capacities": capacities,
        "operational_constraints_enabled": enable_operational_constraints,
        "cutoff_hours": cutoff_hours,
        "cutoff_blocked_candidates": cutoff_blocked,
        "market_express_cap": eff_market_cap,
        "constraint_families_count": 4 if enable_operational_constraints else 2,
    }
    t0 = time.perf_counter()
    # Build CP-SAT model
    model = cp_model.CpModel()
    x: dict[tuple[int, str], cp_model.IntVar] = {}

    for i, entry in enumerate(per_order):
        valid_modes = list(entry["options"].keys())
        for mode in valid_modes:
            x[(i, mode)] = model.NewBoolVar(f"x_{i}_{SHIPPING_MODE_RANK[mode]}")
        # Exactly one shipping option selected per order (always includes keep-current)
        model.Add(sum(x[(i, m)] for m in valid_modes) == 1)

    # Shared daily tier capacity constraints across all N orders
    for mode in SHIPPING_MODE_TIERS:
        vars_for_mode = [x[(i, mode)] for i in range(len(per_order)) if (i, mode) in x]
        if vars_for_mode:
            model.Add(sum(vars_for_mode) <= capacities[mode])

    # Shared total upgrade budget constraint (exact cents)
    budget_cents = round(max(0.0, total_budget) * COST_SCALE)
    model.Add(
        sum(per_order[i]["options"][m]["upgrade_cost_cents"] * var for (i, m), var in x.items())
        <= budget_cents
    )

    # Constraint Family #4: Regional hub daily express upgrade handling cap per Market
    if eff_market_cap is not None:
        markets_present = sorted({entry["market"] for entry in per_order})
        for mkt in markets_present:
            mkt_upgrade_vars = [
                x[(i, m)]
                for i, entry in enumerate(per_order)
                if entry["market"] == mkt
                for m, opt in entry["options"].items()
                if opt["is_upgrade"]
            ]
            if mkt_upgrade_vars:
                model.Add(sum(mkt_upgrade_vars) <= _limit(eff_market_cap, mkt))

    # Minimize total expected loss (exact cents)
    model.Minimize(
        sum(per_order[i]["options"][m]["expected_loss_cents"] * var for (i, m), var in x.items())
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    cp_status = solver.Solve(model)
    solve_ms = round((time.perf_counter() - t0) * 1000, 4)

    if cp_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        status = solver.StatusName(cp_status)
        conflicts = [
            f"{m}: {n} booked vs {capacities[m]} slots. "
            + (
                "No higher tier. Add slots or defer orders."
                if m == SHIPPING_MODE_TIERS[-1]
                else f"At least {n - capacities[m]} must move."
            )
            for m, n in baseline_counts.items()
            if n > capacities[m]
        ]
        if cp_status == cp_model.INFEASIBLE:
            locked = sum(len(e["options"]) == 1 for e in per_order)
            conflicts.append(
                f"{locked} orders have no eligible upgrade. Check cut-offs, tier slots, market limits and budget together."
            )
        else:
            conflicts = [f"{status}: no solution returned. Infeasibility has not been established."]
        return {
            "status": status,
            "estimate_type": "associational_counterfactual",
            "confounding_caveat": ASSOCIATIONAL_CAVEAT,
            "batch_size": len(per_order),
            "constraints": constraints,
            "conflict_diagnosis": conflicts,
            "baseline": baseline_summary,
            "cp_sat": None,
            "bang_for_buck_greedy": bfb_summary,
            "risk_first_greedy": rf_summary,
            "combinatorial_gain_vs_strong_greedy_usd": None,
            "combinatorial_gain_vs_naive_greedy_usd": None,
            "allocations": [],
            "solver_metadata": {
                "engine": "Google OR-Tools CP-SAT",
                "cost_scale": COST_SCALE,
                "cp_sat_status": status,
                "solve_time_ms": solve_ms,
            },
        }

    cp_modes = [
        next(m for m in entry["options"] if solver.Value(x[(i, m)]) == 1)
        for i, entry in enumerate(per_order)
    ]
    cp_summary = _summarize_plan("CP-SAT", per_order, cp_modes, baseline_total_loss)
    check(cp_summary)
    if not cp_summary["feasible"] or round(cp_summary["total_expected_loss_usd"] * 100) != round(
        solver.ObjectiveValue()
    ):
        raise RuntimeError(f"Independent plan check failed {cp_summary} {solver.ObjectiveValue()}")
    cp_summary.update(
        status=solver.StatusName(cp_status),
        runtime_ms=solve_ms,
        bound_cents=solver.BestObjectiveBound(),
    )

    def gain(plan):
        return (
            round(plan["total_expected_loss_usd"] - cp_summary["total_expected_loss_usd"], 2)
            if plan["feasible"]
            else None
        )

    encoder = get_predictor().preprocessor.named_transformers_["cat"]
    known_categories = set(
        encoder.categories_[list(encoder.feature_names_in_).index("Category Name")]
    )
    allocations = []
    for i, entry in enumerate(per_order):
        order = entry["order"]
        cur = entry["current_mode"]
        sel = cp_modes[i]
        base_opt = entry["options"][cur]
        sel_opt = entry["options"][sel]
        allocations.append(
            {
                "order_id": order["order_id"],
                "market": order["Market"],
                "order_region": order["Order Region"],
                "category": order["Category Name"],
                "unseen_category": order["Category Name"] not in known_categories,
                "sales_usd": float(order["Sales"]),
                "penalty_usd": entry["penalty_usd"],
                "current_mode": cur,
                "recommended_mode": sel,
                "greedy_mode": bfb_modes[i],
                "risk_first_mode": rf_modes[i],
                "order_hour": order["order_hour"],
                "options": entry["options"],
                "upgraded": sel != cur,
                "upgrade_cost_usd": sel_opt["upgrade_cost_usd"],
                "baseline_calibrated_prob": base_opt["calibrated_prob"],
                "new_calibrated_prob": sel_opt["calibrated_prob"],
                "expected_loss_reduction_usd": round(
                    (base_opt["expected_loss_cents"] - sel_opt["expected_loss_cents"]) / COST_SCALE,
                    2,
                ),
            }
        )
    allocations.sort(key=lambda a: (a["upgraded"], a["expected_loss_reduction_usd"]), reverse=True)

    return {
        "status": "OPTIMAL" if cp_status == cp_model.OPTIMAL else "FEASIBLE",
        "estimate_type": "associational_counterfactual",
        "confounding_caveat": ASSOCIATIONAL_CAVEAT,
        "batch_size": len(per_order),
        "selection_strategy": selection_strategy,
        "constraints": constraints,
        "decision_differences": sum(a != b for a, b in zip(cp_modes, bfb_modes, strict=True)),
        "conflict_diagnosis": [],
        "baseline": baseline_summary,
        "cp_sat": cp_summary,
        "bang_for_buck_greedy": bfb_summary,
        "risk_first_greedy": rf_summary,
        "combinatorial_gain_vs_strong_greedy_usd": gain(bfb_summary),
        "combinatorial_gain_vs_naive_greedy_usd": gain(rf_summary),
        "allocations": allocations,
        "solver_metadata": {
            "engine": "Google OR-Tools CP-SAT",
            "cost_scale": COST_SCALE,
            "cp_sat_status": "OPTIMAL" if cp_status == cp_model.OPTIMAL else "FEASIBLE",
            "solve_time_ms": solve_ms,
        },
    }


def compute_penalty_sensitivity(
    batch_size: int = 30,
    total_budget: float = 250.0,
    multipliers: tuple[float, ...] = (0.05, 0.15, 0.30),
    selection_strategy: str = "top_risk",
    capacity_overrides: dict[str, int] | None = None,
    orders: list[dict[str, Any]] | None = None,
    enable_operational_constraints: bool = True,
    same_day_cutoff_hour: int = 14,
    market_express_cap: int = DEFAULT_MARKET_EXPRESS_CAP,
) -> dict[str, Any]:
    """Pure in-memory parameter sensitivity sweep across penalty_multiplier values."""
    batch_orders = (
        orders
        if orders is not None
        else load_batch_orders(batch_size=batch_size, selection_strategy=selection_strategy)
    )
    scenarios = []
    for mult in multipliers:
        res = solve_batch_optimization(
            batch_size=len(batch_orders),
            total_budget=total_budget,
            penalty_multiplier=mult,
            capacity_overrides=capacity_overrides,
            orders=batch_orders,
            selection_strategy=selection_strategy,
            enable_operational_constraints=enable_operational_constraints,
            same_day_cutoff_hour=same_day_cutoff_hour,
            market_express_cap=market_express_cap,
        )
        scenarios.append(
            {
                "penalty_multiplier": mult,
                "status": res["status"],
                "baseline_loss_usd": res["baseline"]["total_expected_loss_usd"],
                "cp_sat_loss_usd": res["cp_sat"]["total_expected_loss_usd"]
                if res["cp_sat"]
                else None,
                "cp_sat_savings_usd": res["cp_sat"]["expected_savings_usd"]
                if res["cp_sat"]
                else None,
                "cp_sat_reroute_rate_pct": res["cp_sat"]["reroute_rate_pct"]
                if res["cp_sat"]
                else None,
                "bang_for_buck_loss_usd": (
                    res["bang_for_buck_greedy"]["total_expected_loss_usd"]
                    if res["bang_for_buck_greedy"]["feasible"]
                    else None
                ),
                "bang_for_buck_savings_usd": (
                    res["bang_for_buck_greedy"]["expected_savings_usd"]
                    if res["bang_for_buck_greedy"]["feasible"]
                    else None
                ),
                "risk_first_savings_usd": (
                    res["risk_first_greedy"]["expected_savings_usd"]
                    if res["risk_first_greedy"]["feasible"]
                    else None
                ),
                "cp_sat_gain_over_strong_greedy_usd": res[
                    "combinatorial_gain_vs_strong_greedy_usd"
                ],
            }
        )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "batch_size": len(batch_orders),
        "selection_strategy": selection_strategy,
        "total_budget_usd": total_budget,
        "scenarios": scenarios,
    }


def run_penalty_sensitivity(
    batch_size: int = 30,
    total_budget: float = 250.0,
    multipliers: tuple[float, ...] = (0.05, 0.15, 0.30),
    selection_strategy: str = "top_risk",
    capacity_overrides: dict[str, int] | None = None,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Run parameter sensitivity sweep and persist JSON to `output_path` (defaults to artifacts/)."""
    report = compute_penalty_sensitivity(
        batch_size=batch_size,
        total_budget=total_budget,
        multipliers=multipliers,
        selection_strategy=selection_strategy,
        capacity_overrides=capacity_overrides,
    )
    out = (
        output_path
        if output_path is not None
        else (settings.artifacts_path / "optimizer_sensitivity.json")
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_penalty_sensitivity()
    for s in rep["scenarios"]:
        print(s)
