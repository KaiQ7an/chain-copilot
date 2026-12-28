"""ChainCopilot V2.4 — P2 CVaR95 Risk Optimization & Extreme Stress Testing.

Builds directly on the P1 Tianjin-to-Europe freight forwarding exception remediation
cost model (`src/reasoning/remediation.py`) without duplicating business rules.

Key capabilities:
1. Canonical Discrete CVaR95 (`compute_discrete_cvar95` and `compute_cvar95_lp`):
   Unified Rockafellar-Uryasev discrete CVaR at beta = 0.95 across both the
   two-stage MILP optimizer and 147-day empirical stress evaluation, ensuring
   `cvar95_total_cost_usd >= p95_total_cost_usd` always holds.
2. Two-Stage Rockafellar-Uryasev CVaR95 Buffer Optimization (`optimize_cvar_buffers`):
   Solves via `scipy.optimize.milp` (HiGHS) over a reproducible S = 64 scenario
   ensemble (`np.random.Generator(np.random.PCG64(seed))`) for Stage-1 pre-committed
   daily buffer reservations `x = (x_standby, x_alt, x_spot, x_air_slots, x_air_kg)`
   with reservation fees `c_res = ($8, $18, $32, $95, $0.35)`.
3. 5 Policies x 5 Stress Scenarios on the 147-day P1 horizon:
   - Policies: `baseline_no_remediation`, `static_heuristic_remediation`,
     `risk_neutral_expected` (alpha=0.0), `cvar95_balanced` (alpha=0.50),
     `cvar95_conservative` (alpha=0.85).
   - Scenarios: `nominal`, `demand_surge`, `slot_reduction`, `freight_rate_spike`,
     `sailing_cancellation`.
   - Reports all 5 required metrics: `mean_total_cost_usd`, `p95_total_cost_usd`,
     `cvar95_total_cost_usd`, `unfulfilled_order_ratio`, `gross_margin_change_pct`
     (plus full 147-day accounting fields).
4. Fast interactive simulation helper `simulate_custom_stress(...)` for
   `POST /api/cvar-stress/simulate`.
"""

from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Literal

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix

from src.reasoning.remediation_ablation_support import (
    ACTION_CODES,
    APPROVAL_LIMITS,
    DEFAULT_REMEDIATION_POOLS,
    IS_SAMPLE_BUSINESS_PARAMETERS,
    LANE_NAME,
    PARAMETER_SOURCE,
    PRIMARY_CBM_CAPS,
    PRIMARY_SLOT_CAPS,
    SAMPLE_PARAMETERS_NOTICE,
    UNFULFILLED_PENALTY_FACTOR,
    _apply_demand_multiplier,
    _compute_sop03_sla_penalty,
    allocate_primary_day,
    get_test_interior_days,
    load_enriched_test_orders_by_day,
    solve_day_remediation,
)

CVAR_BETA = 0.95
DEFAULT_ENSEMBLE_SCENARIOS = 64
DEFAULT_ENSEMBLE_SEED = 2026

BUFFER_KEYS: tuple[str, ...] = ("standby", "alt", "spot", "air_slots", "air_kg")

RESERVATION_COSTS_USD: dict[str, float] = {
    "standby": 8.0,
    "alt": 18.0,
    "spot": 32.0,
    "air_slots": 95.0,
    "air_kg": 0.35,
}

BUFFER_UPPER_BOUNDS: dict[str, float] = {
    "standby": 24.0,
    "alt": 8.0,
    "spot": 6.0,
    "air_slots": 3.0,
    "air_kg": 1200.0,
}

POLICY_NAMES: tuple[str, ...] = (
    "baseline_no_remediation",
    "static_heuristic_remediation",
    "risk_neutral_expected",
    "cvar95_balanced",
    "cvar95_conservative",
)

POLICY_ALPHAS: dict[str, float] = {
    "risk_neutral_expected": 0.0,
    "cvar95_balanced": 0.50,
    "cvar95_conservative": 0.85,
}

POLICY_LABELS: dict[str, str] = {
    "baseline_no_remediation": "Baseline (No Remediation)",
    "static_heuristic_remediation": "Static Heuristic Remediation",
    "risk_neutral_expected": "Risk-Neutral Expected Cost (α = 0.00)",
    "cvar95_balanced": "CVaR95 Balanced (α = 0.50)",
    "cvar95_conservative": "CVaR95 Conservative (α = 0.85)",
}

STRESS_SCENARIOS: dict[str, dict[str, Any]] = {
    "nominal": {
        "name": "nominal",
        "label": "Nominal Baseline",
        "description": "Historical 147-day order arrivals, 1.0x carrier capacity, 1.0x freight rates.",
        "demand_multiplier": 1.0,
        "peak_burst_multiplier": 1.0,
        "slot_multiplier": 1.0,
        "pool_multiplier": 1.0,
        "spot_rate_multiplier": 1.0,
        "air_rate_multiplier": 1.0,
        "sailing_cancelled": False,
    },
    "demand_surge": {
        "name": "demand_surge",
        "label": "Demand Surge (+65%, 2.2x Peaks)",
        "description": "+65% average volume surge (1.56x base surge with 2.20x peak tail bursts every 7th day).",
        "demand_multiplier": 1.65,
        "base_surge_multiplier": 1.56,
        "peak_burst_multiplier": 2.20,
        "peak_burst_stride": 7,
        "slot_multiplier": 1.0,
        "pool_multiplier": 1.0,
        "spot_rate_multiplier": 1.0,
        "air_rate_multiplier": 1.0,
        "sailing_cancelled": False,
    },
    "slot_reduction": {
        "name": "slot_reduction",
        "label": "Carrier Slot Reduction (-50%)",
        "description": "-50% unreserved primary & remediation carrier slot capacity; pre-booked Stage-1 buffers remain 100% protected.",
        "demand_multiplier": 1.0,
        "peak_burst_multiplier": 1.0,
        "slot_multiplier": 0.50,
        "pool_multiplier": 0.50,
        "spot_rate_multiplier": 1.0,
        "air_rate_multiplier": 1.0,
        "sailing_cancelled": False,
    },
    "freight_rate_spike": {
        "name": "freight_rate_spike",
        "label": "Freight Rate Spike (2.5x Spot / 1.75x Air)",
        "description": "2.5x unreserved spot ocean surcharge & 1.75x unreserved air freight spike; pre-booked spot/air execute at 1.0x locked contract rates.",
        "demand_multiplier": 1.0,
        "peak_burst_multiplier": 1.0,
        "slot_multiplier": 1.0,
        "pool_multiplier": 1.0,
        "spot_rate_multiplier": 2.50,
        "air_rate_multiplier": 1.75,
        "sailing_cancelled": False,
    },
    "sailing_cancellation": {
        "name": "sailing_cancellation",
        "label": "Primary Sailing Cancellation",
        "description": "Primary sailing blanked on shock days (every 3rd day): primary slots cut by 75% and Action A + x_standby unavailable.",
        "demand_multiplier": 1.0,
        "peak_burst_multiplier": 1.0,
        "slot_multiplier": 1.0,
        "pool_multiplier": 1.0,
        "spot_rate_multiplier": 1.0,
        "air_rate_multiplier": 1.0,
        "sailing_cancelled": True,
        "cancellation_stride": 3,
    },
}


# =============================================================================
# Canonical Discrete CVaR95 Formula (Unified Optimizer & Empirical Reporting)
# =============================================================================


def compute_discrete_cvar95(losses: Sequence[float] | np.ndarray, beta: float = CVAR_BETA) -> float:
    """Exact Rockafellar-Uryasev discrete CVaR at confidence level `beta` (default 0.95).

    Solves the closed-form equivalent of:
        min_eta { eta + 1 / ((1 - beta) * N) * sum_i max(0, L_i - eta) }

    Using 1-indexed k = ceil(beta * N):
        CVaR_beta(L) = ((k - beta * N) * L_(k) + sum_{i=k+1}^N L_(i)) / ((1 - beta) * N)
    """
    if not (0.0 < beta < 1.0):
        raise ValueError(f"beta must be in (0, 1), got {beta}")
    arr = np.asarray(losses, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("losses must be a non-empty 1-D sequence")
    if not np.all(np.isfinite(arr)):
        raise ValueError("losses must contain only finite values")

    n = arr.size
    sorted_l = np.sort(arr)
    k = math.ceil(beta * n)  # 1-indexed in [1, n]
    tail_mass = (1.0 - beta) * n
    boundary_weight = k - beta * n
    cvar = (boundary_weight * float(sorted_l[k - 1]) + float(np.sum(sorted_l[k:]))) / tail_mass
    return float(cvar)


def compute_cvar95_lp(
    losses: Sequence[float] | np.ndarray, beta: float = CVAR_BETA
) -> tuple[float, float]:
    """Solve Rockafellar-Uryasev discrete CVaR LP directly via HiGHS (`linprog`).

    Returns `(cvar_value, optimal_var_eta)`. Used to cross-verify exact equivalence
    with `compute_discrete_cvar95`.
    """
    if not (0.0 < beta < 1.0):
        raise ValueError(f"beta must be in (0, 1), got {beta}")
    arr = np.asarray(losses, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("losses must be a non-empty 1-D sequence")

    n = arr.size
    # Variables: [eta, z_0, ..., z_{n-1}]
    c = np.zeros(1 + n, dtype=float)
    c[0] = 1.0
    c[1:] = 1.0 / ((1.0 - beta) * n)

    # Constraints: -eta - z_i <= -L_i  (i.e. z_i >= L_i - eta)
    rows = np.concatenate([np.arange(n), np.arange(n)])
    cols = np.concatenate([np.zeros(n, dtype=int), 1 + np.arange(n)])
    vals = np.full(2 * n, -1.0, dtype=float)
    a_ub = csc_matrix((vals, (rows, cols)), shape=(n, 1 + n))
    b_ub = -arr

    bounds = [(None, None)] + [(0.0, None)] * n
    res = linprog(c=c, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")
    if not res.success:
        raise RuntimeError(f"CVaR95 LP failed: {res.message}")
    return float(res.fun), float(res.x[0])


def compute_tail_risk_metrics(
    daily_costs: Sequence[float] | np.ndarray, beta: float = CVAR_BETA
) -> dict[str, float]:
    """Compute Mean, P95 (`linear` quantile), and exact discrete CVaR95."""
    arr = np.asarray(daily_costs, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("daily_costs must be a non-empty 1-D sequence")
    mean_val = float(np.mean(arr))
    p95_val = float(np.quantile(arr, beta, method="linear"))
    cvar_val = compute_discrete_cvar95(arr, beta=beta)
    # Guard against tiny floating-point rounding below P95
    if cvar_val + 1e-9 < p95_val:
        raise RuntimeError(f"CVaR95 ({cvar_val}) < P95 ({p95_val}) violated")
    cvar_val = max(cvar_val, p95_val)
    return {
        "mean_total_cost_usd": round(mean_val, 2),
        "p95_total_cost_usd": round(p95_val, 2),
        "cvar95_total_cost_usd": round(cvar_val, 2),
    }


# =============================================================================
# Reproducible S = 64 Scenario Ensemble & Two-Stage Rockafellar-Uryasev MILP
# =============================================================================


def _compute_reservation_cost(buffers: dict[str, float]) -> float:
    return round(
        sum(float(buffers.get(k, 0.0)) * RESERVATION_COSTS_USD[k] for k in BUFFER_KEYS),
        2,
    )


@lru_cache(maxsize=8)
def _build_scenario_ensemble_cached(
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    seed: int = DEFAULT_ENSEMBLE_SEED,
) -> tuple[dict[str, Any], ...]:
    """Construct reproducible S-scenario disruption ensemble grounded in P1 DataCo panel."""
    if n_scenarios < 20:
        raise ValueError(f"n_scenarios must be >= 20, got {n_scenarios}")

    by_day = load_enriched_test_orders_by_day()

    return tuple(build_scenarios_from_panel(by_day, n_scenarios, seed))


def build_scenarios_from_panel(
    by_day: dict[str, list[dict[str, Any]]], n_scenarios: int, seed: int,
) -> tuple[dict[str, Any], ...]:
    """Build an ensemble only from the explicitly supplied panel."""
    if n_scenarios < 20 or not by_day:
        raise ValueError("Need a nonempty panel and at least 20 scenarios")
    days = sorted(by_day)
    day_ranks: list[tuple[int, int, str]] = []
    heavy_days: list[int] = []
    for idx, d in enumerate(days):
        _, exc, _ = allocate_primary_day(by_day[d])
        day_ranks.append((len(exc), idx, d))
        if sum(1 for o in exc if o["cbm"] > 1.66) >= 5:
            heavy_days.append(idx)
    day_ranks.sort()

    rng = np.random.Generator(np.random.PCG64(seed))

    # Reserve 1 extreme surge tail slot (1/64 = 1.56%, inside the 5% CVaR95 tail) and populate
    # the remaining 63 scenarios via stratified PCG64 sampling across the 147 empirical days so
    # risk-neutral expected cost focuses on the empirical mean while CVaR95 policies hedge the tail.
    n_tail = 1
    n_nom = n_scenarios - n_tail

    scenarios: list[dict[str, Any]] = []
    for s_idx in range(n_scenarios):
        if s_idx < n_nom:
            reg = "nominal"
            lo = int(s_idx * len(days) / n_nom)
            hi = min(len(days), max(lo + 1, int((s_idx + 1) * len(days) / n_nom)))
            rank_pos = int(rng.integers(lo, hi))
            d_idx = day_ranks[rank_pos][1]
            d_mult, slot_mult, pool_mult, spot_mult, air_mult, canc = (
                1.0,
                1.0,
                1.0,
                1.0,
                1.0,
                False,
            )
        else:
            reg = "demand_surge_tail"
            d_idx = heavy_days[-1] if heavy_days else day_ranks[-1][1]
            d_mult, slot_mult, pool_mult, spot_mult, air_mult, canc = (
                2.20,
                0.50,
                0.50,
                2.50,
                1.75,
                False,
            )

        sc_orders = _apply_demand_multiplier(by_day[days[d_idx]], d_mult)
        eff_slots = {m: max(1, math.floor(c * slot_mult)) for m, c in PRIMARY_SLOT_CAPS.items()}
        eff_cbm = {m: round(c * slot_mult, 2) for m, c in PRIMARY_CBM_CAPS.items()}
        norm, exc, _ = allocate_primary_day(
            sc_orders,
            primary_slot_caps=eff_slots,
            primary_cbm_caps=eff_cbm,
            sailing_cancelled=canc,
        )

        base_buying = float(sum(o["buying_rate"] for o in norm))
        sm = [o for o in exc if o["cbm"] <= 1.66]
        lg = [o for o in exc if o["cbm"] > 1.66]

        def _class_stats(
            lst: list[dict[str, Any]],
            default_cbm: float,
            default_cw: float,
            is_canc: bool,
            q_cbm: float,
            q_sla: float,
        ) -> tuple[float, float, float, float, float, float, float]:
            if not lst:
                return default_cbm, default_cw, 150.0, 300.0, 15.0, 15.0, 4.0
            cbm = float(np.quantile([o["cbm"] for o in lst], q_cbm))
            cw = float(np.quantile([o["chargeable_weight_kg"] for o in lst], q_cbm))
            buy = float(np.quantile([o["buying_rate"] for o in lst], q_cbm))
            unful = float(
                np.mean(
                    [
                        o["selling_rate"] * UNFULFILLED_PENALTY_FACTOR[o["customer_priority"]]
                        for o in lst
                    ]
                )
            )
            sla_d = float(
                np.quantile(
                    [
                        _compute_sop03_sla_penalty(
                            o["selling_rate"], "P3_STANDARD", 10 if is_canc else 7
                        )
                        for o in lst
                    ],
                    q_sla,
                )
            )
            sla_a = float(
                np.quantile(
                    [
                        _compute_sop03_sla_penalty(o["selling_rate"], "P3_STANDARD", 3)
                        for o in lst
                    ],
                    q_sla,
                )
            )
            sla_b = float(
                np.quantile(
                    [
                        _compute_sop03_sla_penalty(o["selling_rate"], "P3_STANDARD", 1)
                        for o in lst
                    ],
                    q_sla,
                )
            )
            return cbm, cw, buy, unful, sla_d, sla_a, sla_b

        scenarios.append(
            {
                "scenario_idx": s_idx,
                "day": days[d_idx],
                "regime": reg,
                "demand_multiplier": d_mult,
                "slot_multiplier": slot_mult,
                "pool_multiplier": pool_mult,
                "spot_rate_multiplier": spot_mult,
                "air_rate_multiplier": air_mult,
                "cancelled": canc,
                "base_buying": round(base_buying, 2),
                "n_normal": len(norm),
                "n_small": len(sm),
                "n_large": len(lg),
                "sm": _class_stats(sm, 0.50, 140.0, canc, 0.15, 0.10),
                "lg": _class_stats(lg, 2.30, 620.0, canc, 0.30, 0.25),
            }
        )

    return tuple(scenarios)


def build_cvar_scenario_ensemble(
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    seed: int = DEFAULT_ENSEMBLE_SEED,
) -> list[dict[str, Any]]:
    """Return reproducible S-scenario ensemble summary list."""
    return [dict(s) for s in _build_scenario_ensemble_cached(n_scenarios=n_scenarios, seed=seed)]


def optimize_cvar_buffers(
    alpha: float = 0.50,
    *,
    beta: float = CVAR_BETA,
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    seed: int = DEFAULT_ENSEMBLE_SEED,
    upper_bounds: dict[str, float] | None = None,
    scenario_ensemble: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Solve the Two-Stage Rockafellar-Uryasev CVaR95 MILP via `scipy.optimize.milp` (HiGHS).

    Minimizes:
        c_res^T x + (1 - alpha) * mean_s(L_s(x))
                  + alpha * (eta + 1 / ((1 - beta) * S) * sum_s z_s)
    subject to:
        z_s >= L_s(x) - eta, z_s >= 0,
        Stage-2 P1 remediation recourse equations coupling x to capacity,
        locked-in 1.0x contract rates, sailing cancellation voiding of x_standby,
        remediation budget ($1,200/day), and Supervisor (8) / Manager (4) caps.
    """
    if not (0.0 <= alpha <= 1.0):
        raise ValueError(f"alpha must be in [0, 1], got {alpha}")
    if not (0.0 < beta < 1.0):
        raise ValueError(f"beta must be in (0, 1), got {beta}")

    t0 = time.perf_counter()
    scenarios = (tuple(scenario_ensemble) if scenario_ensemble is not None else
                 _build_scenario_ensemble_cached(n_scenarios=n_scenarios, seed=seed))
    if not scenarios:
        raise ValueError("Empty scenario ensemble")
    s_count = len(scenarios)

    ub_map = dict(BUFFER_UPPER_BOUNDS)
    if upper_bounds:
        ub_map.update(upper_bounds)

    c_res = np.array([RESERVATION_COSTS_USD[k] for k in BUFFER_KEYS], dtype=float)
    n_s1 = 6  # x_standby, x_alt, x_spot, x_air_slots, x_air_kg, eta
    stride = 15  # yAs, yAl, yBs, yBl, yCus, yCrs, yCul, yCrl, yDs, yDl, yFu, yFr, us, ul, z
    n_vars = n_s1 + s_count * stride

    c = np.zeros(n_vars, dtype=float)
    c[:5] = c_res
    c[5] = alpha

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:4] = 1  # discrete slot reservations; x_air_kg is continuous kg

    lb = np.zeros(n_vars, dtype=float)
    ub = np.full(n_vars, np.inf, dtype=float)
    ub[0] = float(ub_map["standby"])
    ub[1] = float(ub_map["alt"])
    ub[2] = float(ub_map["spot"])
    ub[3] = float(ub_map["air_slots"])
    ub[4] = float(ub_map["air_kg"])
    lb[5] = -np.inf  # eta is free

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    con_lb: list[float] = []
    con_ub: list[float] = []
    r = 0

    # Air kg reservation requires reserved air slots (<= 450 kg per reserved air slot)
    rows.extend([r, r])
    cols.extend([4, 3])
    vals.extend([1.0, -450.0])
    con_lb.append(-np.inf)
    con_ub.append(0.0)
    r += 1

    base_wait = float(DEFAULT_REMEDIATION_POOLS["wait_standby_slots"])
    base_alt = float(DEFAULT_REMEDIATION_POOLS["alt_carrier_slots"])
    base_spot = float(DEFAULT_REMEDIATION_POOLS["spot_slots"])
    base_next = float(DEFAULT_REMEDIATION_POOLS["next_sailing_slots"])
    base_air_slots = float(DEFAULT_REMEDIATION_POOLS["air_conversion_slots"])
    base_air_kg = float(DEFAULT_REMEDIATION_POOLS["air_conversion_kg_cap"])
    daily_budget = float(DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"])
    max_sup = float(APPROVAL_LIMITS["max_supervisor_approvals"])
    max_mgr = float(APPROVAL_LIMITS["max_manager_approvals"])

    scen_recourse_terms: list[tuple[int, float, list[tuple[int, float]]]] = []

    for s_idx, sc in enumerate(scenarios):
        off = n_s1 + s_idx * stride
        yAs, yAl, yBs, yBl, yCus, yCrs, yCul, yCrl, yDs, yDl, yFu, yFr, us, ul, z = range(
            off, off + stride
        )
        cbm_s, _cw_s, buy_s, unf_s, slad_s, slaa_s, slab_s = sc["sm"]
        cbm_l, cw_l, buy_l, unf_l, slad_l, slaa_l, slab_l = sc["lg"]
        pm = float(sc["pool_multiplier"])
        sm = float(sc["spot_rate_multiplier"])
        am = float(sc["air_rate_multiplier"])
        canc = bool(sc["cancelled"])

        cAs = 15.0 + 3.0 * cbm_s
        cAl = 15.0 + 3.0 * cbm_l
        cBs = 25.0 + 42.0 * cbm_s
        cBl = 25.0 + 42.0 * cbm_l
        cCs_r = 35.0 + 78.0 * cbm_s
        cCl_r = 35.0 + 78.0 * cbm_l
        cCs_u = cCs_r * sm
        cCl_u = cCl_r * sm
        cDs = 25.0 + 6.0 * cbm_s
        cDl = 25.0 + 6.0 * cbm_l
        cF_r = max(45.0, cw_l * 1.85 - buy_l * 0.45)
        cF_u = max(45.0, cw_l * 1.85 * am - buy_l * 0.45)

        ac_list: list[tuple[int, float]] = [
            (yAs, buy_s + cAs + slaa_s),
            (yAl, buy_l + cAl + slaa_l),
            (yBs, buy_s + cBs + slab_s),
            (yBl, buy_l + cBl + slab_l),
            (yCus, buy_s + cCs_u),
            (yCrs, buy_s + cCs_r),
            (yCul, buy_l + cCl_u),
            (yCrl, buy_l + cCl_r),
            (yDs, buy_s + cDs + slad_s),
            (yDl, buy_l + cDl + slad_l),
            (yFu, buy_l + cF_u),
            (yFr, buy_l + cF_r),
            (us, unf_s),
            (ul, unf_l),
        ]
        scen_recourse_terms.append((s_idx, float(sc["base_buying"]), ac_list))

        w_exp = (1.0 - alpha) / s_count
        for v_idx, rc in ac_list:
            c[v_idx] = w_exp * rc
        c[z] = alpha / ((1.0 - beta) * s_count)

        # Demand conservation: small & large exception queues
        for v_idx in (yAs, yBs, yCus, yCrs, yDs, us):
            rows.append(r)
            cols.append(v_idx)
            vals.append(1.0)
        con_lb.append(float(sc["n_small"]))
        con_ub.append(float(sc["n_small"]))
        r += 1

        for v_idx in (yAl, yBl, yCul, yCrl, yDl, yFu, yFr, ul):
            rows.append(r)
            cols.append(v_idx)
            vals.append(1.0)
        con_lb.append(float(sc["n_large"]))
        con_ub.append(float(sc["n_large"]))
        r += 1

        # Action A capacity (voided under sailing cancellation)
        rows.extend([r, r])
        cols.extend([yAs, yAl])
        vals.extend([1.0, 1.0])
        if not canc:
            rows.append(r)
            cols.append(0)
            vals.append(-1.0)
        con_lb.append(-np.inf)
        con_ub.append(0.0 if canc else float(round(base_wait * pm)))
        r += 1

        # Action B capacity (unreserved * pool_mult + protected x_alt)
        rows.extend([r, r, r])
        cols.extend([yBs, yBl, 1])
        vals.extend([1.0, 1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_alt * pm)))
        r += 1

        # Action C unreserved capacity
        rows.extend([r, r])
        cols.extend([yCus, yCul])
        vals.extend([1.0, 1.0])
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_spot * pm)))
        r += 1

        # Action C reserved capacity (1.0x locked contract rate)
        rows.extend([r, r, r])
        cols.extend([yCrs, yCrl, 2])
        vals.extend([1.0, 1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(0.0)
        r += 1

        # Action D capacity
        rows.extend([r, r])
        cols.extend([yDs, yDl])
        vals.extend([1.0, 1.0])
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_next * pm)))
        r += 1

        # Action F unreserved slots
        rows.append(r)
        cols.append(yFu)
        vals.append(1.0)
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_air_slots * pm)))
        r += 1

        # Action F reserved slots
        rows.extend([r, r])
        cols.extend([yFr, 3])
        vals.extend([1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(0.0)
        r += 1

        # Action F reserved kg
        rows.extend([r, r])
        cols.extend([yFr, 4])
        vals.extend([cw_l, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(0.0)
        r += 1

        # Action F unreserved kg
        rows.append(r)
        cols.append(yFu)
        vals.append(cw_l)
        con_lb.append(-np.inf)
        con_ub.append(base_air_kg * pm)
        r += 1

        # Daily remediation budget cap
        for v_idx, ec in (
            (yAs, cAs),
            (yAl, cAl),
            (yBs, cBs),
            (yBl, cBl),
            (yCus, cCs_u),
            (yCrs, cCs_r),
            (yCul, cCl_u),
            (yCrl, cCl_r),
            (yDs, cDs),
            (yDl, cDl),
            (yFu, cF_u),
            (yFr, cF_r),
        ):
            rows.append(r)
            cols.append(v_idx)
            vals.append(ec)
        con_lb.append(-np.inf)
        con_ub.append(daily_budget)
        r += 1

        # Supervisor & Manager approval caps (matching P1 $35/$150/>$150 thresholds)
        sup_vars = [yBs, yBl, yDl]
        mgr_vars = [yFu, yFr]
        if cAl > APPROVAL_LIMITS["auto_max_extra_cost_usd"]:
            sup_vars.append(yAl)
        for v_idx, cost_val in (
            (yCus, cCs_u),
            (yCrs, cCs_r),
            (yCul, cCl_u),
            (yCrl, cCl_r),
        ):
            if cost_val > APPROVAL_LIMITS["supervisor_max_extra_cost_usd"]:
                mgr_vars.append(v_idx)
            else:
                sup_vars.append(v_idx)

        for v_idx in sup_vars:
            rows.append(r)
            cols.append(v_idx)
            vals.append(1.0)
        con_lb.append(-np.inf)
        con_ub.append(max_sup)
        r += 1

        for v_idx in mgr_vars:
            rows.append(r)
            cols.append(v_idx)
            vals.append(1.0)
        con_lb.append(-np.inf)
        con_ub.append(max_mgr)
        r += 1

        # Rockafellar-Uryasev epigraph: L_s(x) - eta - z_s <= 0
        for v_idx, rc in ac_list:
            rows.append(r)
            cols.append(v_idx)
            vals.append(rc)
        rows.extend([r, r])
        cols.extend([5, z])
        vals.extend([-1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(-float(sc["base_buying"]))
        r += 1

    mat = csc_matrix((vals, (rows, cols)), shape=(r, n_vars))
    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(mat, con_lb, con_ub),
    )
    if not res.success:
        raise RuntimeError(f"Rockafellar-Uryasev CVaR MILP failed (alpha={alpha}): {res.message}")

    x_sol = res.x[:5]
    optimal_buffers = {
        "standby": round(float(x_sol[0])),
        "alt": round(float(x_sol[1])),
        "spot": round(float(x_sol[2])),
        "air_slots": round(float(x_sol[3])),
        "air_kg": round(float(x_sol[4]), 1),
    }
    res_cost_per_day = _compute_reservation_cost(optimal_buffers)

    stage2_losses = np.array(
        [
            base_buy + sum(rc * float(res.x[v_idx]) for v_idx, rc in ac_list)
            for _, base_buy, ac_list in scen_recourse_terms
        ],
        dtype=float,
    )
    expected_stage2 = float(np.mean(stage2_losses))
    cvar95_stage2_closed = compute_discrete_cvar95(stage2_losses, beta=beta)
    var95_eta = float(res.x[5])
    # Exact Rockafellar-Uryasev CVaR at solved z_s when alpha > 0, else closed form
    if alpha > 1e-9:
        z_vals = np.array(
            [float(res.x[n_s1 + s_idx * stride + (stride - 1)]) for s_idx in range(s_count)],
            dtype=float,
        )
        cvar95_ru = var95_eta + float(np.sum(z_vals)) / ((1.0 - beta) * s_count)
    else:
        cvar95_ru = cvar95_stage2_closed

    solver_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "alpha": float(alpha),
        "beta": float(beta),
        "n_scenarios": s_count,
        "seed": int(seed),
        "solver_name": "scipy.optimize.milp (HiGHS)",
        "solver_success": bool(res.success),
        "solver_status": int(res.status),
        "solver_message": str(res.message),
        "solver_ms": solver_ms,
        "optimal_buffers": optimal_buffers,
        "upfront_reservation_cost_per_day_usd": res_cost_per_day,
        "reservation_costs_usd": dict(RESERVATION_COSTS_USD),
        "buffer_upper_bounds": dict(ub_map),
        "objective_value_usd": round(float(res.fun), 2),
        "expected_stage2_cost_usd": round(expected_stage2, 2),
        "expected_total_cost_usd": round(res_cost_per_day + expected_stage2, 2),
        "stage2_var95_usd": round(var95_eta, 2),
        "stage2_cvar95_usd": round(cvar95_ru, 2),
        "stage2_cvar95_closed_form_usd": round(cvar95_stage2_closed, 2),
        "total_cvar95_closed_form_usd": round(res_cost_per_day + cvar95_stage2_closed, 2),
    }


# =============================================================================
# 147-Day Stress Evaluation Across All 5 Policies x All 5 Regimes
# =============================================================================


def _day_shock_kwargs(
    scenario_name: str,
    day_idx: int,
    *,
    severity: float = 1.0,
) -> dict[str, Any]:
    """Translate a named stress scenario + severity into per-day P1 `solve_day_remediation` kwargs."""
    if scenario_name not in STRESS_SCENARIOS:
        raise ValueError(f"Unknown stress scenario: {scenario_name!r}")
    if severity <= 0.0:
        raise ValueError(f"severity must be > 0, got {severity}")

    if scenario_name == "nominal":
        return {}

    if scenario_name == "demand_surge":
        base_surge = 1.0 + 0.56 * severity
        peak_surge = 1.0 + 1.20 * severity
        d_mult = peak_surge if (day_idx % 7 == 0) else base_surge
        return {"demand_multiplier": round(d_mult, 4)}

    if scenario_name == "slot_reduction":
        cut_frac = min(0.85, 0.50 * severity)
        mult = max(0.15, round(1.0 - cut_frac, 4))
        return {"capacity_overrides": {"slot_multiplier": mult, "pool_multiplier": mult}}

    if scenario_name == "freight_rate_spike":
        spot_mult = round(1.0 + 1.50 * severity, 4)
        air_mult = round(1.0 + 0.75 * severity, 4)
        return {"rate_multipliers": {"C": spot_mult, "F": air_mult}}

    # sailing_cancellation: primary sailing blanked on shock days (every 3rd day at severity=1.0,
    # scaling frequency smoothly with severity)
    stride = 3 if severity <= 1.1 else (2 if severity <= 1.75 else 1)
    if severity < 0.8:
        stride = 5
    return {"sailing_cancelled": (day_idx % stride == 0)}


def evaluate_policy_on_scenario(
    policy_name: str,
    scenario_name: str,
    *,
    prebooked_buffers: dict[str, float] | None = None,
    reservation_cost_usd: float | None = None,
    alpha: float | None = None,
    days_subset: list[str] | None = None,
    severity: float = 1.0,
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
    seed: int = DEFAULT_ENSEMBLE_SEED,
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    orders_by_day: dict[str, list[dict[str, Any]]] | None = None,
    shock_day_indices: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Evaluate one policy across the 147-day P1 horizon (or specified day subset) under a scenario."""
    if policy_name not in POLICY_NAMES:
        raise ValueError(f"Unknown policy: {policy_name!r}")
    if scenario_name not in STRESS_SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario_name!r}")

    by_day = orders_by_day if orders_by_day is not None else load_enriched_test_orders_by_day()
    all_days = sorted(by_day)

    if days_subset is None:
        eval_indices = list(range(len(all_days)))
    else:
        day_to_idx = {d: i for i, d in enumerate(all_days)}
        eval_indices = [day_to_idx[d] for d in days_subset]

    opt_diag: dict[str, Any] | None = None
    if policy_name == "baseline_no_remediation":
        policy_mode: Literal["optimal", "heuristic", "no_remediation"] = "no_remediation"
        buffers: dict[str, float] = {k: 0 for k in BUFFER_KEYS}
        res_cost_day = 0.0
    elif policy_name == "static_heuristic_remediation":
        policy_mode = "heuristic"
        buffers = {k: 0 for k in BUFFER_KEYS}
        res_cost_day = 0.0
    else:
        policy_mode = "optimal"
        if prebooked_buffers is None:
            if orders_by_day is not None:
                raise ValueError("Explicit evaluation panels require locked prebooked buffers")
            use_alpha = alpha if alpha is not None else POLICY_ALPHAS[policy_name]
            opt_diag = optimize_cvar_buffers(
                alpha=use_alpha,
                seed=seed,
                n_scenarios=n_scenarios,
            )
            buffers = dict(opt_diag["optimal_buffers"])
            res_cost_day = float(opt_diag["upfront_reservation_cost_per_day_usd"])
        else:
            buffers = {k: float(prebooked_buffers.get(k, 0.0)) for k in BUFFER_KEYS}
            res_cost_day = (
                float(reservation_cost_usd)
                if reservation_cost_usd is not None
                else _compute_reservation_cost(buffers)
            )

    daily_total_costs: list[float] = []
    tot_orders = 0
    tot_normal = 0
    tot_remediated = 0
    tot_unresolved = 0
    tot_selling = 0.0
    tot_buying = 0.0
    tot_rem_cost = 0.0
    tot_sla = 0.0
    tot_unful_pen = 0.0
    tot_res_cost = 0.0
    tot_base_gp = 0.0
    agg_actions = Counter({a: 0 for a in ACTION_CODES})

    for idx in eval_indices:
        d = all_days[idx]
        shock_idx = shock_day_indices[d] if shock_day_indices is not None else idx
        shock_kw = _day_shock_kwargs(scenario_name, shock_idx, severity=severity)
        res = solve_day_remediation(
            d,
            by_day[d],
            prebooked_buffers=buffers if any(v > 0 for v in buffers.values()) else None,
            reservation_cost_usd=res_cost_day,
            policy_mode=policy_mode,
            solver_backend=solver_backend,
            **shock_kw,
        )
        acc = res["accounting"]
        daily_total_costs.append(float(acc["total_cost_usd"]))
        tot_orders += int(acc["total_orders"])
        tot_normal += int(acc["normal_count"])
        tot_remediated += int(acc["remediated_count"])
        tot_unresolved += int(acc["unresolved_count"])
        tot_selling += float(acc["total_selling_revenue_usd"])
        tot_buying += float(acc["total_buying_cost_usd"])
        tot_rem_cost += float(acc["total_remediation_cost_usd"])
        tot_sla += float(acc["total_sla_penalty_usd"])
        tot_unful_pen += float(acc["total_unresolved_penalty_usd"])
        tot_res_cost += float(acc["reservation_cost_usd"])
        tot_base_gp += float(acc["baseline_gross_profit_usd"])
        agg_actions.update(res["action_counts"])

    risk = compute_tail_risk_metrics(daily_total_costs, beta=CVAR_BETA)
    total_cost_horizon = round(
        tot_buying + tot_rem_cost + tot_sla + tot_unful_pen + tot_res_cost,
        2,
    )
    tot_selling_r = round(tot_selling, 2)
    net_gp = round(tot_selling_r - total_cost_horizon, 2)
    base_gp_r = round(tot_base_gp, 2)
    base_gm_pct = round(base_gp_r / tot_selling_r * 100.0, 2) if tot_selling_r > 0 else 0.0
    net_gm_pct = round(net_gp / tot_selling_r * 100.0, 2) if tot_selling_r > 0 else 0.0
    gm_change_pct = round(net_gm_pct - base_gm_pct, 2)
    unful_ratio = round(tot_unresolved / tot_orders, 6) if tot_orders > 0 else 0.0

    return {
        "policy": policy_name,
        "policy_label": POLICY_LABELS[policy_name],
        "alpha": (
            float(alpha)
            if alpha is not None
            else POLICY_ALPHAS.get(policy_name)
        ),
        "scenario": scenario_name,
        "scenario_label": STRESS_SCENARIOS[scenario_name]["label"],
        "severity": float(severity),
        "days_evaluated": len(eval_indices),
        "skipped_days": 0,
        "prebooked_buffers": buffers,
        "upfront_reservation_cost_per_day_usd": round(res_cost_day, 2),
        # 5 Required Metrics
        "mean_total_cost_usd": risk["mean_total_cost_usd"],
        "p95_total_cost_usd": risk["p95_total_cost_usd"],
        "cvar95_total_cost_usd": risk["cvar95_total_cost_usd"],
        "unfulfilled_order_ratio": unful_ratio,
        "unfulfilled_order_pct": round(unful_ratio * 100.0, 2),
        "gross_margin_change_pct": gm_change_pct,
        # Supporting accounting details
        "net_gross_margin_pct": net_gm_pct,
        "baseline_gross_margin_pct": base_gm_pct,
        "net_gross_profit_usd": net_gp,
        "total_selling_revenue_usd": tot_selling_r,
        "total_cost_horizon_usd": total_cost_horizon,
        "total_cost_147d_usd": total_cost_horizon,
        "total_buying_cost_usd": round(tot_buying, 2),
        "total_remediation_cost_usd": round(tot_rem_cost, 2),
        "total_sla_penalty_usd": round(tot_sla, 2),
        "total_unresolved_penalty_usd": round(tot_unful_pen, 2),
        "total_reservation_cost_usd": round(tot_res_cost, 2),
        "total_orders": tot_orders,
        "normal_count": tot_normal,
        "remediated_count": tot_remediated,
        "unresolved_count": tot_unresolved,
        "action_counts": dict(agg_actions),
        "optimization_diagnostics": opt_diag,
    }


def run_cvar_stress_suite(
    *,
    seed: int = DEFAULT_ENSEMBLE_SEED,
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
) -> dict[str, Any]:
    """Run full 5-policy x 5-scenario 147-day CVaR95 optimization & stress suite."""
    t0 = time.perf_counter()

    # Step 1: Solve Two-Stage Rockafellar-Uryasev MILP for alpha in {0.0, 0.50, 0.85}
    cvar_optimization: dict[str, Any] = {}
    for pname, alpha_val in POLICY_ALPHAS.items():
        cvar_optimization[pname] = optimize_cvar_buffers(
            alpha=alpha_val,
            beta=CVAR_BETA,
            n_scenarios=n_scenarios,
            seed=seed,
        )

    # Verify monotonicity across alpha = 0.0 <= 0.50 <= 0.85
    fee_0 = cvar_optimization["risk_neutral_expected"]["upfront_reservation_cost_per_day_usd"]
    fee_50 = cvar_optimization["cvar95_balanced"]["upfront_reservation_cost_per_day_usd"]
    fee_85 = cvar_optimization["cvar95_conservative"]["upfront_reservation_cost_per_day_usd"]
    if not (fee_85 + 1e-6 >= fee_50 and fee_50 + 1e-6 >= fee_0):
        raise RuntimeError(
            f"Buffer reservation monotonicity violated: fee_0={fee_0}, fee_50={fee_50}, fee_85={fee_85}"
        )

    # Step 2: Evaluate all 5 policies x 5 scenarios across all 147 test days
    matrix: dict[str, dict[str, dict[str, Any]]] = {}
    rows: list[dict[str, Any]] = []
    for scenario_name in STRESS_SCENARIOS:
        scen_results: dict[str, dict[str, Any]] = {}
        for policy_name in POLICY_NAMES:
            if policy_name in cvar_optimization:
                opt = cvar_optimization[policy_name]
                res = evaluate_policy_on_scenario(
                    policy_name,
                    scenario_name,
                    prebooked_buffers=opt["optimal_buffers"],
                    reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"],
                    alpha=opt["alpha"],
                    solver_backend=solver_backend,
                    seed=seed,
                    n_scenarios=n_scenarios,
                )
            else:
                res = evaluate_policy_on_scenario(
                    policy_name,
                    scenario_name,
                    solver_backend=solver_backend,
                    seed=seed,
                    n_scenarios=n_scenarios,
                )
            # Strip nested opt_diag inside matrix cells to keep JSON compact
            res.pop("optimization_diagnostics", None)
            scen_results[policy_name] = res
            rows.append(res)
        matrix[scenario_name] = scen_results

    # Step 3: Scenario-level headline highlights (CVaR95 Conservative vs Baseline & Risk-Neutral)
    scenario_highlights: dict[str, Any] = {}
    for scenario_name, s_map in matrix.items():
        base = s_map["baseline_no_remediation"]
        heur = s_map["static_heuristic_remediation"]
        rn = s_map["risk_neutral_expected"]
        bal = s_map["cvar95_balanced"]
        cons = s_map["cvar95_conservative"]
        scenario_highlights[scenario_name] = {
            "conservative_vs_baseline_cvar95_savings_usd": round(
                base["cvar95_total_cost_usd"] - cons["cvar95_total_cost_usd"], 2
            ),
            "conservative_vs_heuristic_cvar95_savings_usd": round(
                heur["cvar95_total_cost_usd"] - cons["cvar95_total_cost_usd"], 2
            ),
            "conservative_vs_risk_neutral_cvar95_delta_usd": round(
                cons["cvar95_total_cost_usd"] - rn["cvar95_total_cost_usd"], 2
            ),
            "balanced_vs_risk_neutral_cvar95_delta_usd": round(
                bal["cvar95_total_cost_usd"] - rn["cvar95_total_cost_usd"], 2
            ),
            "conservative_unfulfilled_reduction_vs_baseline_pp": round(
                (base["unfulfilled_order_ratio"] - cons["unfulfilled_order_ratio"]) * 100.0, 2
            ),
            "conservative_unfulfilled_reduction_vs_risk_neutral_pp": round(
                (rn["unfulfilled_order_ratio"] - cons["unfulfilled_order_ratio"]) * 100.0, 2
            ),
        }

    elapsed_s = round(time.perf_counter() - t0, 2)
    ensemble = build_cvar_scenario_ensemble(n_scenarios=n_scenarios, seed=seed)
    regime_counts = dict(Counter(s["regime"] for s in ensemble))

    return {
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        "lane": LANE_NAME,
        "currency": "USD",
        "beta": CVAR_BETA,
        "days_evaluated": 147,
        "skipped_days": 0,
        "runtime_seconds": elapsed_s,
        "policies": [
            {
                "name": p,
                "label": POLICY_LABELS[p],
                "alpha": POLICY_ALPHAS.get(p),
            }
            for p in POLICY_NAMES
        ],
        "scenarios": list(STRESS_SCENARIOS.values()),
        "scenario_ensemble_summary": {
            "n_scenarios": n_scenarios,
            "seed": seed,
            "rng": "PCG64",
            "regime_counts": regime_counts,
        },
        "cvar_optimization": cvar_optimization,
        "matrix": matrix,
        "rows": rows,
        "scenario_highlights": scenario_highlights,
    }


def simulate_custom_stress(
    shock_type: Literal[
        "nominal",
        "demand_surge",
        "slot_reduction",
        "freight_rate_spike",
        "sailing_cancellation",
    ],
    severity: float = 1.0,
    cvar_alpha: float = 0.50,
    *,
    full_horizon: bool = False,
    seed: int = DEFAULT_ENSEMBLE_SEED,
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
) -> dict[str, Any]:
    """Interactive stress simulator for `POST /api/cvar-stress/simulate`.

    Runs in < 1-2 seconds by default using a deterministic 37-day stratified slice
    across the 147 interior test days (or all 147 days when `full_horizon=True`),
    optimizing Stage-1 buffers at `cvar_alpha` and comparing against
    `baseline_no_remediation` and `static_heuristic_remediation`.
    """
    if shock_type not in STRESS_SCENARIOS:
        raise ValueError(f"Unsupported shock_type: {shock_type!r}")
    if not (0.25 <= severity <= 3.0):
        raise ValueError(f"severity must be in [0.25, 3.0], got {severity}")
    if not (0.0 <= cvar_alpha <= 1.0):
        raise ValueError(f"cvar_alpha must be in [0.0, 1.0], got {cvar_alpha}")

    t0 = time.perf_counter()
    all_days = get_test_interior_days()
    days_subset = None if full_horizon else all_days[::4]  # 37 evenly stratified days (includes Sep tails)

    opt = optimize_cvar_buffers(
        alpha=cvar_alpha,
        beta=CVAR_BETA,
        n_scenarios=n_scenarios,
        seed=seed,
    )

    custom_label_policy = "cvar95_balanced" if 0.25 <= cvar_alpha <= 0.70 else (
        "risk_neutral_expected" if cvar_alpha < 0.25 else "cvar95_conservative"
    )

    cvar_res = evaluate_policy_on_scenario(
        custom_label_policy,
        shock_type,
        prebooked_buffers=opt["optimal_buffers"],
        reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"],
        alpha=cvar_alpha,
        days_subset=days_subset,
        severity=severity,
        solver_backend="cp_sat",
    )
    cvar_res["policy"] = "custom_cvar_policy"
    cvar_res["policy_label"] = f"CVaR95 Policy (α = {cvar_alpha:.2f})"
    cvar_res.pop("optimization_diagnostics", None)

    baseline_res = evaluate_policy_on_scenario(
        "baseline_no_remediation",
        shock_type,
        days_subset=days_subset,
        severity=severity,
        solver_backend="cp_sat",
    )
    baseline_res.pop("optimization_diagnostics", None)

    heuristic_res = evaluate_policy_on_scenario(
        "static_heuristic_remediation",
        shock_type,
        days_subset=days_subset,
        severity=severity,
        solver_backend="cp_sat",
    )
    heuristic_res.pop("optimization_diagnostics", None)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        "shock_type": shock_type,
        "scenario_label": STRESS_SCENARIOS[shock_type]["label"],
        "severity": float(severity),
        "cvar_alpha": float(cvar_alpha),
        "beta": CVAR_BETA,
        "horizon_mode": "full_147d" if full_horizon else "stratified_37d_interactive",
        "days_evaluated": len(all_days) if full_horizon else len(days_subset or []),
        "elapsed_ms": elapsed_ms,
        "optimal_buffers": opt["optimal_buffers"],
        "upfront_reservation_cost_per_day_usd": opt["upfront_reservation_cost_per_day_usd"],
        "solver_diagnostics": {
            "solver_name": opt["solver_name"],
            "solver_success": opt["solver_success"],
            "solver_ms": opt["solver_ms"],
            "objective_value_usd": opt["objective_value_usd"],
        },
        "custom_cvar_policy": cvar_res,
        "baseline_no_remediation": baseline_res,
        "static_heuristic_remediation": heuristic_res,
        "comparison": [baseline_res, heuristic_res, cvar_res],
    }
