"""ChainCopilot V2.6 Research Line A — Training-Phase Tail Sailing-Cancellation Prior
+ Strict HiGHS MIP Tolerance Controlled Experiment.

Retrospective public DataCo reanalysis anchored at common baseline `05782e8`.
Follows the exact Train / Validation / Test temporal split, 7-day label maturity
gap, seeds, base 64-scenario training ensemble, and cost definitions established
in V2.4/V2.5 (`src/reasoning/cvar_isolation.py` and `cvar_weight_diagnostic.py`)
without modifying any frozen baseline files or peeking at `test.csv` prior to
policy locking.

Key additions:
1. Strict HiGHS tolerance support (`mip_rel_gap=0.0` / `1e-9`) in the Two-Stage
   Rockafellar-Uryasev CVaR95 MILP, eliminating the `ub_standby=100` default
   `mip_rel_gap=1e-4` suboptimal solution (`standby=43` at `alpha=0.50` instead
   of global optimum `42`, plus `46` vs `45` at `alpha=0.0` under `$1,300` budget).
2. Training-phase parameterized sailing-cancellation tail prior
   (`p_cancel in {0.0, 0.02, 0.05, 0.10, 0.15}`): models primary sailing
   cancellation as an independent Bernoulli(`p_cancel`) tail event on top of the
   64 base training scenarios (`(1 - p_cancel)/64` non-cancelled + `p_cancel/64`
   cancelled training counterparts), evaluated via exact probability-weighted
   Rockafellar-Uryasev CVaR95 without ever reading `test.csv`.
3. Paired 147-day x 5-stress-scenario isolated evaluation across two capacity/
   budget regime classes:
   - Regime 1 (current constraints): `ub_standby=24, daily_budget=$1,200`
   - Regime 2A (relaxed standby UB): `ub_standby=100, daily_budget=$1,200`
   - Regime 2B (relaxed standby UB + diagnostic critical budget):
     `ub_standby=100, daily_budget=$1,300`
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

from src.reasoning.cvar_isolation import (
    ALPHAS,
    CRITERION,
    SEEDS,
    check_separation,
    fit_rates,
    interior,
    panel,
    read_split,
    split_summary,
    stress_draws,
)
from src.reasoning.cvar_stress import (
    BUFFER_KEYS,
    BUFFER_UPPER_BOUNDS,
    CVAR_BETA,
    POLICY_ALPHAS,
    POLICY_LABELS,
    RESERVATION_COSTS_USD,
    STRESS_SCENARIOS,
    _compute_reservation_cost,
    _day_shock_kwargs,
    build_scenarios_from_panel,
    compute_tail_risk_metrics,
)
from src.reasoning.remediation import (
    ACTION_CODES,
    APPROVAL_LIMITS,
    DEFAULT_REMEDIATION_POOLS,
    IS_SAMPLE_BUSINESS_PARAMETERS,
    PARAMETER_SOURCE,
    PRIMARY_CBM_CAPS,
    PRIMARY_SLOT_CAPS,
    UNFULFILLED_PENALTY_FACTOR,
    _apply_demand_multiplier,
    _compute_sop03_sla_penalty,
    allocate_primary_day,
    solve_day_remediation,
)

BASE_COMMIT = "05782e8"
P_CANCEL_GRID: tuple[float, ...] = (0.0, 0.02, 0.05, 0.10, 0.15)
STRICT_MIP_REL_GAP = 0.0
ALT_STRICT_MIP_REL_GAP = 1e-9
TOLERANCE_BENCHMARK_ALPHAS: tuple[float, ...] = (0.0, 0.25, 0.50, 0.57, 0.58, 0.85, 1.0)

ISOLATION_REFERENCE_ENSEMBLE_SHA256 = (
    "d7213de4ba269dc8e19ed3066710bb3c7ab9caa88ec85da06b91c2ddb6c5c01b"
)
LEGACY_FROZEN_CVAR_STRESS_SHA256 = (
    "f8974e8e67068afeab3352dfebc88c1fe5b5281cdf0abf33521f2af8ab6591f3"
)

POLICY_BY_ALPHA: dict[float, str] = {
    0.0: "risk_neutral_expected",
    0.5: "cvar95_balanced",
    0.85: "cvar95_conservative",
}

REGIMES: dict[str, dict[str, Any]] = {
    "regime_1_current": {
        "name": "regime_1_current",
        "regime_class": "regime_1",
        "label": "Regime 1: Current Constraints (ub_standby=24, daily_budget=$1,200)",
        "ub_standby": 24.0,
        "daily_budget_usd": 1200.0,
    },
    "regime_2a_relaxed_ub": {
        "name": "regime_2a_relaxed_ub",
        "regime_class": "regime_2",
        "label": "Regime 2A: Relaxed Standby UB (ub_standby=100, daily_budget=$1,200)",
        "ub_standby": 100.0,
        "daily_budget_usd": 1200.0,
    },
    "regime_2b_relaxed_ub_budget": {
        "name": "regime_2b_relaxed_ub_budget",
        "regime_class": "regime_2",
        "label": "Regime 2B: Relaxed Standby UB + Critical Budget (ub_standby=100, daily_budget=$1,300)",
        "ub_standby": 100.0,
        "daily_budget_usd": 1300.0,
    },
}


# =============================================================================
# Weighted Discrete CVaR (Exact Rockafellar-Uryasev Closed Form)
# =============================================================================


def compute_weighted_discrete_cvar(
    losses: Sequence[float] | np.ndarray,
    weights: Sequence[float] | np.ndarray | None = None,
    *,
    beta: float = CVAR_BETA,
) -> float:
    """Exact Rockafellar-Uryasev discrete CVaR_beta for arbitrary probability weights.

    Computes the closed-form solution of:
        min_eta { eta + 1 / (1 - beta) * sum_s w_s * max(0, L_s - eta) }
    where w_s >= 0 and sum_s w_s = 1.
    """
    if not (0.0 < beta < 1.0):
        raise ValueError(f"beta must be in (0, 1), got {beta}")
    loss_arr = np.asarray(losses, dtype=float)
    if loss_arr.ndim != 1 or loss_arr.size == 0:
        raise ValueError("losses must be a non-empty 1-D sequence")
    if not np.all(np.isfinite(loss_arr)):
        raise ValueError("losses must contain only finite values")

    if weights is None:
        w_arr = np.full(loss_arr.size, 1.0 / loss_arr.size, dtype=float)
    else:
        w_arr = np.asarray(weights, dtype=float)
        if w_arr.shape != loss_arr.shape:
            raise ValueError("weights must match losses shape")
        if not np.all(np.isfinite(w_arr)) or np.any(w_arr < 0.0):
            raise ValueError("weights must be finite and non-negative")
        total_w = float(np.sum(w_arr))
        if abs(total_w - 1.0) > 1e-9:
            raise ValueError(f"weights must sum to 1.0, got {total_w}")

    order = np.argsort(loss_arr, kind="mergesort")
    sorted_l = loss_arr[order]
    sorted_w = w_arr[order]

    cum_w = 0.0
    tail_weighted_sum = 0.0
    for val, w in zip(sorted_l, sorted_w, strict=True):
        if w <= 0.0:
            continue
        prev_cum = cum_w
        cum_w += float(w)
        if cum_w <= beta:
            continue
        tail_part = cum_w - max(prev_cum, beta)
        tail_weighted_sum += tail_part * float(val)

    return float(tail_weighted_sum / (1.0 - beta))


def ensemble_sha256(ensemble: Sequence[dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(list(ensemble), sort_keys=True).encode()).hexdigest()


# =============================================================================
# Training-Phase Tail Sailing-Cancellation Prior Construction (Zero Test Peeking)
# =============================================================================


def _class_stats_for_scenario(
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


def build_cancelled_scenario_from_panel(
    train_panel: Mapping[str, list[dict[str, Any]]],
    base_scenario: Mapping[str, Any],
    scenario_idx: int,
) -> dict[str, Any]:
    """Construct the `sailing_cancelled=True` counterpart of a training scenario.

    Uses only the supplied training panel and exact P1 domain rules:
    - primary slot & CBM caps cut by 75% inside `allocate_primary_day(..., sailing_cancelled=True)`
    - Action A + `x_standby` voided in Stage-2 MILP
    - Action D delay increases from 7 to 10 days (`sla_d`)
    """
    day = str(base_scenario["day"])
    if day not in train_panel:
        raise ValueError(f"Scenario day {day!r} not found in supplied training panel")

    d_mult = float(base_scenario["demand_multiplier"])
    slot_mult = float(base_scenario["slot_multiplier"])
    pool_mult = float(base_scenario["pool_multiplier"])
    spot_mult = float(base_scenario["spot_rate_multiplier"])
    air_mult = float(base_scenario["air_rate_multiplier"])

    sc_orders = _apply_demand_multiplier(train_panel[day], d_mult)
    eff_slots = {m: max(1, math.floor(c * slot_mult)) for m, c in PRIMARY_SLOT_CAPS.items()}
    eff_cbm = {m: round(c * slot_mult, 2) for m, c in PRIMARY_CBM_CAPS.items()}
    norm, exc, _ = allocate_primary_day(
        sc_orders,
        primary_slot_caps=eff_slots,
        primary_cbm_caps=eff_cbm,
        sailing_cancelled=True,
    )

    base_buying = float(sum(o["buying_rate"] for o in norm))
    sm = [o for o in exc if o["cbm"] <= 1.66]
    lg = [o for o in exc if o["cbm"] > 1.66]
    return {
        "scenario_idx": int(scenario_idx),
        "day": day,
        "regime": f"{base_scenario['regime']}_sailing_cancelled_prior",
        "demand_multiplier": d_mult,
        "slot_multiplier": slot_mult,
        "pool_multiplier": pool_mult,
        "spot_rate_multiplier": spot_mult,
        "air_rate_multiplier": air_mult,
        "cancelled": True,
        "base_buying": round(base_buying, 2),
        "n_normal": len(norm),
        "n_small": len(sm),
        "n_large": len(lg),
        "sm": _class_stats_for_scenario(sm, 0.50, 140.0, True, 0.15, 0.10),
        "lg": _class_stats_for_scenario(lg, 2.30, 620.0, True, 0.30, 0.25),
    }


def build_tail_prior_ensemble(
    train_panel: Mapping[str, list[dict[str, Any]]],
    base_ensemble: Sequence[dict[str, Any]],
    p_cancel: float,
    *,
    cached_cancelled_branch: Sequence[dict[str, Any]] | None = None,
) -> tuple[tuple[dict[str, Any], ...], tuple[float, ...]]:
    """Inject an explicit training-phase Bernoulli(`p_cancel`) sailing-cancellation prior.

    - When `p_cancel == 0.0`: returns the exact 64 base training scenarios with
      uniform probability `1/S` (bit-for-bit parity with V2.5 `cvar_isolation`).
    - When `0 < p_cancel < 1`: forms the exact 2-branch independent mixture
      `(s, c) in {0..S-1} x {False, True}` with probabilities:
        - `P(s, c=False) = (1 - p_cancel) / S`
        - `P(s, c=True)  = p_cancel / S`
      preserving the full empirical training distribution without cherry-picking
      individual days or peeking at test cancellation cadence.
    """
    if not (0.0 <= p_cancel < 1.0):
        raise ValueError(f"p_cancel must be in [0, 1), got {p_cancel}")
    if not base_ensemble:
        raise ValueError("base_ensemble must be non-empty")

    s_base = len(base_ensemble)
    if p_cancel == 0.0:
        return tuple(dict(s) for s in base_ensemble), tuple(1.0 / s_base for _ in range(s_base))

    if cached_cancelled_branch is not None:
        if len(cached_cancelled_branch) != s_base:
            raise ValueError("cached_cancelled_branch length must match base_ensemble")
        cancelled_branch = [dict(s) for s in cached_cancelled_branch]
    else:
        cancelled_branch = [
            build_cancelled_scenario_from_panel(train_panel, sc, s_base + idx)
            for idx, sc in enumerate(base_ensemble)
        ]

    combined = tuple([dict(s) for s in base_ensemble] + cancelled_branch)
    weights = tuple(
        [(1.0 - p_cancel) / s_base] * s_base + [p_cancel / s_base] * s_base
    )
    return combined, weights


# =============================================================================
# Strict-Tolerance Probability-Weighted Two-Stage CVaR95 MILP
# =============================================================================


def _scenario_action_costs(sc: Mapping[str, Any]) -> dict[str, float]:
    cbm_s, _cw_s, buy_s, unf_s, slad_s, slaa_s, slab_s = sc["sm"]
    cbm_l, cw_l, buy_l, unf_l, slad_l, slaa_l, slab_l = sc["lg"]
    sm = float(sc["spot_rate_multiplier"])
    am = float(sc["air_rate_multiplier"])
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
    return {
        "cbm_s": cbm_s,
        "cbm_l": cbm_l,
        "cw_l": cw_l,
        "buy_s": buy_s,
        "buy_l": buy_l,
        "unf_s": unf_s,
        "unf_l": unf_l,
        "slad_s": slad_s,
        "slaa_s": slaa_s,
        "slab_s": slab_s,
        "slad_l": slad_l,
        "slaa_l": slaa_l,
        "slab_l": slab_l,
        "cAs": cAs,
        "cAl": cAl,
        "cBs": cBs,
        "cBl": cBl,
        "cCs_r": cCs_r,
        "cCl_r": cCl_r,
        "cCs_u": cCs_u,
        "cCl_u": cCl_u,
        "cDs": cDs,
        "cDl": cDl,
        "cF_r": cF_r,
        "cF_u": cF_u,
    }


def solve_tail_cvar_milp(
    scenarios: Sequence[dict[str, Any]],
    alpha: float,
    *,
    scenario_weights: Sequence[float] | None = None,
    beta: float = CVAR_BETA,
    upper_bounds: dict[str, float] | None = None,
    daily_budget_usd: float | None = None,
    mip_rel_gap: float | None = STRICT_MIP_REL_GAP,
    seed: int = SEEDS["optimization"],
) -> dict[str, Any]:
    """Solve the weighted Two-Stage Rockafellar-Uryasev CVaR95 MILP with explicit HiGHS tolerance.

    When `mip_rel_gap` is `None`, delegates to HiGHS default (`1e-4`), allowing
    direct head-to-head comparison against strict `mip_rel_gap=0.0` or `1e-9`.
    """
    if not (0.0 <= alpha <= 1.0):
        raise ValueError(f"alpha must be in [0, 1], got {alpha}")
    if not (0.0 < beta < 1.0):
        raise ValueError(f"beta must be in (0, 1), got {beta}")
    if not scenarios:
        raise ValueError("Empty scenario ensemble")
    if mip_rel_gap is not None and mip_rel_gap < 0.0:
        raise ValueError(f"mip_rel_gap must be >= 0, got {mip_rel_gap}")

    t0 = time.perf_counter()
    s_count = len(scenarios)
    if scenario_weights is None:
        w = np.full(s_count, 1.0 / s_count, dtype=float)
    else:
        w = np.asarray(scenario_weights, dtype=float)
        if w.shape != (s_count,):
            raise ValueError("scenario_weights length must match scenarios")
        if np.any(w < 0.0) or abs(float(np.sum(w)) - 1.0) > 1e-9:
            raise ValueError("scenario_weights must be non-negative and sum to 1.0")

    ub_map = dict(BUFFER_UPPER_BOUNDS)
    if upper_bounds:
        ub_map.update(upper_bounds)

    c_res = np.array([RESERVATION_COSTS_USD[k] for k in BUFFER_KEYS], dtype=float)
    n_s1 = 6
    stride = 15
    n_vars = n_s1 + s_count * stride

    c = np.zeros(n_vars, dtype=float)
    c[:5] = c_res
    c[5] = alpha

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:4] = 1

    lb = np.zeros(n_vars, dtype=float)
    ub = np.full(n_vars, np.inf, dtype=float)
    for idx, key in enumerate(BUFFER_KEYS):
        ub[idx] = float(ub_map[key])
    lb[5] = -np.inf

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    con_lb: list[float] = []
    con_ub: list[float] = []
    r = 0

    # x_air_kg <= 450 * x_air_slots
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
    daily_budget = (
        float(DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"])
        if daily_budget_usd is None
        else float(daily_budget_usd)
    )
    max_sup = float(APPROVAL_LIMITS["max_supervisor_approvals"])
    max_mgr = float(APPROVAL_LIMITS["max_manager_approvals"])

    scen_recourse_terms: list[tuple[int, float, list[tuple[int, float]]]] = []
    z_indices: list[int] = []

    for s_idx, sc in enumerate(scenarios):
        off = n_s1 + s_idx * stride
        yAs, yAl, yBs, yBl, yCus, yCrs, yCul, yCrl, yDs, yDl, yFu, yFr, us, ul, z = range(
            off, off + stride
        )
        z_indices.append(z)
        k = _scenario_action_costs(sc)
        pm = float(sc["pool_multiplier"])
        canc = bool(sc["cancelled"])
        ws = float(w[s_idx])

        ac_list: list[tuple[int, float]] = [
            (yAs, k["buy_s"] + k["cAs"] + k["slaa_s"]),
            (yAl, k["buy_l"] + k["cAl"] + k["slaa_l"]),
            (yBs, k["buy_s"] + k["cBs"] + k["slab_s"]),
            (yBl, k["buy_l"] + k["cBl"] + k["slab_l"]),
            (yCus, k["buy_s"] + k["cCs_u"]),
            (yCrs, k["buy_s"] + k["cCs_r"]),
            (yCul, k["buy_l"] + k["cCl_u"]),
            (yCrl, k["buy_l"] + k["cCl_r"]),
            (yDs, k["buy_s"] + k["cDs"] + k["slad_s"]),
            (yDl, k["buy_l"] + k["cDl"] + k["slad_l"]),
            (yFu, k["buy_l"] + k["cF_u"]),
            (yFr, k["buy_l"] + k["cF_r"]),
            (us, k["unf_s"]),
            (ul, k["unf_l"]),
        ]
        scen_recourse_terms.append((s_idx, float(sc["base_buying"]), ac_list))

        w_exp = (1.0 - alpha) * ws
        for v_idx, rc in ac_list:
            c[v_idx] = w_exp * rc
        c[z] = alpha * ws / (1.0 - beta)

        # Demand conservation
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

        # Action B capacity
        rows.extend([r, r, r])
        cols.extend([yBs, yBl, 1])
        vals.extend([1.0, 1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_alt * pm)))
        r += 1

        # Action C unreserved & reserved
        rows.extend([r, r])
        cols.extend([yCus, yCul])
        vals.extend([1.0, 1.0])
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_spot * pm)))
        r += 1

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

        # Action F unreserved & reserved slots and kg
        rows.append(r)
        cols.append(yFu)
        vals.append(1.0)
        con_lb.append(-np.inf)
        con_ub.append(float(round(base_air_slots * pm)))
        r += 1

        rows.extend([r, r])
        cols.extend([yFr, 3])
        vals.extend([1.0, -1.0])
        con_lb.append(-np.inf)
        con_ub.append(0.0)
        r += 1

        rows.extend([r, r])
        cols.extend([yFr, 4])
        vals.extend([k["cw_l"], -1.0])
        con_lb.append(-np.inf)
        con_ub.append(0.0)
        r += 1

        rows.append(r)
        cols.append(yFu)
        vals.append(k["cw_l"])
        con_lb.append(-np.inf)
        con_ub.append(base_air_kg * pm)
        r += 1

        # Daily remediation budget cap
        for v_idx, ec in (
            (yAs, k["cAs"]),
            (yAl, k["cAl"]),
            (yBs, k["cBs"]),
            (yBl, k["cBl"]),
            (yCus, k["cCs_u"]),
            (yCrs, k["cCs_r"]),
            (yCul, k["cCl_u"]),
            (yCrl, k["cCl_r"]),
            (yDs, k["cDs"]),
            (yDl, k["cDl"]),
            (yFu, k["cF_u"]),
            (yFr, k["cF_r"]),
        ):
            rows.append(r)
            cols.append(v_idx)
            vals.append(ec)
        con_lb.append(-np.inf)
        con_ub.append(daily_budget)
        r += 1

        # Supervisor & Manager approval caps
        sup_vars = [yBs, yBl, yDl]
        mgr_vars = [yFu, yFr]
        if k["cAl"] > APPROVAL_LIMITS["auto_max_extra_cost_usd"]:
            sup_vars.append(yAl)
        for v_idx, cost_val in (
            (yCus, k["cCs_u"]),
            (yCrs, k["cCs_r"]),
            (yCul, k["cCl_u"]),
            (yCrl, k["cCl_r"]),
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
    options = {"mip_rel_gap": float(mip_rel_gap)} if mip_rel_gap is not None else None
    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(mat, con_lb, con_ub),
        options=options,
    )
    if not res.success:
        raise RuntimeError(
            f"Tail CVaR MILP failed (alpha={alpha}, mip_rel_gap={mip_rel_gap}): {res.message}"
        )

    x_sol = [float(v) for v in res.x[:5]]
    optimal_buffers = {
        "standby": round(x_sol[0]),
        "alt": round(x_sol[1]),
        "spot": round(x_sol[2]),
        "air_slots": round(x_sol[3]),
        "air_kg": round(x_sol[4], 1),
    }
    res_cost_per_day = _compute_reservation_cost(optimal_buffers)
    stage2_losses = np.array(
        [
            base_buy + sum(rc * float(res.x[v_idx]) for v_idx, rc in ac_list)
            for _, base_buy, ac_list in scen_recourse_terms
        ],
        dtype=float,
    )
    weighted_base_buying = float(
        np.sum(w * np.array([float(sc["base_buying"]) for sc in scenarios], dtype=float))
    )
    omitted_constant = (1.0 - alpha) * weighted_base_buying
    expected_stage2 = float(np.sum(w * stage2_losses))
    cvar95_closed = compute_weighted_discrete_cvar(stage2_losses, w, beta=beta)
    var95_eta = float(res.x[5])
    if alpha > 1e-9:
        z_vals = np.array([float(res.x[z_idx]) for z_idx in z_indices], dtype=float)
        cvar95_ru = var95_eta + float(np.sum(w * z_vals)) / (1.0 - beta)
    else:
        cvar95_ru = cvar95_closed

    full_obj = res_cost_per_day + (1.0 - alpha) * expected_stage2 + alpha * cvar95_closed
    shifted_milp_obj = float(res.fun) + omitted_constant
    max_int_dev = max(abs(x_sol[i] - round(x_sol[i])) for i in range(4))
    solver_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "alpha": float(alpha),
        "beta": float(beta),
        "n_scenarios": s_count,
        "cancelled_weight_sum": round(
            float(sum(ws for sc, ws in zip(scenarios, w, strict=True) if bool(sc["cancelled"]))),
            6,
        ),
        "seed": int(seed),
        "solver_name": "scipy.optimize.milp (HiGHS)",
        "mip_rel_gap_option": None if mip_rel_gap is None else float(mip_rel_gap),
        "mip_gap_reported": (
            None if getattr(res, "mip_gap", None) is None else float(res.mip_gap)
        ),
        "mip_dual_bound": (
            None
            if getattr(res, "mip_dual_bound", None) is None
            else round(float(res.mip_dual_bound), 4)
        ),
        "solver_success": bool(res.success),
        "solver_status": int(res.status),
        "solver_message": str(res.message),
        "solver_ms": solver_ms,
        "optimal_buffers": optimal_buffers,
        "max_integer_deviation": round(max_int_dev, 9),
        "upfront_reservation_cost_per_day_usd": res_cost_per_day,
        "daily_budget_usd": daily_budget,
        "buffer_upper_bounds": dict(ub_map),
        "objective_value_usd": round(float(res.fun), 4),
        "omitted_base_buying_constant_usd": round(omitted_constant, 4),
        "full_objective_value_usd": round(full_obj, 4),
        "formula_identity_residual_usd": round(abs(shifted_milp_obj - full_obj), 8),
        "expected_stage2_cost_usd": round(expected_stage2, 4),
        "expected_total_cost_usd": round(res_cost_per_day + expected_stage2, 4),
        "stage2_var95_usd": round(var95_eta, 4),
        "stage2_cvar95_usd": round(cvar95_ru, 4),
        "stage2_cvar95_closed_form_usd": round(cvar95_closed, 4),
        "cvar_ru_vs_closed_diff_usd": round(abs(cvar95_ru - cvar95_closed), 8),
        "total_cvar95_closed_form_usd": round(res_cost_per_day + cvar95_closed, 4),
    }


# =============================================================================
# HiGHS Tolerance Benchmark (Default 1e-4 vs Strict 0.0 and 1e-9)
# =============================================================================


def run_solver_tolerance_benchmark(
    base_ensemble: Sequence[dict[str, Any]],
    train_panel: Mapping[str, list[dict[str, Any]]],
    *,
    p_cancel_grid: Sequence[float] = P_CANCEL_GRID,
    regimes: Mapping[str, Mapping[str, Any]] = REGIMES,
    cached_cancelled_branch: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Benchmark default HiGHS (`mip_rel_gap=1e-4`) vs strict (`0.0` and `1e-9`)."""
    # Part A: Exact reproduction of V2.5 ub_standby=100, budget=$1,200, p_cancel=0.0 sweep
    ub100_rows: list[dict[str, Any]] = []
    for alpha in TOLERANCE_BENCHMARK_ALPHAS:
        s_def = solve_tail_cvar_milp(
            base_ensemble,
            alpha,
            upper_bounds={"standby": 100.0},
            daily_budget_usd=1200.0,
            mip_rel_gap=None,
        )
        s_zero = solve_tail_cvar_milp(
            base_ensemble,
            alpha,
            upper_bounds={"standby": 100.0},
            daily_budget_usd=1200.0,
            mip_rel_gap=STRICT_MIP_REL_GAP,
        )
        s_1e9 = solve_tail_cvar_milp(
            base_ensemble,
            alpha,
            upper_bounds={"standby": 100.0},
            daily_budget_usd=1200.0,
            mip_rel_gap=ALT_STRICT_MIP_REL_GAP,
        )
        ub100_rows.append(
            {
                "alpha": float(alpha),
                "default_buffers": s_def["optimal_buffers"],
                "default_full_objective_usd": s_def["full_objective_value_usd"],
                "default_solver_ms": s_def["solver_ms"],
                "default_mip_gap_reported": s_def["mip_gap_reported"],
                "strict_0_buffers": s_zero["optimal_buffers"],
                "strict_0_full_objective_usd": s_zero["full_objective_value_usd"],
                "strict_0_solver_ms": s_zero["solver_ms"],
                "strict_0_mip_gap_reported": s_zero["mip_gap_reported"],
                "strict_1e9_buffers": s_1e9["optimal_buffers"],
                "strict_1e9_full_objective_usd": s_1e9["full_objective_value_usd"],
                "strict_1e9_solver_ms": s_1e9["solver_ms"],
                "default_vs_strict_0_suboptimality_usd": round(
                    s_def["full_objective_value_usd"] - s_zero["full_objective_value_usd"], 4
                ),
                "strict_1e9_matches_strict_0": (
                    s_1e9["optimal_buffers"] == s_zero["optimal_buffers"]
                    and abs(
                        s_1e9["full_objective_value_usd"] - s_zero["full_objective_value_usd"]
                    )
                    < 1e-3
                ),
                "default_was_suboptimal": s_def["optimal_buffers"] != s_zero["optimal_buffers"],
            }
        )

    # Part B: Full experimental grid tolerance audit (all regimes x p_cancel x alpha)
    grid_rows: list[dict[str, Any]] = []
    suboptimal_cases: list[dict[str, Any]] = []
    for p_cancel in p_cancel_grid:
        ens, w = build_tail_prior_ensemble(
            train_panel,
            base_ensemble,
            p_cancel,
            cached_cancelled_branch=cached_cancelled_branch,
        )
        for reg_key, reg_cfg in regimes.items():
            for alpha in ALPHAS:
                s_def = solve_tail_cvar_milp(
                    ens,
                    alpha,
                    scenario_weights=w,
                    upper_bounds={"standby": float(reg_cfg["ub_standby"])},
                    daily_budget_usd=float(reg_cfg["daily_budget_usd"]),
                    mip_rel_gap=None,
                )
                s_strict = solve_tail_cvar_milp(
                    ens,
                    alpha,
                    scenario_weights=w,
                    upper_bounds={"standby": float(reg_cfg["ub_standby"])},
                    daily_budget_usd=float(reg_cfg["daily_budget_usd"]),
                    mip_rel_gap=STRICT_MIP_REL_GAP,
                )
                subopt_usd = round(
                    s_def["full_objective_value_usd"] - s_strict["full_objective_value_usd"], 4
                )
                differs = s_def["optimal_buffers"] != s_strict["optimal_buffers"]
                entry = {
                    "regime": reg_key,
                    "p_cancel": float(p_cancel),
                    "alpha": float(alpha),
                    "default_buffers": s_def["optimal_buffers"],
                    "strict_buffers": s_strict["optimal_buffers"],
                    "default_full_objective_usd": s_def["full_objective_value_usd"],
                    "strict_full_objective_usd": s_strict["full_objective_value_usd"],
                    "default_suboptimality_usd": subopt_usd,
                    "default_solver_ms": s_def["solver_ms"],
                    "strict_solver_ms": s_strict["solver_ms"],
                    "default_differs_from_strict": differs,
                }
                grid_rows.append(entry)
                if differs:
                    suboptimal_cases.append(entry)

    def_times = [r["default_solver_ms"] for r in grid_rows]
    str_times = [r["strict_solver_ms"] for r in grid_rows]
    return {
        "ub100_p0_reproduction": {
            "description": (
                "Reproduces V2.5 ub_standby=100, daily_budget=$1,200, p_cancel=0.0 across "
                "default HiGHS (mip_rel_gap=1e-4) vs strict mip_rel_gap=0.0 and 1e-9."
            ),
            "rows": ub100_rows,
            "n_default_suboptimal": sum(1 for r in ub100_rows if r["default_was_suboptimal"]),
            "all_strict_1e9_match_strict_0": all(
                r["strict_1e9_matches_strict_0"] for r in ub100_rows
            ),
        },
        "full_grid_audit": {
            "n_total_solves": len(grid_rows),
            "n_default_suboptimal": len(suboptimal_cases),
            "mean_default_solver_ms": round(float(np.mean(def_times)), 2),
            "mean_strict_solver_ms": round(float(np.mean(str_times)), 2),
            "max_default_solver_ms": round(float(np.max(def_times)), 2),
            "max_strict_solver_ms": round(float(np.max(str_times)), 2),
            "mean_overhead_ms": round(
                float(np.mean(str_times) - np.mean(def_times)), 2
            ),
            "suboptimal_cases": suboptimal_cases,
            "rows": grid_rows,
        },
    }


# =============================================================================
# Budget-Aware Paired Daily Evaluation (Validation & Test)
# =============================================================================


def evaluate_policy_with_budget(
    policy_name: str,
    scenario_name: str,
    *,
    orders_by_day: Mapping[str, list[dict[str, Any]]],
    shock_day_indices: Mapping[str, int],
    prebooked_buffers: dict[str, float] | None = None,
    reservation_cost_usd: float | None = None,
    alpha: float | None = None,
    daily_budget_usd: float | None = None,
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
) -> dict[str, Any]:
    """Evaluate one policy on an explicit panel with optional Stage-2 budget override.

    Uses the exact same shock stream, P1 daily remediation solver, and fixed-
    denominator accounting as `cvar_stress.evaluate_policy_on_scenario`, while
    ensuring Regime 2B (`daily_budget=$1,300`) applies the same budget constraint
    to ALL policies (no-remediation, static heuristic, and CVaR candidates).
    """
    if scenario_name not in STRESS_SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario_name!r}")

    t0 = time.perf_counter()
    all_days = sorted(orders_by_day)

    if policy_name == "baseline_no_remediation":
        policy_mode: Literal["optimal", "heuristic", "no_remediation"] = "no_remediation"
        buffers: dict[str, float] = {k: 0.0 for k in BUFFER_KEYS}
        res_cost_day = 0.0
    elif policy_name == "static_heuristic_remediation":
        policy_mode = "heuristic"
        buffers = {k: 0.0 for k in BUFFER_KEYS}
        res_cost_day = 0.0
    else:
        policy_mode = "optimal"
        if prebooked_buffers is None:
            raise ValueError("Explicit evaluation requires locked prebooked_buffers")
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

    for d in all_days:
        shock_idx = shock_day_indices[d]
        shock_kw = _day_shock_kwargs(scenario_name, shock_idx, severity=1.0)
        res = solve_day_remediation(
            d,
            orders_by_day[d],
            prebooked_buffers=buffers if any(v > 0 for v in buffers.values()) else None,
            reservation_cost_usd=res_cost_day,
            budget_override_usd=daily_budget_usd,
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
    fulfilled_ratio = round(1.0 - unful_ratio, 6)

    return {
        "policy": policy_name,
        "policy_label": POLICY_LABELS.get(policy_name, policy_name),
        "alpha": float(alpha) if alpha is not None else POLICY_ALPHAS.get(policy_name),
        "scenario": scenario_name,
        "scenario_label": STRESS_SCENARIOS[scenario_name]["label"],
        "daily_budget_usd": (
            float(DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"])
            if daily_budget_usd is None
            else float(daily_budget_usd)
        ),
        "days_evaluated": len(all_days),
        "skipped_days": 0,
        "prebooked_buffers": buffers,
        "upfront_reservation_cost_per_day_usd": round(res_cost_day, 2),
        "mean_total_cost_usd": risk["mean_total_cost_usd"],
        "p95_total_cost_usd": risk["p95_total_cost_usd"],
        "cvar95_total_cost_usd": risk["cvar95_total_cost_usd"],
        "fulfilled_order_ratio": fulfilled_ratio,
        "unfulfilled_order_ratio": unful_ratio,
        "unfulfilled_order_pct": round(unful_ratio * 100.0, 2),
        "gross_margin_change_pct": gm_change_pct,
        "net_gross_margin_pct": net_gm_pct,
        "baseline_gross_margin_pct": base_gm_pct,
        "net_gross_profit_usd": net_gp,
        "total_selling_revenue_usd": tot_selling_r,
        "total_cost_horizon_usd": total_cost_horizon,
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
        "evaluation_seconds": round(time.perf_counter() - t0, 4),
    }


def _booking_cache_key(daily_budget_usd: float, buffers: Mapping[str, float]) -> str:
    norm = {k: round(float(buffers.get(k, 0.0)), 4) for k in BUFFER_KEYS}
    return f"budget={daily_budget_usd:.2f}|{json.dumps(norm, sort_keys=True)}"


# =============================================================================
# Strictly Isolated Lock & Full Evaluation Pipeline
# =============================================================================


def lock_tail_cvar_policies(
    processed_dir: Path,
    raw_csv: Path,
    *,
    n_scenarios: int = 64,
    backend: Literal["cp_sat", "highs"] = "cp_sat",
    p_cancel_grid: Sequence[float] = P_CANCEL_GRID,
    regimes: Mapping[str, Mapping[str, Any]] = REGIMES,
    strict_mip_rel_gap: float = STRICT_MIP_REL_GAP,
) -> dict[str, Any]:
    """Read train & validation ONLY (never test.csv), solve strict MILPs, and lock alphas."""
    train_raw = read_split(processed_dir, "train")
    val_raw = read_split(processed_dir, "val")
    input_summaries = {
        "train": split_summary(train_raw),
        "validation": split_summary(val_raw),
    }
    check_separation(interior(train_raw), interior(val_raw))
    cutoff = pd.Timestamp(val_raw.day.min()) - pd.Timedelta(days=7)
    train = interior(train_raw[pd.to_datetime(train_raw.order_date) < cutoff])
    val = interior(val_raw)
    check_separation(train, val)

    rates = fit_rates(train, raw_csv)
    train_panel = panel(train, rates)
    base_ensemble = build_scenarios_from_panel(train_panel, n_scenarios, SEEDS["optimization"])
    cancelled_branch = tuple(
        build_cancelled_scenario_from_panel(train_panel, sc, n_scenarios + idx)
        for idx, sc in enumerate(base_ensemble)
    )

    tolerance_benchmark = run_solver_tolerance_benchmark(
        base_ensemble,
        train_panel,
        p_cancel_grid=p_cancel_grid,
        regimes=regimes,
        cached_cancelled_branch=cancelled_branch,
    )

    val_panel = panel(val, rates)
    val_shocks = stress_draws(list(val_panel), SEEDS["validation_stress"])

    val_score_cache: dict[str, dict[str, Any]] = {}
    locked_regimes: dict[str, dict[str, Any]] = {}

    for reg_key, reg_cfg in regimes.items():
        ub_st = float(reg_cfg["ub_standby"])
        bud = float(reg_cfg["daily_budget_usd"])
        by_p_cancel: dict[str, dict[str, Any]] = {}

        for p_cancel in p_cancel_grid:
            p_key = f"{p_cancel:.2f}"
            ens, weights = build_tail_prior_ensemble(
                train_panel,
                base_ensemble,
                p_cancel,
                cached_cancelled_branch=cancelled_branch,
            )
            candidates = [
                solve_tail_cvar_milp(
                    ens,
                    alpha,
                    scenario_weights=weights,
                    upper_bounds={"standby": ub_st},
                    daily_budget_usd=bud,
                    mip_rel_gap=strict_mip_rel_gap,
                    seed=SEEDS["optimization"],
                )
                for alpha in ALPHAS
            ]

            validation_rows: list[dict[str, Any]] = []
            for opt in candidates:
                cache_key = _booking_cache_key(bud, opt["optimal_buffers"])
                if cache_key not in val_score_cache:
                    val_score_cache[cache_key] = evaluate_policy_with_budget(
                        POLICY_BY_ALPHA[opt["alpha"]],
                        "nominal",
                        orders_by_day=val_panel,
                        shock_day_indices=val_shocks,
                        prebooked_buffers=opt["optimal_buffers"],
                        reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"],
                        alpha=opt["alpha"],
                        daily_budget_usd=bud,
                        solver_backend=backend,
                    )
                cached = val_score_cache[cache_key]
                validation_rows.append(
                    {
                        **cached,
                        "policy": POLICY_BY_ALPHA[opt["alpha"]],
                        "policy_label": POLICY_LABELS[POLICY_BY_ALPHA[opt["alpha"]]],
                        "alpha": opt["alpha"],
                    }
                )

            winner_idx = min(
                range(len(ALPHAS)),
                key=lambda i: (
                    validation_rows[i]["cvar95_total_cost_usd"],
                    validation_rows[i]["mean_total_cost_usd"],
                    ALPHAS[i],
                ),
            )
            unique_bookings = {
                json.dumps(c["optimal_buffers"], sort_keys=True) for c in candidates
            }
            by_p_cancel[p_key] = {
                "p_cancel": float(p_cancel),
                "n_ensemble_scenarios": len(ens),
                "n_cancelled_scenarios": sum(1 for s in ens if bool(s["cancelled"])),
                "ensemble_sha256": ensemble_sha256(ens),
                "n_unique_bookings_across_alphas": len(unique_bookings),
                "alphas_produce_distinct_bookings": len(unique_bookings) > 1,
                "candidates": candidates,
                "validation": validation_rows,
                "selected": candidates[winner_idx],
                "selected_validation": validation_rows[winner_idx],
            }

        locked_regimes[reg_key] = {
            **dict(reg_cfg),
            "by_p_cancel": by_p_cancel,
        }

    return {
        "train": train,
        "validation_frame": val,
        "rates": rates,
        "input_splits": input_summaries,
        "base_ensemble": base_ensemble,
        "base_ensemble_sha256": ensemble_sha256(base_ensemble),
        "tolerance_benchmark": tolerance_benchmark,
        "locked_regimes": locked_regimes,
    }


def _relative_source_key(path: Path, kind: str) -> str:
    if kind == "raw":
        return f"data/raw/{path.name}"
    return f"data/processed/{path.name}"


def run_tail_cvar_audit(
    processed_dir: Path,
    raw_csv: Path,
    *,
    n_scenarios: int = 64,
    backend: Literal["cp_sat", "highs"] = "cp_sat",
    p_cancel_grid: Sequence[float] = P_CANCEL_GRID,
    regimes: Mapping[str, Mapping[str, Any]] = REGIMES,
    strict_mip_rel_gap: float = STRICT_MIP_REL_GAP,
    frozen_cvar_stress_path: Path | None = None,
) -> dict[str, Any]:
    """Execute the complete strictly isolated V2.6 Research Line A experiment."""
    started = time.perf_counter()
    locked = lock_tail_cvar_policies(
        processed_dir,
        raw_csv,
        n_scenarios=n_scenarios,
        backend=backend,
        p_cancel_grid=p_cancel_grid,
        regimes=regimes,
        strict_mip_rel_gap=strict_mip_rel_gap,
    )
    locking_seconds = time.perf_counter() - started

    # First test.csv read occurs ONLY after every regime, p_cancel, and alpha is locked.
    input_test = read_split(processed_dir, "test")
    test = interior(input_test)
    for split_name in ("train", "validation_frame"):
        check_separation(locked[split_name], test)

    test_orders = panel(test, locked["rates"])
    test_shocks = stress_draws(list(test_orders), SEEDS["test_stress"])

    # Shared test evaluation cache keyed by (scenario, daily_budget_usd, policy_or_booking_key)
    test_cell_cache: dict[tuple[str, str], dict[str, Any]] = {}
    unique_eval_count = 0

    def _eval_cached(
        scenario: str,
        policy_name: str,
        *,
        daily_budget_usd: float,
        opt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        nonlocal unique_eval_count
        if opt is None:
            key = (scenario, f"budget={daily_budget_usd:.2f}|policy={policy_name}")
        else:
            key = (scenario, _booking_cache_key(daily_budget_usd, opt["optimal_buffers"]))

        if key in test_cell_cache:
            base_cell = test_cell_cache[key]
            return {
                **base_cell,
                "policy": policy_name,
                "policy_label": POLICY_LABELS.get(policy_name, policy_name),
                "alpha": opt["alpha"] if opt is not None else POLICY_ALPHAS.get(policy_name),
                "reused_identical_booking_evaluation": True,
            }

        cell = evaluate_policy_with_budget(
            policy_name,
            scenario,
            orders_by_day=test_orders,
            shock_day_indices=test_shocks,
            prebooked_buffers=opt["optimal_buffers"] if opt is not None else None,
            reservation_cost_usd=(
                opt["upfront_reservation_cost_per_day_usd"] if opt is not None else None
            ),
            alpha=opt["alpha"] if opt is not None else None,
            daily_budget_usd=daily_budget_usd,
            solver_backend=backend,
        )
        cell["reused_identical_booking_evaluation"] = False
        test_cell_cache[key] = cell
        unique_eval_count += 1
        return cell

    results_by_regime: dict[str, dict[str, Any]] = {}
    headline_rows: list[dict[str, Any]] = []

    for reg_key, reg_locked in locked["locked_regimes"].items():
        bud = float(reg_locked["daily_budget_usd"])
        baselines_by_scenario: dict[str, dict[str, dict[str, Any]]] = {}
        for scenario in STRESS_SCENARIOS:
            baselines_by_scenario[scenario] = {
                "baseline_no_remediation": _eval_cached(
                    scenario, "baseline_no_remediation", daily_budget_usd=bud
                ),
                "static_heuristic_remediation": _eval_cached(
                    scenario, "static_heuristic_remediation", daily_budget_usd=bud
                ),
            }

        p_cancel_results: dict[str, dict[str, Any]] = {}
        for p_key, p_locked in reg_locked["by_p_cancel"].items():
            candidates = p_locked["candidates"]
            policies_map = {
                "risk_neutral_expected": candidates[0],
                "cvar95_balanced": candidates[1],
                "cvar95_conservative": candidates[2],
            }
            selected_alpha = p_locked["selected"]["alpha"]
            selected_policy_name = POLICY_BY_ALPHA[selected_alpha]

            matrix: dict[str, dict[str, dict[str, Any]]] = {}
            for scenario in STRESS_SCENARIOS:
                cells: dict[str, dict[str, Any]] = {
                    "baseline_no_remediation": dict(
                        baselines_by_scenario[scenario]["baseline_no_remediation"]
                    ),
                    "static_heuristic_remediation": dict(
                        baselines_by_scenario[scenario]["static_heuristic_remediation"]
                    ),
                }
                for pname, opt in policies_map.items():
                    cells[pname] = _eval_cached(
                        scenario, pname, daily_budget_usd=bud, opt=opt
                    )
                sel_cell = dict(cells[selected_policy_name])
                sel_cell["policy"] = "validation_selected"
                sel_cell["selected_from_policy"] = selected_policy_name
                cells["validation_selected"] = sel_cell
                matrix[scenario] = cells

            # Summarize sailing_cancellation vs heuristic & nominal trade-offs
            sc_heur = matrix["sailing_cancellation"]["static_heuristic_remediation"]
            nom_heur = matrix["nominal"]["static_heuristic_remediation"]
            sc_comparisons: dict[str, dict[str, Any]] = {}
            for pname in (
                "risk_neutral_expected",
                "cvar95_balanced",
                "cvar95_conservative",
                "validation_selected",
            ):
                sc_pol = matrix["sailing_cancellation"][pname]
                nom_pol = matrix["nominal"][pname]
                mean_diff_sc = round(
                    sc_pol["mean_total_cost_usd"] - sc_heur["mean_total_cost_usd"], 2
                )
                cvar_diff_sc = round(
                    sc_pol["cvar95_total_cost_usd"] - sc_heur["cvar95_total_cost_usd"], 2
                )
                sc_comparisons[pname] = {
                    "buffers": sc_pol["prebooked_buffers"],
                    "reservation_fee_usd": sc_pol["upfront_reservation_cost_per_day_usd"],
                    "sailing_cancellation_mean_cost_usd": sc_pol["mean_total_cost_usd"],
                    "sailing_cancellation_cvar95_usd": sc_pol["cvar95_total_cost_usd"],
                    "sailing_cancellation_fulfilled_pct": round(
                        sc_pol["fulfilled_order_ratio"] * 100.0, 4
                    ),
                    "sailing_cancellation_net_gm_pct": sc_pol["net_gross_margin_pct"],
                    "sailing_cancellation_mean_vs_heuristic_usd": mean_diff_sc,
                    "sailing_cancellation_cvar95_vs_heuristic_usd": cvar_diff_sc,
                    "beats_heuristic_on_sailing_cancellation_mean": mean_diff_sc < 0.0,
                    "beats_heuristic_on_sailing_cancellation_cvar95": cvar_diff_sc < 0.0,
                    "nominal_mean_cost_usd": nom_pol["mean_total_cost_usd"],
                    "nominal_cvar95_usd": nom_pol["cvar95_total_cost_usd"],
                    "nominal_fulfilled_pct": round(nom_pol["fulfilled_order_ratio"] * 100.0, 4),
                    "nominal_net_gm_pct": nom_pol["net_gross_margin_pct"],
                    "nominal_mean_vs_heuristic_usd": round(
                        nom_pol["mean_total_cost_usd"] - nom_heur["mean_total_cost_usd"], 2
                    ),
                    "nominal_cvar95_vs_heuristic_usd": round(
                        nom_pol["cvar95_total_cost_usd"] - nom_heur["cvar95_total_cost_usd"], 2
                    ),
                }

            p_cancel_results[p_key] = {
                "p_cancel": p_locked["p_cancel"],
                "n_ensemble_scenarios": p_locked["n_ensemble_scenarios"],
                "n_cancelled_scenarios": p_locked["n_cancelled_scenarios"],
                "ensemble_sha256": p_locked["ensemble_sha256"],
                "n_unique_bookings_across_alphas": p_locked["n_unique_bookings_across_alphas"],
                "alphas_produce_distinct_bookings": p_locked["alphas_produce_distinct_bookings"],
                "candidates": candidates,
                "validation": p_locked["validation"],
                "selected_alpha": selected_alpha,
                "selected_buffers": p_locked["selected"]["optimal_buffers"],
                "sailing_cancellation_vs_heuristic": sc_comparisons,
                "matrix": matrix,
            }

            headline_rows.append(
                {
                    "regime": reg_key,
                    "p_cancel": p_locked["p_cancel"],
                    "alphas_distinct": p_locked["alphas_produce_distinct_bookings"],
                    "bookings_by_alpha": {
                        f"{c['alpha']:.2f}": c["optimal_buffers"] for c in candidates
                    },
                    "selected_alpha": selected_alpha,
                    "any_alpha_beats_heuristic_sc_mean": any(
                        v["beats_heuristic_on_sailing_cancellation_mean"]
                        for k, v in sc_comparisons.items()
                        if k != "validation_selected"
                    ),
                    "any_alpha_beats_heuristic_sc_cvar95": any(
                        v["beats_heuristic_on_sailing_cancellation_cvar95"]
                        for k, v in sc_comparisons.items()
                        if k != "validation_selected"
                    ),
                    "selected_beats_heuristic_sc_mean": sc_comparisons["validation_selected"][
                        "beats_heuristic_on_sailing_cancellation_mean"
                    ],
                    "selected_beats_heuristic_sc_cvar95": sc_comparisons["validation_selected"][
                        "beats_heuristic_on_sailing_cancellation_cvar95"
                    ],
                }
            )

        results_by_regime[reg_key] = {
            "name": reg_locked["name"],
            "regime_class": reg_locked["regime_class"],
            "label": reg_locked["label"],
            "ub_standby": reg_locked["ub_standby"],
            "daily_budget_usd": reg_locked["daily_budget_usd"],
            "by_p_cancel": p_cancel_results,
        }

    # Verify frozen legacy artifact untouched if present
    frozen_check: dict[str, Any] | None = None
    if frozen_cvar_stress_path and frozen_cvar_stress_path.exists():
        digest = hashlib.sha256(frozen_cvar_stress_path.read_bytes()).hexdigest()
        frozen_check = {
            "path": str(frozen_cvar_stress_path),
            "sha256": digest,
            "matches_frozen_baseline": digest == LEGACY_FROZEN_CVAR_STRESS_SHA256,
        }

    source_files = {
        _relative_source_key(raw_csv, "raw"): hashlib.sha256(raw_csv.read_bytes()).hexdigest(),
        **{
            _relative_source_key(processed_dir / f"{s}.csv", "processed"): hashlib.sha256(
                (processed_dir / f"{s}.csv").read_bytes()
            ).hexdigest()
            for s in ("train", "val", "test")
        },
    }

    return {
        "base_commit": BASE_COMMIT,
        "experiment": "v26_research_line_a_tail_cvar_prior_and_strict_highs_tolerance",
        "scope": (
            "retrospective public DataCo isolated reanalysis; strictly zero test.csv access "
            "before policy locking; illustrative sample business parameters"
        ),
        "data_source": "kaggle_dataco_real_csv",
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "source_files": source_files,
        "runtime_seconds": round(time.perf_counter() - started, 4),
        "fit_book_select_seconds": round(locking_seconds, 4),
        "unique_test_scenario_evaluations": unique_eval_count,
        "backend": backend,
        "strict_mip_rel_gap": float(strict_mip_rel_gap),
        "alpha_grid": list(ALPHAS),
        "p_cancel_grid": [float(p) for p in p_cancel_grid],
        "beta": CVAR_BETA,
        "seeds": dict(SEEDS),
        "rng": "PCG64",
        "criterion": CRITERION,
        "tail_prior_mechanism": (
            "Independent Bernoulli(p_cancel) sailing-cancellation mixture over the 64 "
            "train-only base scenarios: (1 - p_cancel)/64 non-cancelled + p_cancel/64 "
            "cancelled counterparts re-allocated through allocate_primary_day(..., "
            "sailing_cancelled=True) and 10-day Action D SLA delay. Exact weighted "
            "Rockafellar-Uryasev CVaR95 MILP. At p_cancel=0.0 reduces identically to "
            "the 64-scenario V2.5 isolated baseline."
        ),
        "input_splits": {**locked["input_splits"], "test": split_summary(input_test)},
        "splits": {
            "train": split_summary(locked["train"]),
            "validation": split_summary(locked["validation_frame"]),
            "test": split_summary(test),
        },
        "pairwise_day_overlap": 0,
        "pairwise_order_overlap": 0,
        "base_optimization_ensemble_sha256": locked["base_ensemble_sha256"],
        "matches_v25_isolation_ensemble_sha256": (
            locked["base_ensemble_sha256"] == ISOLATION_REFERENCE_ENSEMBLE_SHA256
        ),
        "optimization_source_days": sorted({s["day"] for s in locked["base_ensemble"]}),
        "test_shock_indices": test_shocks,
        "frozen_legacy_check": frozen_check,
        "solver_tolerance_benchmark": locked["tolerance_benchmark"],
        "headline_summary": headline_rows,
        "regimes": results_by_regime,
    }
