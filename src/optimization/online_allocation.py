"""Chain-Copilot V3.2 — Online Freight Capacity Allocation Under Uncertain Demand
and Limited Recourse.

Implements a strictly causal online decision framework for intraday freight exception
remediation under limited daily budget, carrier slot pools, air-weight limits, and
approval quotas, aligned with the existing Tianjin-to-Europe DataCo evaluation protocol
(`src/reasoning/forecast_ablation.py` & `src/reasoning/remediation_ablation_support.py`).

Causal Online Protocol (Zero Future Information Leakage):
    At intraday arrival step `t` on day `d`, every online policy may access ONLY:
      1. Historical statistics, LP dual priors, and demand prototypes estimated strictly
         from past complete days `< d` (train/validation or causal trailing window);
      2. Known day-start resource endowments `init_pools` and operating conditions;
      3. Orders arrived up to step `t` on day `d` and remaining resources `rem_pools`.
    Future arrivals `> t` on day `d` are structurally inaccessible to the decision kernel.

Policies Implemented:
    - `offline_clairvoyant`: Full-day clairvoyant benchmark (CP-SAT / optional HiGHS exact).
    - `myopic_online`: Chronological greedy sequential baseline (reproduces V2.6 `online_sequential`).
    - `dynamic_budget_pacing`: Policy 1 — Empirical intraday arrival CDF budget/capacity pacing.
    - `nested_protection_emsrb`: Policy 2 — Littlewood / EMSR-b multi-class nested protection.
    - `online_dual_bid_price`: Policy 3 — LP dual shadow-price prior + intraday adaptive bid-price.
    - `rolling_horizon_mpc`: Policy 4 — Receding-horizon stochastic MILP/LP Model Predictive Control.
    - `hybrid_dual_protection`: Policy 5 — Shadow-price bid-price control + EMSR-b VIP protection.
"""

from __future__ import annotations

import copy
import math
import time
from collections import Counter
from dataclasses import dataclass, field
from statistics import NormalDist
from typing import Any, Literal

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix

from src.reasoning import forecast_ablation as fa
from src.reasoning import remediation_ablation_support as rem

PolicyName = Literal[
    "offline_clairvoyant",
    "offline_clairvoyant_exact",
    "offline_accounting_oracle",
    "online_wave_8h",
    "online_wave_4h",
    "myopic_online",
    "dynamic_budget_pacing",
    "nested_protection_emsrb",
    "online_dual_bid_price",
    "rolling_horizon_mpc",
    "hybrid_dual_protection",
]

ACCOUNTING_ORACLE_POLICY: str = "offline_accounting_oracle"

ONLINE_POLICY_NAMES: tuple[str, ...] = (
    "myopic_online",
    "dynamic_budget_pacing",
    "nested_protection_emsrb",
    "online_dual_bid_price",
    "rolling_horizon_mpc",
    "hybrid_dual_protection",
)

ALL_POLICY_NAMES: tuple[str, ...] = (
    "offline_clairvoyant",
    "online_wave_8h",
    "online_wave_4h",
    *ONLINE_POLICY_NAMES,
)

PRIORITY_CLASSES: tuple[str, ...] = ("P1_VIP", "P2_CORPORATE", "P3_STANDARD")
DUAL_RESOURCE_KEYS: tuple[str, ...] = (
    "budget",
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
    "air_kg",
    "sup",
    "mgr",
)

_STD_NORM = NormalDist(0.0, 1.0)
_UNRESOLVED_SURCHARGE_USD = 50.0


# =============================================================================
# Core Data Structures
# =============================================================================


@dataclass(frozen=True)
class PolicyConfig:
    """Hyperparameter configuration for an online allocation policy.

    All hyperparameters are locked on validation data only (never tuned on test).
    """

    name: str
    # Policy 1: Dynamic Budget Pacing
    pacing_slack_gamma: float = 1.15
    pacing_init_cushion_delta: float = 0.08
    pacing_per_order_kappa: float = 1.60
    pacing_fallback_mult: float = 2.50
    pacing_late_cdf_threshold: float = 0.88
    # Policy 2: EMSR-b Nested Protection
    emsrb_slot_z_scale: float = 0.85
    emsrb_upgrade_z_scale: float = 1.00
    emsrb_vip_upgrade_floor_ratio: float = 0.85
    emsrb_budget_buffer_mult: float = 1.10
    # Policy 3: Online Dual / Shadow-Price Bid-Price Control
    dual_prior_scale: float = 1.00
    dual_approval_scale: float = 0.50
    dual_step_eta: float = 0.25
    dual_drift_beta: float = 0.40
    dual_max_budget_lambda: float = 40.0
    dual_max_slot_lambda: float = 2500.0
    dual_endgame_relax: float = 0.30
    dual_update_mode: Literal["additive", "mirror"] = "mirror"
    # Policy 4: Rolling-Horizon MPC
    mpc_demand_quantiles: tuple[float, ...] = (0.20, 0.50, 0.80)
    mpc_demand_scale: float = 1.00
    mpc_max_scenarios: int = 3
    # Policy 5: Hybrid Dual + Nested Protection
    hybrid_dual_prior_scale: float = 1.00
    hybrid_dual_approval_scale: float = 0.50
    hybrid_dual_step_eta: float = 0.25
    hybrid_dual_drift_beta: float = 0.40
    hybrid_vip_protection_z: float = 0.75
    hybrid_vip_barrier_mult: float = 1.00
    hybrid_hard_vip_reserve: bool = False
    # Common solver backend for offline oracle
    oracle_solver_backend: Literal["cp_sat", "highs"] = "cp_sat"


@dataclass
class HistoricalPrior:
    """Strictly causal historical prior estimated solely from past complete days `< d`."""

    window_days: int
    first_day: str
    last_day: str
    intraday_hour_counts: np.ndarray  # shape (24,), expected exceptions per hour
    intraday_hour_cdf: np.ndarray  # shape (24,), cumulative share F(h) with F(23) = 1.0
    mean_daily_exceptions: float
    std_daily_exceptions: float
    daily_exception_quantiles: dict[float, float]
    class_daily_mean: dict[str, float]
    class_daily_std: dict[str, float]
    class_mean_salvage_value: dict[str, float]
    class_mean_base_cost: dict[str, float]
    mean_base_cost_all: float
    mean_salvage_roi_per_dollar: float
    mean_upgrade_roi_per_dollar: float
    dual_prior: dict[str, float]
    mpc_prototypes: list[dict[str, Any]]
    # Cached raw historical exceptions summary for regime-specific LP dual re-solving
    _hist_day_exceptions: list[list[dict[str, Any]]] = field(default_factory=list, repr=False)


@dataclass
class OnlineDayState:
    """Strictly causal intraday running state updated ONLY from arrived orders `<= t`."""

    arrived_exceptions: int = 0
    current_hour: int = 0
    arrived_in_current_hour: int = 0
    budget_spent_usd: float = 0.0
    dual_prices: dict[str, float] = field(default_factory=dict)
    dual_budget_history: list[float] = field(default_factory=list)


# =============================================================================
# Accounting & Objective Helpers
# =============================================================================


def compute_solver_objective(result: dict[str, Any]) -> float:
    """Compute exact risk-adjusted optimization objective minimized by the Offline Oracle.

    Matches `rem._solve_exceptions_cp_sat` / `rem._solve_exceptions_highs` bit-for-bit:
        J = sum_{remediated} (extra_cost + sla_penalty + residual_delay_risk * breach_exposure)
          + sum_{unresolved} (unfulfilled_penalty + 50.0)
    """
    obj = 0.0
    for rec in result["remediation_actions"]:
        selling = float(rec["selling_rate"])
        sales = float(rec["sales_usd"])
        prio = str(rec["customer_priority"])
        breach_exposure = selling * rem.BREACH_EXPOSURE_MULT[prio] + sales * 0.25
        obj += (
            float(rec["extra_cost_usd"])
            + float(rec["sla_penalty_usd"])
            + float(rec["residual_delay_risk"]) * breach_exposure
        )
    for rec in result["unresolved_orders"]:
        obj += float(rec["unfulfilled_penalty_usd"]) + _UNRESOLVED_SURCHARGE_USD
    return round(float(obj), 4)


def _order_unful_obj(order: dict[str, Any]) -> float:
    return (
        float(order["selling_rate"]) * rem.UNFULFILLED_PENALTY_FACTOR[str(order["customer_priority"])]
        + _UNRESOLVED_SURCHARGE_USD
    )


def _solve_day_lp_relaxation_duals(
    exc_orders: list[dict[str, Any]],
    pools: dict[str, Any],
    *,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: frozenset[str] = frozenset(),
    sailing_cancelled: bool = False,
) -> dict[str, float]:
    """Solve the LP relaxation of a single historical day against `pools` and return
    nonnegative shadow prices (cost reduction per unit additional resource).
    """
    zeros = {k: 0.0 for k in DUAL_RESOURCE_KEYS}
    if not exc_orders:
        return zeros

    allow_res_spot = pools["reserved_slots"]["C"] > 0
    allow_res_air = pools["reserved_slots"]["F"] > 0 and pools["reserved_air_kg_cap"] > 0.0
    opts_list = [
        rem.generate_action_options(
            o,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            sailing_cancelled=sailing_cancelled,
            allow_reserved_spot=allow_res_spot,
            allow_reserved_air=allow_res_air,
        )
        for o in exc_orders
    ]

    n_exc = len(exc_orders)
    c_obj: list[float] = []
    eq_r: list[int] = []
    eq_c: list[int] = []
    eq_v: list[float] = []
    ub_r: list[int] = []
    ub_c: list[int] = []
    ub_v: list[float] = []

    ac_idx = {a: idx for idx, a in enumerate(rem.ACTION_CODES)}
    col = 0
    for i, order in enumerate(exc_orders):
        unful = _order_unful_obj(order)
        cw = float(order["chargeable_weight_kg"])
        for opt in opts_list[i]:
            ac = opt["action_code"]
            c_obj.append(float(opt["solver_obj_cost_usd"]))
            eq_r.append(i)
            eq_c.append(col)
            eq_v.append(1.0)

            # Row 0: budget; 1..6: A..F slots; 7: air_kg; 8: sup; 9: mgr
            extra = float(opt["extra_cost_usd"])
            if extra > 0.0:
                ub_r.append(0)
                ub_c.append(col)
                ub_v.append(extra)
            ub_r.append(1 + ac_idx[ac])
            ub_c.append(col)
            ub_v.append(1.0)
            if ac == "F" and cw > 0.0:
                ub_r.append(7)
                ub_c.append(col)
                ub_v.append(cw)
            auth = opt["approval_authority"]
            if auth == "Shift Supervisor":
                ub_r.append(8)
                ub_c.append(col)
                ub_v.append(1.0)
            elif auth == "Regional Ops Manager":
                ub_r.append(9)
                ub_c.append(col)
                ub_v.append(1.0)
            col += 1

        # Unresolved option (consumes zero resources)
        c_obj.append(unful)
        eq_r.append(i)
        eq_c.append(col)
        eq_v.append(1.0)
        col += 1

    a_eq = csc_matrix((eq_v, (eq_r, eq_c)), shape=(n_exc, col))
    b_eq = np.ones(n_exc, dtype=float)
    a_ub = csc_matrix((ub_v, (ub_r, ub_c)), shape=(10, col))
    b_ub = np.array(
        [
            float(pools["daily_remediation_budget_usd"]),
            *(float(pools["total_slots"][a]) for a in rem.ACTION_CODES),
            float(pools["total_air_kg_cap"]),
            float(pools["max_supervisor_approvals"]),
            float(pools["max_manager_approvals"]),
        ],
        dtype=float,
    )

    res = linprog(
        c=np.asarray(c_obj, dtype=float),
        A_ub=a_ub,
        b_ub=b_ub,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=(0.0, 1.0),
        method="highs",
    )
    if not res.success or res.ineqlin is None:
        return zeros

    # For minimization with A_ub x <= b_ub, shadow price = -dual >= 0
    marginals = np.maximum(0.0, -np.asarray(res.ineqlin.marginals, dtype=float))
    return {k: float(marginals[idx]) for idx, k in enumerate(DUAL_RESOURCE_KEYS)}


def _build_mpc_prototypes(
    hist_exc_days: list[list[dict[str, Any]]],
    *,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: frozenset[str] = frozenset(),
    sailing_cancelled: bool = False,
) -> list[dict[str, Any]]:
    """Aggregate historical exceptions into compact `(priority, size_bucket)` prototypes
    for fast receding-horizon stochastic MPC. Uses strictly past days only.
    """
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    total_orders = 0
    for day_exc in hist_exc_days:
        for order in day_exc:
            prio = str(order["customer_priority"])
            size_lbl = "small" if float(order["cbm"]) <= 1.66 else "large"
            buckets.setdefault((prio, size_lbl), []).append(order)
            total_orders += 1

    if total_orders == 0:
        return []

    prototypes: list[dict[str, Any]] = []
    for (prio, size_lbl), orders in sorted(buckets.items()):
        share = len(orders) / total_orders
        unful_vals = [_order_unful_obj(o) for o in orders]
        by_ac: dict[str, list[tuple[dict[str, Any], float]]] = {}
        for o in orders:
            cw = float(o["chargeable_weight_kg"])
            opts = rem.generate_action_options(
                o,
                rate_multipliers=rate_multipliers,
                disabled_actions=disabled_actions,
                sailing_cancelled=sailing_cancelled,
            )
            # Keep one representative option per action_code (cheapest objective)
            best_by_ac: dict[str, dict[str, Any]] = {}
            for opt in opts:
                ac = opt["action_code"]
                if ac not in best_by_ac or opt["solver_obj_cost_usd"] < best_by_ac[ac]["solver_obj_cost_usd"]:
                    best_by_ac[ac] = opt
            for ac, opt in best_by_ac.items():
                by_ac.setdefault(ac, []).append((opt, cw))

        proto_actions: list[dict[str, Any]] = []
        for ac in rem.ACTION_CODES:
            entries = by_ac.get(ac)
            if not entries:
                continue
            elig_frac = len(entries) / len(orders)
            if elig_frac < 0.15:
                continue
            proto_actions.append(
                {
                    "action_code": ac,
                    "elig_frac": float(elig_frac),
                    "solver_obj_cost_usd": float(np.mean([e[0]["solver_obj_cost_usd"] for e in entries])),
                    "extra_cost_usd": float(np.mean([e[0]["extra_cost_usd"] for e in entries])),
                    "air_kg": float(np.mean([e[1] for e in entries])) if ac == "F" else 0.0,
                    "sup_frac": float(
                        np.mean([1.0 if e[0]["approval_authority"] == "Shift Supervisor" else 0.0 for e in entries])
                    ),
                    "mgr_frac": float(
                        np.mean([1.0 if e[0]["approval_authority"] == "Regional Ops Manager" else 0.0 for e in entries])
                    ),
                }
            )
        prototypes.append(
            {
                "key": f"{prio}_{size_lbl}",
                "priority": prio,
                "size_bucket": size_lbl,
                "share": float(share),
                "unful_obj_usd": float(np.mean(unful_vals)),
                "actions": proto_actions,
            }
        )
    return prototypes


def _extract_day_history_summary(
    orders: list[dict[str, Any]],
    *,
    primary_slot_caps: dict[str, int] | None = None,
    primary_cbm_caps: dict[str, float] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: frozenset[str] = frozenset(),
    sailing_cancelled: bool = False,
    demand_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Pre-extract per-day exception summary once for O(1) rolling-window aggregation."""
    day_orders = (
        rem._apply_demand_multiplier(orders, demand_multiplier)
        if abs(demand_multiplier - 1.0) > 1e-9
        else orders
    )
    _, exc, _ = rem.allocate_primary_day(
        day_orders,
        primary_slot_caps=primary_slot_caps,
        primary_cbm_caps=primary_cbm_caps,
        sailing_cancelled=sailing_cancelled,
    )
    hour_counts = np.zeros(24, dtype=float)
    class_counts = {c: 0 for c in PRIORITY_CLASSES}
    class_salvage: dict[str, list[float]] = {c: [] for c in PRIORITY_CLASSES}
    class_base_cost: dict[str, list[float]] = {c: [] for c in PRIORITY_CLASSES}
    salvage_rois: list[float] = []
    upgrade_rois: list[float] = []
    # Compact prototype accumulator keyed by (priority, size_bucket)
    proto_orders: dict[tuple[str, str], dict[str, Any]] = {}

    for o in exc:
        h = max(0, min(23, int(o["order_hour"])))
        hour_counts[h] += 1.0
        prio = str(o["customer_priority"])
        size_lbl = "small" if float(o["cbm"]) <= 1.66 else "large"
        class_counts[prio] += 1
        unful = _order_unful_obj(o)
        cw = float(o["chargeable_weight_kg"])
        opts = rem.generate_action_options(
            o,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            sailing_cancelled=sailing_cancelled,
        )
        pkey = (prio, size_lbl)
        pentry = proto_orders.setdefault(
            pkey,
            {"count": 0, "unful_sum": 0.0, "actions": {}},
        )
        pentry["count"] += 1
        pentry["unful_sum"] += unful

        if opts:
            cheapest_b = min(opts, key=lambda x: (float(x["extra_cost_usd"]), float(x["solver_obj_cost_usd"])))
            best_obj = min(opts, key=lambda x: float(x["solver_obj_cost_usd"]))
            base_extra = float(cheapest_b["extra_cost_usd"])
            base_salvage = max(0.0, unful - float(cheapest_b["solver_obj_cost_usd"]))
            class_base_cost[prio].append(base_extra)
            class_salvage[prio].append(base_salvage)
            if base_extra > 1e-6:
                salvage_rois.append(base_salvage / base_extra)
            delta_b = float(best_obj["extra_cost_usd"]) - base_extra
            delta_obj = float(cheapest_b["solver_obj_cost_usd"]) - float(best_obj["solver_obj_cost_usd"])
            if delta_b > 1e-6 and delta_obj > 0.0:
                upgrade_rois.append(delta_obj / delta_b)

            best_by_ac: dict[str, dict[str, Any]] = {}
            for opt in opts:
                ac = opt["action_code"]
                if ac not in best_by_ac or opt["solver_obj_cost_usd"] < best_by_ac[ac]["solver_obj_cost_usd"]:
                    best_by_ac[ac] = opt
            for ac, opt in best_by_ac.items():
                a_acc = pentry["actions"].setdefault(
                    ac, {"n": 0, "obj_sum": 0.0, "extra_sum": 0.0, "air_kg_sum": 0.0, "sup_sum": 0.0, "mgr_sum": 0.0}
                )
                a_acc["n"] += 1
                a_acc["obj_sum"] += float(opt["solver_obj_cost_usd"])
                a_acc["extra_sum"] += float(opt["extra_cost_usd"])
                if ac == "F":
                    a_acc["air_kg_sum"] += cw
                if opt["approval_authority"] == "Shift Supervisor":
                    a_acc["sup_sum"] += 1.0
                elif opt["approval_authority"] == "Regional Ops Manager":
                    a_acc["mgr_sum"] += 1.0

    return {
        "exc": exc,
        "n_exc": len(exc),
        "hour_counts": hour_counts,
        "class_counts": class_counts,
        "class_salvage": class_salvage,
        "class_base_cost": class_base_cost,
        "salvage_rois": salvage_rois,
        "upgrade_rois": upgrade_rois,
        "proto_orders": proto_orders,
    }


def _merge_proto_summaries(day_summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    total_orders = 0
    for ds in day_summaries:
        for pkey, pentry in ds["proto_orders"].items():
            total_orders += int(pentry["count"])
            m = merged.setdefault(pkey, {"count": 0, "unful_sum": 0.0, "actions": {}})
            m["count"] += int(pentry["count"])
            m["unful_sum"] += float(pentry["unful_sum"])
            for ac, acc in pentry["actions"].items():
                ma = m["actions"].setdefault(
                    ac, {"n": 0, "obj_sum": 0.0, "extra_sum": 0.0, "air_kg_sum": 0.0, "sup_sum": 0.0, "mgr_sum": 0.0}
                )
                for field_k in ("n", "obj_sum", "extra_sum", "air_kg_sum", "sup_sum", "mgr_sum"):
                    ma[field_k] += acc[field_k]

    if total_orders == 0:
        return []
    prototypes: list[dict[str, Any]] = []
    for (prio, size_lbl), m in sorted(merged.items()):
        cnt = max(1, int(m["count"]))
        proto_actions: list[dict[str, Any]] = []
        for ac in rem.ACTION_CODES:
            acc = m["actions"].get(ac)
            if not acc or acc["n"] == 0:
                continue
            elig_frac = acc["n"] / cnt
            if elig_frac < 0.15:
                continue
            n_ac = float(acc["n"])
            proto_actions.append(
                {
                    "action_code": ac,
                    "elig_frac": float(elig_frac),
                    "solver_obj_cost_usd": float(acc["obj_sum"] / n_ac),
                    "extra_cost_usd": float(acc["extra_sum"] / n_ac),
                    "air_kg": float(acc["air_kg_sum"] / n_ac) if ac == "F" else 0.0,
                    "sup_frac": float(acc["sup_sum"] / n_ac),
                    "mgr_frac": float(acc["mgr_sum"] / n_ac),
                }
            )
        prototypes.append(
            {
                "key": f"{prio}_{size_lbl}",
                "priority": prio,
                "size_bucket": size_lbl,
                "share": float(cnt / total_orders),
                "unful_obj_usd": float(m["unful_sum"] / cnt),
                "actions": proto_actions,
            }
        )
    return prototypes


def build_historical_prior(
    hist_orders_by_day: dict[str, list[dict[str, Any]]],
    *,
    init_pools: dict[str, Any],
    primary_slot_caps: dict[str, int] | None = None,
    primary_cbm_caps: dict[str, float] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    sailing_cancelled: bool = False,
    demand_multiplier: float = 1.0,
    window_days: int = 30,
    dual_cache: dict[str, dict[str, float]] | None = None,
    day_summary_cache: dict[str, dict[str, Any]] | None = None,
) -> HistoricalPrior:
    """Estimate strictly causal historical statistics, arrival CDF, LP dual priors,
    and MPC prototypes from the trailing `window_days` of `hist_orders_by_day`.

    IMPORTANT: Caller must pass ONLY days strictly `< current_day` to uphold zero leakage.
    """
    days_sorted = sorted(hist_orders_by_day)
    if not days_sorted:
        raise ValueError("hist_orders_by_day must be non-empty")
    selected_days = days_sorted[-window_days:] if window_days > 0 else days_sorted
    disabled = frozenset(disabled_actions or ())

    hour_counts = np.zeros(24, dtype=float)
    daily_exc_counts: list[float] = []
    class_daily: dict[str, list[float]] = {c: [] for c in PRIORITY_CLASSES}
    class_salvage: dict[str, list[float]] = {c: [] for c in PRIORITY_CLASSES}
    class_base_cost: dict[str, list[float]] = {c: [] for c in PRIORITY_CLASSES}
    salvage_rois: list[float] = []
    upgrade_rois: list[float] = []
    day_summaries: list[dict[str, Any]] = []
    dual_samples: list[dict[str, float]] = []

    for day in selected_days:
        if day_summary_cache is not None and day in day_summary_cache:
            ds = day_summary_cache[day]
        else:
            ds = _extract_day_history_summary(
                hist_orders_by_day[day],
                primary_slot_caps=primary_slot_caps,
                primary_cbm_caps=primary_cbm_caps,
                rate_multipliers=rate_multipliers,
                disabled_actions=disabled,
                sailing_cancelled=sailing_cancelled,
                demand_multiplier=demand_multiplier,
            )
            if day_summary_cache is not None:
                day_summary_cache[day] = ds
        day_summaries.append(ds)
        hour_counts += ds["hour_counts"]
        daily_exc_counts.append(float(ds["n_exc"]))
        for c in PRIORITY_CLASSES:
            class_daily[c].append(float(ds["class_counts"][c]))
            class_salvage[c].extend(ds["class_salvage"][c])
            class_base_cost[c].extend(ds["class_base_cost"][c])
        salvage_rois.extend(ds["salvage_rois"])
        upgrade_rois.extend(ds["upgrade_rois"])

        # LP relaxation shadow prices for this historical day under today's endowment
        if dual_cache is not None and day in dual_cache:
            duals_d = dual_cache[day]
        else:
            duals_d = _solve_day_lp_relaxation_duals(
                ds["exc"],
                init_pools,
                rate_multipliers=rate_multipliers,
                disabled_actions=disabled,
                sailing_cancelled=sailing_cancelled,
            )
            if dual_cache is not None:
                dual_cache[day] = duals_d
        dual_samples.append(duals_d)

    n_days = len(selected_days)
    # Laplace-smoothed intraday hourly expected arrivals so CDF is strictly monotone
    smoothed_hour_counts = (hour_counts + 0.05) / n_days
    cdf = np.cumsum(smoothed_hour_counts) / float(np.sum(smoothed_hour_counts))
    cdf[-1] = 1.0

    exc_arr = np.asarray(daily_exc_counts, dtype=float)
    mean_exc = float(np.mean(exc_arr)) if exc_arr.size else 1.0
    std_exc = float(np.std(exc_arr, ddof=1)) if exc_arr.size > 1 else max(1.0, math.sqrt(mean_exc))
    quantiles = {
        q: float(np.quantile(exc_arr, q)) if exc_arr.size else mean_exc
        for q in (0.10, 0.20, 0.25, 0.50, 0.75, 0.80, 0.90)
    }

    class_mean = {c: float(np.mean(class_daily[c])) for c in PRIORITY_CLASSES}
    class_std = {
        c: float(np.std(class_daily[c], ddof=1)) if len(class_daily[c]) > 1 else max(0.5, math.sqrt(max(0.1, class_mean[c])))
        for c in PRIORITY_CLASSES
    }
    default_salvage = {"P1_VIP": 1200.0, "P2_CORPORATE": 800.0, "P3_STANDARD": 500.0}
    class_salv = {
        c: float(np.mean(class_salvage[c])) if class_salvage[c] else default_salvage[c]
        for c in PRIORITY_CLASSES
    }
    all_base_costs = [v for c in PRIORITY_CLASSES for v in class_base_cost[c]]
    mean_base_all = float(np.mean(all_base_costs)) if all_base_costs else 25.0
    class_base = {
        c: float(np.mean(class_base_cost[c])) if class_base_cost[c] else mean_base_all
        for c in PRIORITY_CLASSES
    }

    dual_prior = {
        k: float(np.mean([d[k] for d in dual_samples])) if dual_samples else 0.0
        for k in DUAL_RESOURCE_KEYS
    }
    prototypes = _merge_proto_summaries(day_summaries)

    return HistoricalPrior(
        window_days=n_days,
        first_day=selected_days[0],
        last_day=selected_days[-1],
        intraday_hour_counts=smoothed_hour_counts,
        intraday_hour_cdf=cdf,
        mean_daily_exceptions=mean_exc,
        std_daily_exceptions=std_exc,
        daily_exception_quantiles=quantiles,
        class_daily_mean=class_mean,
        class_daily_std=class_std,
        class_mean_salvage_value=class_salv,
        class_mean_base_cost=class_base,
        mean_base_cost_all=mean_base_all,
        mean_salvage_roi_per_dollar=float(np.mean(salvage_rois)) if salvage_rois else 20.0,
        mean_upgrade_roi_per_dollar=float(np.mean(upgrade_rois)) if upgrade_rois else 0.6,
        dual_prior=dual_prior,
        mpc_prototypes=prototypes,
        _hist_day_exceptions=[ds["exc"] for ds in day_summaries],
    )


# =============================================================================
# Intraday Progress & Resource-Feasibility Helpers
# =============================================================================


def _expected_remaining_exceptions(
    hour: int,
    seen_in_hour: int,
    prior: HistoricalPrior,
    *,
    include_current: bool = True,
) -> float:
    """Strictly causal estimate of remaining exception arrivals from current order onwards."""
    h = max(0, min(23, int(hour)))
    rem_in_h = max(0.0, float(prior.intraday_hour_counts[h]) - float(seen_in_hour))
    if not include_current:
        rem_in_h = max(0.0, rem_in_h - 1.0)
    future_hours = float(np.sum(prior.intraday_hour_counts[h + 1 :])) if h < 23 else 0.0
    if include_current:
        return max(1.0, rem_in_h + future_hours)
    return max(0.0, rem_in_h + future_hours)


def _elapsed_progress_fraction(hour: int, seen_in_hour: int, prior: HistoricalPrior) -> float:
    """Strictly causal expected intraday arrival progress in [0, 1]."""
    h = max(0, min(23, int(hour)))
    prev_cdf = float(prior.intraday_hour_cdf[h - 1]) if h > 0 else 0.0
    cur_share = float(prior.intraday_hour_cdf[h]) - prev_cdf
    mu_h = max(1e-6, float(prior.intraday_hour_counts[h]))
    within_h = min(1.0, float(seen_in_hour) / mu_h)
    return float(min(1.0, max(0.0, prev_cdf + within_h * cur_share)))


def _feasible_options(
    order: dict[str, Any],
    options: list[dict[str, Any]],
    rem_pools: dict[str, Any],
    *,
    split_c: bool,
    split_f: bool,
) -> list[dict[str, Any]]:
    unful_obj = _order_unful_obj(order)
    return [
        opt
        for opt in options
        if float(opt["solver_obj_cost_usd"]) < unful_obj
        and fa._option_feasible_in_remaining(order, opt, rem_pools, split_c=split_c, split_f=split_f)
    ]


# =============================================================================
# Individual Online Policy Decision Kernels (All Strictly Causal)
# =============================================================================


def _decide_myopic(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not feasible_opts:
        return None
    return min(feasible_opts, key=lambda o: (float(o["solver_obj_cost_usd"]), str(o["option_id"])))


def _decide_dynamic_budget_pacing(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
    rem_pools: dict[str, Any],
    init_pools: dict[str, Any],
    state: OnlineDayState,
    prior: HistoricalPrior,
    cfg: PolicyConfig,
) -> dict[str, Any] | None:
    """Policy 1 — Empirical intraday arrival CDF budget/capacity pacing.

    Bounds cumulative and per-order spend using historical intraday arrival progress F(h)
    and remaining expected arrivals N_rem(h), preventing morning budget burn on expensive
    risk-reduction upgrades while preserving low-cost basic fulfillment.
    """
    if not feasible_opts:
        return None

    hour = int(order["order_hour"])
    init_budget = float(init_pools["daily_remediation_budget_usd"])
    rem_budget = float(rem_pools["daily_remediation_budget_usd"])
    if init_budget <= 1e-9:
        zero_cost = [o for o in feasible_opts if float(o["extra_cost_usd"]) <= 1e-9]
        return _decide_myopic(order, zero_cost)

    f_h = float(prior.intraday_hour_cdf[max(0, min(23, hour))])
    n_rem = _expected_remaining_exceptions(hour, state.arrived_in_current_hour, prior, include_current=True)

    # Cumulative spend envelope B_cap(h) = B_0 * min(1, gamma * F(h) + delta)
    cum_cap = init_budget * min(1.0, cfg.pacing_slack_gamma * f_h + cfg.pacing_init_cushion_delta)
    envelope_headroom = max(0.0, cum_cap - state.budget_spent_usd)

    # Fair-share per-order cap kappa * (B_rem / N_rem)
    fair_share = rem_budget / max(1.0, n_rem)
    per_order_cap = cfg.pacing_per_order_kappa * fair_share

    # In final hours (F(h) >= threshold), release envelope so remaining budget is utilized
    if f_h >= cfg.pacing_late_cdf_threshold:
        spend_cap = rem_budget
    else:
        spend_cap = min(rem_budget, min(per_order_cap, envelope_headroom))

    # Also pace supervisor/manager approvals when early in the day
    paced_opts: list[dict[str, Any]] = []
    for opt in feasible_opts:
        if float(opt["extra_cost_usd"]) > spend_cap + 1e-7:
            continue
        auth = opt["approval_authority"]
        if f_h < cfg.pacing_late_cdf_threshold:
            if auth == "Shift Supervisor":
                init_sup = int(init_pools["max_supervisor_approvals"])
                used_sup = init_sup - int(rem_pools["max_supervisor_approvals"])
                if init_sup > 0 and used_sup + 1 > math.ceil(init_sup * min(1.0, cfg.pacing_slack_gamma * f_h + 0.15)):
                    continue
            elif auth == "Regional Ops Manager":
                init_mgr = int(init_pools["max_manager_approvals"])
                used_mgr = init_mgr - int(rem_pools["max_manager_approvals"])
                if init_mgr > 0 and used_mgr + 1 > math.ceil(init_mgr * min(1.0, cfg.pacing_slack_gamma * f_h + 0.15)):
                    continue
        paced_opts.append(opt)

    if paced_opts:
        return min(paced_opts, key=lambda o: (float(o["solver_obj_cost_usd"]), str(o["option_id"])))

    # Fallback: pick cheapest-extra-cost option if affordable within fallback multiple of fair share
    cheapest = min(feasible_opts, key=lambda o: (float(o["extra_cost_usd"]), float(o["solver_obj_cost_usd"])))
    if float(cheapest["extra_cost_usd"]) <= cfg.pacing_fallback_mult * fair_share + 1e-7:
        return cheapest
    return None


def _compute_emsrb_protection_levels(
    hour: int,
    seen_in_hour: int,
    prior: HistoricalPrior,
    cfg: PolicyConfig,
) -> dict[str, float]:
    """Compute Belobaba EMSR-b nested slot and budget protection levels for classes 1..3
    and for basic fulfillment vs premium risk-reduction upgrades.
    """
    n_rem = _expected_remaining_exceptions(hour, seen_in_hour, prior, include_current=False)
    rho = n_rem / max(1.0, prior.mean_daily_exceptions)
    sqrt_rho = math.sqrt(max(0.0, rho))

    mu = {c: prior.class_daily_mean[c] * rho for c in PRIORITY_CLASSES}
    sig = {c: prior.class_daily_std[c] * sqrt_rho for c in PRIORITY_CLASSES}
    rev = prior.class_mean_salvage_value
    cost = prior.class_mean_base_cost

    def _protect(higher_classes: tuple[str, ...], lower_val: float, z_scale: float) -> tuple[float, float]:
        agg_mu = sum(mu[c] for c in higher_classes)
        agg_var = sum(sig[c] ** 2 for c in higher_classes)
        agg_sig = math.sqrt(max(0.0, agg_var))
        if agg_mu <= 1e-9:
            return 0.0, 0.0
        weighted_r = sum(mu[c] * rev[c] for c in higher_classes) / agg_mu
        weighted_b = sum(mu[c] * cost[c] for c in higher_classes) / agg_mu
        # Littlewood critical fractile q = 1 - r_low / r_high
        q = min(0.99, max(0.05, 1.0 - lower_val / max(1e-6, weighted_r)))
        z = _STD_NORM.inv_cdf(q)
        y_slots = max(0.0, agg_mu + z_scale * z * agg_sig)
        y_budget = y_slots * weighted_b * cfg.emsrb_budget_buffer_mult
        return y_slots, y_budget

    # Protect P1_VIP from P2_CORPORATE & P3_STANDARD
    y1_slots, y1_budget = _protect(("P1_VIP",), rev["P2_CORPORATE"], cfg.emsrb_slot_z_scale)
    # Protect (P1_VIP + P2_CORPORATE) from P3_STANDARD
    y12_slots, y12_budget = _protect(("P1_VIP", "P2_CORPORATE"), rev["P3_STANDARD"], cfg.emsrb_slot_z_scale)

    # Protect ALL basic fulfillments (Classes 1..3) from Class 4 (Premium Upgrades B/C/E/F)
    all_mu = sum(mu[c] for c in PRIORITY_CLASSES)
    all_sig = math.sqrt(max(0.0, sum(sig[c] ** 2 for c in PRIORITY_CLASSES)))
    q_upg = min(
        0.99,
        max(0.05, 1.0 - prior.mean_upgrade_roi_per_dollar / max(1e-6, prior.mean_salvage_roi_per_dollar)),
    )
    z_upg = _STD_NORM.inv_cdf(q_upg)
    y_basic_slots = max(0.0, all_mu + cfg.emsrb_upgrade_z_scale * z_upg * all_sig)
    y_basic_budget = y_basic_slots * prior.mean_base_cost_all * cfg.emsrb_budget_buffer_mult

    return {
        "y1_slots": y1_slots,
        "y1_budget": y1_budget,
        "y12_slots": y12_slots,
        "y12_budget": y12_budget,
        "y_basic_slots": y_basic_slots,
        "y_basic_budget": y_basic_budget,
    }


def _decide_nested_protection_emsrb(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
    rem_pools: dict[str, Any],
    state: OnlineDayState,
    prior: HistoricalPrior,
    cfg: PolicyConfig,
) -> dict[str, Any] | None:
    """Policy 2 — Littlewood / EMSR-b multi-class nested budget & capacity protection."""
    if not feasible_opts:
        return None

    hour = int(order["order_hour"])
    prio = str(order["customer_priority"])
    prot = _compute_emsrb_protection_levels(hour, state.arrived_in_current_hour, prior, cfg)

    rem_budget = float(rem_pools["daily_remediation_budget_usd"])
    rem_basic_slots = int(rem_pools["total_slots"]["A"]) + int(rem_pools["total_slots"]["D"])

    # Nested protection threshold for basic admission of this class
    if prio == "P1_VIP":
        req_budget_reserve = 0.0
        req_slot_reserve = 0.0
    elif prio == "P2_CORPORATE":
        req_budget_reserve = prot["y1_budget"]
        req_slot_reserve = prot["y1_slots"]
    else:
        req_budget_reserve = prot["y12_budget"]
        req_slot_reserve = prot["y12_slots"]

    # Identify cheapest-budget basic option
    cheapest = min(feasible_opts, key=lambda o: (float(o["extra_cost_usd"]), float(o["solver_obj_cost_usd"])))
    base_cost = float(cheapest["extra_cost_usd"])

    # Check if basic admission violates higher-class nested protection
    rem_budget_after_base = rem_budget - base_cost
    uses_basic_slot = cheapest["action_code"] in ("A", "D")
    rem_slots_after_base = rem_basic_slots - (1 if uses_basic_slot else 0)
    if prio != "P1_VIP":
        if rem_budget_after_base < req_budget_reserve - 1e-7:
            return None
        if uses_basic_slot and rem_slots_after_base < math.floor(req_slot_reserve):
            return None

    # Determine which options are allowed without violating basic-fulfillment upgrade protection
    upgrade_floor = prot["y_basic_budget"] * (
        cfg.emsrb_vip_upgrade_floor_ratio if prio == "P1_VIP" else 1.0
    )
    allowed_opts: list[dict[str, Any]] = [cheapest]
    for opt in feasible_opts:
        if opt is cheapest:
            continue
        extra = float(opt["extra_cost_usd"])
        # Permit upgrade only if post-action budget still covers protected future basic demand
        if rem_budget - extra >= max(req_budget_reserve, upgrade_floor) - 1e-7:
            # Also protect Shift Supervisor approvals for higher-priority classes
            if (
                opt["approval_authority"] == "Shift Supervisor"
                and prio == "P3_STANDARD"
                and int(rem_pools["max_supervisor_approvals"]) <= math.ceil(prot["y1_slots"] * 0.25)
            ):
                continue
            allowed_opts.append(opt)

    return min(allowed_opts, key=lambda o: (float(o["solver_obj_cost_usd"]), str(o["option_id"])))


def _option_dual_surcharge(
    order: dict[str, Any],
    opt: dict[str, Any],
    duals: dict[str, float],
) -> float:
    ac = opt["action_code"]
    surcharge = duals["budget"] * float(opt["extra_cost_usd"]) + duals[ac]
    if ac == "F":
        surcharge += duals["air_kg"] * float(order["chargeable_weight_kg"])
    auth = opt["approval_authority"]
    if auth == "Shift Supervisor":
        surcharge += duals["sup"]
    elif auth == "Regional Ops Manager":
        surcharge += duals["mgr"]
    return float(surcharge)


def _update_online_duals(
    order: dict[str, Any],
    chosen: dict[str, Any] | None,
    rem_pools: dict[str, Any],
    init_pools: dict[str, Any],
    state: OnlineDayState,
    prior: HistoricalPrior,
    *,
    step_eta: float,
    drift_beta: float,
    max_budget_lambda: float,
    max_slot_lambda: float,
    endgame_relax: float,
    update_mode: Literal["additive", "mirror"] = "mirror",
    approval_scale: float = 0.50,
) -> None:
    """Online Dual Mirror Descent / paced subgradient update on `state.dual_prices`.

    Follows Balseiro, Lu & Mirrokni (2023) dual mirror descent with remaining-horizon
    pacing feedback so shadow prices track true marginal opportunity costs without
    oscillating on small integer approval quotas.
    """
    n_day = max(1.0, prior.mean_daily_exceptions)
    inv_sqrt_n = 1.0 / math.sqrt(n_day)
    elapsed_f = _elapsed_progress_fraction(int(order["order_hour"]), state.arrived_in_current_hour, prior)

    cons: dict[str, float] = {k: 0.0 for k in DUAL_RESOURCE_KEYS}
    if chosen is not None:
        ac = chosen["action_code"]
        cons["budget"] = float(chosen["extra_cost_usd"])
        cons[ac] = 1.0
        if ac == "F":
            cons["air_kg"] = float(order["chargeable_weight_kg"])
        auth = chosen["approval_authority"]
        if auth == "Shift Supervisor":
            cons["sup"] = 1.0
        elif auth == "Regional Ops Manager":
            cons["mgr"] = 1.0

    init_caps: dict[str, float] = {
        "budget": float(init_pools["daily_remediation_budget_usd"]),
        **{a: float(init_pools["total_slots"][a]) for a in rem.ACTION_CODES},
        "air_kg": float(init_pools["total_air_kg_cap"]),
        "sup": float(init_pools["max_supervisor_approvals"]),
        "mgr": float(init_pools["max_manager_approvals"]),
    }
    rem_caps: dict[str, float] = {
        "budget": float(rem_pools["daily_remediation_budget_usd"]),
        **{a: float(rem_pools["total_slots"][a]) for a in rem.ACTION_CODES},
        "air_kg": float(rem_pools["total_air_kg_cap"]),
        "sup": float(rem_pools["max_supervisor_approvals"]),
        "mgr": float(rem_pools["max_manager_approvals"]),
    }

    for k in DUAL_RESOURCE_KEYS:
        cap0 = init_caps[k]
        if cap0 <= 1e-9:
            state.dual_prices[k] = 0.0
            continue
        target_rate = cap0 / n_day
        step_excess = (cons[k] - target_rate) / cap0
        used_frac = 1.0 - rem_caps[k] / cap0
        pacing_drift = used_frac - elapsed_f

        cur_lam = float(state.dual_prices.get(k, 0.0))
        prior_k = float(prior.dual_prior.get(k, 0.0))
        if k in ("sup", "mgr"):
            prior_k *= approval_scale
        floor_scale = 1.5 if k == "budget" else (0.5 if k == "air_kg" else 30.0)
        base_scale = max(prior_k, floor_scale)

        if update_mode == "mirror" and cur_lam > 1e-6:
            # Multiplicative entropic mirror descent step (bounded exponent for numerical safety)
            expo = step_eta * n_day * inv_sqrt_n * step_excess + drift_beta * inv_sqrt_n * pacing_drift
            expo = max(-0.5, min(0.5, expo))
            new_lam = cur_lam * math.exp(expo)
        else:
            new_lam = cur_lam + base_scale * inv_sqrt_n * (
                step_eta * n_day * step_excess + drift_beta * pacing_drift
            )

        # Smooth end-of-day relaxation when surplus capacity remains in final hours
        if elapsed_f >= 0.85 and pacing_drift < -0.05:
            new_lam *= max(0.0, 1.0 - endgame_relax)

        cap_max = max_budget_lambda if k == "budget" else max_slot_lambda
        state.dual_prices[k] = float(min(cap_max, max(0.0, new_lam)))

    state.dual_budget_history.append(state.dual_prices["budget"])


def _decide_online_dual_bid_price(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
    state: OnlineDayState,
) -> dict[str, Any] | None:
    """Policy 3 — Shadow-price / bid-price online primal-dual decision rule."""
    if not feasible_opts:
        return None
    unful_obj = _order_unful_obj(order)
    duals = state.dual_prices

    best_opt: dict[str, Any] | None = None
    best_val = unful_obj
    for opt in feasible_opts:
        val = float(opt["solver_obj_cost_usd"]) + _option_dual_surcharge(order, opt, duals)
        if val < best_val - 1e-9 or (
            abs(val - best_val) <= 1e-9 and best_opt is not None and str(opt["option_id"]) < str(best_opt["option_id"])
        ):
            best_val = val
            best_opt = opt
    return best_opt


def _decide_rolling_horizon_mpc(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
    rem_pools: dict[str, Any],
    state: OnlineDayState,
    prior: HistoricalPrior,
    cfg: PolicyConfig,
) -> dict[str, Any] | None:
    """Policy 4 — Receding-Horizon Stochastic Model Predictive Control (MPC).

    Evaluates every feasible discrete action `x_0 in A_feas(i) U {unresolved}` for the
    current arriving order by solving the exact continuous two-stage future recourse LP
    over `S` historical demand-volume scenarios of prototype future orders subject to
    post-action remaining resources `rem_pools - r(x_0)`. Executes ONLY `x_0*`.

    Exact discrete enumeration over `<= 7` first-stage actions paired with pure HiGHS LP
    recourse eliminates MILP branch-and-bound overhead while guaranteeing the exact
    global optimum of the receding-horizon stochastic program.
    """
    if not feasible_opts:
        return None

    n_rem = _expected_remaining_exceptions(
        int(order["order_hour"]), state.arrived_in_current_hour, prior, include_current=False
    )
    if n_rem <= 0.15 or not prior.mpc_prototypes:
        return _decide_myopic(order, feasible_opts)

    mean_exc = max(1.0, prior.mean_daily_exceptions)
    q_list = cfg.mpc_demand_quantiles[: max(1, cfg.mpc_max_scenarios)]
    scen_mults = [
        max(0.25, (prior.daily_exception_quantiles.get(q, mean_exc) / mean_exc) * cfg.mpc_demand_scale)
        for q in q_list
    ]
    n_scen = len(scen_mults)
    scen_w = 1.0 / n_scen

    prototypes = prior.mpc_prototypes
    n_proto = len(prototypes)
    ac_idx = {a: idx for idx, a in enumerate(rem.ACTION_CODES)}

    # Build reusable future-recourse LP template (same A_eq, A_ub, c across all candidate x_0;
    # only the right-hand side b_ub changes by r(x_0)!)
    c_fut: list[float] = []
    ub_vars: list[float] = []
    eq_r: list[int] = []
    eq_c: list[int] = []
    eq_v: list[float] = []
    ub_r: list[int] = []
    ub_c: list[int] = []
    ub_v: list[float] = []
    b_eq_list: list[float] = []

    col = 0
    for s, mult in enumerate(scen_mults):
        rb = 10 * s
        for k, proto in enumerate(prototypes):
            eq_row = s * n_proto + k
            demand_sk = max(0.0, n_rem * mult * float(proto["share"]))
            b_eq_list.append(demand_sk)
            for pact in proto["actions"]:
                ac = pact["action_code"]
                elig_cap = demand_sk * float(pact["elig_frac"])
                c_fut.append(scen_w * float(pact["solver_obj_cost_usd"]))
                ub_vars.append(elig_cap)

                eq_r.append(eq_row)
                eq_c.append(col)
                eq_v.append(1.0)

                if pact["extra_cost_usd"] > 0.0:
                    ub_r.append(rb + 0)
                    ub_c.append(col)
                    ub_v.append(float(pact["extra_cost_usd"]))
                ub_r.append(rb + 1 + ac_idx[ac])
                ub_c.append(col)
                ub_v.append(1.0)
                if ac == "F" and pact["air_kg"] > 0.0:
                    ub_r.append(rb + 7)
                    ub_c.append(col)
                    ub_v.append(float(pact["air_kg"]))
                if pact["sup_frac"] > 0.0:
                    ub_r.append(rb + 8)
                    ub_c.append(col)
                    ub_v.append(float(pact["sup_frac"]))
                if pact["mgr_frac"] > 0.0:
                    ub_r.append(rb + 9)
                    ub_c.append(col)
                    ub_v.append(float(pact["mgr_frac"]))
                col += 1

            # Prototype unresolved flow (consumes zero resources -> always feasible)
            c_fut.append(scen_w * float(proto["unful_obj_usd"]))
            ub_vars.append(demand_sk)
            eq_r.append(eq_row)
            eq_c.append(col)
            eq_v.append(1.0)
            col += 1

    c_arr = np.asarray(c_fut, dtype=float)
    a_eq = csc_matrix((eq_v, (eq_r, eq_c)), shape=(n_scen * n_proto, col))
    b_eq = np.asarray(b_eq_list, dtype=float)
    a_ub = csc_matrix((ub_v, (ub_r, ub_c)), shape=(10 * n_scen, col))
    bounds_list = [(0.0, u) for u in ub_vars]

    base_caps = np.array(
        [
            float(rem_pools["daily_remediation_budget_usd"]),
            *(float(rem_pools["total_slots"][a]) for a in rem.ACTION_CODES),
            float(rem_pools["total_air_kg_cap"]),
            float(rem_pools["max_supervisor_approvals"]),
            float(rem_pools["max_manager_approvals"]),
        ],
        dtype=float,
    )

    def _future_cost(post_caps: np.ndarray) -> float:
        b_ub = np.tile(np.maximum(0.0, post_caps), n_scen)
        lp_res = linprog(
            c=c_arr,
            A_ub=a_ub,
            b_ub=b_ub,
            A_eq=a_eq,
            b_eq=b_eq,
            bounds=bounds_list,
            method="highs",
        )
        if not lp_res.success or lp_res.fun is None:
            return float("inf")
        return float(lp_res.fun)

    cur_cw = float(order["chargeable_weight_kg"])
    best_opt: dict[str, Any] | None = None
    best_total = _order_unful_obj(order) + _future_cost(base_caps)

    for opt in feasible_opts:
        ac = opt["action_code"]
        delta = np.zeros(10, dtype=float)
        delta[0] = float(opt["extra_cost_usd"])
        delta[1 + ac_idx[ac]] = 1.0
        if ac == "F":
            delta[7] = cur_cw
        auth = opt["approval_authority"]
        if auth == "Shift Supervisor":
            delta[8] = 1.0
        elif auth == "Regional Ops Manager":
            delta[9] = 1.0

        val = float(opt["solver_obj_cost_usd"]) + _future_cost(base_caps - delta)
        if val < best_total - 1e-7 or (
            abs(val - best_total) <= 1e-7 and best_opt is not None and str(opt["option_id"]) < str(best_opt["option_id"])
        ):
            best_total = val
            best_opt = opt

    return best_opt


def _decide_hybrid_dual_protection(
    order: dict[str, Any],
    feasible_opts: list[dict[str, Any]],
    rem_pools: dict[str, Any],
    state: OnlineDayState,
    prior: HistoricalPrior,
    cfg: PolicyConfig,
) -> dict[str, Any] | None:
    """Policy 5 — Hybrid Online Dual Shadow-Price + EMSR-b VIP Nested Protection.

    Combines adaptive shadow-price bid-price valuation across all resource constraints
    with EMSR-b VIP/Corporate nested protection floors when remaining budget or low-cost
    capacity enters the scarcity reserve zone.
    """
    if not feasible_opts:
        return None

    hour = int(order["order_hour"])
    prio = str(order["customer_priority"])
    unful_obj = _order_unful_obj(order)
    duals = state.dual_prices

    # Compute VIP/Corporate nested protection reserves
    emsrb_cfg = PolicyConfig(
        name="nested_protection_emsrb",
        emsrb_slot_z_scale=cfg.hybrid_vip_protection_z,
        emsrb_upgrade_z_scale=cfg.hybrid_vip_protection_z,
        emsrb_budget_buffer_mult=cfg.hybrid_vip_barrier_mult,
    )
    prot = _compute_emsrb_protection_levels(hour, state.arrived_in_current_hour, prior, emsrb_cfg)

    rem_budget = float(rem_pools["daily_remediation_budget_usd"])
    rem_basic_slots = int(rem_pools["total_slots"]["A"]) + int(rem_pools["total_slots"]["D"])

    if prio == "P1_VIP":
        budget_floor = 0.0
        slot_floor = 0.0
    elif prio == "P2_CORPORATE":
        budget_floor = prot["y1_budget"]
        slot_floor = prot["y1_slots"]
    else:
        budget_floor = prot["y12_budget"]
        slot_floor = prot["y12_slots"]

    best_opt: dict[str, Any] | None = None
    best_val = unful_obj

    for opt in feasible_opts:
        extra = float(opt["extra_cost_usd"])
        ac = opt["action_code"]
        rem_b_after = rem_budget - extra
        rem_s_after = rem_basic_slots - (1 if ac in ("A", "D") else 0)

        # Hard nested VIP protection gate if enabled and non-VIP would breach VIP/Corp reserve
        if cfg.hybrid_hard_vip_reserve and prio != "P1_VIP":
            if rem_b_after < budget_floor - 1e-7:
                continue
            if ac in ("A", "D") and rem_s_after < math.floor(slot_floor):
                continue

        # Soft scarcity barrier when approaching nested protection reserve
        barrier = 0.0
        if not cfg.hybrid_hard_vip_reserve and prio != "P1_VIP" and budget_floor > 1e-6:
            deficit_b = max(0.0, budget_floor - rem_b_after)
            if deficit_b > 0.0:
                barrier += deficit_b * max(2.0, duals["budget"] * 1.5)
            deficit_s = max(0.0, slot_floor - rem_s_after)
            if ac in ("A", "D") and deficit_s > 0.0:
                barrier += deficit_s * max(100.0, prior.class_mean_salvage_value["P1_VIP"] * 0.25)

        val = float(opt["solver_obj_cost_usd"]) + _option_dual_surcharge(order, opt, duals) + barrier
        if val < best_val - 1e-9 or (
            abs(val - best_val) <= 1e-9 and best_opt is not None and str(opt["option_id"]) < str(best_opt["option_id"])
        ):
            best_val = val
            best_opt = opt

    return best_opt


# =============================================================================
# Same-Objective Exact Accounting Oracle (HiGHS, mip_rel_gap=0.0)
# =============================================================================


def _solve_day_accounting_oracle(
    day: str,
    orders: list[dict[str, Any]],
    *,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    reservation_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Solve the full-day exact accounting-cost lower bound (`cash_oracle`).

    Directly minimizes realized accounting cost:
        sum_{shipped} (buying_rate + extra_cost_usd + sla_penalty_usd)
      + sum_{unresolved} round(selling_rate * unfulfilled_penalty_factor, 2)
    subject to identical daily budget, slot, air-weight, and approval constraints,
    using SciPy HiGHS with `mip_rel_gap=0.0` (exact integer optimality).
    """
    t0_day = time.perf_counter()
    base_orders = [dict(o) for o in orders]
    scaled_orders = rem._apply_demand_multiplier(base_orders, demand_multiplier)

    ov = dict(capacity_overrides or {})
    slot_mult = float(ov.get("slot_multiplier", 1.0))
    cbm_mult = float(ov.get("cbm_multiplier", slot_mult))
    eff_primary_slots = dict(ov.get("primary_slot_caps", rem.PRIMARY_SLOT_CAPS))
    eff_primary_cbm = dict(ov.get("primary_cbm_caps", rem.PRIMARY_CBM_CAPS))
    if abs(slot_mult - 1.0) > 1e-9:
        eff_primary_slots = {m: max(1, math.floor(cap * slot_mult)) for m, cap in eff_primary_slots.items()}
    if abs(cbm_mult - 1.0) > 1e-9:
        eff_primary_cbm = {m: round(cap * cbm_mult, 2) for m, cap in eff_primary_cbm.items()}

    normal_allocation, exception_queue, primary_diag = rem.allocate_primary_day(
        scaled_orders,
        primary_slot_caps=eff_primary_slots,
        primary_cbm_caps=eff_primary_cbm,
        sailing_cancelled=sailing_cancelled,
    )
    pools = rem._resolve_effective_pools(
        capacity_overrides=capacity_overrides,
        prebooked_buffers=prebooked_buffers,
        budget_override_usd=budget_override_usd,
        sailing_cancelled=sailing_cancelled,
    )
    disabled = frozenset(disabled_actions or ())
    allow_res_spot = pools["reserved_slots"]["C"] > 0
    allow_res_air = pools["reserved_slots"]["F"] > 0 and pools["reserved_air_kg_cap"] > 0.0
    options_per_order = [
        rem.generate_action_options(
            o,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled,
            sailing_cancelled=sailing_cancelled,
            allow_reserved_spot=allow_res_spot,
            allow_reserved_air=allow_res_air,
        )
        for o in exception_queue
    ]

    n_exc = len(exception_queue)
    chosen: list[dict[str, Any] | None] = [None] * n_exc
    mip_gap: float = 0.0
    solver_status = "OPTIMAL"

    if n_exc > 0:
        has_reserved_c_split = pools["reserved_slots"]["C"] > 0 and any(
            opt["option_id"] == "C_RESERVED" for opts in options_per_order for opt in opts
        )
        has_reserved_f_split = pools["reserved_slots"]["F"] > 0 and any(
            opt["option_id"] == "F_RESERVED" for opts in options_per_order for opt in opts
        )

        rows_i: list[int] = []
        cols_j: list[int] = []
        vals: list[float] = []
        c_obj: list[float] = []
        var_map: list[tuple[int, dict[str, Any] | None]] = []

        row_base = n_exc
        ac_idx = {a: idx for idx, a in enumerate(rem.ACTION_CODES)}
        col = 0

        for i, order in enumerate(exception_queue):
            cw = float(order["chargeable_weight_kg"])
            buying = float(order["buying_rate"])
            selling = float(order["selling_rate"])
            priority = str(order["customer_priority"])
            unful_cash = round(selling * rem.UNFULFILLED_PENALTY_FACTOR[priority], 2)

            for opt in options_per_order[i]:
                ac = opt["action_code"]
                c_obj.append(buying + float(opt["extra_cost_usd"]) + float(opt["sla_penalty_usd"]))
                rows_i.append(i)
                cols_j.append(col)
                vals.append(1.0)

                rows_i.append(row_base + ac_idx[ac])
                cols_j.append(col)
                vals.append(1.0)

                if ac == "F":
                    rows_i.append(row_base + 6)
                    cols_j.append(col)
                    vals.append(cw)

                rows_i.append(row_base + 7)
                cols_j.append(col)
                vals.append(float(opt["extra_cost_usd"]))

                if opt["approval_authority"] == "Shift Supervisor":
                    rows_i.append(row_base + 8)
                    cols_j.append(col)
                    vals.append(1.0)
                elif opt["approval_authority"] == "Regional Ops Manager":
                    rows_i.append(row_base + 9)
                    cols_j.append(col)
                    vals.append(1.0)

                if has_reserved_c_split:
                    if opt["option_id"] == "C_RESERVED":
                        rows_i.append(row_base + 10)
                        cols_j.append(col)
                        vals.append(1.0)
                    elif ac == "C":
                        rows_i.append(row_base + 11)
                        cols_j.append(col)
                        vals.append(1.0)

                if has_reserved_f_split:
                    if opt["option_id"] == "F_RESERVED":
                        rows_i.append(row_base + 12)
                        cols_j.append(col)
                        vals.append(1.0)
                        rows_i.append(row_base + 14)
                        cols_j.append(col)
                        vals.append(cw)
                    elif ac == "F":
                        rows_i.append(row_base + 13)
                        cols_j.append(col)
                        vals.append(1.0)

                var_map.append((i, opt))
                col += 1

            c_obj.append(unful_cash)
            rows_i.append(i)
            cols_j.append(col)
            vals.append(1.0)
            var_map.append((i, None))
            col += 1

        ub_extra = [float(pools["total_slots"][a]) for a in rem.ACTION_CODES] + [
            float(pools["total_air_kg_cap"]),
            float(pools["daily_remediation_budget_usd"]),
            float(pools["max_supervisor_approvals"]),
            float(pools["max_manager_approvals"]),
            float(pools["reserved_slots"]["C"]) if has_reserved_c_split else 1e9,
            float(pools["unreserved_slots"]["C"]) if has_reserved_c_split else 1e9,
            float(pools["reserved_slots"]["F"]) if has_reserved_f_split else 1e9,
            float(pools["unreserved_slots"]["F"]) if has_reserved_f_split else 1e9,
            float(pools["reserved_air_kg_cap"]) if has_reserved_f_split else 1e9,
        ]
        n_rows = row_base + len(ub_extra)
        lb = np.array([1.0] * n_exc + [0.0] * len(ub_extra), dtype=float)
        ub = np.array([1.0] * n_exc + ub_extra, dtype=float)
        mat = csc_matrix((vals, (rows_i, cols_j)), shape=(n_rows, col))
        milp_res = milp(
            c=np.asarray(c_obj, dtype=float),
            integrality=np.ones(col, dtype=int),
            bounds=Bounds(0.0, 1.0),
            constraints=LinearConstraint(mat, lb, ub),
            options={"mip_rel_gap": 0.0},
        )
        if not milp_res.success:
            raise RuntimeError(f"HiGHS accounting oracle MILP failed: {milp_res.message}")
        mip_gap = float(getattr(milp_res, "mip_gap", 0.0) or 0.0)
        for j, val in enumerate(milp_res.x):
            if val > 0.5:
                i, opt = var_map[j]
                chosen[i] = opt

    remediation_actions: list[dict[str, Any]] = []
    unresolved_orders: list[dict[str, Any]] = []
    action_counts = Counter({a: 0 for a in rem.ACTION_CODES})
    approval_counts = Counter(
        {"Ops Specialist (Auto)": 0, "Shift Supervisor": 0, "Regional Ops Manager": 0}
    )
    air_kg_used = 0.0
    for order, opt in zip(exception_queue, chosen, strict=True):
        if opt is None:
            unresolved_orders.append(rem._build_unresolved_record(order))
        else:
            remediation_actions.append(rem._build_remediated_record(order, opt))
            action_counts[opt["action_code"]] += 1
            approval_counts[opt["approval_authority"]] += 1
            if opt["action_code"] == "F":
                air_kg_used += float(order["chargeable_weight_kg"])

    exc_reason_counts = Counter(o["exception_reason"] for o in exception_queue)
    all_orders = normal_allocation + remediation_actions + unresolved_orders
    total_orders = len(all_orders)
    shipped_orders = normal_allocation + remediation_actions

    total_selling_revenue_usd = round(sum(float(o["selling_rate"]) for o in all_orders), 2)
    total_buying_cost_usd = round(sum(float(o["buying_rate"]) for o in shipped_orders), 2)
    total_remediation_cost_usd = round(sum(float(a["extra_cost_usd"]) for a in remediation_actions), 2)
    total_sla_penalty_usd = round(sum(float(o["sla_penalty_usd"]) for o in shipped_orders), 2)
    total_unresolved_penalty_usd = round(sum(float(u["unfulfilled_penalty_usd"]) for u in unresolved_orders), 2)
    reservation_cost_r = round(float(reservation_cost_usd), 2)
    total_cost_usd = round(
        total_buying_cost_usd
        + total_remediation_cost_usd
        + total_sla_penalty_usd
        + total_unresolved_penalty_usd
        + reservation_cost_r,
        2,
    )
    net_gross_profit_usd = round(total_selling_revenue_usd - total_cost_usd, 2)
    baseline_gross_profit_usd = round(
        sum(float(o["selling_rate"]) - float(o["buying_rate"]) for o in all_orders), 2
    )
    baseline_gross_margin_pct = (
        round(baseline_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_pct = (
        round(net_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_change_pct = round(gross_margin_pct - baseline_gross_margin_pct, 2)
    unfulfilled_order_ratio = round(len(unresolved_orders) / total_orders, 6) if total_orders > 0 else 0.0

    res = {
        "day": day,
        "lane": rem.LANE_NAME,
        "is_sample_business_parameters": rem.IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": rem.PARAMETER_SOURCE,
        "arrival_mode": ACCOUNTING_ORACLE_POLICY,
        "solver_status": solver_status,
        "mip_gap": mip_gap,
        "solver_ms": round((time.perf_counter() - t0_day) * 1000.0, 2),
        "total_orders": total_orders,
        "normal_allocation": normal_allocation,
        "remediation_actions": remediation_actions,
        "unresolved_orders": unresolved_orders,
        "action_counts": dict(action_counts),
        "approval_counts": dict(approval_counts),
        "exception_reason_counts": dict(exc_reason_counts),
        "carrier_capacity": {
            **primary_diag,
            "remediation_pools": pools,
            "air_kg_used": round(air_kg_used, 1),
            "budget_used_usd": total_remediation_cost_usd,
        },
        "accounting": {
            "total_orders": total_orders,
            "normal_count": len(normal_allocation),
            "remediated_count": len(remediation_actions),
            "unresolved_count": len(unresolved_orders),
            "total_selling_revenue_usd": total_selling_revenue_usd,
            "total_buying_cost_usd": total_buying_cost_usd,
            "total_remediation_cost_usd": total_remediation_cost_usd,
            "total_sla_penalty_usd": total_sla_penalty_usd,
            "total_unresolved_penalty_usd": total_unresolved_penalty_usd,
            "reservation_cost_usd": reservation_cost_r,
            "total_cost_usd": total_cost_usd,
            "net_gross_profit_usd": net_gross_profit_usd,
            "baseline_gross_profit_usd": baseline_gross_profit_usd,
            "baseline_gross_margin_pct": baseline_gross_margin_pct,
            "gross_margin_pct": gross_margin_pct,
            "gross_margin_change_pct": gross_margin_change_pct,
            "unfulfilled_order_ratio": unfulfilled_order_ratio,
        },
    }
    return _attach_online_telemetry(res, policy_name=ACCOUNTING_ORACLE_POLICY, latencies_ms=[], depletion_info=None)


# =============================================================================
# Unified Day-Level Online & Oracle Solver
# =============================================================================


def solve_day_online_policy(
    day: str,
    orders: list[dict[str, Any]],
    *,
    policy: str | PolicyConfig,
    prior: HistoricalPrior | None = None,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    reservation_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Solve a single day under any of the 6 online policies, wave baselines, or offline oracles.

    Returns the exact Chain-Copilot accounting schema augmented with online telemetry:
      - `solver_obj_total_usd`: exact risk-adjusted optimization objective
      - `mip_gap`: solver relative MIP gap when applicable (float or None)
      - `decision_latencies_ms`: per-exception-order decision latency list
      - `premature_budget_depleted`: bool (depleted before 70% intraday progress)
      - `premature_resource_depleted`: bool (budget or low-cost capacity depleted < 70% progress)
      - `vip_total_count`, `vip_fulfilled_count`
    """
    cfg = PolicyConfig(name=policy) if isinstance(policy, str) else policy
    pname = cfg.name

    if pname == ACCOUNTING_ORACLE_POLICY:
        return _solve_day_accounting_oracle(
            day,
            orders,
            capacity_overrides=capacity_overrides,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            prebooked_buffers=prebooked_buffers,
            demand_multiplier=demand_multiplier,
            sailing_cancelled=sailing_cancelled,
            budget_override_usd=budget_override_usd,
            reservation_cost_usd=reservation_cost_usd,
        )

    # Delegate offline oracle and reference wave baselines to canonical implementations
    if pname in ("offline_clairvoyant", "offline_clairvoyant_exact"):
        backend: Literal["cp_sat", "highs"] = (
            "highs" if pname == "offline_clairvoyant_exact" else cfg.oracle_solver_backend
        )
        captured_gaps: list[float] = []
        if backend == "highs":
            orig_milp = rem.milp

            def _wrapped_milp(*args: Any, **kwargs: Any) -> Any:
                out_m = orig_milp(*args, **kwargs)
                if hasattr(out_m, "mip_gap") and out_m.mip_gap is not None:
                    captured_gaps.append(float(out_m.mip_gap))
                return out_m

            rem.milp = _wrapped_milp  # type: ignore[assignment]
            try:
                res = rem.solve_day_remediation(
                    day,
                    orders,
                    capacity_overrides=capacity_overrides,
                    rate_multipliers=rate_multipliers,
                    disabled_actions=disabled_actions,
                    prebooked_buffers=prebooked_buffers,
                    demand_multiplier=demand_multiplier,
                    sailing_cancelled=sailing_cancelled,
                    budget_override_usd=budget_override_usd,
                    policy_mode="optimal",
                    solver_backend=backend,
                    reservation_cost_usd=reservation_cost_usd,
                )
            finally:
                rem.milp = orig_milp  # type: ignore[assignment]
            res["mip_gap"] = max(captured_gaps) if captured_gaps else 0.0
        else:
            res = rem.solve_day_remediation(
                day,
                orders,
                capacity_overrides=capacity_overrides,
                rate_multipliers=rate_multipliers,
                disabled_actions=disabled_actions,
                prebooked_buffers=prebooked_buffers,
                demand_multiplier=demand_multiplier,
                sailing_cancelled=sailing_cancelled,
                budget_override_usd=budget_override_usd,
                policy_mode="optimal",
                solver_backend=backend,
                reservation_cost_usd=reservation_cost_usd,
            )
            res["mip_gap"] = None
        return _attach_online_telemetry(res, policy_name=pname, latencies_ms=[], depletion_info=None)

    if pname in ("online_wave_4h", "online_wave_8h"):
        res = fa.solve_day_remediation_online(
            day,
            orders,
            arrival_mode=pname,  # type: ignore[arg-type]
            capacity_overrides=capacity_overrides,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            prebooked_buffers=prebooked_buffers,
            demand_multiplier=demand_multiplier,
            sailing_cancelled=sailing_cancelled,
            budget_override_usd=budget_override_usd,
            reservation_cost_usd=reservation_cost_usd,
        )
        res["mip_gap"] = None
        return _attach_online_telemetry(res, policy_name=pname, latencies_ms=[], depletion_info=None)

    if pname not in ONLINE_POLICY_NAMES:
        raise ValueError(f"Unknown policy name: {pname!r}")
    if pname != "myopic_online" and prior is None:
        raise ValueError(f"Policy {pname!r} requires a strictly causal HistoricalPrior")

    t0_day = time.perf_counter()
    base_orders = [dict(o) for o in orders]
    scaled_orders = rem._apply_demand_multiplier(base_orders, demand_multiplier)

    ov = dict(capacity_overrides or {})
    slot_mult = float(ov.get("slot_multiplier", 1.0))
    cbm_mult = float(ov.get("cbm_multiplier", slot_mult))
    eff_primary_slots = dict(ov.get("primary_slot_caps", rem.PRIMARY_SLOT_CAPS))
    eff_primary_cbm = dict(ov.get("primary_cbm_caps", rem.PRIMARY_CBM_CAPS))
    if abs(slot_mult - 1.0) > 1e-9:
        eff_primary_slots = {m: max(1, math.floor(cap * slot_mult)) for m, cap in eff_primary_slots.items()}
    if abs(cbm_mult - 1.0) > 1e-9:
        eff_primary_cbm = {m: round(cap * cbm_mult, 2) for m, cap in eff_primary_cbm.items()}

    normal_allocation, exception_queue, primary_diag = rem.allocate_primary_day(
        scaled_orders,
        primary_slot_caps=eff_primary_slots,
        primary_cbm_caps=eff_primary_cbm,
        sailing_cancelled=sailing_cancelled,
    )
    exception_queue.sort(key=lambda o: (int(o["order_hour"]), str(o["order_id"])))

    original_pools = rem._resolve_effective_pools(
        capacity_overrides=capacity_overrides,
        prebooked_buffers=prebooked_buffers,
        budget_override_usd=budget_override_usd,
        sailing_cancelled=sailing_cancelled,
    )
    rem_pools = copy.deepcopy(original_pools)
    disabled = frozenset(disabled_actions or ())
    rm = dict(rate_multipliers or {})
    mult_c = float(rm.get("C", 1.0))
    mult_f = float(rm.get("F", 1.0))

    # Initialize strictly causal intraday state
    state = OnlineDayState()
    if pname in ("online_dual_bid_price", "hybrid_dual_protection") and prior is not None:
        scale = cfg.dual_prior_scale if pname == "online_dual_bid_price" else cfg.hybrid_dual_prior_scale
        app_scale = (
            cfg.dual_approval_scale if pname == "online_dual_bid_price" else cfg.hybrid_dual_approval_scale
        )
        state.dual_prices = {
            k: float(prior.dual_prior.get(k, 0.0)) * scale * (app_scale if k in ("sup", "mgr") else 1.0)
            for k in DUAL_RESOURCE_KEYS
        }
        state.dual_budget_history.append(state.dual_prices["budget"])

    remediation_actions: list[dict[str, Any]] = []
    unresolved_orders: list[dict[str, Any]] = []
    latencies_ms: list[float] = []

    init_budget = float(original_pools["daily_remediation_budget_usd"])
    init_low_slots = int(original_pools["total_slots"]["A"]) + int(original_pools["total_slots"]["D"])
    budget_deplete_idx: int | None = None
    cap_deplete_idx: int | None = None
    budget_deplete_hour: int | None = None
    budget_low_threshold = min(20.0, 0.05 * init_budget) if init_budget > 0.0 else 0.0

    last_hour = -1
    for idx, exc in enumerate(exception_queue):
        cur_hour = int(exc["order_hour"])
        if cur_hour != last_hour:
            state.current_hour = cur_hour
            state.arrived_in_current_hour = 0
            last_hour = cur_hour

        t_dec0 = time.perf_counter()
        allow_res_spot = rem_pools["reserved_slots"]["C"] > 0
        allow_res_air = rem_pools["reserved_slots"]["F"] > 0 and rem_pools["reserved_air_kg_cap"] > 0.0
        split_c = allow_res_spot and mult_c > 1.0 + 1e-9
        split_f = allow_res_air and mult_f > 1.0 + 1e-9

        opts = rem.generate_action_options(
            exc,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled,
            sailing_cancelled=sailing_cancelled,
            allow_reserved_spot=allow_res_spot,
            allow_reserved_air=allow_res_air,
        )
        feasible_opts = _feasible_options(exc, opts, rem_pools, split_c=split_c, split_f=split_f)

        if pname == "myopic_online":
            chosen = _decide_myopic(exc, feasible_opts)
        elif pname == "dynamic_budget_pacing":
            assert prior is not None
            chosen = _decide_dynamic_budget_pacing(
                exc, feasible_opts, rem_pools, original_pools, state, prior, cfg
            )
        elif pname == "nested_protection_emsrb":
            assert prior is not None
            chosen = _decide_nested_protection_emsrb(exc, feasible_opts, rem_pools, state, prior, cfg)
        elif pname == "online_dual_bid_price":
            chosen = _decide_online_dual_bid_price(exc, feasible_opts, state)
        elif pname == "rolling_horizon_mpc":
            assert prior is not None
            chosen = _decide_rolling_horizon_mpc(exc, feasible_opts, rem_pools, state, prior, cfg)
        else:  # hybrid_dual_protection
            assert prior is not None
            chosen = _decide_hybrid_dual_protection(exc, feasible_opts, rem_pools, state, prior, cfg)

        # Apply irreversible online commitment & update causal intraday state
        if chosen is None:
            unresolved_orders.append(rem._build_unresolved_record(exc))
        else:
            fa._decrement_remaining_pools(exc, chosen, rem_pools, split_c=split_c, split_f=split_f)
            state.budget_spent_usd = round(state.budget_spent_usd + float(chosen["extra_cost_usd"]), 4)
            remediation_actions.append(rem._build_remediated_record(exc, chosen))

        state.arrived_exceptions += 1
        state.arrived_in_current_hour += 1

        if pname == "online_dual_bid_price" and prior is not None:
            _update_online_duals(
                exc,
                chosen,
                rem_pools,
                original_pools,
                state,
                prior,
                step_eta=cfg.dual_step_eta,
                drift_beta=cfg.dual_drift_beta,
                max_budget_lambda=cfg.dual_max_budget_lambda,
                max_slot_lambda=cfg.dual_max_slot_lambda,
                endgame_relax=cfg.dual_endgame_relax,
                update_mode=cfg.dual_update_mode,
                approval_scale=cfg.dual_approval_scale,
            )
        elif pname == "hybrid_dual_protection" and prior is not None:
            _update_online_duals(
                exc,
                chosen,
                rem_pools,
                original_pools,
                state,
                prior,
                step_eta=cfg.hybrid_dual_step_eta,
                drift_beta=cfg.hybrid_dual_drift_beta,
                max_budget_lambda=cfg.dual_max_budget_lambda,
                max_slot_lambda=cfg.dual_max_slot_lambda,
                endgame_relax=cfg.dual_endgame_relax,
                update_mode=cfg.dual_update_mode,
                approval_scale=cfg.hybrid_dual_approval_scale,
            )

        latencies_ms.append((time.perf_counter() - t_dec0) * 1000.0)

        # Ex-post depletion telemetry (never read by policy)
        if (
            init_budget > 0.0
            and budget_deplete_idx is None
            and float(rem_pools["daily_remediation_budget_usd"]) < budget_low_threshold
        ):
            budget_deplete_idx = idx + 1
            budget_deplete_hour = cur_hour
        if init_low_slots > 0 and cap_deplete_idx is None:
            rem_low = int(rem_pools["total_slots"]["A"]) + int(rem_pools["total_slots"]["D"])
            if rem_low <= 0:
                cap_deplete_idx = idx + 1

    # Exact Chain-Copilot accounting
    action_counts = Counter({a: 0 for a in rem.ACTION_CODES})
    approval_counts = Counter(
        {"Ops Specialist (Auto)": 0, "Shift Supervisor": 0, "Regional Ops Manager": 0}
    )
    air_kg_used = 0.0
    for rec in remediation_actions:
        action_counts[rec["action_code"]] += 1
        approval_counts[rec["approval_authority"]] += 1
        if rec["action_code"] == "F":
            air_kg_used += float(rec["chargeable_weight_kg"])

    exc_reason_counts = Counter(o["exception_reason"] for o in exception_queue)
    all_orders = normal_allocation + remediation_actions + unresolved_orders
    total_orders = len(all_orders)
    shipped_orders = normal_allocation + remediation_actions

    total_selling_revenue_usd = round(sum(float(o["selling_rate"]) for o in all_orders), 2)
    total_buying_cost_usd = round(sum(float(o["buying_rate"]) for o in shipped_orders), 2)
    total_remediation_cost_usd = round(sum(float(a["extra_cost_usd"]) for a in remediation_actions), 2)
    total_sla_penalty_usd = round(sum(float(o["sla_penalty_usd"]) for o in shipped_orders), 2)
    total_unresolved_penalty_usd = round(sum(float(u["unfulfilled_penalty_usd"]) for u in unresolved_orders), 2)
    reservation_cost_r = round(float(reservation_cost_usd), 2)
    total_cost_usd = round(
        total_buying_cost_usd
        + total_remediation_cost_usd
        + total_sla_penalty_usd
        + total_unresolved_penalty_usd
        + reservation_cost_r,
        2,
    )
    net_gross_profit_usd = round(total_selling_revenue_usd - total_cost_usd, 2)
    baseline_gross_profit_usd = round(
        sum(float(o["selling_rate"]) - float(o["buying_rate"]) for o in all_orders), 2
    )
    baseline_gross_margin_pct = (
        round(baseline_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_pct = (
        round(net_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_change_pct = round(gross_margin_pct - baseline_gross_margin_pct, 2)
    unfulfilled_order_ratio = round(len(unresolved_orders) / total_orders, 6) if total_orders > 0 else 0.0

    accounting = {
        "total_orders": total_orders,
        "normal_count": len(normal_allocation),
        "remediated_count": len(remediation_actions),
        "unresolved_count": len(unresolved_orders),
        "total_selling_revenue_usd": total_selling_revenue_usd,
        "total_buying_cost_usd": total_buying_cost_usd,
        "total_remediation_cost_usd": total_remediation_cost_usd,
        "total_sla_penalty_usd": total_sla_penalty_usd,
        "total_unresolved_penalty_usd": total_unresolved_penalty_usd,
        "reservation_cost_usd": reservation_cost_r,
        "total_cost_usd": total_cost_usd,
        "net_gross_profit_usd": net_gross_profit_usd,
        "baseline_gross_profit_usd": baseline_gross_profit_usd,
        "baseline_gross_margin_pct": baseline_gross_margin_pct,
        "gross_margin_pct": gross_margin_pct,
        "gross_margin_change_pct": gross_margin_change_pct,
        "unfulfilled_order_ratio": unfulfilled_order_ratio,
    }

    n_exc = len(exception_queue)
    b_prog = (budget_deplete_idx / n_exc) if (budget_deplete_idx is not None and n_exc > 0) else 1.0
    c_prog = (cap_deplete_idx / n_exc) if (cap_deplete_idx is not None and n_exc > 0) else 1.0
    depletion_info = {
        "budget_depletion_progress": round(float(b_prog), 4),
        "capacity_depletion_progress": round(float(c_prog), 4),
        "budget_depletion_hour": budget_deplete_hour,
        "premature_budget_depleted": bool(n_exc > 0 and b_prog < 0.70),
        "premature_resource_depleted": bool(n_exc > 0 and min(b_prog, c_prog) < 0.70),
        "budget_utilization_pct": round(total_remediation_cost_usd / init_budget * 100.0, 2)
        if init_budget > 0.0
        else 0.0,
        "dual_budget_init": round(float(state.dual_budget_history[0]), 4)
        if state.dual_budget_history
        else None,
        "dual_budget_final": round(float(state.dual_budget_history[-1]), 4)
        if state.dual_budget_history
        else None,
    }

    res = {
        "day": day,
        "lane": rem.LANE_NAME,
        "is_sample_business_parameters": rem.IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": rem.PARAMETER_SOURCE,
        "arrival_mode": pname,
        "solver_status": pname.upper(),
        "mip_gap": None,
        "solver_ms": round((time.perf_counter() - t0_day) * 1000.0, 2),
        "total_orders": total_orders,
        "normal_allocation": normal_allocation,
        "remediation_actions": remediation_actions,
        "unresolved_orders": unresolved_orders,
        "action_counts": dict(action_counts),
        "approval_counts": dict(approval_counts),
        "exception_reason_counts": dict(exc_reason_counts),
        "carrier_capacity": {
            **primary_diag,
            "remediation_pools": original_pools,
            "air_kg_used": round(air_kg_used, 1),
            "budget_used_usd": total_remediation_cost_usd,
        },
        "accounting": accounting,
    }
    return _attach_online_telemetry(res, policy_name=pname, latencies_ms=latencies_ms, depletion_info=depletion_info)


def _attach_online_telemetry(
    res: dict[str, Any],
    *,
    policy_name: str,
    latencies_ms: list[float],
    depletion_info: dict[str, Any] | None,
) -> dict[str, Any]:
    all_orders = res["normal_allocation"] + res["remediation_actions"] + res["unresolved_orders"]
    vip_total = sum(1 for o in all_orders if o["customer_priority"] == "P1_VIP")
    vip_unres = sum(1 for o in res["unresolved_orders"] if o["customer_priority"] == "P1_VIP")
    vip_fulfilled = vip_total - vip_unres

    if depletion_info is None:
        pools = res["carrier_capacity"]["remediation_pools"]
        init_b = float(pools["daily_remediation_budget_usd"])
        used_b = float(res["accounting"]["total_remediation_cost_usd"])
        depletion_info = {
            "budget_depletion_progress": None,
            "capacity_depletion_progress": None,
            "budget_depletion_hour": None,
            "premature_budget_depleted": False,
            "premature_resource_depleted": False,
            "budget_utilization_pct": round(used_b / init_b * 100.0, 2) if init_b > 0.0 else 0.0,
            "dual_budget_init": None,
            "dual_budget_final": None,
        }

    res["policy_name"] = policy_name
    res["solver_obj_total_usd"] = compute_solver_objective(res)
    res["vip_total_count"] = vip_total
    res["vip_fulfilled_count"] = vip_fulfilled
    res["vip_unresolved_count"] = vip_unres
    res["decision_latencies_ms"] = latencies_ms
    res["online_telemetry"] = depletion_info
    return res


# =============================================================================
# Multi-Day Causal Horizon Evaluator
# =============================================================================


def evaluate_policy_horizon(
    eval_orders_by_day: dict[str, list[dict[str, Any]]],
    history_orders_by_day: dict[str, list[dict[str, Any]]],
    *,
    policy: str | PolicyConfig,
    prebooked_buffers: dict[str, float] | None = None,
    reservation_cost_usd: float = 0.0,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    day_kwargs_fn: Any | None = None,
    rolling_window_days: int = 30,
    update_history_causally: bool = True,
    verify_constraints: bool = True,
) -> dict[str, Any]:
    """Evaluate a policy chronologically across `eval_orders_by_day` with strict causality.

    When `update_history_causally=True`, each completed day `d` is appended to the
    trailing historical buffer ONLY AFTER day `d` finishes, so day `d+1` can adapt
    to distribution shifts using strictly past days `<= d` (zero leakage).
    """
    cfg = PolicyConfig(name=policy) if isinstance(policy, str) else policy
    pname = cfg.name
    eval_days = sorted(eval_orders_by_day)
    if not eval_days:
        raise ValueError("eval_orders_by_day must be non-empty")

    # Enforce strict temporal separation between initial history and evaluation start
    hist_pool: dict[str, list[dict[str, Any]]] = {
        d: list(orders) for d, orders in history_orders_by_day.items() if d < eval_days[0]
    }
    if (
        pname
        not in (
            "offline_clairvoyant",
            "offline_clairvoyant_exact",
            ACCOUNTING_ORACLE_POLICY,
            "online_wave_4h",
            "online_wave_8h",
            "myopic_online",
        )
        and not hist_pool
    ):
        raise ValueError("Need at least 1 historical day strictly earlier than eval start")

    needs_prior = pname in (
        "dynamic_budget_pacing",
        "nested_protection_emsrb",
        "online_dual_bid_price",
        "rolling_horizon_mpc",
        "hybrid_dual_protection",
    )

    # Cache per-day LP dual solves and per-day history summaries keyed by endowment signature
    dual_cache_by_sig: dict[str, dict[str, dict[str, float]]] = {}
    day_summary_cache_by_sig: dict[str, dict[str, dict[str, Any]]] = {}
    cached_frozen_prior: dict[str, HistoricalPrior] = {}

    rows: list[dict[str, Any]] = []
    all_latencies: list[float] = []
    total_actions = Counter({a: 0 for a in rem.ACTION_CODES})
    t0 = time.perf_counter()

    for day in eval_days:
        day_kw = dict(day_kwargs_fn(day)) if day_kwargs_fn is not None else {}
        cap_ov = day_kw.get("capacity_overrides", capacity_overrides)
        r_mult = day_kw.get("rate_multipliers", rate_multipliers)
        dis_act = day_kw.get("disabled_actions", disabled_actions)
        d_mult = float(day_kw.get("demand_multiplier", demand_multiplier))
        s_canc = bool(day_kw.get("sailing_cancelled", sailing_cancelled))
        b_ov = day_kw.get("budget_override_usd", budget_override_usd)

        prior: HistoricalPrior | None = None
        if needs_prior:
            init_pools = rem._resolve_effective_pools(
                capacity_overrides=cap_ov,
                prebooked_buffers=prebooked_buffers,
                budget_override_usd=b_ov,
                sailing_cancelled=s_canc,
            )
            ov_dict = dict(cap_ov or {})
            slot_mult = float(ov_dict.get("slot_multiplier", 1.0))
            cbm_mult = float(ov_dict.get("cbm_multiplier", slot_mult))
            eff_p_slots = dict(ov_dict.get("primary_slot_caps", rem.PRIMARY_SLOT_CAPS))
            eff_p_cbm = dict(ov_dict.get("primary_cbm_caps", rem.PRIMARY_CBM_CAPS))
            if abs(slot_mult - 1.0) > 1e-9:
                eff_p_slots = {m: max(1, math.floor(c * slot_mult)) for m, c in eff_p_slots.items()}
            if abs(cbm_mult - 1.0) > 1e-9:
                eff_p_cbm = {m: round(c * cbm_mult, 2) for m, c in eff_p_cbm.items()}

            # Note: under stress shocks (like demand_surge), pre-dispatch prior sees nominal history
            # unless the regime is a known day-start endowment change (budget / slot cap / cancellation).
            sig = (
                f"{init_pools['daily_remediation_budget_usd']:.2f}|"
                f"{tuple(init_pools['total_slots'][a] for a in rem.ACTION_CODES)}|"
                f"{slot_mult:.3f}|{int(s_canc)}|{sorted((r_mult or {}).items())}"
            )
            if not update_history_causally and sig in cached_frozen_prior:
                prior = cached_frozen_prior[sig]
            else:
                d_cache = dual_cache_by_sig.setdefault(sig, {})
                ds_sig = f"{slot_mult:.3f}|{int(s_canc)}|{sorted((r_mult or {}).items())}"
                ds_cache = day_summary_cache_by_sig.setdefault(ds_sig, {})
                prior = build_historical_prior(
                    hist_pool,
                    init_pools=init_pools,
                    primary_slot_caps=eff_p_slots,
                    primary_cbm_caps=eff_p_cbm,
                    rate_multipliers=r_mult,
                    disabled_actions=dis_act,
                    sailing_cancelled=s_canc,
                    demand_multiplier=1.0,  # Strictly pre-shock nominal demand history
                    window_days=rolling_window_days,
                    dual_cache=d_cache,
                    day_summary_cache=ds_cache,
                )
                if not update_history_causally:
                    cached_frozen_prior[sig] = prior

        res = solve_day_online_policy(
            day,
            eval_orders_by_day[day],
            policy=cfg,
            prior=prior,
            capacity_overrides=cap_ov,
            rate_multipliers=r_mult,
            disabled_actions=dis_act,
            prebooked_buffers=prebooked_buffers,
            demand_multiplier=d_mult,
            sailing_cancelled=s_canc,
            budget_override_usd=b_ov,
            reservation_cost_usd=reservation_cost_usd,
        )
        if verify_constraints:
            fa.check_day_result(res)

        rec = fa._day_record_from_result(res)
        rec["solver_obj_total_usd"] = res["solver_obj_total_usd"]
        rec["solver_status"] = res.get("solver_status")
        rec["mip_gap"] = res.get("mip_gap")
        rec["vip_total_count"] = res["vip_total_count"]
        rec["vip_fulfilled_count"] = res["vip_fulfilled_count"]
        rec["premature_budget_depleted"] = res["online_telemetry"]["premature_budget_depleted"]
        rec["premature_resource_depleted"] = res["online_telemetry"]["premature_resource_depleted"]
        rec["budget_depletion_progress"] = res["online_telemetry"]["budget_depletion_progress"]
        rec["budget_utilization_pct"] = res["online_telemetry"]["budget_utilization_pct"]
        rec["dual_budget_init"] = res["online_telemetry"]["dual_budget_init"]
        rec["dual_budget_final"] = res["online_telemetry"]["dual_budget_final"]
        rec["action_counts"] = dict(res["action_counts"])
        rows.append(rec)
        all_latencies.extend(res["decision_latencies_ms"])
        total_actions.update(res["action_counts"])

        # Strictly causal update: day `day` enters history ONLY AFTER its decisions are finalized
        if update_history_causally:
            hist_pool[day] = list(eval_orders_by_day[day])

    elapsed = time.perf_counter() - t0
    summary = fa.summarize_daily_rows(rows, eval_seconds=elapsed)
    vip_tot = sum(int(r["vip_total_count"]) for r in rows)
    vip_ful = sum(int(r["vip_fulfilled_count"]) for r in rows)
    prem_b = sum(1 for r in rows if r["premature_budget_depleted"])
    prem_r = sum(1 for r in rows if r["premature_resource_depleted"])
    lat_arr = np.asarray(all_latencies, dtype=float)
    gaps = [float(r["mip_gap"]) for r in rows if r.get("mip_gap") is not None]
    status_counts = dict(Counter(str(r.get("solver_status", "UNKNOWN")) for r in rows))
    day_ms_arr = np.asarray([float(r.get("solver_ms", 0.0)) for r in rows], dtype=float)

    summary.update(
        {
            "policy": pname,
            "mean_solver_obj_usd": round(float(np.mean([r["solver_obj_total_usd"] for r in rows])), 2),
            "total_solver_obj_usd": round(float(np.sum([r["solver_obj_total_usd"] for r in rows])), 2),
            "vip_total_count": vip_tot,
            "vip_fulfilled_count": vip_ful,
            "vip_fulfillment_rate_pct": round(vip_ful / vip_tot * 100.0, 4) if vip_tot > 0 else 100.0,
            "fulfillment_rate_pct": round(float(summary["fulfilled_order_ratio"]) * 100.0, 4),
            "premature_budget_depletion_days": prem_b,
            "premature_budget_depletion_rate_pct": round(prem_b / len(rows) * 100.0, 2),
            "premature_resource_depletion_days": prem_r,
            "premature_resource_depletion_rate_pct": round(prem_r / len(rows) * 100.0, 2),
            "mean_budget_utilization_pct": round(
                float(np.mean([r["budget_utilization_pct"] for r in rows])), 2
            ),
            "decision_latency_p50_ms": round(float(np.quantile(lat_arr, 0.50)), 4) if lat_arr.size else None,
            "decision_latency_p95_ms": round(float(np.quantile(lat_arr, 0.95)), 4) if lat_arr.size else None,
            "decision_latency_mean_ms": round(float(np.mean(lat_arr)), 4) if lat_arr.size else None,
            "day_solve_p95_ms": round(float(np.percentile(day_ms_arr, 95)), 3) if day_ms_arr.size else 0.0,
            "solver_status_counts": status_counts,
            "nonzero_gap_days": sum(1 for g in gaps if g > 1e-10),
            "max_mip_gap": float(max(gaps)) if gaps else None,
            "action_counts_total": dict(total_actions),
        }
    )
    return {"summary": summary, "daily_rows": rows}


# =============================================================================
# Step-by-Step Intraday Decision Trace for Interactive Replay Lab
# =============================================================================


def _map_priority_tier_code(order: dict[str, Any]) -> str:
    """Map customer priority + commercial value to intuitive P1..P4 operational tier."""
    prio = str(order.get("customer_priority", "P3_STANDARD"))
    if prio == "P1_VIP":
        return "P1"
    if prio == "P2_CORPORATE":
        return "P2"
    if float(order.get("selling_rate", 0.0)) >= 350.0:
        return "P3"
    return "P4"


def _build_rationale(
    pname: str,
    chosen: dict[str, Any] | None,
    feasible_opts: list[dict[str, Any]],
    *,
    rem_budget_before: float,
    shadow_budget: float,
    opportunity_cost: float,
) -> tuple[str, str]:
    """Return `(rationale_code, rationale_en)` explaining the exact policy choice."""
    if not feasible_opts:
        if rem_budget_before < 18.0:
            return (
                "budget_exhausted",
                "Remaining remediation budget exhausted; order left unresolved.",
            )
        return (
            "capacity_exhausted",
            "No feasible carrier slot or approval quota remains; order left unresolved.",
        )

    myopic_best = min(
        feasible_opts, key=lambda o: (float(o["solver_obj_cost_usd"]), str(o["option_id"]))
    )
    if chosen is None:
        if pname == "nested_protection_emsrb":
            return (
                "emsrb_reserved_for_vip",
                "Deferred by EMSR-b nested protection to preserve scarce budget/slots for higher-priority arrivals.",
            )
        if pname == "dynamic_budget_pacing":
            return (
                "pacing_throttled",
                "Deferred by intraday CDF budget pacing envelope to prevent premature budget depletion.",
            )
        if pname in ("online_dual_bid_price", "hybrid_dual_protection"):
            return (
                "dual_threshold_rejected",
                f"Shadow-priced cost (lambda_B={shadow_budget:.2f}, opp_cost=${opportunity_cost:.1f}) exceeded non-fulfillment penalty.",
            )
        if pname == "rolling_horizon_mpc":
            return (
                "mpc_future_value_exceeded",
                "Receding-horizon LP valued remaining resources higher for forecasted future arrivals.",
            )
        return ("unresolved_optimal", "Leaving order unresolved minimized full-day recourse objective.")

    ac = chosen["action_code"]
    if pname == "myopic_online":
        return (
            "myopic_single_order_min",
            f"Greedy single-order optimum selected Action {ac} (${chosen['extra_cost_usd']:.2f}) with zero shadow price on future scarcity.",
        )
    if chosen["option_id"] != myopic_best["option_id"]:
        saved_budget = float(myopic_best["extra_cost_usd"]) - float(chosen["extra_cost_usd"])
        if pname == "dynamic_budget_pacing":
            return (
                "pacing_downgraded_upgrade",
                f"Intraday CDF pacing capped spend, selecting Action {ac} over {myopic_best['action_code']} (saving ${saved_budget:.2f} budget).",
            )
        if pname == "nested_protection_emsrb":
            return (
                "emsrb_protected_upgrade_floor",
                f"EMSR-b basic-fulfillment reserve selected Action {ac} over {myopic_best['action_code']} (preserving ${saved_budget:.2f} for later orders).",
            )
        if pname in ("online_dual_bid_price", "hybrid_dual_protection"):
            return (
                "dual_steered_budget_efficient",
                f"Shadow price lambda_B={shadow_budget:.2f} (opp_cost=${opportunity_cost:.1f}) steered choice to budget-efficient Action {ac} over {myopic_best['action_code']}.",
            )
        if pname == "rolling_horizon_mpc":
            return (
                "mpc_receding_horizon_steered",
                f"Receding-horizon stochastic LP preserved ${saved_budget:.2f} budget for future arrivals by selecting Action {ac} over {myopic_best['action_code']}.",
            )
        return (
            "oracle_global_reallocation",
            f"Offline Clairvoyant globally allocated Action {ac} instead of myopic {myopic_best['action_code']}.",
        )
    return (
        "aligned_best_feasible",
        f"Selected Action {ac} (${chosen['extra_cost_usd']:.2f}); marginal risk reduction justified resource consumption.",
    )


def trace_day_online_policy(
    day: str,
    orders: list[dict[str, Any]],
    *,
    policy: str | PolicyConfig,
    prior: HistoricalPrior | None = None,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    reservation_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Replay a single day and return exact per-order step traces + 24-hour trajectory.

    Uses the exact same causal decision kernels as `solve_day_online_policy` (or the
    Offline Clairvoyant assignment replayed chronologically for benchmark comparison).
    """
    cfg = PolicyConfig(name=policy) if isinstance(policy, str) else policy
    pname = cfg.name
    if pname not in (*ONLINE_POLICY_NAMES, "offline_clairvoyant", "offline_clairvoyant_exact", ACCOUNTING_ORACLE_POLICY):
        raise ValueError(f"Unsupported replay policy: {pname!r}")
    if pname not in ("myopic_online", "offline_clairvoyant", "offline_clairvoyant_exact", ACCOUNTING_ORACLE_POLICY) and prior is None:
        raise ValueError(f"Policy {pname!r} requires a HistoricalPrior")

    base_orders = [dict(o) for o in orders]
    scaled_orders = rem._apply_demand_multiplier(base_orders, demand_multiplier)

    ov = dict(capacity_overrides or {})
    slot_mult = float(ov.get("slot_multiplier", 1.0))
    cbm_mult = float(ov.get("cbm_multiplier", slot_mult))
    eff_primary_slots = dict(ov.get("primary_slot_caps", rem.PRIMARY_SLOT_CAPS))
    eff_primary_cbm = dict(ov.get("primary_cbm_caps", rem.PRIMARY_CBM_CAPS))
    if abs(slot_mult - 1.0) > 1e-9:
        eff_primary_slots = {m: max(1, math.floor(cap * slot_mult)) for m, cap in eff_primary_slots.items()}
    if abs(cbm_mult - 1.0) > 1e-9:
        eff_primary_cbm = {m: round(cap * cbm_mult, 2) for m, cap in eff_primary_cbm.items()}

    normal_allocation, exception_queue, _primary_diag = rem.allocate_primary_day(
        scaled_orders,
        primary_slot_caps=eff_primary_slots,
        primary_cbm_caps=eff_primary_cbm,
        sailing_cancelled=sailing_cancelled,
    )
    exception_queue.sort(key=lambda o: (int(o["order_hour"]), str(o["order_id"])))

    original_pools = rem._resolve_effective_pools(
        capacity_overrides=capacity_overrides,
        prebooked_buffers=prebooked_buffers,
        budget_override_usd=budget_override_usd,
        sailing_cancelled=sailing_cancelled,
    )
    rem_pools = copy.deepcopy(original_pools)
    disabled = frozenset(disabled_actions or ())
    rm = dict(rate_multipliers or {})
    mult_c = float(rm.get("C", 1.0))
    mult_f = float(rm.get("F", 1.0))

    # For offline oracle replay, pre-solve the full-day optimal assignment map
    oracle_action_by_id: dict[str, str | None] = {}
    if pname in ("offline_clairvoyant", "offline_clairvoyant_exact", ACCOUNTING_ORACLE_POLICY):
        oracle_res = solve_day_online_policy(
            day,
            orders,
            policy=cfg,
            capacity_overrides=capacity_overrides,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            prebooked_buffers=prebooked_buffers,
            demand_multiplier=demand_multiplier,
            sailing_cancelled=sailing_cancelled,
            budget_override_usd=budget_override_usd,
            reservation_cost_usd=reservation_cost_usd,
        )
        for rec in oracle_res["remediation_actions"]:
            oid_suf = "_RESERVED" if rec.get("used_prebooked_buffer") and rec["action_code"] in ("C", "F") else ""
            oracle_action_by_id[str(rec["order_id"])] = f"{rec['action_code']}{oid_suf}"
        for rec in oracle_res["unresolved_orders"]:
            oracle_action_by_id[str(rec["order_id"])] = None

    state = OnlineDayState()
    if pname in ("online_dual_bid_price", "hybrid_dual_protection") and prior is not None:
        scale = cfg.dual_prior_scale if pname == "online_dual_bid_price" else cfg.hybrid_dual_prior_scale
        app_scale = (
            cfg.dual_approval_scale if pname == "online_dual_bid_price" else cfg.hybrid_dual_approval_scale
        )
        state.dual_prices = {
            k: float(prior.dual_prior.get(k, 0.0)) * scale * (app_scale if k in ("sup", "mgr") else 1.0)
            for k in DUAL_RESOURCE_KEYS
        }
        state.dual_budget_history.append(state.dual_prices["budget"])

    init_budget = float(original_pools["daily_remediation_budget_usd"])
    init_total_slots = int(sum(original_pools["total_slots"].values()))
    budget_low_threshold = min(20.0, 0.05 * init_budget) if init_budget > 0.0 else 0.0

    steps: list[dict[str, Any]] = []
    remediation_actions: list[dict[str, Any]] = []
    unresolved_orders: list[dict[str, Any]] = []
    budget_exhausted_hour: int | None = None
    budget_exhausted_step: int | None = None
    capacity_exhausted_hour: int | None = None
    capacity_exhausted_step: int | None = None

    last_hour = -1
    for idx, exc in enumerate(exception_queue):
        cur_hour = int(exc["order_hour"])
        if cur_hour != last_hour:
            state.current_hour = cur_hour
            state.arrived_in_current_hour = 0
            last_hour = cur_hour

        allow_res_spot = rem_pools["reserved_slots"]["C"] > 0
        allow_res_air = rem_pools["reserved_slots"]["F"] > 0 and rem_pools["reserved_air_kg_cap"] > 0.0
        split_c = allow_res_spot and mult_c > 1.0 + 1e-9
        split_f = allow_res_air and mult_f > 1.0 + 1e-9

        all_opts = rem.generate_action_options(
            exc,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled,
            sailing_cancelled=sailing_cancelled,
            allow_reserved_spot=allow_res_spot,
            allow_reserved_air=allow_res_air,
        )
        feasible_opts = _feasible_options(exc, all_opts, rem_pools, split_c=split_c, split_f=split_f)
        feasible_ids = {o["option_id"] for o in feasible_opts}
        rem_budget_before = float(rem_pools["daily_remediation_budget_usd"])

        t_dec0 = time.perf_counter()
        if pname in ("offline_clairvoyant", "offline_clairvoyant_exact", ACCOUNTING_ORACLE_POLICY):
            target_oid = oracle_action_by_id.get(str(exc["order_id"]))
            chosen = next((o for o in all_opts if o["option_id"] == target_oid), None)
        elif pname == "myopic_online":
            chosen = _decide_myopic(exc, feasible_opts)
        elif pname == "dynamic_budget_pacing":
            assert prior is not None
            chosen = _decide_dynamic_budget_pacing(
                exc, feasible_opts, rem_pools, original_pools, state, prior, cfg
            )
        elif pname == "nested_protection_emsrb":
            assert prior is not None
            chosen = _decide_nested_protection_emsrb(exc, feasible_opts, rem_pools, state, prior, cfg)
        elif pname == "online_dual_bid_price":
            chosen = _decide_online_dual_bid_price(exc, feasible_opts, state)
        elif pname == "rolling_horizon_mpc":
            assert prior is not None
            chosen = _decide_rolling_horizon_mpc(exc, feasible_opts, rem_pools, state, prior, cfg)
        else:
            assert prior is not None
            chosen = _decide_hybrid_dual_protection(exc, feasible_opts, rem_pools, state, prior, cfg)
        dec_ms = round((time.perf_counter() - t_dec0) * 1000.0, 4)

        # Compute interpretable shadow price & opportunity cost BEFORE pool decrement
        if pname in ("online_dual_bid_price", "hybrid_dual_protection"):
            shadow_b = float(state.dual_prices.get("budget", 0.0))
            opp_cost = _option_dual_surcharge(exc, chosen, state.dual_prices) if chosen is not None else 0.0
        elif prior is not None and pname in ("rolling_horizon_mpc", "offline_clairvoyant", "offline_clairvoyant_exact", ACCOUNTING_ORACLE_POLICY):
            shadow_b = float(prior.dual_prior.get("budget", 0.0))
            opp_cost = shadow_b * float(chosen["extra_cost_usd"]) if chosen is not None else 0.0
        elif prior is not None and pname in ("dynamic_budget_pacing", "nested_protection_emsrb"):
            # Implied scarcity multiplier from remaining budget vs remaining expected base demand
            n_rem_cur = _expected_remaining_exceptions(cur_hour, state.arrived_in_current_hour, prior, include_current=True)
            req_b = max(1.0, n_rem_cur * prior.mean_base_cost_all)
            scarcity_ratio = max(0.0, req_b / max(1.0, rem_budget_before) - 0.5)
            shadow_b = round(min(20.0, float(prior.dual_prior.get("budget", 1.5)) * scarcity_ratio), 3)
            opp_cost = shadow_b * float(chosen["extra_cost_usd"]) if chosen is not None else 0.0
        else:
            shadow_b = 0.0
            opp_cost = 0.0

        rationale_code, rationale_en = _build_rationale(
            pname,
            chosen,
            feasible_opts,
            rem_budget_before=rem_budget_before,
            shadow_budget=shadow_b,
            opportunity_cost=opp_cost,
        )

        # Commit decision
        if chosen is None:
            unres_rec = rem._build_unresolved_record(exc)
            unresolved_orders.append(unres_rec)
            est_cost = 0.0
            sla_pen = 0.0
            unful_pen = float(unres_rec["unfulfilled_penalty_usd"])
            chosen_obj = _order_unful_obj(exc)
            chosen_code = "UNRESOLVED"
            chosen_label = "Unresolved (Deferred / Escalated)"
            approval_auth = "Escalated (Unresolved)"
            approval_req = True
        else:
            fa._decrement_remaining_pools(exc, chosen, rem_pools, split_c=split_c, split_f=split_f)
            state.budget_spent_usd = round(state.budget_spent_usd + float(chosen["extra_cost_usd"]), 4)
            rem_rec = rem._build_remediated_record(exc, chosen)
            remediation_actions.append(rem_rec)
            est_cost = float(chosen["extra_cost_usd"])
            sla_pen = float(chosen["sla_penalty_usd"])
            unful_pen = 0.0
            chosen_obj = float(chosen["solver_obj_cost_usd"])
            chosen_code = str(chosen["action_code"])
            chosen_label = str(chosen["action_label"])
            approval_auth = str(chosen["approval_authority"])
            approval_req = approval_auth != "Ops Specialist (Auto)"

        state.arrived_exceptions += 1
        state.arrived_in_current_hour += 1

        if pname == "online_dual_bid_price" and prior is not None:
            _update_online_duals(
                exc,
                chosen,
                rem_pools,
                original_pools,
                state,
                prior,
                step_eta=cfg.dual_step_eta,
                drift_beta=cfg.dual_drift_beta,
                max_budget_lambda=cfg.dual_max_budget_lambda,
                max_slot_lambda=cfg.dual_max_slot_lambda,
                endgame_relax=cfg.dual_endgame_relax,
                update_mode=cfg.dual_update_mode,
                approval_scale=cfg.dual_approval_scale,
            )
        elif pname == "hybrid_dual_protection" and prior is not None:
            _update_online_duals(
                exc,
                chosen,
                rem_pools,
                original_pools,
                state,
                prior,
                step_eta=cfg.hybrid_dual_step_eta,
                drift_beta=cfg.hybrid_dual_drift_beta,
                max_budget_lambda=cfg.dual_max_budget_lambda,
                max_slot_lambda=cfg.dual_max_slot_lambda,
                endgame_relax=cfg.dual_endgame_relax,
                update_mode=cfg.dual_update_mode,
                approval_scale=cfg.hybrid_dual_approval_scale,
            )

        rem_budget_after = float(rem_pools["daily_remediation_budget_usd"])
        rem_standby_after = int(rem_pools["total_slots"]["A"])
        rem_total_slots_after = int(sum(rem_pools["total_slots"].values()))

        if init_budget > 0.0 and budget_exhausted_step is None and rem_budget_after < budget_low_threshold:
            budget_exhausted_step = idx
            budget_exhausted_hour = cur_hour
        if (
            capacity_exhausted_step is None
            and (int(rem_pools["total_slots"]["A"]) + int(rem_pools["total_slots"]["D"])) <= 0
        ):
            capacity_exhausted_step = idx
            capacity_exhausted_hour = cur_hour

        # Candidate action table for UI inspection
        candidates = [
            {
                "option_id": str(opt["option_id"]),
                "action_code": str(opt["action_code"]),
                "action_label": str(opt["action_label"]),
                "extra_cost_usd": float(opt["extra_cost_usd"]),
                "sla_penalty_usd": float(opt["sla_penalty_usd"]),
                "solver_obj_cost_usd": round(float(opt["solver_obj_cost_usd"]), 2),
                "residual_delay_risk": float(opt["residual_delay_risk"]),
                "transit_delta_days": opt["transit_delta_days"],
                "approval_authority": str(opt["approval_authority"]),
                "approval_required": str(opt["approval_authority"]) != "Ops Specialist (Auto)",
                "feasible": opt["option_id"] in feasible_ids,
                "selected": chosen is not None and opt["option_id"] == chosen["option_id"],
            }
            for opt in all_opts
        ]

        order_date_str = str(exc.get("order_date", f"{day} {cur_hour:02d}:00:00"))
        hhmm = order_date_str[11:16] if len(order_date_str) >= 16 else f"{cur_hour:02d}:00"
        forecast_cum = (
            round(float(prior.intraday_hour_cdf[cur_hour]) * prior.mean_daily_exceptions, 2)
            if prior is not None
            else float(idx + 1)
        )

        steps.append(
            {
                "step_index": idx,
                "order_id": str(exc["order_id"]),
                "order_hour": cur_hour,
                "timestamp": hhmm,
                "priority_tier": _map_priority_tier_code(exc),
                "customer_priority": str(exc["customer_priority"]),
                "shipping_mode": str(exc["shipping_mode"]),
                "cbm": float(exc["cbm"]),
                "selling_rate_usd": float(exc["selling_rate"]),
                "buying_rate_usd": float(exc["buying_rate"]),
                "base_delay_risk": float(exc["base_delay_risk"]),
                "exception_reason": str(exc.get("exception_reason", "high_delay_risk")),
                "deadline_eta": str(exc["original_eta"]),
                "promised_transit_days": int(exc["promised_transit_days"]),
                "cutoff_hour": int(rem.TIER_CUTOFFS[str(exc["shipping_mode"])]),
                "candidate_actions": candidates,
                "recommended_action": chosen_code,
                "recommended_action_label": chosen_label,
                "estimated_cost_usd": round(est_cost, 2),
                "sla_penalty_usd": round(sla_pen, 2),
                "unfulfilled_penalty_usd": round(unful_pen, 2),
                "solver_obj_cost_usd": round(chosen_obj, 2),
                "opportunity_cost_usd": round(float(opp_cost), 2),
                "shadow_price_budget": round(float(shadow_b), 4),
                "approval_authority": approval_auth,
                "approval_required": approval_req,
                "rationale_code": rationale_code,
                "rationale_en": rationale_en,
                "decision_latency_ms": dec_ms,
                "remaining_budget_usd": round(rem_budget_after, 2),
                "remaining_standby_slots": rem_standby_after,
                "remaining_total_slots": rem_total_slots_after,
                "cumulative_budget_spent_usd": round(state.budget_spent_usd, 2),
                "cumulative_arrivals": idx + 1,
                "forecast_cumulative_arrivals": forecast_cum,
            }
        )

    # Build 24-hour trajectory (00:00..23:00)
    hourly_timeline: list[dict[str, Any]] = []
    cum_actual = 0
    last_rem_b = init_budget
    last_rem_slots = init_total_slots
    last_rem_standby = int(original_pools["total_slots"]["A"])
    last_shadow = float(state.dual_budget_history[0]) if state.dual_budget_history else (
        float(prior.dual_prior.get("budget", 0.0)) if prior is not None else 0.0
    )
    steps_by_hour: dict[int, list[dict[str, Any]]] = {}
    for st in steps:
        steps_by_hour.setdefault(int(st["order_hour"]), []).append(st)

    for h in range(24):
        h_steps = steps_by_hour.get(h, [])
        if h_steps:
            cum_actual = int(h_steps[-1]["cumulative_arrivals"])
            last_rem_b = float(h_steps[-1]["remaining_budget_usd"])
            last_rem_slots = int(h_steps[-1]["remaining_total_slots"])
            last_rem_standby = int(h_steps[-1]["remaining_standby_slots"])
            last_shadow = float(h_steps[-1]["shadow_price_budget"])
        forecast_h = (
            round(float(prior.intraday_hour_cdf[h]) * prior.mean_daily_exceptions, 2)
            if prior is not None
            else float(cum_actual)
        )
        hourly_timeline.append(
            {
                "hour": h,
                "label": f"{h:02d}:00",
                "actual_cumulative_demand": cum_actual,
                "forecast_cumulative_demand": forecast_h,
                "remaining_budget_usd": round(last_rem_b, 2),
                "remaining_capacity_slots": last_rem_slots,
                "remaining_standby_slots": last_rem_standby,
                "shadow_price_budget": round(last_shadow, 4),
            }
        )

    # Exact day-level summary matching solve_day_online_policy accounting
    all_orders = normal_allocation + remediation_actions + unresolved_orders
    shipped = normal_allocation + remediation_actions
    tot_rev = round(sum(float(o["selling_rate"]) for o in all_orders), 2)
    tot_buy = round(sum(float(o["buying_rate"]) for o in shipped), 2)
    tot_rem = round(sum(float(a["extra_cost_usd"]) for a in remediation_actions), 2)
    tot_sla = round(sum(float(o["sla_penalty_usd"]) for o in shipped), 2)
    tot_unful = round(sum(float(u["unfulfilled_penalty_usd"]) for u in unresolved_orders), 2)
    res_fee = round(float(reservation_cost_usd), 2)
    tot_cost = round(tot_buy + tot_rem + tot_sla + tot_unful + res_fee, 2)
    solver_obj = compute_solver_objective(
        {"remediation_actions": remediation_actions, "unresolved_orders": unresolved_orders}
    )
    vip_tot = sum(1 for o in all_orders if o["customer_priority"] == "P1_VIP")
    vip_unres = sum(1 for o in unresolved_orders if o["customer_priority"] == "P1_VIP")

    return {
        "day": day,
        "policy": pname,
        "init_budget_usd": round(init_budget, 2),
        "init_total_slots": init_total_slots,
        "init_standby_slots": int(original_pools["total_slots"]["A"]),
        "total_orders": len(all_orders),
        "normal_count": len(normal_allocation),
        "exception_count": len(exception_queue),
        "remediated_count": len(remediation_actions),
        "unresolved_count": len(unresolved_orders),
        "fulfillment_rate_pct": round((1.0 - len(unresolved_orders) / len(all_orders)) * 100.0, 2)
        if all_orders
        else 100.0,
        "vip_fulfillment_rate_pct": round((1.0 - vip_unres / vip_tot) * 100.0, 2) if vip_tot else 100.0,
        "total_selling_revenue_usd": tot_rev,
        "total_cost_usd": tot_cost,
        "total_remediation_cost_usd": tot_rem,
        "total_sla_penalty_usd": tot_sla,
        "total_unresolved_penalty_usd": tot_unful,
        "solver_obj_total_usd": solver_obj,
        "budget_exhausted_hour": budget_exhausted_hour,
        "budget_exhausted_step": budget_exhausted_step,
        "capacity_exhausted_hour": capacity_exhausted_hour,
        "capacity_exhausted_step": capacity_exhausted_step,
        "hourly_timeline": hourly_timeline,
        "steps": steps,
    }
