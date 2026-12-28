"""Retrospective public-data audit; legacy CVaR entry points remain frozen.

Protocol fixed before running: alpha grid (0, .5, .85), validation minimum
daily CVaR95, then mean cost, then smaller alpha. No refit after selection.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.reasoning.cvar_ablation_support import (
    POLICY_LABELS,
    STRESS_SCENARIOS,
    build_scenarios_from_panel,
    evaluate_policy_on_scenario,
    optimize_cvar_buffers,
)
from src.reasoning.dispatch import DAYS, MODE, failures
from src.reasoning.remediation_ablation_support import enrich_order

ALPHAS = (0.0, 0.5, 0.85)
SEEDS = {"optimization": 2026, "validation_stress": 2027, "test_stress": 2028}
CRITERION = "minimum validation nominal daily CVaR95, then mean cost, then alpha"


def read_split(root: Path, name: str) -> pd.DataFrame:
    frame = pd.read_csv(root / f"{name}.csv")
    frame["day"] = frame.order_date.str[:10]
    if frame.order_id.duplicated().any() or frame["Order Id"].duplicated().any():
        raise ValueError(f"Duplicate order identifiers in {name}")
    return frame


def interior(frame: pd.DataFrame) -> pd.DataFrame:
    days = sorted(frame.day.unique())
    if len(days) < 3:
        raise ValueError("Need at least three calendar days")
    return frame[frame.day.between(days[1], days[-2])].copy()


def check_separation(left: pd.DataFrame, right: pd.DataFrame) -> None:
    if (left.empty or right.empty or left.day.max() >= right.day.min()
            or set(left.order_id) & set(right.order_id)
            or set(left["Order Id"]) & set(right["Order Id"])):
        raise ValueError("Panels must be ordered with disjoint days and order identifiers")


def fit_rates(train: pd.DataFrame, raw_path: Path) -> dict:
    # Only training identifiers enter the label join and probability estimates.
    outcomes = pd.read_csv(raw_path, encoding="latin1", usecols=[
        "Order Id", "Days for shipping (real)", "Delivery Status",
    ]).drop_duplicates("Order Id")
    labeled = train.merge(outcomes, on="Order Id", validate="one_to_one")
    if len(labeled) != len(train):
        raise ValueError("Missing training outcomes")
    rates = {}
    for (mode, pm), group in labeled.groupby([MODE, labeled.order_hour >= 12]):
        for deadline in DAYS.values():
            rates[mode, bool(pm), deadline] = (
                (int(failures(group, deadline).sum()) + 1) / (len(group) + 2), len(group),
            )
    return rates


def panel(frame: pd.DataFrame, rates: dict) -> dict[str, list[dict[str, Any]]]:
    return {str(day): [enrich_order(row, rates) for row in group.sort_values(
        ["order_hour", "order_id"], kind="mergesort").to_dict("records")]
        for day, group in frame.groupby("day", sort=True)}


def stress_draws(days: list[str], seed: int) -> dict[str, int]:
    # Independent stream from training sampling; one shared draw per day for all policies.
    rng = np.random.Generator(np.random.PCG64(seed))
    return dict(zip(sorted(days), map(int, rng.integers(0, 2**31, len(days)))))


def score(orders: dict, opt: dict, shocks: dict, scenario: str = "nominal",
          backend: str = "highs") -> dict:
    return evaluate_policy_on_scenario(
        "cvar95_balanced", scenario, orders_by_day=orders, shock_day_indices=shocks,
        prebooked_buffers=opt["optimal_buffers"],
        reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"],
        alpha=opt["alpha"], solver_backend=backend,
    )


def lock_policy(root: Path, raw_path: Path, n_scenarios: int = 64,
                backend: str = "highs") -> dict:
    """Reads train and validation only; test cannot affect fit, buffers or selection."""
    train, val = read_split(root, "train"), read_split(root, "val")
    input_summaries = {"train": split_summary(train), "validation": split_summary(val)}
    check_separation(interior(train), interior(val))
    # Exclude shared boundary dates and allow seven days for training outcomes to mature.
    cutoff = pd.Timestamp(val.day.min()) - pd.Timedelta(days=7)
    train = interior(train[pd.to_datetime(train.order_date) < cutoff])
    val = interior(val)
    check_separation(train, val)
    rates = fit_rates(train, raw_path)
    ensemble = build_scenarios_from_panel(panel(train, rates), n_scenarios,
                                          SEEDS["optimization"])
    val_panel = panel(val, rates)
    shocks = stress_draws(list(val_panel), SEEDS["validation_stress"])
    candidates = [optimize_cvar_buffers(alpha=alpha, scenario_ensemble=ensemble,
                                       seed=SEEDS["optimization"]) for alpha in ALPHAS]
    validation = []
    shared_scores = {}
    for opt in candidates:
        key = json.dumps(opt["optimal_buffers"], sort_keys=True)
        if key not in shared_scores:
            shared_scores[key] = score(val_panel, opt, shocks, backend=backend)
        validation.append({**shared_scores[key], "alpha": opt["alpha"]})
    winner = min(range(len(ALPHAS)), key=lambda i: (
        validation[i]["cvar95_total_cost_usd"], validation[i]["mean_total_cost_usd"],
        ALPHAS[i],
    ))
    return {"train": train, "validation_frame": val, "rates": rates,
            "input_splits": input_summaries,
            "ensemble": ensemble, "candidates": candidates,
            "validation": validation, "selected": candidates[winner]}


def split_summary(frame: pd.DataFrame) -> dict:
    return {"first_day": frame.day.min(), "last_day": frame.day.max(),
            "first_order_time": frame.order_date.min(), "last_order_time": frame.order_date.max(),
            "days": int(frame.day.nunique()), "orders": len(frame),
            "order_ids_sha256": hashlib.sha256(
                "\n".join(sorted(map(str, frame.order_id))).encode()).hexdigest()}


def run_isolated_audit(root: Path, raw_path: Path, n_scenarios: int = 64,
                       backend: str = "highs") -> dict:
    started = time.perf_counter()
    locked = lock_policy(root, raw_path, n_scenarios, backend)
    locking_seconds = time.perf_counter() - started
    # First test read occurs after fitting, all candidate bookings, and alpha selection.
    input_test = read_split(root, "test")
    test = interior(input_test)
    for name in ("train", "validation_frame"):
        check_separation(locked[name], test)
    orders = panel(test, locked["rates"])
    shocks = stress_draws(list(orders), SEEDS["test_stress"])
    matrix = {}
    policies = {"risk_neutral_expected": locked["candidates"][0],
                "cvar95_balanced": locked["candidates"][1],
                "cvar95_conservative": locked["candidates"][2]}
    for scenario in STRESS_SCENARIOS:
        cells = {}
        shared_cells = {}
        for name in ("baseline_no_remediation", "static_heuristic_remediation", *policies):
            opt = policies.get(name)
            key = json.dumps(opt["optimal_buffers"], sort_keys=True) if opt else name
            if key in shared_cells:
                cells[name] = {**shared_cells[key], "policy": name,
                               "policy_label": POLICY_LABELS[name], "alpha": opt["alpha"],
                               "reused_identical_booking_evaluation": True}
                continue
            cell_started = time.perf_counter()
            cells[name] = evaluate_policy_on_scenario(
                name, scenario, orders_by_day=orders, shock_day_indices=shocks,
                prebooked_buffers=opt["optimal_buffers"] if opt else None,
                reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"] if opt else None,
                alpha=opt["alpha"] if opt else None, solver_backend=backend,
            )
            cells[name]["evaluation_seconds"] = round(time.perf_counter() - cell_started, 4)
            cells[name]["fulfilled_order_ratio"] = round(
                1.0 - cells[name]["unfulfilled_order_ratio"], 6)
            shared_cells[key] = cells[name]
        selected_name = next(name for name, opt in policies.items()
                             if opt["alpha"] == locked["selected"]["alpha"])
        cells["validation_selected"] = dict(cells[selected_name])
        cells["validation_selected"]["policy"] = "validation_selected"
        matrix[scenario] = cells
    return {"base_commit": "95a77d0", "scope": "retrospective public DataCo reanalysis; not new external validation",
            "data_source": "kaggle_dataco_real_csv",
            "source_files": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in [raw_path, *(root / f"{s}.csv" for s in ("train", "val", "test"))]},
            "runtime_seconds": round(time.perf_counter() - started, 4),
            "fit_book_select_seconds": round(locking_seconds, 4),
            "timing_scope": "per unique booking evaluation only; identical bookings share results and timing to prevent wall-time-limited solver noise; candidate MILP solver_ms and shared fit/book/select reported separately; selected row reuses the locked candidate result",
            "margin_scope": "all policies use identical shocked orders and fixed contracted selling revenue; illustrative freight rates, not observed enterprise gross margin",
            "sample_business_parameters": True, "criterion": CRITERION,
            "alpha_grid": ALPHAS, "seeds": SEEDS, "rng": "PCG64",
            "validation_stress_scope": "selection uses nominal only; independent validation stream is reserved and does not change the preset selection rule",
            "optimization_objective_scope": "legacy MILP objective omits the decision-independent (1-alpha)*mean base buying constant; use evaluated total costs for policy comparison",
            "input_splits": {**locked["input_splits"], "test": split_summary(input_test)},
            "n_optimization_scenarios": n_scenarios, "backend": backend,
            "splits": {"train": split_summary(locked["train"]),
                       "validation": split_summary(locked["validation_frame"]),
                       "test": split_summary(test)},
            "pairwise_day_overlap": 0, "pairwise_order_overlap": 0,
            "optimization_source_days": sorted({s["day"] for s in locked["ensemble"]}),
            "optimization_ensemble_sha256": hashlib.sha256(json.dumps(
                locked["ensemble"], sort_keys=True).encode()).hexdigest(),
            "test_shock_indices": shocks, "candidates": locked["candidates"],
            "validation": locked["validation"], "selected": locked["selected"],
            "matrix": matrix}
