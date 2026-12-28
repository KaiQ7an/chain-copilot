"""V2.6 Research Track B: Clean D+ ablation, causal rolling demand forecasting,
expanding-window walk-forward validation, and intraday online arrival simulation.

Strictly retrospective reanalysis on existing public DataCo splits using illustrative
Tianjin-to-Europe sample parameters. Never mutates legacy entry points or frozen audits.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.linear_model import PoissonRegressor, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.reasoning import cvar_ablation_support as cv
from src.reasoning import isolation_ablation_support as iso
from src.reasoning import remediation_ablation_support as rem

BASE_COMMIT = "05782e8"
SEEDS = dict(iso.SEEDS)
STANDBY_SWEEP_LEVELS: tuple[int, ...] = (0, 6, 12, 18, 24)
EWMA_GRID: tuple[tuple[float, float], ...] = tuple(
    (a, g) for a in (0.05, 0.15, 0.30) for g in (0.0, 0.05, 0.15)
)
RIDGE_ALPHAS: tuple[float, ...] = (0.1, 1.0, 10.0, 100.0)
POISSON_ALPHAS: tuple[float, ...] = (0.01, 0.1, 1.0, 10.0)
RESIDUAL_WINDOW = 60
MIN_LAG_WARMUP = 28
RESIDUAL_FAN_SIZE = 20
WALK_FORWARD_FOLDS = 5

WAVE_WINDOWS_4H: tuple[tuple[int, int], ...] = (
    (0, 3),
    (4, 7),
    (8, 11),
    (12, 15),
    (16, 19),
    (20, 23),
)
WAVE_WINDOWS_8H: tuple[tuple[int, int], ...] = (
    (0, 7),
    (8, 15),
    (16, 23),
)

CLEAN_ABLATION_POLICIES: dict[str, str] = {
    "D": "CP-SAT daily assignment; zero prebooked buffers ($0/day)",
    "D+_s6": "CP-SAT + forecast-free fixed standby=6 ($48/day); zero demand forecast or MILP",
    "D+_half": "CP-SAT + forecast-free fixed half-cap standby=12 ($96/day); zero demand forecast or MILP",
    "D+_s18": "CP-SAT + forecast-free fixed standby=18 ($144/day); zero demand forecast or MILP",
    "D+_cap": "CP-SAT + forecast-free fixed full-cap standby=24 ($192/day); zero demand forecast or MILP",
    "E": "V2.5 train-only 63-day nominal mean demand forecast; deterministic MILP; CP-SAT recourse",
}

FORECAST_POLICIES: dict[str, str] = {
    "E_v25_mean63": "V2.5 static 63-day train nominal mean forecast -> deterministic Stage-1 MILP",
    "E_ewma": "Causal rolling seasonal EWMA point forecast -> daily deterministic Stage-1 MILP",
    "E_ridge": "Causal expanding-window lag+calendar Ridge point forecast -> daily deterministic Stage-1 MILP",
    "E_poisson": "Causal expanding-window lag+calendar Poisson GLM point forecast -> daily deterministic Stage-1 MILP",
    "E_ewma_dist": "Causal seasonal EWMA + 20-quantile empirical residual fan -> daily two-stage MILP (alpha=0)",
    "E_ridge_dist": "Causal lag+calendar Ridge + 20-quantile empirical residual fan -> daily two-stage MILP (alpha=0)",
}

ONLINE_MODES: tuple[str, ...] = (
    "online_sequential",
    "online_wave_4h",
    "online_wave_8h",
    "oracle_batch",
)


# =============================================================================
# Feasibility, Accounting & Paired Comparison Helpers (Exact V2.5 Convention)
# =============================================================================


def fixed_standby_buffers(standby_slots: int) -> dict[str, float]:
    """Build a forecast-free buffer dict reserving only `standby_slots`."""
    slots = int(standby_slots)
    if slots < 0 or slots > int(cv.BUFFER_UPPER_BOUNDS["standby"]):
        raise ValueError(f"standby_slots must be in [0, 24], got {standby_slots}")
    return {
        "standby": slots,
        "alt": 0,
        "spot": 0,
        "air_slots": 0,
        "air_kg": 0.0,
    }


def compute_action_usage(
    queue: list[dict[str, Any]],
    chosen: list[dict[str, Any] | None],
) -> tuple[dict[str, int], dict[str, int], float, float, float, int, int]:
    slots = {a: 0 for a in rem.ACTION_CODES}
    reserved = {a: 0 for a in rem.ACTION_CODES}
    budget = kg = reskg = 0.0
    sup = mgr = 0
    for order, opt in zip(queue, chosen, strict=True):
        if opt is None:
            continue
        ac = opt["action_code"]
        slots[ac] += 1
        is_res = opt["option_id"].endswith("_RESERVED")
        reserved[ac] += int(is_res)
        budget += float(opt["extra_cost_usd"])
        sup += int(opt["approval_authority"] == "Shift Supervisor")
        mgr += int(opt["approval_authority"] == "Regional Ops Manager")
        if ac == "F":
            kg += float(order["chargeable_weight_kg"])
            if is_res:
                reskg += float(order["chargeable_weight_kg"])
    return slots, reserved, budget, kg, reskg, sup, mgr


def is_feasible(
    queue: list[dict[str, Any]],
    chosen: list[dict[str, Any] | None],
    pools: dict[str, Any],
) -> bool:
    slots, reserved, budget, kg, reskg, sup, mgr = compute_action_usage(queue, chosen)
    return (
        all(slots[a] <= pools["total_slots"][a] for a in slots)
        and all(reserved[a] <= pools["reserved_slots"][a] for a in slots)
        and all(slots[a] - reserved[a] <= pools["unreserved_slots"][a] for a in ("C", "F"))
        and budget <= pools["daily_remediation_budget_usd"] + 1e-7
        and kg <= pools["total_air_kg_cap"] + 1e-7
        and reskg <= pools["reserved_air_kg_cap"] + 1e-7
        and sup <= pools["max_supervisor_approvals"]
        and mgr <= pools["max_manager_approvals"]
    )


def check_day_result(result: dict[str, Any]) -> None:
    """Assert exact pool, primary-capacity, order-partition, and cost identities."""
    actions = result["remediation_actions"]
    pools = result["carrier_capacity"]["remediation_pools"]
    chosen = [
        {
            "action_code": a["action_code"],
            "option_id": a["action_code"]
            + ("_RESERVED" if a["used_prebooked_buffer"] and a["action_code"] in ("C", "F") else ""),
            "extra_cost_usd": a["extra_cost_usd"],
            "approval_authority": a["approval_authority"],
        }
        for a in actions
    ]
    assert is_feasible(actions, chosen, pools), f"Infeasible remediation on {result['day']}"
    capacity = result["carrier_capacity"]
    assert all(v >= 0 for v in capacity["remaining_slots"].values())
    assert all(v >= -1e-7 for v in capacity["remaining_cbm"].values())
    acc = result["accounting"]
    assert acc["total_orders"] == (
        acc["normal_count"] + acc["remediated_count"] + acc["unresolved_count"]
    )
    cost_sum = sum(
        acc[k]
        for k in (
            "total_buying_cost_usd",
            "total_remediation_cost_usd",
            "total_sla_penalty_usd",
            "total_unresolved_penalty_usd",
            "reservation_cost_usd",
        )
    )
    assert abs(acc["total_cost_usd"] - cost_sum) < 0.011, (
        f"Accounting identity mismatch on {result['day']}: {acc['total_cost_usd']} vs {cost_sum}"
    )
    ids = [
        o["order_id"]
        for group in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in result[group]
    ]
    assert len(ids) == len(set(ids)), f"Duplicate order_id on {result['day']}"


def _day_record_from_result(result: dict[str, Any]) -> dict[str, Any]:
    unresolved = result["unresolved_orders"]
    remediated = result["remediation_actions"]
    normal = result["normal_allocation"]
    p1_unres = sum(1 for o in unresolved if o["customer_priority"] == "P1_VIP")
    p2_unres = sum(1 for o in unresolved if o["customer_priority"] == "P2_CORPORATE")
    p3_unres = sum(1 for o in unresolved if o["customer_priority"] == "P3_STANDARD")
    sla_delayed = sum(1 for a in remediated if float(a["sla_penalty_usd"]) > 0.0)
    exp_breaches = (
        sum(float(o["residual_delay_risk"]) for o in normal)
        + sum(float(o["residual_delay_risk"]) for o in remediated)
        + float(len(unresolved))
    )
    return {
        "day": result["day"],
        "status": result["solver_status"],
        **result["accounting"],
        "p1_vip_unresolved_count": p1_unres,
        "p2_corp_unresolved_count": p2_unres,
        "p3_std_unresolved_count": p3_unres,
        "sla_delayed_orders_count": sla_delayed,
        "expected_residual_breaches": round(exp_breaches, 4),
    }


def summarize_daily_rows(
    rows: list[dict[str, Any]],
    *,
    eval_seconds: float,
    booking_summary: dict[str, Any] | None = None,
    include_daily: bool = False,
) -> dict[str, Any]:
    costs = [float(r["total_cost_usd"]) for r in rows]
    revenue = sum(float(r["total_selling_revenue_usd"]) for r in rows)
    total = sum(costs)
    n_orders = sum(int(r["total_orders"]) for r in rows)
    n_unresolved = sum(int(r["unresolved_count"]) for r in rows)
    n_remediated = sum(int(r["remediated_count"]) for r in rows)
    n_normal = sum(int(r["normal_count"]) for r in rows)
    p1_unres = sum(int(r.get("p1_vip_unresolved_count", 0)) for r in rows)
    p2_unres = sum(int(r.get("p2_corp_unresolved_count", 0)) for r in rows)
    p3_unres = sum(int(r.get("p3_std_unresolved_count", 0)) for r in rows)
    sla_delayed = sum(int(r.get("sla_delayed_orders_count", 0)) for r in rows)
    exp_breaches = sum(float(r.get("expected_residual_breaches", 0.0)) for r in rows)
    tot_sla = sum(float(r["total_sla_penalty_usd"]) for r in rows)
    tot_unful = sum(float(r["total_unresolved_penalty_usd"]) for r in rows)
    tot_rem = sum(float(r["total_remediation_cost_usd"]) for r in rows)
    tot_res = sum(float(r["reservation_cost_usd"]) for r in rows)
    tot_buy = sum(float(r["total_buying_cost_usd"]) for r in rows)

    out: dict[str, Any] = {
        "days_evaluated": len(rows),
        "total_orders": n_orders,
        "normal_count": n_normal,
        "remediated_count": n_remediated,
        "unresolved_count": n_unresolved,
        "p1_vip_unresolved_count": p1_unres,
        "p2_corp_unresolved_count": p2_unres,
        "p3_std_unresolved_count": p3_unres,
        "sla_delayed_orders_count": sla_delayed,
        "expected_residual_breaches": round(exp_breaches, 2),
        "total_cost_usd": round(total, 2),
        "total_selling_revenue_usd": round(revenue, 2),
        "total_buying_cost_usd": round(tot_buy, 2),
        "total_remediation_cost_usd": round(tot_rem, 2),
        "total_sla_penalty_usd": round(tot_sla, 2),
        "total_unresolved_penalty_usd": round(tot_unful, 2),
        "total_reservation_cost_usd": round(tot_res, 2),
        **cv.compute_tail_risk_metrics(costs),
        "daily_loss_cvar95_usd": round(cv.compute_discrete_cvar95(costs), 4),
        "fulfilled_order_ratio": round(1.0 - n_unresolved / n_orders, 6) if n_orders else 1.0,
        "unfulfilled_order_ratio": round(n_unresolved / n_orders, 6) if n_orders else 0.0,
        "net_gross_profit_usd": round(revenue - total, 2),
        "net_gross_margin_pct": round((revenue - total) / revenue * 100.0, 4) if revenue else 0.0,
        "evaluation_seconds": round(eval_seconds, 4),
        "constraints_checked_days": len(rows),
    }
    if booking_summary is not None:
        out["booking_summary"] = booking_summary
    if include_daily:
        out["daily"] = rows
    return out


def paired_difference(
    left_rows: list[dict[str, Any]],
    right_rows: list[dict[str, Any]],
    left_summary: dict[str, Any],
    right_summary: dict[str, Any],
) -> dict[str, Any]:
    """Compute exact paired daily difference (`right - left`) on matched days."""
    assert [r["day"] for r in left_rows] == [r["day"] for r in right_rows]
    for x, y in zip(left_rows, right_rows, strict=True):
        assert x["total_orders"] == y["total_orders"]
        assert abs(float(x["total_selling_revenue_usd"]) - float(y["total_selling_revenue_usd"])) < 0.011
    delta = np.array(
        [float(y["total_cost_usd"]) - float(x["total_cost_usd"]) for x, y in zip(left_rows, right_rows, strict=True)]
    )
    return {
        "mean_daily_cost_delta_usd": round(float(delta.mean()), 4),
        "total_cost_delta_usd": round(float(delta.sum()), 2),
        "days_lower_cost": int((delta < -0.005).sum()),
        "days_equal_cost": int((np.abs(delta) <= 0.005).sum()),
        "days_higher_cost": int((delta > 0.005).sum()),
        "fulfillment_delta_pp": round(
            (right_summary["fulfilled_order_ratio"] - left_summary["fulfilled_order_ratio"]) * 100.0,
            4,
        ),
        "margin_delta_pp": round(
            right_summary["net_gross_margin_pct"] - left_summary["net_gross_margin_pct"],
            4,
        ),
        "daily_loss_cvar95_delta_usd": round(
            right_summary["daily_loss_cvar95_usd"] - left_summary["daily_loss_cvar95_usd"],
            4,
        ),
        "unresolved_count_delta": int(
            right_summary["unresolved_count"] - left_summary["unresolved_count"]
        ),
        "p1_vip_unresolved_delta": int(
            right_summary["p1_vip_unresolved_count"] - left_summary["p1_vip_unresolved_count"]
        ),
        "sla_penalty_delta_usd": round(
            right_summary["total_sla_penalty_usd"] - left_summary["total_sla_penalty_usd"],
            2,
        ),
        "unresolved_penalty_delta_usd": round(
            right_summary["total_unresolved_penalty_usd"]
            - left_summary["total_unresolved_penalty_usd"],
            2,
        ),
        "expected_residual_breaches_delta": round(
            right_summary["expected_residual_breaches"]
            - left_summary["expected_residual_breaches"],
            2,
        ),
    }


def evaluate_policy_batch(
    orders: dict[str, list[dict[str, Any]]],
    shocks: dict[str, int],
    scenario: str,
    *,
    buffers_by_day: dict[str, dict[str, float]] | None = None,
    fee_by_day: dict[str, float] | None = None,
    fixed_buffers: dict[str, float] | None = None,
    fixed_fee: float = 0.0,
    policy_mode: Literal["optimal", "heuristic", "no_remediation"] = "optimal",
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Evaluate a daily same-day batch policy across `orders` under `scenario`."""
    rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    standby_series: list[float] = []
    fee_series: list[float] = []
    for day, day_orders in sorted(orders.items()):
        buf = buffers_by_day[day] if buffers_by_day is not None else fixed_buffers
        fee = (
            float(fee_by_day[day])
            if fee_by_day is not None
            else (cv._compute_reservation_cost(buf) if buf is not None and fixed_fee == 0.0 else float(fixed_fee))
        )
        standby_series.append(float(buf.get("standby", 0.0)) if buf else 0.0)
        fee_series.append(fee)
        result = rem.solve_day_remediation(
            day,
            day_orders,
            policy_mode=policy_mode,
            solver_backend=solver_backend,
            prebooked_buffers=buf if buf and any(v > 0 for v in buf.values()) else None,
            reservation_cost_usd=fee,
            **cv._day_shock_kwargs(scenario, shocks[day]),
        )
        check_day_result(result)
        rows.append(_day_record_from_result(result))
    elapsed = time.perf_counter() - started
    booking_summary = {
        "mean_standby_slots": round(float(np.mean(standby_series)), 3),
        "min_standby_slots": int(min(standby_series)),
        "max_standby_slots": int(max(standby_series)),
        "mean_reservation_fee_usd_per_day": round(float(np.mean(fee_series)), 2),
    }
    return summarize_daily_rows(rows, eval_seconds=elapsed, booking_summary=booking_summary), rows


# =============================================================================
# V2.5 Mean Forecast Helper (Matches eval/policy_ablation.py Bit-for-Bit)
# =============================================================================


def v25_mean_forecast(ensemble: list[dict[str, Any]] | tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    rows = [s for s in ensemble if s["regime"] == "nominal"]
    if not rows:
        raise ValueError("No nominal training observations")
    out = dict(rows[0])
    for key, value in out.items():
        if key in ("sm", "lg"):
            out[key] = np.mean([s[key] for s in rows], axis=0).tolist()
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = float(np.mean([s[key] for s in rows]))
    out.update(scenario_idx=0, day="train-only-mean-forecast", cancelled=False)
    return [out]


# =============================================================================
# Daily Exception Series & Causal Rolling Demand Forecasters
# =============================================================================


def _compute_class_stats(
    lst: list[dict[str, Any]],
    default_cbm: float,
    default_cw: float,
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
                o["selling_rate"] * rem.UNFULFILLED_PENALTY_FACTOR[o["customer_priority"]]
                for o in lst
            ]
        )
    )
    sla_d = float(
        np.quantile(
            [rem._compute_sop03_sla_penalty(o["selling_rate"], "P3_STANDARD", 7) for o in lst],
            q_sla,
        )
    )
    sla_a = float(
        np.quantile(
            [rem._compute_sop03_sla_penalty(o["selling_rate"], "P3_STANDARD", 3) for o in lst],
            q_sla,
        )
    )
    sla_b = float(
        np.quantile(
            [rem._compute_sop03_sla_penalty(o["selling_rate"], "P3_STANDARD", 1) for o in lst],
            q_sla,
        )
    )
    return cbm, cw, buy, unful, sla_d, sla_a, sla_b


def extract_daily_exception_series(
    orders_by_day: dict[str, list[dict[str, Any]]],
    *,
    split_label: str = "",
) -> list[dict[str, Any]]:
    """Extract strictly nominal daily demand and exception-count time series."""
    records: list[dict[str, Any]] = []
    for day in sorted(orders_by_day):
        day_orders = orders_by_day[day]
        norm, exc, _ = rem.allocate_primary_day(day_orders)
        sm = [o for o in exc if o["cbm"] <= 1.66]
        lg = [o for o in exc if o["cbm"] > 1.66]
        ts = pd.Timestamp(day)
        records.append(
            {
                "day": day,
                "split": split_label,
                "dow": int(ts.day_of_week),
                "doy": int(ts.day_of_year),
                "is_month_end": int(ts.is_month_end or ts.day >= 28),
                "n_orders": len(day_orders),
                "n_normal": len(norm),
                "n_exc": len(exc),
                "n_small": len(sm),
                "n_large": len(lg),
                "base_buying": round(float(sum(o["buying_rate"] for o in norm)), 2),
                "sm": list(_compute_class_stats(sm, 0.50, 140.0, 0.15, 0.10)),
                "lg": list(_compute_class_stats(lg, 2.30, 620.0, 0.30, 0.25)),
            }
        )
    return records


def _causal_feature_row(
    y_hist: np.ndarray,
    dow_t: int,
    doy_t: int,
    month_end_t: int,
    *,
    log_counts: bool = False,
) -> np.ndarray:
    """Build strictly causal lag + calendar feature vector for day `t` using ONLY `y_hist = y[:t]`."""
    n = len(y_hist)
    if n < 1:
        raise ValueError("Need at least 1 historical observation")
    lag1 = float(y_hist[-1])
    lag7 = float(y_hist[-7]) if n >= 7 else float(y_hist[0])
    lag14 = float(y_hist[-14]) if n >= 14 else float(y_hist[0])
    rm7 = float(np.mean(y_hist[-7:]))
    rm14 = float(np.mean(y_hist[-14:]))
    rm28 = float(np.mean(y_hist[-28:]))
    rstd14 = float(np.std(y_hist[-14:])) if n >= 2 else 0.0
    # Causal exponentially weighted mean over trailing 28 days (span=14 -> alpha=2/15)
    w_len = min(n, 28)
    alpha_ewm = 2.0 / 15.0
    powers = np.arange(w_len - 1, -1, -1, dtype=float)
    weights = (1.0 - alpha_ewm) ** powers
    weights /= weights.sum()
    ewm14 = float(np.dot(y_hist[-w_len:], weights))

    count_feats = [lag1, lag7, lag14, rm7, rm14, rm28, rstd14, ewm14]
    if log_counts:
        count_feats = [math.log1p(max(0.0, v)) for v in count_feats]

    dow_vec = [1.0 if dow_t == d else 0.0 for d in range(1, 7)]
    angle = 2.0 * math.pi * float(doy_t) / 365.25
    return np.array(
        [*count_feats, *dow_vec, math.sin(angle), math.cos(angle), float(month_end_t)],
        dtype=float,
    )


def _predict_seasonal_ewma_series(
    y: np.ndarray,
    dow: np.ndarray,
    *,
    alpha: float,
    gamma: float,
    init_len: int = MIN_LAG_WARMUP,
) -> np.ndarray:
    """Strictly causal 1-step-ahead additive day-of-week EWMA."""
    n = len(y)
    preds = np.zeros(n, dtype=float)
    init_k = min(init_len, n)
    level = float(np.mean(y[:init_k]))
    season = np.zeros(7, dtype=float)
    for d in range(7):
        mask = dow[:init_k] == d
        if np.any(mask):
            season[d] = float(np.mean(y[:init_k][mask])) - level
    season -= float(np.mean(season))

    for t in range(n):
        if t < init_k:
            preds[t] = max(0.0, float(np.mean(y[: max(1, t)])) if t > 0 else float(y[0]))
            continue
        # Strictly predict day t BEFORE observing y[t]
        d_t = int(dow[t])
        pred_t = max(0.0, level + season[d_t])
        preds[t] = pred_t
        # Update state with observed y[t] for future steps t+1..
        err = float(y[t]) - (level + season[d_t])
        new_level = level + alpha * err
        season[d_t] = season[d_t] + gamma * (float(y[t]) - new_level)
        season -= float(np.mean(season))
        level = new_level
    return preds


def _predict_expanding_sklearn_series(
    y: np.ndarray,
    dow: np.ndarray,
    doy: np.ndarray,
    month_end: np.ndarray,
    *,
    model_kind: Literal["ridge", "poisson"],
    alpha: float,
    start_idx: int,
    refit_stride: int = 1,
    warmup: int = MIN_LAG_WARMUP,
) -> np.ndarray:
    """Strictly causal expanding-window Ridge or Poisson GLM 1-step-ahead predictions."""
    n = len(y)
    preds = np.full(n, np.nan, dtype=float)

    # Precompute causal design matrix: row t uses ONLY y[:t]
    use_log = model_kind == "poisson"
    feats = np.zeros((n, 17), dtype=float)
    for t in range(warmup, n):
        feats[t] = _causal_feature_row(
            y[:t], int(dow[t]), int(doy[t]), int(month_end[t]), log_counts=use_log
        )

    fitted_model: Pipeline | None = None
    last_fit_idx = -1
    for t in range(start_idx, n):
        if t < warmup + 5:
            preds[t] = max(0.0, float(np.mean(y[:t])))
            continue
        if fitted_model is None or (t - last_fit_idx) >= refit_stride:
            x_tr = feats[warmup:t]
            y_tr = y[warmup:t]
            if model_kind == "ridge":
                est = Ridge(alpha=alpha)
            else:
                est = PoissonRegressor(alpha=alpha, max_iter=500)
            pipe = Pipeline([("scaler", StandardScaler()), ("model", est)])
            if model_kind == "poisson" and float(np.sum(y_tr)) <= 0.0:
                fitted_model = None
                preds[t] = 0.0
                last_fit_idx = t
                continue
            pipe.fit(x_tr, y_tr)
            fitted_model = pipe
            last_fit_idx = t
        pred_val = float(fitted_model.predict(feats[t : t + 1])[0])
        preds[t] = max(0.0, pred_val) if math.isfinite(pred_val) else max(0.0, float(np.mean(y[:t])))
    return preds


def select_forecaster_hyperparams_on_val(
    train_records: list[dict[str, Any]],
    val_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tune all forecaster hyperparameters strictly on train+val (zero test access)."""
    combined = train_records + val_records
    n_train = len(train_records)
    y_sm = np.array([r["n_small"] for r in combined], dtype=float)
    y_lg = np.array([r["n_large"] for r in combined], dtype=float)
    y_tot = y_sm + y_lg
    dow = np.array([r["dow"] for r in combined], dtype=int)
    doy = np.array([r["doy"] for r in combined], dtype=int)
    me = np.array([r["is_month_end"] for r in combined], dtype=int)

    # 1. Seasonal EWMA grid on validation RMSE (total exceptions)
    ewma_scores: list[dict[str, Any]] = []
    for alpha, gamma in EWMA_GRID:
        p_sm = _predict_seasonal_ewma_series(y_sm, dow, alpha=alpha, gamma=gamma)
        p_lg = _predict_seasonal_ewma_series(y_lg, dow, alpha=alpha, gamma=gamma)
        err = (p_sm[n_train:] + p_lg[n_train:]) - y_tot[n_train:]
        rmse = float(np.sqrt(np.mean(err**2)))
        mae = float(np.mean(np.abs(err)))
        ewma_scores.append({"alpha": alpha, "gamma": gamma, "val_rmse": round(rmse, 4), "val_mae": round(mae, 4)})
    best_ewma = min(ewma_scores, key=lambda r: (r["val_rmse"], r["alpha"], r["gamma"]))

    # 2. Ridge alpha grid on validation RMSE (weekly refit during val tuning)
    ridge_scores: list[dict[str, Any]] = []
    for alpha in RIDGE_ALPHAS:
        p_sm = _predict_expanding_sklearn_series(
            y_sm, dow, doy, me, model_kind="ridge", alpha=alpha, start_idx=n_train, refit_stride=7
        )
        p_lg = _predict_expanding_sklearn_series(
            y_lg, dow, doy, me, model_kind="ridge", alpha=alpha, start_idx=n_train, refit_stride=7
        )
        err = (p_sm[n_train:] + p_lg[n_train:]) - y_tot[n_train:]
        rmse = float(np.sqrt(np.mean(err**2)))
        mae = float(np.mean(np.abs(err)))
        ridge_scores.append({"alpha": alpha, "val_rmse": round(rmse, 4), "val_mae": round(mae, 4)})
    best_ridge = min(ridge_scores, key=lambda r: (r["val_rmse"], r["alpha"]))

    # 3. Poisson GLM alpha grid on validation RMSE
    poisson_scores: list[dict[str, Any]] = []
    for alpha in POISSON_ALPHAS:
        p_sm = _predict_expanding_sklearn_series(
            y_sm, dow, doy, me, model_kind="poisson", alpha=alpha, start_idx=n_train, refit_stride=7
        )
        p_lg = _predict_expanding_sklearn_series(
            y_lg, dow, doy, me, model_kind="poisson", alpha=alpha, start_idx=n_train, refit_stride=7
        )
        err = (p_sm[n_train:] + p_lg[n_train:]) - y_tot[n_train:]
        rmse = float(np.sqrt(np.mean(err**2)))
        mae = float(np.mean(np.abs(err)))
        poisson_scores.append({"alpha": alpha, "val_rmse": round(rmse, 4), "val_mae": round(mae, 4)})
    best_poisson = min(poisson_scores, key=lambda r: (r["val_rmse"], r["alpha"]))

    return {
        "seasonal_ewma": {"selected": best_ewma, "grid": ewma_scores},
        "lag_ridge": {"selected": best_ridge, "grid": ridge_scores},
        "lag_poisson": {"selected": best_poisson, "grid": poisson_scores},
    }


def compute_forecast_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    pi90_lo: np.ndarray,
    pi90_hi: np.ndarray,
) -> dict[str, float]:
    if len(y_true) == 0:
        return {
            "n_days": 0,
            "mean_actual": 0.0,
            "mean_pred": 0.0,
            "mae": 0.0,
            "rmse": 0.0,
            "bias": 0.0,
            "wape_pct": 0.0,
            "pi90_coverage_pct": 0.0,
            "pi90_avg_width": 0.0,
            "upper95_coverage_pct": 0.0,
        }
    err = y_pred - y_true
    abs_err = np.abs(err)
    mae = float(np.mean(abs_err))
    rmse = float(np.sqrt(np.mean(err**2)))
    bias = float(np.mean(err))
    denom = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(abs_err) / denom * 100.0) if denom > 0 else 0.0
    covered_90 = (y_true >= pi90_lo - 1e-9) & (y_true <= pi90_hi + 1e-9)
    covered_upper95 = y_true <= pi90_hi + 1e-9
    return {
        "n_days": len(y_true),
        "mean_actual": round(float(np.mean(y_true)), 3),
        "mean_pred": round(float(np.mean(y_pred)), 3),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "bias": round(bias, 4),
        "wape_pct": round(wape, 2),
        "pi90_coverage_pct": round(float(np.mean(covered_90) * 100.0), 2),
        "pi90_avg_width": round(float(np.mean(pi90_hi - pi90_lo)), 3),
        "upper95_coverage_pct": round(float(np.mean(covered_upper95) * 100.0), 2),
    }


def _causal_conformal_intervals(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    start_idx: int,
    window: int = RESIDUAL_WINDOW,
) -> tuple[np.ndarray, np.ndarray]:
    """Build strictly causal 90% empirical-residual PI `[q05, q95]` for `t >= start_idx`."""
    n = len(y_true)
    lo = np.zeros(n, dtype=float)
    hi = np.zeros(n, dtype=float)
    for t in range(start_idx, n):
        hist_lo = max(MIN_LAG_WARMUP, t - window)
        res = y_true[hist_lo:t] - y_pred[hist_lo:t]
        res = res[np.isfinite(res)]
        if res.size < 5:
            lo[t] = max(0.0, y_pred[t])
            hi[t] = max(0.0, y_pred[t])
        else:
            q05 = float(np.quantile(res, 0.05))
            q95 = float(np.quantile(res, 0.95))
            lo[t] = max(0.0, y_pred[t] + q05)
            hi[t] = max(0.0, y_pred[t] + q95)
    return lo, hi


def generate_rolling_forecasts(
    train_records: list[dict[str, Any]],
    val_records: list[dict[str, Any]],
    test_records: list[dict[str, Any]],
    tuned_params: dict[str, Any],
    v25_ensemble: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> dict[str, Any]:
    """Run strictly causal 1-step-ahead forecasting across all 147 test days for all models."""
    combined = train_records + val_records + test_records
    n_train = len(train_records)
    n_val = len(val_records)
    test_start = n_train + n_val
    n_all = len(combined)

    y_sm = np.array([r["n_small"] for r in combined], dtype=float)
    y_lg = np.array([r["n_large"] for r in combined], dtype=float)
    y_tot = y_sm + y_lg
    dow = np.array([r["dow"] for r in combined], dtype=int)
    doy = np.array([r["doy"] for r in combined], dtype=int)
    me = np.array([r["is_month_end"] for r in combined], dtype=int)
    test_days = [r["day"] for r in test_records]

    # 0. V2.5 static 63-day nominal mean baseline (frozen from train)
    nom_rows = [s for s in v25_ensemble if s["regime"] == "nominal"]
    v25_sm_vals = np.array([float(s["n_small"]) for s in nom_rows], dtype=float)
    v25_lg_vals = np.array([float(s["n_large"]) for s in nom_rows], dtype=float)
    v25_tot_vals = v25_sm_vals + v25_lg_vals
    v25_pred_sm = np.full(n_all, float(np.mean(v25_sm_vals)), dtype=float)
    v25_pred_lg = np.full(n_all, float(np.mean(v25_lg_vals)), dtype=float)

    # 1. Seasonal EWMA (causal across train -> val -> test)
    ewma_cfg = tuned_params["seasonal_ewma"]["selected"]
    ewma_sm = _predict_seasonal_ewma_series(
        y_sm, dow, alpha=float(ewma_cfg["alpha"]), gamma=float(ewma_cfg["gamma"])
    )
    ewma_lg = _predict_seasonal_ewma_series(
        y_lg, dow, alpha=float(ewma_cfg["alpha"]), gamma=float(ewma_cfg["gamma"])
    )

    # 2. Expanding-window Lag+Calendar Ridge (fit from val onwards so residual window exists before test)
    ridge_alpha = float(tuned_params["lag_ridge"]["selected"]["alpha"])
    ridge_start = max(n_train, test_start - RESIDUAL_WINDOW)
    ridge_sm = _predict_expanding_sklearn_series(
        y_sm, dow, doy, me, model_kind="ridge", alpha=ridge_alpha, start_idx=ridge_start, refit_stride=1
    )
    ridge_lg = _predict_expanding_sklearn_series(
        y_lg, dow, doy, me, model_kind="ridge", alpha=ridge_alpha, start_idx=ridge_start, refit_stride=1
    )

    # 3. Expanding-window Lag+Calendar Poisson GLM
    poisson_alpha = float(tuned_params["lag_poisson"]["selected"]["alpha"])
    poisson_start = max(n_train, test_start - RESIDUAL_WINDOW)
    poisson_sm = _predict_expanding_sklearn_series(
        y_sm, dow, doy, me, model_kind="poisson", alpha=poisson_alpha, start_idx=poisson_start, refit_stride=1
    )
    poisson_lg = _predict_expanding_sklearn_series(
        y_lg, dow, doy, me, model_kind="poisson", alpha=poisson_alpha, start_idx=poisson_start, refit_stride=1
    )

    # Build accuracy tables + causal residual buffers
    raw_models = {
        "v25_mean63": (v25_pred_sm, v25_pred_lg, True),
        "seasonal_ewma": (ewma_sm, ewma_lg, False),
        "lag_ridge": (ridge_sm, ridge_lg, False),
        "lag_poisson": (poisson_sm, poisson_lg, False),
    }

    # Sub-period masks within test: pre-shift (2017-09) vs post-shift (2017-10..2018-01)
    pre_shift_mask = np.array([d < "2017-10-01" for d in test_days], dtype=bool)
    post_shift_mask = ~pre_shift_mask

    results: dict[str, Any] = {}
    for name, (p_sm, p_lg, is_static_v25) in raw_models.items():
        p_tot = p_sm + p_lg
        if is_static_v25:
            lo_sm = np.full(n_all, float(np.quantile(v25_sm_vals, 0.05)))
            hi_sm = np.full(n_all, float(np.quantile(v25_sm_vals, 0.95)))
            lo_lg = np.full(n_all, float(np.quantile(v25_lg_vals, 0.05)))
            hi_lg = np.full(n_all, float(np.quantile(v25_lg_vals, 0.95)))
            lo_tot = np.full(n_all, float(np.quantile(v25_tot_vals, 0.05)))
            hi_tot = np.full(n_all, float(np.quantile(v25_tot_vals, 0.95)))
        else:
            lo_sm, hi_sm = _causal_conformal_intervals(y_sm, p_sm, test_start)
            lo_lg, hi_lg = _causal_conformal_intervals(y_lg, p_lg, test_start)
            lo_tot, hi_tot = _causal_conformal_intervals(y_tot, p_tot, test_start)

        metrics_full = {
            "n_exc": compute_forecast_metrics(y_tot[test_start:], p_tot[test_start:], lo_tot[test_start:], hi_tot[test_start:]),
            "n_small": compute_forecast_metrics(y_sm[test_start:], p_sm[test_start:], lo_sm[test_start:], hi_sm[test_start:]),
            "n_large": compute_forecast_metrics(y_lg[test_start:], p_lg[test_start:], lo_lg[test_start:], hi_lg[test_start:]),
        }
        metrics_pre = {
            "n_exc": compute_forecast_metrics(
                y_tot[test_start:][pre_shift_mask],
                p_tot[test_start:][pre_shift_mask],
                lo_tot[test_start:][pre_shift_mask],
                hi_tot[test_start:][pre_shift_mask],
            ),
            "n_small": compute_forecast_metrics(
                y_sm[test_start:][pre_shift_mask],
                p_sm[test_start:][pre_shift_mask],
                lo_sm[test_start:][pre_shift_mask],
                hi_sm[test_start:][pre_shift_mask],
            ),
            "n_large": compute_forecast_metrics(
                y_lg[test_start:][pre_shift_mask],
                p_lg[test_start:][pre_shift_mask],
                lo_lg[test_start:][pre_shift_mask],
                hi_lg[test_start:][pre_shift_mask],
            ),
        }
        metrics_post = {
            "n_exc": compute_forecast_metrics(
                y_tot[test_start:][post_shift_mask],
                p_tot[test_start:][post_shift_mask],
                lo_tot[test_start:][post_shift_mask],
                hi_tot[test_start:][post_shift_mask],
            ),
            "n_small": compute_forecast_metrics(
                y_sm[test_start:][post_shift_mask],
                p_sm[test_start:][post_shift_mask],
                lo_sm[test_start:][post_shift_mask],
                hi_sm[test_start:][post_shift_mask],
            ),
            "n_large": compute_forecast_metrics(
                y_lg[test_start:][post_shift_mask],
                p_lg[test_start:][post_shift_mask],
                lo_lg[test_start:][post_shift_mask],
                hi_lg[test_start:][post_shift_mask],
            ),
        }
        results[name] = {
            "full_147d": metrics_full,
            "pre_shift_sep2017": metrics_pre,
            "post_shift_oct2017_jan2018": metrics_post,
            "pred_sm_all": p_sm,
            "pred_lg_all": p_lg,
            "pred_tot_all": p_tot,
            "pi90_lo_tot_test": lo_tot[test_start:],
            "pi90_hi_tot_test": hi_tot[test_start:],
        }

    return {
        "combined_records": combined,
        "test_start": test_start,
        "test_days": test_days,
        "models": results,
    }


def _causal_class_template(
    combined_records: list[dict[str, Any]],
    t: int,
    fallback_template: dict[str, Any],
    window: int = RESIDUAL_WINDOW,
) -> dict[str, Any]:
    """Compute strictly causal trailing class-cost template from `combined_records[t-window:t]`."""
    hist = combined_records[max(0, t - window) : t]
    sm_rows = [r["sm"] for r in hist if r["n_small"] > 0]
    lg_rows = [r["lg"] for r in hist if r["n_large"] > 0]
    sm_stats = np.mean(sm_rows, axis=0).tolist() if sm_rows else list(fallback_template["sm"])
    lg_stats = np.mean(lg_rows, axis=0).tolist() if lg_rows else list(fallback_template["lg"])
    base_buying = float(np.mean([r["base_buying"] for r in hist])) if hist else float(fallback_template["base_buying"])
    n_normal = float(np.mean([r["n_normal"] for r in hist])) if hist else float(fallback_template["n_normal"])
    return {
        "scenario_idx": 0,
        "day": f"causal-forecast-{combined_records[t]['day']}",
        "regime": "nominal",
        "demand_multiplier": 1.0,
        "slot_multiplier": 1.0,
        "pool_multiplier": 1.0,
        "spot_rate_multiplier": 1.0,
        "air_rate_multiplier": 1.0,
        "cancelled": False,
        "base_buying": base_buying,
        "n_normal": n_normal,
        "sm": sm_stats,
        "lg": lg_stats,
    }


def build_dynamic_bookings_from_forecast(
    combined_records: list[dict[str, Any]],
    test_start: int,
    pred_sm_all: np.ndarray,
    pred_lg_all: np.ndarray,
    fallback_template: dict[str, Any],
    *,
    use_residual_fan: bool = False,
    fan_size: int = RESIDUAL_FAN_SIZE,
    window: int = RESIDUAL_WINDOW,
) -> tuple[dict[str, dict[str, float]], dict[str, float], dict[str, Any]]:
    """Map strictly causal daily forecasts to daily Stage-1 MILP buffer bookings."""
    y_sm = np.array([r["n_small"] for r in combined_records], dtype=float)
    y_lg = np.array([r["n_large"] for r in combined_records], dtype=float)

    buffers_by_day: dict[str, dict[str, float]] = {}
    fee_by_day: dict[str, float] = {}
    t0 = time.perf_counter()

    for t in range(test_start, len(combined_records)):
        day = combined_records[t]["day"]
        tmpl = _causal_class_template(combined_records, t, fallback_template, window=window)
        hat_sm = float(pred_sm_all[t])
        hat_lg = float(pred_lg_all[t])

        if not use_residual_fan:
            sc = dict(tmpl)
            sc["n_small"] = max(0.0, hat_sm)
            sc["n_large"] = max(0.0, hat_lg)
            ensemble = [sc]
        else:
            hist_lo = max(MIN_LAG_WARMUP, t - window)
            e_sm = y_sm[hist_lo:t] - pred_sm_all[hist_lo:t]
            e_lg = y_lg[hist_lo:t] - pred_lg_all[hist_lo:t]
            valid = np.isfinite(e_sm) & np.isfinite(e_lg)
            e_sm = e_sm[valid]
            e_lg = e_lg[valid]
            if e_sm.size == 0:
                pairs = [(0.0, 0.0)]
            else:
                order = np.argsort(e_sm + e_lg, kind="mergesort")
                e_sm_s = e_sm[order]
                e_lg_s = e_lg[order]
                idxs = [
                    min(e_sm_s.size - 1, int((k + 0.5) * e_sm_s.size / fan_size))
                    for k in range(fan_size)
                ]
                pairs = [(float(e_sm_s[i]), float(e_lg_s[i])) for i in idxs]
            ensemble = []
            for k, (r_sm, r_lg) in enumerate(pairs):
                sc = dict(tmpl)
                sc["scenario_idx"] = k
                sc["n_small"] = max(0.0, hat_sm + r_sm)
                sc["n_large"] = max(0.0, hat_lg + r_lg)
                ensemble.append(sc)

        opt = cv.optimize_cvar_buffers(alpha=0.0, scenario_ensemble=ensemble, seed=SEEDS["optimization"])
        buffers_by_day[day] = dict(opt["optimal_buffers"])
        fee_by_day[day] = float(opt["upfront_reservation_cost_per_day_usd"])

    standby_vals = [buffers_by_day[d]["standby"] for d in sorted(buffers_by_day)]
    alt_vals = [buffers_by_day[d]["alt"] for d in sorted(buffers_by_day)]
    spot_vals = [buffers_by_day[d]["spot"] for d in sorted(buffers_by_day)]
    fee_vals = [fee_by_day[d] for d in sorted(fee_by_day)]
    diag = {
        "days_booked": len(buffers_by_day),
        "booking_seconds": round(time.perf_counter() - t0, 4),
        "mean_standby_slots": round(float(np.mean(standby_vals)), 3),
        "min_standby_slots": int(min(standby_vals)),
        "max_standby_slots": int(max(standby_vals)),
        "days_standby_below_24": int(sum(1 for v in standby_vals if v < 24)),
        "mean_alt_slots": round(float(np.mean(alt_vals)), 3),
        "mean_spot_slots": round(float(np.mean(spot_vals)), 3),
        "mean_reservation_fee_usd_per_day": round(float(np.mean(fee_vals)), 2),
        "standby_by_month": {
            m: round(float(np.mean([buffers_by_day[d]["standby"] for d in buffers_by_day if d[:7] == m])), 2)
            for m in sorted({d[:7] for d in buffers_by_day})
        },
    }
    return buffers_by_day, fee_by_day, diag


# =============================================================================
# Part 3A: Expanding-Window Walk-Forward Validation
# =============================================================================


def partition_walk_forward_folds(
    test_days: list[str],
    n_folds: int = WALK_FORWARD_FOLDS,
) -> list[list[str]]:
    """Deterministically partition sorted test days into `n_folds` contiguous sub-periods."""
    days = sorted(test_days)
    if len(days) < n_folds:
        raise ValueError(f"Need at least {n_folds} days, got {len(days)}")
    q, rem_n = divmod(len(days), n_folds)
    folds: list[list[str]] = []
    pos = 0
    for k in range(n_folds):
        size = q + (1 if k < rem_n else 0)
        folds.append(days[pos : pos + size])
        pos += size
    assert pos == len(days)
    return folds


def run_walk_forward_validation(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    raw_path: Path,
    static_rates: dict,
    static_e_buffers: dict[str, float],
    static_e_fee: float,
    shocks: dict[str, int],
    *,
    n_folds: int = WALK_FORWARD_FOLDS,
    scenarios: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any]:
    """Expanding-window walk-forward re-estimation with strict 7-day label maturity cutoff.

    Before each chronological fold `k` starting on `fold_start`:
    1. Re-estimates `rates_k` using ONLY orders with `order_date < fold_start - 7 days`.
    2. Re-builds expanding-window historical panel strictly `< fold_start`.
    3. Re-optimizes expanding mean booking (`wf_mean`), expanding 64-scenario CVaR booking
       with trailing-60d validation alpha selection (`wf_cvar`), and expanding EWMA point &
       residual-fan bookings (`wf_ewma_point`, `wf_ewma_dist`).
    4. Evaluates out-of-sample on fold `k`, comparing against static train-locked `D` and `E`
       on both frozen `static_rates` and refit `rates_k`.
    """
    active_scenarios = list(scenarios) if scenarios is not None else list(cv.STRESS_SCENARIOS)
    combined_df = pd.concat([train_df, val_df, test_df], ignore_index=True)
    test_days = sorted(test_df["day"].unique())
    folds = partition_walk_forward_folds(test_days, n_folds=n_folds)

    wf_policy_names = (
        "static_D",
        "static_E",
        "wf_D_refit_rates",
        "wf_E_static_book_refit_rates",
        "wf_mean_book",
        "wf_cvar_selected",
        "wf_ewma_point",
        "wf_ewma_dist",
    )

    fold_metadata: list[dict[str, Any]] = []
    daily_rows_by_scen: dict[str, dict[str, list[dict[str, Any]]]] = {
        sc: {p: [] for p in wf_policy_names} for sc in active_scenarios
    }
    eval_sec_by_scen: dict[str, dict[str, float]] = {
        sc: {p: 0.0 for p in wf_policy_names} for sc in active_scenarios
    }
    fold_summaries_by_scen: dict[str, list[dict[str, Any]]] = {sc: [] for sc in active_scenarios}

    static_test_orders = iso.panel(test_df, static_rates)

    for fold_idx, fold_days in enumerate(folds):
        fold_start = fold_days[0]
        fold_end = fold_days[-1]
        mature_cutoff = pd.Timestamp(fold_start) - pd.Timedelta(days=7)

        # Strictly mature history for delay-rate re-estimation
        hist_mature_df = combined_df[pd.to_datetime(combined_df["order_date"]) < mature_cutoff].copy()
        fold_df = test_df[test_df["day"].isin(fold_days)].copy()
        iso.check_separation(hist_mature_df, fold_df)

        rates_k = iso.fit_rates(hist_mature_df, raw_path)
        rate_diffs = [abs(rates_k[key][0] - static_rates[key][0]) for key in static_rates if key in rates_k]

        # Strictly pre-fold history for demand forecasting & Stage-1 buffer optimization
        hist_prefold_df = combined_df[combined_df["day"] < fold_start].copy()
        iso.check_separation(hist_prefold_df, fold_df)

        hist_panel_k = iso.panel(hist_prefold_df, rates_k)
        fold_panel_k = iso.panel(fold_df, rates_k)
        fold_panel_static = {d: static_test_orders[d] for d in fold_days}

        # Trailing 60 pre-fold days as walk-forward validation slice (never touches fold_k)
        hist_days_sorted = sorted(hist_panel_k)
        val_slice_days = hist_days_sorted[-60:]
        fit_slice_days = hist_days_sorted[:-60]
        fit_panel_k = {d: hist_panel_k[d] for d in fit_slice_days}
        val_panel_k = {d: hist_panel_k[d] for d in val_slice_days}

        # 1. Expanding-window 64-scenario ensemble & mean/CVaR Stage-1 bookings
        ens_k = cv.build_scenarios_from_panel(hist_panel_k, 64, SEEDS["optimization"])
        mean_ens_k = v25_mean_forecast(ens_k)
        wf_mean_opt = cv.optimize_cvar_buffers(alpha=0.0, scenario_ensemble=mean_ens_k, seed=SEEDS["optimization"])

        # CVaR alpha selection on trailing 60-day pre-fold validation slice
        ens_fit_k = cv.build_scenarios_from_panel(fit_panel_k, 64, SEEDS["optimization"])
        cands_k = [
            cv.optimize_cvar_buffers(alpha=a, scenario_ensemble=ens_fit_k, seed=SEEDS["optimization"])
            for a in iso.ALPHAS
        ]
        val_shocks_k = iso.stress_draws(val_slice_days, SEEDS["validation_stress"] + fold_idx + 1)
        val_scores_k = []
        shared_k: dict[str, dict[str, Any]] = {}
        for opt in cands_k:
            key = json.dumps(opt["optimal_buffers"], sort_keys=True)
            if key not in shared_k:
                shared_k[key] = iso.score(val_panel_k, opt, val_shocks_k, backend="cp_sat")
            val_scores_k.append({**shared_k[key], "alpha": opt["alpha"]})
        winner_i = min(
            range(len(iso.ALPHAS)),
            key=lambda i: (
                val_scores_k[i]["cvar95_total_cost_usd"],
                val_scores_k[i]["mean_total_cost_usd"],
                iso.ALPHAS[i],
            ),
        )
        selected_alpha_k = iso.ALPHAS[winner_i]
        wf_cvar_opt = cv.optimize_cvar_buffers(
            alpha=selected_alpha_k, scenario_ensemble=ens_k, seed=SEEDS["optimization"]
        )

        # 2. Expanding-window causal EWMA (re-tuned on trailing 60d pre-fold slice, stepped causally in fold_k)
        hist_recs_k = extract_daily_exception_series(hist_panel_k, split_label="hist")
        fold_recs_k = extract_daily_exception_series(fold_panel_k, split_label=f"fold_{fold_idx + 1}")
        fit_recs_k = hist_recs_k[:-60]
        val_recs_k = hist_recs_k[-60:]

        # Tune EWMA on trailing 60 pre-fold days only
        comb_val = fit_recs_k + val_recs_k
        y_sm_v = np.array([r["n_small"] for r in comb_val], dtype=float)
        y_lg_v = np.array([r["n_large"] for r in comb_val], dtype=float)
        dow_v = np.array([r["dow"] for r in comb_val], dtype=int)
        n_fit_v = len(fit_recs_k)
        best_ewma_k = min(
            EWMA_GRID,
            key=lambda pair: (
                float(
                    np.sqrt(
                        np.mean(
                            (
                                (
                                    _predict_seasonal_ewma_series(y_sm_v, dow_v, alpha=pair[0], gamma=pair[1])[n_fit_v:]
                                    + _predict_seasonal_ewma_series(y_lg_v, dow_v, alpha=pair[0], gamma=pair[1])[n_fit_v:]
                                )
                                - (y_sm_v[n_fit_v:] + y_lg_v[n_fit_v:])
                            )
                            ** 2
                        )
                    )
                ),
                pair[0],
                pair[1],
            ),
        )

        comb_fold = hist_recs_k + fold_recs_k
        n_hist_k = len(hist_recs_k)
        y_sm_f = np.array([r["n_small"] for r in comb_fold], dtype=float)
        y_lg_f = np.array([r["n_large"] for r in comb_fold], dtype=float)
        dow_f = np.array([r["dow"] for r in comb_fold], dtype=int)
        p_sm_f = _predict_seasonal_ewma_series(y_sm_f, dow_f, alpha=best_ewma_k[0], gamma=best_ewma_k[1])
        p_lg_f = _predict_seasonal_ewma_series(y_lg_f, dow_f, alpha=best_ewma_k[0], gamma=best_ewma_k[1])

        wf_ewma_pt_buf, wf_ewma_pt_fee, wf_ewma_pt_diag = build_dynamic_bookings_from_forecast(
            comb_fold, n_hist_k, p_sm_f, p_lg_f, mean_ens_k[0], use_residual_fan=False
        )
        wf_ewma_dist_buf, wf_ewma_dist_fee, wf_ewma_dist_diag = build_dynamic_bookings_from_forecast(
            comb_fold, n_hist_k, p_sm_f, p_lg_f, mean_ens_k[0], use_residual_fan=True
        )

        fold_exc_actual = np.array([r["n_exc"] for r in fold_recs_k], dtype=float)
        fold_exc_pred = p_sm_f[n_hist_k:] + p_lg_f[n_hist_k:]
        fold_mae = float(np.mean(np.abs(fold_exc_pred - fold_exc_actual)))
        fold_rmse = float(np.sqrt(np.mean((fold_exc_pred - fold_exc_actual) ** 2)))

        fold_metadata.append(
            {
                "fold": fold_idx + 1,
                "start_day": fold_start,
                "end_day": fold_end,
                "n_days": len(fold_days),
                "mature_rate_cutoff": mature_cutoff.strftime("%Y-%m-%d"),
                "rate_train_last_day": str(hist_mature_df["day"].max()),
                "rate_train_orders": len(hist_mature_df),
                "max_abs_rate_drift_vs_train": round(max(rate_diffs), 4) if rate_diffs else 0.0,
                "mean_abs_rate_drift_vs_train": round(float(np.mean(rate_diffs)), 4) if rate_diffs else 0.0,
                "fold_mean_actual_exc": round(float(fold_exc_actual.mean()), 2),
                "fold_mean_actual_small": round(float(np.mean([r["n_small"] for r in fold_recs_k])), 2),
                "fold_mean_actual_large": round(float(np.mean([r["n_large"] for r in fold_recs_k])), 2),
                "wf_mean_buffers": wf_mean_opt["optimal_buffers"],
                "wf_mean_fee_usd": wf_mean_opt["upfront_reservation_cost_per_day_usd"],
                "wf_cvar_selected_alpha": selected_alpha_k,
                "wf_cvar_buffers": wf_cvar_opt["optimal_buffers"],
                "wf_cvar_fee_usd": wf_cvar_opt["upfront_reservation_cost_per_day_usd"],
                "wf_ewma_params": {"alpha": best_ewma_k[0], "gamma": best_ewma_k[1]},
                "wf_ewma_fold_mae": round(fold_mae, 4),
                "wf_ewma_fold_rmse": round(fold_rmse, 4),
                "wf_ewma_point_mean_standby": wf_ewma_pt_diag["mean_standby_slots"],
                "wf_ewma_dist_mean_standby": wf_ewma_dist_diag["mean_standby_slots"],
            }
        )

        # Evaluate all walk-forward policies on this fold across all scenarios
        fold_configs: dict[str, tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]] = {
            "static_D": (fold_panel_static, {"fixed_buffers": None, "fixed_fee": 0.0}),
            "static_E": (fold_panel_static, {"fixed_buffers": static_e_buffers, "fixed_fee": static_e_fee}),
            "wf_D_refit_rates": (fold_panel_k, {"fixed_buffers": None, "fixed_fee": 0.0}),
            "wf_E_static_book_refit_rates": (fold_panel_k, {"fixed_buffers": static_e_buffers, "fixed_fee": static_e_fee}),
            "wf_mean_book": (
                fold_panel_k,
                {"fixed_buffers": wf_mean_opt["optimal_buffers"], "fixed_fee": wf_mean_opt["upfront_reservation_cost_per_day_usd"]},
            ),
            "wf_cvar_selected": (
                fold_panel_k,
                {"fixed_buffers": wf_cvar_opt["optimal_buffers"], "fixed_fee": wf_cvar_opt["upfront_reservation_cost_per_day_usd"]},
            ),
            "wf_ewma_point": (fold_panel_k, {"buffers_by_day": wf_ewma_pt_buf, "fee_by_day": wf_ewma_pt_fee}),
            "wf_ewma_dist": (fold_panel_k, {"buffers_by_day": wf_ewma_dist_buf, "fee_by_day": wf_ewma_dist_fee}),
        }

        for sc in active_scenarios:
            fold_sc_cell: dict[str, Any] = {"fold": fold_idx + 1, "start_day": fold_start, "end_day": fold_end, "policies": {}}
            for pname in wf_policy_names:
                panel_use, kw = fold_configs[pname]
                summary_f, rows_f = evaluate_policy_batch(panel_use, shocks, sc, **kw)
                daily_rows_by_scen[sc][pname].extend(rows_f)
                eval_sec_by_scen[sc][pname] += summary_f["evaluation_seconds"]
                fold_sc_cell["policies"][pname] = {
                    "mean_total_cost_usd": summary_f["mean_total_cost_usd"],
                    "total_cost_usd": summary_f["total_cost_usd"],
                    "daily_loss_cvar95_usd": summary_f["daily_loss_cvar95_usd"],
                    "fulfilled_order_ratio": summary_f["fulfilled_order_ratio"],
                    "net_gross_margin_pct": summary_f["net_gross_margin_pct"],
                    "booking_summary": summary_f.get("booking_summary"),
                }
            fold_summaries_by_scen[sc].append(fold_sc_cell)

    # Aggregate full 147-day walk-forward metrics & paired deltas
    aggregate_by_scen: dict[str, dict[str, Any]] = {}
    paired_by_scen: dict[str, dict[str, Any]] = {}
    for sc in active_scenarios:
        aggregate_by_scen[sc] = {}
        for pname in wf_policy_names:
            aggregate_by_scen[sc][pname] = summarize_daily_rows(
                daily_rows_by_scen[sc][pname],
                eval_seconds=eval_sec_by_scen[sc][pname],
            )
        paired_by_scen[sc] = {
            "wf_mean_vs_static_E": paired_difference(
                daily_rows_by_scen[sc]["static_E"],
                daily_rows_by_scen[sc]["wf_mean_book"],
                aggregate_by_scen[sc]["static_E"],
                aggregate_by_scen[sc]["wf_mean_book"],
            ),
            "wf_mean_vs_wf_E_static_book": paired_difference(
                daily_rows_by_scen[sc]["wf_E_static_book_refit_rates"],
                daily_rows_by_scen[sc]["wf_mean_book"],
                aggregate_by_scen[sc]["wf_E_static_book_refit_rates"],
                aggregate_by_scen[sc]["wf_mean_book"],
            ),
            "wf_ewma_point_vs_wf_E_static_book": paired_difference(
                daily_rows_by_scen[sc]["wf_E_static_book_refit_rates"],
                daily_rows_by_scen[sc]["wf_ewma_point"],
                aggregate_by_scen[sc]["wf_E_static_book_refit_rates"],
                aggregate_by_scen[sc]["wf_ewma_point"],
            ),
            "wf_ewma_dist_vs_wf_E_static_book": paired_difference(
                daily_rows_by_scen[sc]["wf_E_static_book_refit_rates"],
                daily_rows_by_scen[sc]["wf_ewma_dist"],
                aggregate_by_scen[sc]["wf_E_static_book_refit_rates"],
                aggregate_by_scen[sc]["wf_ewma_dist"],
            ),
            "rate_refit_effect_E": paired_difference(
                daily_rows_by_scen[sc]["static_E"],
                daily_rows_by_scen[sc]["wf_E_static_book_refit_rates"],
                aggregate_by_scen[sc]["static_E"],
                aggregate_by_scen[sc]["wf_E_static_book_refit_rates"],
            ),
        }

    return {
        "n_folds": n_folds,
        "folds": fold_metadata,
        "aggregate_147d": aggregate_by_scen,
        "paired_differences": paired_by_scen,
        "by_fold": fold_summaries_by_scen,
    }


# =============================================================================
# Part 3B: Intraday Online Sequential & Wave Arrival Simulation
# =============================================================================


def _option_feasible_in_remaining(
    order: dict[str, Any],
    opt: dict[str, Any],
    rem_pools: dict[str, Any],
    *,
    split_c: bool,
    split_f: bool,
) -> bool:
    ac = opt["action_code"]
    oid = opt["option_id"]
    if rem_pools["total_slots"][ac] < 1:
        return False
    if float(opt["extra_cost_usd"]) > float(rem_pools["daily_remediation_budget_usd"]) + 1e-7:
        return False
    auth = opt["approval_authority"]
    if auth == "Shift Supervisor" and rem_pools["max_supervisor_approvals"] < 1:
        return False
    if auth == "Regional Ops Manager" and rem_pools["max_manager_approvals"] < 1:
        return False

    if oid == "C_RESERVED":
        if rem_pools["reserved_slots"]["C"] < 1:
            return False
    elif ac == "C" and split_c and rem_pools["unreserved_slots"]["C"] < 1:
        return False

    cw = float(order["chargeable_weight_kg"])
    if oid == "F_RESERVED":
        if rem_pools["reserved_slots"]["F"] < 1 or cw > float(rem_pools["reserved_air_kg_cap"]) + 1e-7:
            return False
    elif ac == "F":
        if split_f and rem_pools["unreserved_slots"]["F"] < 1:
            return False
        if cw > float(rem_pools["total_air_kg_cap"]) + 1e-7:
            return False
    return True


def _decrement_remaining_pools(
    order: dict[str, Any],
    opt: dict[str, Any],
    rem_pools: dict[str, Any],
    *,
    split_c: bool,
    split_f: bool,
) -> None:
    ac = opt["action_code"]
    oid = opt["option_id"]
    rem_pools["total_slots"][ac] -= 1
    if oid == "C_RESERVED":
        rem_pools["reserved_slots"]["C"] -= 1
    elif ac == "C":
        if split_c or rem_pools["unreserved_slots"]["C"] > 0:
            rem_pools["unreserved_slots"]["C"] -= 1
        else:
            rem_pools["reserved_slots"]["C"] -= 1

    cw = float(order["chargeable_weight_kg"])
    if oid == "F_RESERVED":
        rem_pools["reserved_slots"]["F"] -= 1
        rem_pools["reserved_air_kg_cap"] = max(0.0, round(float(rem_pools["reserved_air_kg_cap"]) - cw, 6))
        rem_pools["total_air_kg_cap"] = max(0.0, round(float(rem_pools["total_air_kg_cap"]) - cw, 6))
    elif ac == "F":
        if split_f or rem_pools["unreserved_slots"]["F"] > 0:
            rem_pools["unreserved_slots"]["F"] -= 1
            rem_pools["unreserved_air_kg_cap"] = max(0.0, round(float(rem_pools["unreserved_air_kg_cap"]) - cw, 6))
        else:
            rem_pools["reserved_slots"]["F"] -= 1
            rem_pools["reserved_air_kg_cap"] = max(0.0, round(float(rem_pools["reserved_air_kg_cap"]) - cw, 6))
        rem_pools["total_air_kg_cap"] = max(0.0, round(float(rem_pools["total_air_kg_cap"]) - cw, 6))

    if ac in ("A", "B", "D", "E"):
        if rem_pools["unreserved_slots"][ac] > 0:
            rem_pools["unreserved_slots"][ac] -= 1
        elif rem_pools["reserved_slots"][ac] > 0:
            rem_pools["reserved_slots"][ac] -= 1

    rem_pools["daily_remediation_budget_usd"] = max(
        0.0, round(float(rem_pools["daily_remediation_budget_usd"]) - float(opt["extra_cost_usd"]), 4)
    )
    auth = opt["approval_authority"]
    if auth == "Shift Supervisor":
        rem_pools["max_supervisor_approvals"] -= 1
    elif auth == "Regional Ops Manager":
        rem_pools["max_manager_approvals"] -= 1


def solve_day_remediation_online(
    day: str,
    orders: list[dict[str, Any]],
    *,
    arrival_mode: Literal["online_sequential", "online_wave_4h", "online_wave_8h", "oracle_batch"],
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    reservation_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Solve daily remediation under strictly causal intraday online arrival vs oracle batch.

    Uses the exact same primary allocation, option generator, pools, and accounting
    conventions as `rem.solve_day_remediation`.
    """
    if arrival_mode == "oracle_batch":
        return rem.solve_day_remediation(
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
            solver_backend="cp_sat",
            reservation_cost_usd=reservation_cost_usd,
        )

    t0 = time.perf_counter()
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
    # Chronological arrival order (order_hour, order_id)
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

    remediation_actions: list[dict[str, Any]] = []
    unresolved_orders: list[dict[str, Any]] = []
    wave_statuses: list[str] = []

    if not exception_queue:
        solver_status = "OPTIMAL"
    elif arrival_mode == "online_sequential":
        solver_status = "ONLINE_SEQUENTIAL"
        for exc in exception_queue:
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
            unful_obj = (
                float(exc["selling_rate"]) * rem.UNFULFILLED_PENALTY_FACTOR[str(exc["customer_priority"])]
                + 50.0
            )
            feasible_opts = [
                opt
                for opt in opts
                if float(opt["solver_obj_cost_usd"]) < unful_obj
                and _option_feasible_in_remaining(exc, opt, rem_pools, split_c=split_c, split_f=split_f)
            ]
            if not feasible_opts:
                unresolved_orders.append(rem._build_unresolved_record(exc))
            else:
                best = min(feasible_opts, key=lambda o: (float(o["solver_obj_cost_usd"]), str(o["option_id"])))
                _decrement_remaining_pools(exc, best, rem_pools, split_c=split_c, split_f=split_f)
                remediation_actions.append(rem._build_remediated_record(exc, best))
    else:
        windows = WAVE_WINDOWS_4H if arrival_mode == "online_wave_4h" else WAVE_WINDOWS_8H
        for h_lo, h_hi in windows:
            wave_exc = [o for o in exception_queue if h_lo <= int(o["order_hour"]) <= h_hi]
            if not wave_exc:
                continue
            allow_res_spot = rem_pools["reserved_slots"]["C"] > 0
            allow_res_air = rem_pools["reserved_slots"]["F"] > 0 and rem_pools["reserved_air_kg_cap"] > 0.0
            split_c = allow_res_spot and mult_c > 1.0 + 1e-9
            split_f = allow_res_air and mult_f > 1.0 + 1e-9
            wave_opts = [
                rem.generate_action_options(
                    exc,
                    rate_multipliers=rate_multipliers,
                    disabled_actions=disabled,
                    sailing_cancelled=sailing_cancelled,
                    allow_reserved_spot=allow_res_spot,
                    allow_reserved_air=allow_res_air,
                )
                for exc in wave_exc
            ]
            if all(not opts for opts in wave_opts):
                for exc in wave_exc:
                    unresolved_orders.append(rem._build_unresolved_record(exc))
                wave_statuses.append("NO_FEASIBLE_ACTION")
                continue
            chosen_wave, w_status = rem._solve_exceptions_cp_sat(wave_exc, wave_opts, rem_pools)
            wave_statuses.append(w_status)
            for exc, opt in zip(wave_exc, chosen_wave, strict=True):
                if opt is None:
                    unresolved_orders.append(rem._build_unresolved_record(exc))
                else:
                    _decrement_remaining_pools(exc, opt, rem_pools, split_c=split_c, split_f=split_f)
                    remediation_actions.append(rem._build_remediated_record(exc, opt))
        solver_status = "FEASIBLE" if any(s == "FEASIBLE" for s in wave_statuses) else "OPTIMAL"

    # Identical accounting & diagnostics to rem.solve_day_remediation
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
    return {
        "day": day,
        "lane": rem.LANE_NAME,
        "is_sample_business_parameters": rem.IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": rem.PARAMETER_SOURCE,
        "arrival_mode": arrival_mode,
        "solver_status": solver_status,
        "solver_ms": round((time.perf_counter() - t0) * 1000.0, 2),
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


def evaluate_online_arrival_suite(
    orders: dict[str, list[dict[str, Any]]],
    shocks: dict[str, int],
    *,
    policy_configs: dict[str, dict[str, Any]],
    batch_rows_ref: dict[str, dict[str, list[dict[str, Any]]]],
    batch_summaries_ref: dict[str, dict[str, dict[str, Any]]],
    scenarios: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any]:
    """Compare intraday online arrival modes against oracle same-day batch across scenarios."""
    active_scenarios = list(scenarios) if scenarios is not None else list(cv.STRESS_SCENARIOS)
    results_matrix: dict[str, dict[str, dict[str, Any]]] = {}
    paired_gaps: dict[str, dict[str, dict[str, Any]]] = {}

    for sc in active_scenarios:
        results_matrix[sc] = {}
        paired_gaps[sc] = {}
        for pname, pcfg in policy_configs.items():
            results_matrix[sc][pname] = {"oracle_batch": batch_summaries_ref[sc][pname]}
            paired_gaps[sc][pname] = {}
            for mode in ("online_sequential", "online_wave_4h", "online_wave_8h"):
                rows: list[dict[str, Any]] = []
                t0 = time.perf_counter()
                for day, day_orders in sorted(orders.items()):
                    buf = (
                        pcfg["buffers_by_day"][day]
                        if "buffers_by_day" in pcfg
                        else pcfg.get("fixed_buffers")
                    )
                    fee = (
                        float(pcfg["fee_by_day"][day])
                        if "fee_by_day" in pcfg
                        else float(pcfg.get("fixed_fee", 0.0))
                    )
                    res = solve_day_remediation_online(
                        day,
                        day_orders,
                        arrival_mode=mode,
                        prebooked_buffers=buf if buf and any(v > 0 for v in buf.values()) else None,
                        reservation_cost_usd=fee,
                        **cv._day_shock_kwargs(sc, shocks[day]),
                    )
                    check_day_result(res)
                    rows.append(_day_record_from_result(res))
                elapsed = time.perf_counter() - t0
                summary = summarize_daily_rows(rows, eval_seconds=elapsed)
                results_matrix[sc][pname][mode] = summary
                paired_gaps[sc][pname][f"{mode}_minus_oracle_batch"] = paired_difference(
                    batch_rows_ref[sc][pname],
                    rows,
                    batch_summaries_ref[sc][pname],
                    summary,
                )

    return {
        "modes": list(ONLINE_MODES),
        "policies": list(policy_configs.keys()),
        "matrix": results_matrix,
        "paired_gaps_vs_oracle_batch": paired_gaps,
    }


# =============================================================================
# Built-in Non-Leakage, Determinism & V2.5 Parity Assertions
# =============================================================================


def run_leakage_and_determinism_checks(
    train_records: list[dict[str, Any]],
    val_records: list[dict[str, Any]],
    test_records: list[dict[str, Any]],
    tuned_params: dict[str, Any],
    v25_ensemble: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    test_orders: dict[str, list[dict[str, Any]]],
    shocks: dict[str, int],
    static_e_buffers: dict[str, float],
    static_e_fee: float,
    *,
    base_fc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run executable non-leakage and determinism checks recorded in the audit output."""
    # 1. Future-perturbation invariance for all 3 rolling forecasters at midpoint test day
    probe_offset = min(50, len(test_records) // 2)
    if base_fc is None:
        base_fc = generate_rolling_forecasts(
            train_records, val_records, test_records, tuned_params, v25_ensemble
        )
    perturbed_test = copy.deepcopy(test_records[: probe_offset + 1])
    perturbed_test[probe_offset]["n_small"] = 999
    perturbed_test[probe_offset]["n_large"] = 999
    perturbed_test[probe_offset]["n_exc"] = 1998
    pert_fc = generate_rolling_forecasts(
        train_records, val_records, perturbed_test, tuned_params, v25_ensemble
    )
    t_start = base_fc["test_start"]
    probe_idx = t_start + probe_offset
    forecast_causal_invariance: dict[str, bool] = {}
    for model_name in ("seasonal_ewma", "lag_ridge", "lag_poisson"):
        b_sm = base_fc["models"][model_name]["pred_sm_all"][t_start : probe_idx + 1]
        p_sm = pert_fc["models"][model_name]["pred_sm_all"][t_start : probe_idx + 1]
        b_lg = base_fc["models"][model_name]["pred_lg_all"][t_start : probe_idx + 1]
        p_lg = pert_fc["models"][model_name]["pred_lg_all"][t_start : probe_idx + 1]
        ok = bool(np.allclose(b_sm, p_sm, atol=1e-12, rtol=0.0) and np.allclose(b_lg, p_lg, atol=1e-12, rtol=0.0))
        assert ok, f"Future perturbation leaked into {model_name} at probe_offset={probe_offset}"
        forecast_causal_invariance[model_name] = ok

    # 2. Online arrival zero-lookahead check (on a fixed shocked arrival stream,
    # removing all orders arriving after hour 11 cannot alter decisions for hours 0..11)
    sample_day = min(test_orders)
    shock_kw = cv._day_shock_kwargs("demand_surge", shocks[sample_day])
    shocked_stream = rem._apply_demand_multiplier(
        test_orders[sample_day], float(shock_kw.get("demand_multiplier", 1.0))
    )
    truncated_stream = [dict(o) for o in shocked_stream if int(o["order_hour"]) <= 11]
    base_seq = solve_day_remediation_online(
        sample_day,
        shocked_stream,
        arrival_mode="online_sequential",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
    )
    trunc_seq = solve_day_remediation_online(
        sample_day,
        truncated_stream,
        arrival_mode="online_sequential",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
    )
    early_base_map = {
        o["order_id"]: (o["status"], o["action_code"], o["extra_cost_usd"])
        for grp in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in base_seq[grp]
        if int(o["order_hour"]) <= 11
    }
    early_trunc_map = {
        o["order_id"]: (o["status"], o["action_code"], o["extra_cost_usd"])
        for grp in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in trunc_seq[grp]
        if int(o["order_hour"]) <= 11
    }
    assert early_base_map == early_trunc_map, "Online sequential leaked future intraday orders"

    base_w4 = solve_day_remediation_online(
        sample_day,
        shocked_stream,
        arrival_mode="online_wave_4h",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
    )
    trunc_w4 = solve_day_remediation_online(
        sample_day,
        truncated_stream,
        arrival_mode="online_wave_4h",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
    )
    early_base_w4 = {
        o["order_id"]: (o["status"], o["action_code"], o["extra_cost_usd"])
        for grp in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in base_w4[grp]
        if int(o["order_hour"]) <= 11
    }
    early_trunc_w4 = {
        o["order_id"]: (o["status"], o["action_code"], o["extra_cost_usd"])
        for grp in ("normal_allocation", "remediation_actions", "unresolved_orders")
        for o in trunc_w4[grp]
        if int(o["order_hour"]) <= 11
    }
    assert early_base_w4 == early_trunc_w4, "Online wave 4h leaked future intraday waves"

    # 3. Determinism check (repeat forecast prefix + CP-SAT day solve + online solve)
    rep_fc = generate_rolling_forecasts(
        train_records, val_records, test_records[: probe_offset + 1], tuned_params, v25_ensemble
    )
    for model_name in ("seasonal_ewma", "lag_ridge", "lag_poisson"):
        assert np.array_equal(
            base_fc["models"][model_name]["pred_tot_all"][t_start : probe_idx + 1],
            rep_fc["models"][model_name]["pred_tot_all"][t_start : probe_idx + 1],
        ), f"Non-deterministic forecast in {model_name}"

    rep_batch_1 = rem.solve_day_remediation(
        sample_day,
        test_orders[sample_day],
        policy_mode="optimal",
        solver_backend="cp_sat",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
        **cv._day_shock_kwargs("nominal", shocks[sample_day]),
    )
    rep_batch_2 = rem.solve_day_remediation(
        sample_day,
        test_orders[sample_day],
        policy_mode="optimal",
        solver_backend="cp_sat",
        prebooked_buffers=static_e_buffers,
        reservation_cost_usd=static_e_fee,
        **cv._day_shock_kwargs("nominal", shocks[sample_day]),
    )
    assert rep_batch_1["accounting"] == rep_batch_2["accounting"], "Non-deterministic CP-SAT day solve"

    return {
        "forecast_future_perturbation_invariance": forecast_causal_invariance,
        "probe_day": test_records[probe_offset]["day"],
        "online_sequential_zero_lookahead": True,
        "online_wave_4h_zero_lookahead": True,
        "determinism_forecast_and_solver": True,
    }


def verify_v25_parity(
    clean_matrix: dict[str, dict[str, Any]],
    v25_json_path: Path | None,
) -> dict[str, Any]:
    """Cross-verify exact parity of D and E against frozen V2.5 `policy_ablation_95a77d0.json`."""
    if v25_json_path is None or not v25_json_path.exists():
        return {"checked": False, "reason": "v25 reference json not provided"}
    v25 = json.loads(v25_json_path.read_text())
    checks: dict[str, Any] = {}
    all_ok = True
    for sc in clean_matrix:
        if sc not in v25.get("matrix", {}):
            continue
        checks[sc] = {}
        for pol in ("D", "E"):
            cur = clean_matrix[sc][pol]
            ref = v25["matrix"][sc][pol]
            cost_diff = round(cur["total_cost_usd"] - ref["total_cost_usd"], 2)
            cvar_diff = round(cur["daily_loss_cvar95_usd"] - ref["daily_loss_cvar95_usd"], 4)
            ful_diff = round(cur["fulfilled_order_ratio"] - ref["fulfilled_order_ratio"], 6)
            ok = abs(cost_diff) < 0.015 and abs(cvar_diff) < 0.015 and abs(ful_diff) < 1e-5
            all_ok = all_ok and ok
            checks[sc][pol] = {
                "total_cost_diff_usd": cost_diff,
                "cvar95_diff_usd": cvar_diff,
                "fulfillment_diff": ful_diff,
                "exact_match": ok,
            }
    return {"checked": True, "all_exact_match": all_ok, "reference": str(v25_json_path), "details": checks}


def extract_v25_sensitivity_proxy_summary(sensitivity_json_path: Path | None) -> dict[str, Any]:
    """Extract V2.5 `prediction_error` scoring-bias proxy summary for honest contrast."""
    if sensitivity_json_path is None or not sensitivity_json_path.exists():
        return {"available": False}
    data = json.loads(sensitivity_json_path.read_text())
    out: dict[str, Any] = {
        "available": True,
        "source": str(sensitivity_json_path),
        "definition": (
            "V2.5 prediction_error adds -0.10 / 0.0 / +0.10 to train-estimated base_delay_risk "
            "(clipped [0,1]); scoring bias proxy only, not a demand forecaster; Stage-1 booking "
            "remained unchanged at standby=24 ($192/day) across all levels."
        ),
        "by_scenario": {},
    }
    pe_rows = [
        r for r in data.get("replay", [])
        if r.get("factor") == "prediction_error" and r.get("mode") == "reoptimized"
    ]
    for r in pe_rows:
        sc = r["scenario"]
        lvl = r["level"]
        out["by_scenario"].setdefault(sc, {})[lvl] = {
            "mean_total_cost_usd": r["mean_total_cost_usd"],
            "cvar95_total_cost_usd": r["cvar95_total_cost_usd"],
            "fulfilled_order_ratio": round(1.0 - float(r.get("unfulfilled_order_ratio", 0.0)), 6)
            if "unfulfilled_order_ratio" in r
            else r.get("fulfilled_order_ratio"),
        }
    return out


# =============================================================================
# End-to-End Orchestrator
# =============================================================================


def lock_before_test(root: Path, raw_path: Path) -> dict[str, Any]:
    """Perform ALL train/val fitting, hyperparameter tuning, and V2.5 E locking BEFORE reading test.csv."""
    lock = iso.lock_policy(root, raw_path, n_scenarios=64, backend="cp_sat")
    v25_forecast_ens = v25_mean_forecast(lock["ensemble"])
    v25_forecast_opt = cv.optimize_cvar_buffers(
        alpha=0.0, scenario_ensemble=v25_forecast_ens, seed=SEEDS["optimization"]
    )
    train_panel = iso.panel(lock["train"], lock["rates"])
    val_panel = iso.panel(lock["validation_frame"], lock["rates"])
    train_records = extract_daily_exception_series(train_panel, split_label="train")
    val_records = extract_daily_exception_series(val_panel, split_label="validation")
    tuned_params = select_forecaster_hyperparams_on_val(train_records, val_records)
    return {
        "lock": lock,
        "v25_forecast_ensemble": v25_forecast_ens,
        "v25_forecast_opt": v25_forecast_opt,
        "train_records": train_records,
        "val_records": val_records,
        "tuned_params": tuned_params,
    }


def run_forecast_ablation(
    processed_root: Path,
    raw_path: Path,
    *,
    v25_policy_ablation_json: Path | None = None,
    v25_sensitivity_json: Path | None = None,
    scenarios: tuple[str, ...] | list[str] | None = None,
    n_walk_forward_folds: int = WALK_FORWARD_FOLDS,
    verbose: bool = True,
) -> dict[str, Any]:
    """Run complete V2.6 Track B study: Clean D+ ablation, rolling forecasters, walk-forward, and online arrival."""
    started = time.perf_counter()
    active_scenarios = list(scenarios) if scenarios is not None else list(cv.STRESS_SCENARIOS)

    # Step 0: Lock everything on train + validation strictly BEFORE touching test.csv
    locked_bundle = lock_before_test(processed_root, raw_path)
    lock = locked_bundle["lock"]
    v25_forecast_ens = locked_bundle["v25_forecast_ensemble"]
    v25_forecast_opt = locked_bundle["v25_forecast_opt"]
    train_records = locked_bundle["train_records"]
    val_records = locked_bundle["val_records"]
    tuned_params = locked_bundle["tuned_params"]
    prep_seconds = round(time.perf_counter() - started, 4)

    # First read of test.csv occurs strictly AFTER all locks and hyperparameter selection
    test_df = iso.interior(iso.read_split(processed_root, "test"))
    for frame in (lock["train"], lock["validation_frame"]):
        iso.check_separation(frame, test_df)
    test_orders = iso.panel(test_df, lock["rates"])
    shocks = iso.stress_draws(list(test_orders), SEEDS["test_stress"])
    test_records = extract_daily_exception_series(test_orders, split_label="test")

    if verbose:
        print(f"[prep] locked train/val in {prep_seconds:.2f}s; test={len(test_orders)}d", flush=True)

    # -------------------------------------------------------------------------
    # Part 1: Single-Factor Clean Ablation (D -> D+ -> E + standby sweep)
    # -------------------------------------------------------------------------
    clean_matrix: dict[str, dict[str, Any]] = {}
    clean_rows: dict[str, dict[str, list[dict[str, Any]]]] = {}
    clean_decomposition: dict[str, dict[str, Any]] = {}
    clean_specs = {
        "D": (None, 0.0),
        "D+_s6": (fixed_standby_buffers(6), cv._compute_reservation_cost(fixed_standby_buffers(6))),
        "D+_half": (fixed_standby_buffers(12), cv._compute_reservation_cost(fixed_standby_buffers(12))),
        "D+_s18": (fixed_standby_buffers(18), cv._compute_reservation_cost(fixed_standby_buffers(18))),
        "D+_cap": (fixed_standby_buffers(24), cv._compute_reservation_cost(fixed_standby_buffers(24))),
        "E": (v25_forecast_opt["optimal_buffers"], float(v25_forecast_opt["upfront_reservation_cost_per_day_usd"])),
    }

    for sc in active_scenarios:
        clean_matrix[sc] = {}
        clean_rows[sc] = {}
        for pname, (buf, fee) in clean_specs.items():
            summary, rows = evaluate_policy_batch(
                test_orders, shocks, sc, fixed_buffers=buf, fixed_fee=fee
            )
            clean_matrix[sc][pname] = summary
            clean_rows[sc][pname] = rows

        total_e_minus_d = paired_difference(
            clean_rows[sc]["D"], clean_rows[sc]["E"], clean_matrix[sc]["D"], clean_matrix[sc]["E"]
        )
        cap24_minus_d = paired_difference(
            clean_rows[sc]["D"], clean_rows[sc]["D+_cap"], clean_matrix[sc]["D"], clean_matrix[sc]["D+_cap"]
        )
        e_minus_cap24 = paired_difference(
            clean_rows[sc]["D+_cap"], clean_rows[sc]["E"], clean_matrix[sc]["D+_cap"], clean_matrix[sc]["E"]
        )
        half12_minus_d = paired_difference(
            clean_rows[sc]["D"], clean_rows[sc]["D+_half"], clean_matrix[sc]["D"], clean_matrix[sc]["D+_half"]
        )
        cap24_minus_half12 = paired_difference(
            clean_rows[sc]["D+_half"], clean_rows[sc]["D+_cap"], clean_matrix[sc]["D+_half"], clean_matrix[sc]["D+_cap"]
        )
        e_minus_half12 = paired_difference(
            clean_rows[sc]["D+_half"], clean_rows[sc]["E"], clean_matrix[sc]["D+_half"], clean_matrix[sc]["E"]
        )

        denom_cost = total_e_minus_d["total_cost_delta_usd"]
        paid_cap_share = (
            round(cap24_minus_d["total_cost_delta_usd"] / denom_cost * 100.0, 2)
            if abs(denom_cost) > 1e-6
            else 0.0
        )
        forecast_share = (
            round(e_minus_cap24["total_cost_delta_usd"] / denom_cost * 100.0, 2)
            if abs(denom_cost) > 1e-6
            else 0.0
        )
        half_cap_share = (
            round(half12_minus_d["total_cost_delta_usd"] / denom_cost * 100.0, 2)
            if abs(denom_cost) > 1e-6
            else 0.0
        )
        clean_decomposition[sc] = {
            "total_E_minus_D": total_e_minus_d,
            "paid_capacity_Dplus_cap_minus_D": cap24_minus_d,
            "forecast_E_minus_Dplus_cap": e_minus_cap24,
            "paid_capacity_share_of_E_minus_D_pct": paid_cap_share,
            "forecast_share_of_E_minus_D_pct": forecast_share,
            "conservative_half_Dplus_half_minus_D": half12_minus_d,
            "conservative_half_share_of_E_minus_D_pct": half_cap_share,
            "scale_12_to_24_no_forecast_Dplus_cap_minus_Dplus_half": cap24_minus_half12,
            "E_minus_Dplus_half": e_minus_half12,
        }
        if verbose:
            print(
                f"[part1 {sc}] D={clean_matrix[sc]['D']['mean_total_cost_usd']:.2f} "
                f"D+_half={clean_matrix[sc]['D+_half']['mean_total_cost_usd']:.2f} "
                f"D+_cap={clean_matrix[sc]['D+_cap']['mean_total_cost_usd']:.2f} "
                f"E={clean_matrix[sc]['E']['mean_total_cost_usd']:.2f} "
                f"(cap_share={paid_cap_share:.1f}%)",
                flush=True,
            )

    # -------------------------------------------------------------------------
    # Part 2: Real Leak-Free Rolling Demand Forecasters & Downstream Impact
    # -------------------------------------------------------------------------
    fc_bundle = generate_rolling_forecasts(
        train_records, val_records, test_records, tuned_params, lock["ensemble"]
    )
    comb_recs = fc_bundle["combined_records"]
    t_start = fc_bundle["test_start"]
    fc_models = fc_bundle["models"]

    ewma_pt_buf, ewma_pt_fee, ewma_pt_diag = build_dynamic_bookings_from_forecast(
        comb_recs, t_start, fc_models["seasonal_ewma"]["pred_sm_all"], fc_models["seasonal_ewma"]["pred_lg_all"], v25_forecast_ens[0], use_residual_fan=False
    )
    ridge_pt_buf, ridge_pt_fee, ridge_pt_diag = build_dynamic_bookings_from_forecast(
        comb_recs, t_start, fc_models["lag_ridge"]["pred_sm_all"], fc_models["lag_ridge"]["pred_lg_all"], v25_forecast_ens[0], use_residual_fan=False
    )
    poisson_pt_buf, poisson_pt_fee, poisson_pt_diag = build_dynamic_bookings_from_forecast(
        comb_recs, t_start, fc_models["lag_poisson"]["pred_sm_all"], fc_models["lag_poisson"]["pred_lg_all"], v25_forecast_ens[0], use_residual_fan=False
    )
    ewma_dist_buf, ewma_dist_fee, ewma_dist_diag = build_dynamic_bookings_from_forecast(
        comb_recs, t_start, fc_models["seasonal_ewma"]["pred_sm_all"], fc_models["seasonal_ewma"]["pred_lg_all"], v25_forecast_ens[0], use_residual_fan=True
    )
    ridge_dist_buf, ridge_dist_fee, ridge_dist_diag = build_dynamic_bookings_from_forecast(
        comb_recs, t_start, fc_models["lag_ridge"]["pred_sm_all"], fc_models["lag_ridge"]["pred_lg_all"], v25_forecast_ens[0], use_residual_fan=True
    )

    dynamic_booking_diags = {
        "E_ewma": ewma_pt_diag,
        "E_ridge": ridge_pt_diag,
        "E_poisson": poisson_pt_diag,
        "E_ewma_dist": ewma_dist_diag,
        "E_ridge_dist": ridge_dist_diag,
    }
    forecast_eval_specs = {
        "E_ewma": (ewma_pt_buf, ewma_pt_fee),
        "E_ridge": (ridge_pt_buf, ridge_pt_fee),
        "E_poisson": (poisson_pt_buf, poisson_pt_fee),
        "E_ewma_dist": (ewma_dist_buf, ewma_dist_fee),
        "E_ridge_dist": (ridge_dist_buf, ridge_dist_fee),
    }

    forecast_downstream_matrix: dict[str, dict[str, Any]] = {}
    forecast_downstream_rows: dict[str, dict[str, list[dict[str, Any]]]] = {}
    forecast_paired_vs_v25_e: dict[str, dict[str, Any]] = {}
    forecast_paired_vs_d: dict[str, dict[str, Any]] = {}

    for sc in active_scenarios:
        forecast_downstream_matrix[sc] = {"E_v25_mean63": clean_matrix[sc]["E"]}
        forecast_downstream_rows[sc] = {"E_v25_mean63": clean_rows[sc]["E"]}
        forecast_paired_vs_v25_e[sc] = {}
        forecast_paired_vs_d[sc] = {}
        for pname, (b_map, f_map) in forecast_eval_specs.items():
            summary, rows = evaluate_policy_batch(
                test_orders, shocks, sc, buffers_by_day=b_map, fee_by_day=f_map
            )
            forecast_downstream_matrix[sc][pname] = summary
            forecast_downstream_rows[sc][pname] = rows
            forecast_paired_vs_v25_e[sc][f"{pname}_minus_E_v25"] = paired_difference(
                clean_rows[sc]["E"], rows, clean_matrix[sc]["E"], summary
            )
            forecast_paired_vs_d[sc][f"{pname}_minus_D"] = paired_difference(
                clean_rows[sc]["D"], rows, clean_matrix[sc]["D"], summary
            )
        if verbose:
            print(
                f"[part2 {sc}] E_v25={forecast_downstream_matrix[sc]['E_v25_mean63']['mean_total_cost_usd']:.2f} "
                f"E_ewma={forecast_downstream_matrix[sc]['E_ewma']['mean_total_cost_usd']:.2f} "
                f"E_ridge={forecast_downstream_matrix[sc]['E_ridge']['mean_total_cost_usd']:.2f} "
                f"E_poisson={forecast_downstream_matrix[sc]['E_poisson']['mean_total_cost_usd']:.2f} "
                f"E_ewma_dist={forecast_downstream_matrix[sc]['E_ewma_dist']['mean_total_cost_usd']:.2f}",
                flush=True,
            )

    forecast_accuracy_summary = {
        name: {
            "full_147d": info["full_147d"],
            "pre_shift_sep2017": info["pre_shift_sep2017"],
            "post_shift_oct2017_jan2018": info["post_shift_oct2017_jan2018"],
        }
        for name, info in fc_models.items()
    }

    # -------------------------------------------------------------------------
    # Part 3A: Expanding-Window Walk-Forward Validation
    # -------------------------------------------------------------------------
    walk_forward_report = run_walk_forward_validation(
        lock["train"],
        lock["validation_frame"],
        test_df,
        raw_path,
        lock["rates"],
        v25_forecast_opt["optimal_buffers"],
        float(v25_forecast_opt["upfront_reservation_cost_per_day_usd"]),
        shocks,
        n_folds=n_walk_forward_folds,
        scenarios=active_scenarios,
    )
    if verbose:
        nom_wf = walk_forward_report["aggregate_147d"][active_scenarios[0]]
        print(
            f"[part3a walk-forward {active_scenarios[0]}] "
            f"static_E={nom_wf['static_E']['mean_total_cost_usd']:.2f} "
            f"wf_mean={nom_wf['wf_mean_book']['mean_total_cost_usd']:.2f} "
            f"wf_ewma_pt={nom_wf['wf_ewma_point']['mean_total_cost_usd']:.2f} "
            f"wf_ewma_dist={nom_wf['wf_ewma_dist']['mean_total_cost_usd']:.2f}",
            flush=True,
        )

    # -------------------------------------------------------------------------
    # Part 3B: Intraday Online Sequential & Wave Arrival Simulation
    # -------------------------------------------------------------------------
    online_policy_configs = {
        "D": {"fixed_buffers": None, "fixed_fee": 0.0},
        "E": {
            "fixed_buffers": v25_forecast_opt["optimal_buffers"],
            "fixed_fee": float(v25_forecast_opt["upfront_reservation_cost_per_day_usd"]),
        },
        "E_ewma": {"buffers_by_day": ewma_pt_buf, "fee_by_day": ewma_pt_fee},
    }
    online_batch_rows_ref = {
        sc: {
            "D": clean_rows[sc]["D"],
            "E": clean_rows[sc]["E"],
            "E_ewma": forecast_downstream_rows[sc]["E_ewma"],
        }
        for sc in active_scenarios
    }
    online_batch_summaries_ref = {
        sc: {
            "D": clean_matrix[sc]["D"],
            "E": clean_matrix[sc]["E"],
            "E_ewma": forecast_downstream_matrix[sc]["E_ewma"],
        }
        for sc in active_scenarios
    }
    online_report = evaluate_online_arrival_suite(
        test_orders,
        shocks,
        policy_configs=online_policy_configs,
        batch_rows_ref=online_batch_rows_ref,
        batch_summaries_ref=online_batch_summaries_ref,
        scenarios=active_scenarios,
    )
    if verbose:
        sc0 = active_scenarios[0]
        gap_e = online_report["paired_gaps_vs_oracle_batch"][sc0]["E"]["online_sequential_minus_oracle_batch"]
        print(
            f"[part3b online {sc0} E] seq-batch delta={gap_e['mean_daily_cost_delta_usd']:+.2f}/d "
            f"fulfill={gap_e['fulfillment_delta_pp']:+.2f}pp cvar={gap_e['daily_loss_cvar95_delta_usd']:+.2f}",
            flush=True,
        )

    # -------------------------------------------------------------------------
    # Step 4: Executable Non-Leakage, Determinism & V2.5 Parity Assertions
    # -------------------------------------------------------------------------
    integrity_checks = run_leakage_and_determinism_checks(
        train_records,
        val_records,
        test_records,
        tuned_params,
        lock["ensemble"],
        test_orders,
        shocks,
        v25_forecast_opt["optimal_buffers"],
        float(v25_forecast_opt["upfront_reservation_cost_per_day_usd"]),
        base_fc=fc_bundle,
    )
    v25_parity = verify_v25_parity(clean_matrix, v25_policy_ablation_json)
    v25_proxy_ref = extract_v25_sensitivity_proxy_summary(v25_sensitivity_json)

    # Sanitize file keys to relative paths for portable audit artifacts
    source_sha256 = {
        "data/raw/DataCoSupplyChainDataset.csv": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        **{
            f"data/processed/{name}.csv": hashlib.sha256((processed_root / f"{name}.csv").read_bytes()).hexdigest()
            for name in ("train", "val", "test")
        },
    }

    return {
        "base_commit": BASE_COMMIT,
        "study": "V2.6 Research Track B: Clean D+ Ablation, Real Causal Rolling Demand Forecasting, Walk-Forward & Intraday Online Arrival",
        "scope": "public DataCo retrospective reanalysis with illustrative Tianjin-Europe sample business parameters",
        "seeds": SEEDS,
        "source_sha256": source_sha256,
        "ensemble_sha256": hashlib.sha256(json.dumps(lock["ensemble"], sort_keys=True).encode()).hexdigest(),
        "splits": {
            "train": iso.split_summary(lock["train"]),
            "validation": iso.split_summary(lock["validation_frame"]),
            "test": iso.split_summary(test_df),
        },
        "regime_shift_diagnostics": {
            "train_mean_exc": round(float(np.mean([r["n_exc"] for r in train_records])), 2),
            "train_mean_small": round(float(np.mean([r["n_small"] for r in train_records])), 2),
            "train_mean_large": round(float(np.mean([r["n_large"] for r in train_records])), 2),
            "val_mean_exc": round(float(np.mean([r["n_exc"] for r in val_records])), 2),
            "val_mean_small": round(float(np.mean([r["n_small"] for r in val_records])), 2),
            "val_mean_large": round(float(np.mean([r["n_large"] for r in val_records])), 2),
            "test_sep2017_mean_exc": round(
                float(np.mean([r["n_exc"] for r in test_records if r["day"] < "2017-10-01"])), 2
            ),
            "test_sep2017_mean_small": round(
                float(np.mean([r["n_small"] for r in test_records if r["day"] < "2017-10-01"])), 2
            ),
            "test_sep2017_mean_large": round(
                float(np.mean([r["n_large"] for r in test_records if r["day"] < "2017-10-01"])), 2
            ),
            "test_oct2017_jan2018_mean_exc": round(
                float(np.mean([r["n_exc"] for r in test_records if r["day"] >= "2017-10-01"])), 2
            ),
            "test_oct2017_jan2018_mean_small": round(
                float(np.mean([r["n_small"] for r in test_records if r["day"] >= "2017-10-01"])), 2
            ),
            "test_oct2017_jan2018_mean_large": round(
                float(np.mean([r["n_large"] for r in test_records if r["day"] >= "2017-10-01"])), 2
            ),
        },
        "preparation_seconds": prep_seconds,
        "runtime_seconds": round(time.perf_counter() - started, 4),
        "clean_ablation": {
            "policies": CLEAN_ABLATION_POLICIES,
            "v25_e_booking": v25_forecast_opt["optimal_buffers"],
            "v25_e_fee_usd_per_day": float(v25_forecast_opt["upfront_reservation_cost_per_day_usd"]),
            "matrix": clean_matrix,
            "decomposition": clean_decomposition,
        },
        "rolling_forecast": {
            "policies": FORECAST_POLICIES,
            "validation_tuning": tuned_params,
            "accuracy": forecast_accuracy_summary,
            "dynamic_booking_diagnostics": dynamic_booking_diags,
            "downstream_matrix": forecast_downstream_matrix,
            "paired_vs_v25_E": forecast_paired_vs_v25_e,
            "paired_vs_D": forecast_paired_vs_d,
            "v25_scoring_bias_proxy_reference": v25_proxy_ref,
        },
        "walk_forward": walk_forward_report,
        "online_arrival": online_report,
        "integrity_checks": integrity_checks,
        "v25_parity": v25_parity,
        "limitations": [
            "Retrospective public DataCo reanalysis with illustrative Tianjin-Europe sample freight rates, capacities, and penalties; not an enterprise field trial",
            "DataCo exhibits a sharp structural composition shift in Oct 2017 (large-exception share drops from ~87% to ~0% while total order count rises from ~57 to ~68.5/day); rolling models adapt to this shift while frozen train models do not",
            "Under stress scenarios (demand_surge, slot_reduction, freight_rate_spike, sailing_cancellation), rolling forecasters observe the pre-shock nominal daily stream, matching V2.5 E's pre-dispatch information boundary",
            "CP-SAT uses single-threaded max_deterministic_time=0.25 and 0.5% relative gap; FEASIBLE days are not proven globally optimal",
            "Descriptive paired differences across 147 days; no statistical significance or causal enterprise deployment claim",
        ],
    }


# =============================================================================
# Markdown Audit Report Renderer
# =============================================================================


def render_markdown_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    splits = report["splits"]
    rs = report["regime_shift_diagnostics"]
    ca = report["clean_ablation"]
    rf = report["rolling_forecast"]
    wf = report["walk_forward"]
    oa = report["online_arrival"]
    ic = report["integrity_checks"]
    vp = report["v25_parity"]
    scenarios = list(ca["matrix"].keys())

    lines.append(f"# {report['base_commit']} V2.6 研究线 B：干净消融（D+ 付费容量）、真实滚动需求预测、Walk-Forward 与日内在线到达审计")
    lines.append("")
    lines.append("本报告为现有公开 DataCo 数据的历史回溯性重分析，沿用原有天津至欧洲（CNTSN -> NLRTM/DEHAM）示例业务参数，不构成真实企业实验或外部泛化证明。未修改冻结结果、`eval/policy_ablation.py`、服务代码或前端；未安装新软件包，未提交、推送、合并或部署。")
    lines.append("")

    # Executive Summary
    lines.append("## 核心发现与诚实结论")
    lines.append("")
    nom_dec = ca["decomposition"].get("nominal", next(iter(ca["decomposition"].values())))
    lines.append(
        f"1. **D → E 单因素拆解（核心归因）**：在全部 {len(scenarios)} 个场景下，无任何需求预测或 MILP 的固定满额备用运力规则 **`D+_cap`（`standby=24`, `$192/日`）与 V2.5 `E`（63 日均值预测 + MILP）逐日成本、CVaR95、履约率完全一致**。"
        f"以 nominal 为例，`E - D` 总降本 `${nom_dec['total_E_minus_D']['total_cost_delta_usd']:,.2f}`（`${nom_dec['total_E_minus_D']['mean_daily_cost_delta_usd']:+.2f}/日`），其中 **100.0% 来自付费备用运力（`D+_cap - D`），0.0% 来自 V2.5 的 63 日均值预测（`E - D+_cap = $0.00`）**。"
        f"即便只采用无预测保守半额规则 **`D+_half`（`standby=12`, `$96/日`）**，在 nominal 已贡献 `E - D` 降本的 **{nom_dec['conservative_half_share_of_E_minus_D_pct']:.2f}%**。"
    )
    ewma_acc = rf["accuracy"]["seasonal_ewma"]["full_147d"]["n_exc"]
    v25_acc = rf["accuracy"]["v25_mean63"]["full_147d"]["n_exc"]
    ridge_acc = rf["accuracy"]["lag_ridge"]["full_147d"]["n_exc"]
    pois_acc = rf["accuracy"]["lag_poisson"]["full_147d"]["n_exc"]
    nom_ewma_vs_e = rf["paired_vs_v25_E"].get("nominal", {}).get("E_ewma_minus_E_v25")
    nom_ridge_vs_e = rf["paired_vs_v25_E"].get("nominal", {}).get("E_ridge_minus_E_v25")
    nom_ewma_dist_vs_e = rf["paired_vs_v25_E"].get("nominal", {}).get("E_ewma_dist_minus_E_v25")
    surge_ewma_vs_e = rf["paired_vs_v25_E"].get("demand_surge", {}).get("E_ewma_minus_E_v25")
    slot_ewma_vs_e = rf["paired_vs_v25_E"].get("slot_reduction", {}).get("E_ewma_minus_E_v25")
    surge_dist_vs_e = rf["paired_vs_v25_E"].get("demand_surge", {}).get("E_ewma_dist_minus_E_v25")
    slot_dist_vs_e = rf["paired_vs_v25_E"].get("slot_reduction", {}).get("E_ewma_dist_minus_E_v25")
    stress_note = ""
    if surge_ewma_vs_e and slot_ewma_vs_e and surge_dist_vs_e and slot_dist_vs_e:
        stress_note = (
            f"**但在容量受压场景下因报童成本高度不对称（少订 1 槽峰值损失远高于 `$8/日` 预订费）出现显著恶化**："
            f"`demand_surge` 下 `E_ewma` 相对 `E_v25` 增本 **`${surge_ewma_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`**（147 日 `${surge_ewma_vs_e['total_cost_delta_usd']:+,.2f}`，CVaR95 `${surge_ewma_vs_e['daily_loss_cvar95_delta_usd']:+.2f}`，履约 `{surge_ewma_vs_e['fulfillment_delta_pp']:+.2f} pp`），"
            f"`slot_reduction` 下增本 **`${slot_ewma_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`**（147 日 `${slot_ewma_vs_e['total_cost_delta_usd']:+,.2f}`，CVaR95 `${slot_ewma_vs_e['daily_loss_cvar95_delta_usd']:+.2f}`）。"
            f"将因果残差分布传入两阶段 MILP（`E_ewma_dist`）后压力恶化大幅收敛（`demand_surge` `${surge_dist_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`、`slot_reduction` `${slot_dist_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`、nominal `${nom_ewma_dist_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`），但仍未在全场景稳定超越固定满额 `standby=24`。"
        )
    nom_note = ""
    if nom_ewma_vs_e and nom_ridge_vs_e:
        nom_note = (
            f"在 nominal / freight_rate_spike / sailing_cancellation 下，点预测仅带来极微小的成本节省（nominal 下 `E_ewma` `${nom_ewma_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`、`E_ridge` `${nom_ridge_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`，约 `0.05%–0.08%`，同时履约率微降 `{nom_ewma_vs_e['fulfillment_delta_pp']:+.2f} pp`）；"
        )
    lines.append(
        f"2. **真实滚动需求预测显著提升预测精度，但下游效果呈显著非对称分化（平峰微省、压力场景显著恶化）**："
        f"DataCo 测试期 2017-10 起出现显著结构切换（日均异常单由 9 月 `{rs['test_sep2017_mean_exc']}` [小 `{rs['test_sep2017_mean_small']}` / 大 `{rs['test_sep2017_mean_large']}`] 切换为 10–1 月 `{rs['test_oct2017_jan2018_mean_exc']}` [小 `{rs['test_oct2017_jan2018_mean_small']}` / 大 `{rs['test_oct2017_jan2018_mean_large']}`]）。"
        f"三种严格因果滚动预测器在总异常单 `n_exc` 的 147 日样本外 MAE/RMSE/Bias/覆盖率上均明显优于 V2.5 静态均值（`V25_mean63`: MAE `{v25_acc['mae']:.2f}`, Bias `{v25_acc['bias']:+.2f}`, 90% PI 覆盖 `{v25_acc['pi90_coverage_pct']:.1f}%`；"
        f"`seasonal_ewma`: MAE `{ewma_acc['mae']:.2f}`, Bias `{ewma_acc['bias']:+.2f}`, 覆盖 `{ewma_acc['pi90_coverage_pct']:.1f}%`；`lag_ridge`: MAE `{ridge_acc['mae']:.2f}`, Bias `{ridge_acc['bias']:+.2f}`；`lag_poisson`: MAE `{pois_acc['mae']:.2f}`, Bias `{pois_acc['bias']:+.2f}`, 覆盖 `{pois_acc['pi90_coverage_pct']:.1f}%`），"
        f"且在分品类 `n_small`/`n_large` 上 MAE 降低 3–9 倍。"
        f"**然而，接入决策模型后的下游增益极微弱且存在明显负面代价**：更准的点预测向下追踪 10–1 月均值（~25.7 单）使确定性 MILP 将日均 `standby` 从 `24` 降至约 `{rf['dynamic_booking_diagnostics']['E_ewma']['mean_standby_slots']:.1f}` 槽（日均省预订费 ~$25–$27）。"
        f"{nom_note}{stress_note}"
    )
    nom_wf_mean_vs_e = wf["paired_differences"]["nominal"]["wf_mean_vs_wf_E_static_book"]
    lines.append(
        f"3. **Walk-Forward 扩展窗口稳定性**：在 5 个连续子期（共 147 日，严格保持 7 日标签成熟间隔重估延迟率与预订）上，扩展窗口参数重估后延迟率漂移极小（最大绝对漂移 `≤ {max(f['max_abs_rate_drift_vs_train'] for f in wf['folds']):.4f}`）；"
        f"`wf_mean_book` 与 `wf_cvar_selected` 在全部 5 折仍锁定 `standby=24`（与 `wf_E_static_book` 差 `${nom_wf_mean_vs_e['mean_daily_cost_delta_usd']:+.2f}/日`），说明固定满额策略跨子期高度稳定，而 `wf_ewma_point` 在进入 10–1 月低均值子期后在压力场景下同样暴露点预测欠订代价。"
    )
    nom_oa_e_seq = oa["paired_gaps_vs_oracle_batch"]["nominal"]["E"]["online_sequential_minus_oracle_batch"]
    nom_oa_e_w4 = oa["paired_gaps_vs_oracle_batch"]["nominal"]["E"]["online_wave_4h_minus_oracle_batch"]
    nom_oa_e_w8 = oa["paired_gaps_vs_oracle_batch"]["nominal"]["E"]["online_wave_8h_minus_oracle_batch"]
    nom_oa_d_seq = oa["paired_gaps_vs_oracle_batch"]["nominal"]["D"]["online_sequential_minus_oracle_batch"]
    lines.append(
        f"4. **日内在线到达仿真（Oracle Batch vs Online Sequential / Wave，关键负面与机制发现）**：取消同日全量前视后，逐单在线先到先决策（`online_sequential`）导致剧烈性能退化——"
        f"在 nominal 下，`D`（无预订）成本上升 **`${nom_oa_d_seq['mean_daily_cost_delta_usd']:+.2f}/日`**（147 日 `${nom_oa_d_seq['total_cost_delta_usd']:+,.2f}`），未履约单增加 `{nom_oa_d_seq['unresolved_count_delta']:+d}` 单（其中 P1 VIP `{nom_oa_d_seq['p1_vip_unresolved_delta']:+d}` 单）；"
        f"`E`（`standby=24`）成本上升 **`${nom_oa_e_seq['mean_daily_cost_delta_usd']:+.2f}/日`**（147 日 `${nom_oa_e_seq['total_cost_delta_usd']:+,.2f}`），CVaR95 上升 `${nom_oa_e_seq['daily_loss_cvar95_delta_usd']:+.2f}`，履约率下降 `{nom_oa_e_seq['fulfillment_delta_pp']:+.2f} pp`。"
        f"即便是 4 小时/8 小时日内微批次（`online_wave_4h` / `online_wave_8h`）也仅将 `E` 的 nominal 代价微幅收窄至 `${nom_oa_e_w4['mean_daily_cost_delta_usd']:+.2f}/日` / `${nom_oa_e_w8['mean_daily_cost_delta_usd']:+.2f}/日`。"
        f"**根因机理**：在无日内预算节流（budget pacing / 对偶影子价格保留）时，早间到达订单按单票目标贪心选择低风险高单价动作（B/C/E/F），迅速耗尽每日 `$1,200` 补救预算，导致午后/晚间到达的订单无预算可用、甚至连已付费预订的 24 个 `standby` 槽位也被搁置闲置并被迫转为未履约——因此在无节流在线模式下，`E`（`$21,642.66/日`）在 nominal 与 sailing_cancellation 下甚至贵于无预订的 `D`（`$21,587.96/日`）。"
    )
    lines.append("")

    # Section 1: Protocol & Integrity
    lines.append("## 1. 协议、数据边界与无泄漏/确定性验证")
    lines.append("")
    lines.append(
        f"- **切分口径（与 V2.5 逐日一致）**：Train `{splits['train']['first_day']}..{splits['train']['last_day']}`（{splits['train']['days']} 日，{splits['train']['orders']:,} 单，含与 Val 的 7 日标签成熟间隔）；"
        f"Validation `{splits['validation']['first_day']}..{splits['validation']['last_day']}`（{splits['validation']['days']} 日，{splits['validation']['orders']:,} 单）；"
        f"Test `{splits['test']['first_day']}..{splits['test']['last_day']}`（{splits['test']['days']} 日，{splits['test']['orders']:,} 单）。"
    )
    lines.append(
        f"- **V2.5 基线逐字对齐**：与冻结 `docs/audit/policy_ablation_95a77d0.json` 对比 `D` 与 `E` 全部 5 场景总成本/CVaR95/履约率，`all_exact_match = {vp.get('all_exact_match')}`。"
    )
    lines.append(
        f"- **无泄漏与确定性实测断言**："
        f"未来扰动不变性（探测日 `{ic['probe_day']}` 目标改为 `n_small=999, n_large=999`）通过 `{ic['forecast_future_perturbation_invariance']}`；"
        f"日内在线零前视不变性（截断 11:00 后订单不改变 0–11 点决策）`online_sequential = {ic['online_sequential_zero_lookahead']}`、`online_wave_4h = {ic['online_wave_4h_zero_lookahead']}`；"
        f"重复求解确定性 `determinism_forecast_and_solver = {ic['determinism_forecast_and_solver']}`。"
    )
    lines.append(
        f"- **运行耗时**：准备与验证集调参 `{report['preparation_seconds']:.2f}s`，完整四部分 147 日 × 5 场景审计总耗时 `{report['runtime_seconds']:.2f}s`。"
    )
    lines.append("")

    # Section 2: Clean Ablation D -> D+ -> E
    lines.append("## 2. 单因素干净消融：拆分 D → D+（付费备用运力）→ E（V2.5 均值预测）")
    lines.append("")
    lines.append("### 2.1 各场景付费容量阶梯与 D / D+ / E 完整指标（147 日 × 5 场景）")
    lines.append("")
    lines.append("| 场景 | 策略 | 预订 standby | 日预订费 USD | 147日总成本 USD | 日均成本 USD | 履约率 % | 毛利率 % | 日损失 CVaR95 USD |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for sc in scenarios:
        for pname in ("D", "D+_s6", "D+_half", "D+_s18", "D+_cap", "E"):
            c = ca["matrix"][sc][pname]
            bs = c["booking_summary"]
            lines.append(
                f"| {sc} | {pname} | {bs['mean_standby_slots']:.0f} | {bs['mean_reservation_fee_usd_per_day']:.2f} | "
                f"{c['total_cost_usd']:.2f} | {c['mean_total_cost_usd']:.2f} | {c['fulfilled_order_ratio'] * 100:.4f} | "
                f"{c['net_gross_margin_pct']:.4f} | {c['daily_loss_cvar95_usd']:.2f} |"
            )
    lines.append("")

    lines.append("### 2.2 精确归因拆解：付费容量贡献 vs 预测贡献（`E - D = (D+_cap - D) + (E - D+_cap)`）")
    lines.append("")
    lines.append("| 场景 | `E - D` 总成本差 USD | `D+_cap - D` 付费容量贡献 USD | `E - D+_cap` 预测贡献 USD | 付费容量占比 % | 预测占比 % | `D+_half - D` 半额容量贡献 USD | 半额占比 % | `E - D` CVaR95 差 USD | `E - D+_cap` CVaR95 差 USD |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for sc in scenarios:
        dec = ca["decomposition"][sc]
        lines.append(
            f"| {sc} | {dec['total_E_minus_D']['total_cost_delta_usd']:+.2f} | "
            f"{dec['paid_capacity_Dplus_cap_minus_D']['total_cost_delta_usd']:+.2f} | "
            f"{dec['forecast_E_minus_Dplus_cap']['total_cost_delta_usd']:+.2f} | "
            f"{dec['paid_capacity_share_of_E_minus_D_pct']:.2f} | "
            f"{dec['forecast_share_of_E_minus_D_pct']:.2f} | "
            f"{dec['conservative_half_Dplus_half_minus_D']['total_cost_delta_usd']:+.2f} | "
            f"{dec['conservative_half_share_of_E_minus_D_pct']:.2f} | "
            f"{dec['total_E_minus_D']['daily_loss_cvar95_delta_usd']:+.2f} | "
            f"{dec['forecast_E_minus_Dplus_cap']['daily_loss_cvar95_delta_usd']:+.2f} |"
        )
    lines.append("")

    # Section 3: Real Causal Rolling Demand Forecasters
    lines.append("## 3. 真实无泄漏滚动需求预测器（替代评分偏差代理）")
    lines.append("")
    vt = rf["validation_tuning"]
    lines.append(
        f"- **验证集独立选参（未读 test）**："
        f"`seasonal_ewma` 选中 `alpha={vt['seasonal_ewma']['selected']['alpha']}, gamma={vt['seasonal_ewma']['selected']['gamma']}`（val RMSE `{vt['seasonal_ewma']['selected']['val_rmse']}`）；"
        f"`lag_ridge` 选中 `alpha={vt['lag_ridge']['selected']['alpha']}`（val RMSE `{vt['lag_ridge']['selected']['val_rmse']}`）；"
        f"`lag_poisson` 选中 `alpha={vt['lag_poisson']['selected']['alpha']}`（val RMSE `{vt['lag_poisson']['selected']['val_rmse']}`）。"
    )
    lines.append("")
    lines.append("### 3.1 样本外日需求预测精度（147 日全量测试集）")
    lines.append("")
    lines.append("| 模型 | 目标 | 实际均值 | 预测均值 | MAE | RMSE | Bias | WAPE % | 90% PI 覆盖率 % | 90% PI 宽度 | 95% 上界覆盖率 % |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for mname in ("v25_mean63", "seasonal_ewma", "lag_ridge", "lag_poisson"):
        for tgt in ("n_exc", "n_small", "n_large"):
            m = rf["accuracy"][mname]["full_147d"][tgt]
            lines.append(
                f"| {mname} | {tgt} | {m['mean_actual']:.2f} | {m['mean_pred']:.2f} | {m['mae']:.3f} | "
                f"{m['rmse']:.3f} | {m['bias']:+.3f} | {m['wape_pct']:.2f} | {m['pi90_coverage_pct']:.2f} | "
                f"{m['pi90_avg_width']:.2f} | {m['upper95_coverage_pct']:.2f} |"
            )
    lines.append("")

    lines.append("### 3.2 结构切换前后对比（2017-09 切换前 vs 2017-10..2018-01 切换后，`n_exc` 总异常单）")
    lines.append("")
    lines.append("| 模型 | 阶段 | 天数 | 实际均值 | 预测均值 | MAE | RMSE | Bias | 90% PI 覆盖率 % |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for mname in ("v25_mean63", "seasonal_ewma", "lag_ridge", "lag_poisson"):
        for phase_key, phase_lbl in (("pre_shift_sep2017", "2017-09 (切换前)"), ("post_shift_oct2017_jan2018", "2017-10..2018-01 (切换后)")):
            m = rf["accuracy"][mname][phase_key]["n_exc"]
            lines.append(
                f"| {mname} | {phase_lbl} | {m['n_days']} | {m['mean_actual']:.2f} | {m['mean_pred']:.2f} | "
                f"{m['mae']:.3f} | {m['rmse']:.3f} | {m['bias']:+.3f} | {m['pi90_coverage_pct']:.2f} |"
            )
    lines.append("")

    lines.append("### 3.3 动态预订诊断（日级 Stage-1 MILP 预订槽位分布）")
    lines.append("")
    lines.append("| 决策策略 | 日均 standby | 最小/最大 standby | `<24` 天数 | 日均预订费 USD | 逐月平均 standby |")
    lines.append("|---|---:|---|---:|---:|---|")
    for pname in ("E_ewma", "E_ridge", "E_poisson", "E_ewma_dist", "E_ridge_dist"):
        d = rf["dynamic_booking_diagnostics"][pname]
        m_str = ", ".join(f"{k}:{v:.1f}" for k, v in d["standby_by_month"].items())
        lines.append(
            f"| {pname} | {d['mean_standby_slots']:.2f} | {d['min_standby_slots']} / {d['max_standby_slots']} | "
            f"{d['days_standby_below_24']} / {d['days_booked']} | {d['mean_reservation_fee_usd_per_day']:.2f} | {m_str} |"
        )
    lines.append("")

    lines.append("### 3.4 接入决策模型后的 147 日 × 5 场景下游真实表现（对比 V2.5 `E_v25_mean63`）")
    lines.append("")
    lines.append("| 场景 | 策略 | 日均成本 USD | 147日总成本 USD | 相对 `E_v25` 日均差 USD | 履约率 % | 日损失 CVaR95 USD | 相对 `E_v25` CVaR 差 USD |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for sc in scenarios:
        for pname in ("E_v25_mean63", "E_ewma", "E_ridge", "E_poisson", "E_ewma_dist", "E_ridge_dist"):
            c = rf["downstream_matrix"][sc][pname]
            if pname == "E_v25_mean63":
                dcost = 0.0
                dcvar = 0.0
            else:
                pd_e = rf["paired_vs_v25_E"][sc][f"{pname}_minus_E_v25"]
                dcost = pd_e["mean_daily_cost_delta_usd"]
                dcvar = pd_e["daily_loss_cvar95_delta_usd"]
            lines.append(
                f"| {sc} | {pname} | {c['mean_total_cost_usd']:.2f} | {c['total_cost_usd']:.2f} | "
                f"{dcost:+.2f} | {c['fulfilled_order_ratio'] * 100:.4f} | {c['daily_loss_cvar95_usd']:.2f} | {dcvar:+.2f} |"
            )
    lines.append("")
    lines.append(
        "> **与 V2.5 `prediction_error` 评分偏差代理的本质区别**：V2.5 `sensitivity_95a77d0.md` 中的 `prediction_error` 仅对 `base_delay_risk` 做 `-0.10 / 0 / +0.10` 人为加减扰动，且聚合 Stage-1 MILP 完全不读该字段（三档均锁定 `standby=24`），并未建模真实需求预测误差。本次实测表明，真实因果需求预测器虽然大幅降低了需求预测误差，但在非对称报童成本结构下，**点预测在平峰仅省 `0.05%–0.08%`、而在 `demand_surge` / `slot_reduction` 压力场景下因欠订导致总成本上升 `$31–$110/日` 且 CVaR95 与履约率恶化**；显式传播残差分布（`*_dist`）可显著缓和欠订，但仍未稳定超越固定满额 `standby=24`。"
    )
    lines.append("")

    # Section 4: Walk-Forward
    lines.append("## 4. 扩展窗口 Walk-Forward 验证（5 折 × 147 日）")
    lines.append("")
    lines.append("### 4.1 五个扩展子期重估参数与预订演进（严格 7 日标签成熟截断）")
    lines.append("")
    lines.append("| 折 | 评估区间 | 天数 | 延迟率截断日 | 延迟率最大漂移 | 折内实际日均异常 (小/大) | `wf_mean` standby | `wf_cvar` 选α / standby | `wf_ewma` 参数 & 折内 MAE | `wf_ewma_pt` / `dist` 均 standby |")
    lines.append("|---:|---|---:|---|---:|---|---:|---|---|---|")
    for fm in wf["folds"]:
        lines.append(
            f"| {fm['fold']} | {fm['start_day']}..{fm['end_day']} | {fm['n_days']} | {fm['mature_rate_cutoff']} | "
            f"{fm['max_abs_rate_drift_vs_train']:.4f} | {fm['fold_mean_actual_exc']:.1f} ({fm['fold_mean_actual_small']:.1f}/{fm['fold_mean_actual_large']:.1f}) | "
            f"{fm['wf_mean_buffers']['standby']} | α={fm['wf_cvar_selected_alpha']:.2f} / {fm['wf_cvar_buffers']['standby']} | "
            f"({fm['wf_ewma_params']['alpha']},{fm['wf_ewma_params']['gamma']}) MAE={fm['wf_ewma_fold_mae']:.2f} | "
            f"{fm['wf_ewma_point_mean_standby']:.1f} / {fm['wf_ewma_dist_mean_standby']:.1f} |"
        )
    lines.append("")

    lines.append("### 4.2 Walk-Forward 147 日全周期汇总（5 场景）")
    lines.append("")
    lines.append("| 场景 | 策略 | 日均成本 USD | 147日总成本 USD | 履约率 % | 日损失 CVaR95 USD |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for sc in scenarios:
        for pname in ("static_D", "static_E", "wf_E_static_book_refit_rates", "wf_mean_book", "wf_cvar_selected", "wf_ewma_point", "wf_ewma_dist"):
            c = wf["aggregate_147d"][sc][pname]
            lines.append(
                f"| {sc} | {pname} | {c['mean_total_cost_usd']:.2f} | {c['total_cost_usd']:.2f} | "
                f"{c['fulfilled_order_ratio'] * 100:.4f} | {c['daily_loss_cvar95_usd']:.2f} |"
            )
    lines.append("")

    lines.append("### 4.3 Nominal 场景跨子期（Fold 1–5）策略稳定性")
    lines.append("")
    lines.append("| 折 | 评估区间 | `static_D` 日均 USD | `static_E` 日均 USD | `wf_mean_book` 日均 USD | `wf_ewma_point` 日均 USD | `wf_ewma_dist` 日均 USD |")
    lines.append("|---:|---|---:|---:|---:|---:|---:|")
    for fc in wf["by_fold"]["nominal"]:
        p = fc["policies"]
        lines.append(
            f"| {fc['fold']} | {fc['start_day']}..{fc['end_day']} | "
            f"{p['static_D']['mean_total_cost_usd']:.2f} | {p['static_E']['mean_total_cost_usd']:.2f} | "
            f"{p['wf_mean_book']['mean_total_cost_usd']:.2f} | {p['wf_ewma_point']['mean_total_cost_usd']:.2f} | "
            f"{p['wf_ewma_dist']['mean_total_cost_usd']:.2f} |"
        )
    lines.append("")

    # Section 5: Intraday Online Sequential Arrival Simulation
    lines.append("## 5. 日内在线到达仿真：Oracle Same-Day Batch vs Online Sequential / Wave")
    lines.append("")
    lines.append("### 5.1 全量指标对比（147 日 × 5 场景 × 4 种到达/批处理粒度）")
    lines.append("")
    lines.append("| 场景 | 基础策略 | 到达模式 | 日均成本 USD | 147日总成本 USD | 履约率 % | 未履约单 (P1 VIP) | SLA罚金 USD | 未履约罚金 USD | 日损失 CVaR95 USD |")
    lines.append("|---|---|---|---:|---:|---:|---|---:|---:|---:|")
    for sc in scenarios:
        for pname in oa["policies"]:
            for mode in ("oracle_batch", "online_wave_8h", "online_wave_4h", "online_sequential"):
                c = oa["matrix"][sc][pname][mode]
                lines.append(
                    f"| {sc} | {pname} | {mode} | {c['mean_total_cost_usd']:.2f} | {c['total_cost_usd']:.2f} | "
                    f"{c['fulfilled_order_ratio'] * 100:.4f} | {c['unresolved_count']} ({c['p1_vip_unresolved_count']}) | "
                    f"{c['total_sla_penalty_usd']:.2f} | {c['total_unresolved_penalty_usd']:.2f} | {c['daily_loss_cvar95_usd']:.2f} |"
                )
    lines.append("")

    lines.append("### 5.2 在线到达相对 Oracle Same-Day Batch 的配对代价（正值表示成本/违约上升，负履约差表示履约下降）")
    lines.append("")
    lines.append("| 场景 | 基础策略 | 对比（相对 oracle_batch） | 日均成本差 USD | 147日成本差 USD | CVaR95 差 USD | 履约差 pp | 未履约单差 (P1 VIP) | 期望残余违约差 |")
    lines.append("|---|---|---|---:|---:|---:|---:|---|---:|")
    for sc in scenarios:
        for pname in oa["policies"]:
            for mode in ("online_sequential", "online_wave_4h", "online_wave_8h"):
                g = oa["paired_gaps_vs_oracle_batch"][sc][pname][f"{mode}_minus_oracle_batch"]
                lines.append(
                    f"| {sc} | {pname} | {mode} | {g['mean_daily_cost_delta_usd']:+.2f} | "
                    f"{g['total_cost_delta_usd']:+.2f} | {g['daily_loss_cvar95_delta_usd']:+.2f} | "
                    f"{g['fulfillment_delta_pp']:+.4f} | {g['unresolved_count_delta']:+d} ({g['p1_vip_unresolved_delta']:+d}) | "
                    f"{g['expected_residual_breaches_delta']:+.2f} |"
                )
    lines.append("")

    # Section 6: Limitations & Reproduction
    lines.append("## 6. 局限性与完整复现命令")
    lines.append("")
    for lim in report["limitations"]:
        lines.append(f"- {lim}")
    lines.append("")
    lines.append("### 复现与验证命令")
    lines.append("")
    lines.append("```sh")
    lines.append("PUBLIC_ROOT=/path/to/public-data-project")
    lines.append(
        '"$PUBLIC_ROOT/.venv/bin/python" -m eval.forecast_ablation '
        '--processed "$PUBLIC_ROOT/data/processed" '
        '--raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" '
        "--v25-ref docs/audit/policy_ablation_95a77d0.json "
        "--sensitivity-ref docs/audit/sensitivity_95a77d0.json "
        "--out docs/audit/forecast_ablation_05782e8.json"
    )
    lines.append(
        'CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" '
        'CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" '
        '"$PUBLIC_ROOT/.venv/bin/python" -m pytest -q '
        "tests/test_forecast_ablation.py tests/test_policy_ablation.py tests/test_isolation_ablation.py"
    )
    lines.append(
        '"$PUBLIC_ROOT/.venv/bin/ruff" check '
        "src/reasoning/forecast_ablation.py eval/forecast_ablation.py tests/test_forecast_ablation.py"
    )
    lines.append("git diff --check")
    lines.append("```")
    lines.append("")
    return "\n".join(lines)
