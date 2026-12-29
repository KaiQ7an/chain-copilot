"""Exploratory stress on train-booked buffers, separate from the frozen audit."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from src.config import settings
from src.reasoning.cvar_isolation import (
    SEEDS,
    check_separation,
    interior,
    lock_policy,
    panel,
    read_split,
    stress_draws,
)
from src.reasoning.cvar_stress import evaluate_policy_on_scenario, optimize_cvar_buffers

_INTERACTIVE_N_SCENARIOS = 64
_INTERACTIVE_BACKEND = "cp_sat"


def _file_fingerprint(path: Path) -> tuple[str, int, int, int]:
    """Return a deterministic stat fingerprint that raises FileNotFoundError if absent."""
    st = path.stat()
    return (str(path.resolve()), int(st.st_ino), int(st.st_mtime_ns), int(st.st_size))


@lru_cache(maxsize=4)
def _lock_policy_cached(
    processed_dir_str: str,
    raw_path_str: str,
    train_fp: tuple[str, int, int, int],
    val_fp: tuple[str, int, int, int],
    raw_fp: tuple[str, int, int, int],
    n_scenarios: int,
    backend: str,
) -> dict[str, Any]:
    """Cache train/validation policy locking keyed strictly by train/val/raw fingerprints.

    Test split paths and bytes never enter this cache key, preserving full train/val vs test
    isolation and ensuring deterministic invalidation whenever inputs or parameters change.
    """
    _ = (train_fp, val_fp, raw_fp)
    return lock_policy(Path(processed_dir_str), Path(raw_path_str), n_scenarios, backend)


@lru_cache(maxsize=4)
def _test_panel_cached(
    processed_dir_str: str,
    raw_path_str: str,
    train_fp: tuple[str, int, int, int],
    val_fp: tuple[str, int, int, int],
    raw_fp: tuple[str, int, int, int],
    test_fp: tuple[str, int, int, int],
    n_scenarios: int,
    backend: str,
) -> tuple[dict[str, list[dict[str, Any]]], tuple[str, ...], dict[str, int]]:
    """Load, validate temporal/ID separation, and enrich the held-out test panel."""
    _ = test_fp
    locked = _lock_policy_cached(
        processed_dir_str, raw_path_str, train_fp, val_fp, raw_fp, n_scenarios, backend
    )
    test = interior(read_split(Path(processed_dir_str), "test"))
    for name in ("train", "validation_frame"):
        check_separation(locked[name], test)
    orders = panel(test, locked["rates"])
    days = tuple(sorted(orders)[::4])
    shocks = stress_draws(list(orders), SEEDS["test_stress"])
    return orders, days, shocks


@lru_cache(maxsize=16)
def _optimize_buffers_cached(
    processed_dir_str: str,
    raw_path_str: str,
    train_fp: tuple[str, int, int, int],
    val_fp: tuple[str, int, int, int],
    raw_fp: tuple[str, int, int, int],
    n_scenarios: int,
    backend: str,
    alpha: float,
) -> dict[str, Any]:
    locked = _lock_policy_cached(
        processed_dir_str, raw_path_str, train_fp, val_fp, raw_fp, n_scenarios, backend
    )
    return optimize_cvar_buffers(
        alpha=alpha, scenario_ensemble=locked["ensemble"], seed=SEEDS["optimization"]
    )


def clear_interactive_caches() -> None:
    """Clear all interactive CVaR isolation caches (useful in tests and benchmarks)."""
    _lock_policy_cached.cache_clear()
    _test_panel_cached.cache_clear()
    _optimize_buffers_cached.cache_clear()


def simulate_isolated_stress(shock_type: str, severity: float, alpha: float) -> dict[str, Any]:
    processed_dir = settings.processed_path
    raw_path = settings.raw_dataco_path
    train_fp = _file_fingerprint(processed_dir / "train.csv")
    val_fp = _file_fingerprint(processed_dir / "val.csv")
    raw_fp = _file_fingerprint(raw_path)
    test_fp = _file_fingerprint(processed_dir / "test.csv")

    processed_str = str(processed_dir.resolve())
    raw_str = str(raw_path.resolve())
    alpha_val = float(alpha)

    locked = _lock_policy_cached(
        processed_str,
        raw_str,
        train_fp,
        val_fp,
        raw_fp,
        _INTERACTIVE_N_SCENARIOS,
        _INTERACTIVE_BACKEND,
    )
    # User alpha is exploratory; it never changes the published validation selection.
    opt = _optimize_buffers_cached(
        processed_str,
        raw_str,
        train_fp,
        val_fp,
        raw_fp,
        _INTERACTIVE_N_SCENARIOS,
        _INTERACTIVE_BACKEND,
        alpha_val,
    )
    orders, days, shocks = _test_panel_cached(
        processed_str,
        raw_str,
        train_fp,
        val_fp,
        raw_fp,
        test_fp,
        _INTERACTIVE_N_SCENARIOS,
        _INTERACTIVE_BACKEND,
    )

    results: dict[str, Any] = {}
    for name in ("baseline_no_remediation", "static_heuristic_remediation", "cvar95_balanced"):
        custom = name == "cvar95_balanced"
        results["custom_cvar_policy" if custom else name] = evaluate_policy_on_scenario(
            name,
            shock_type,
            orders_by_day=orders,
            shock_day_indices=shocks,
            days_subset=list(days),
            severity=severity,
            solver_backend=_INTERACTIVE_BACKEND,
            prebooked_buffers=opt["optimal_buffers"] if custom else None,
            reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"] if custom else None,
            alpha=alpha_val if custom else None,
        )
    return {
        **results,
        "audit_mode": "isolated_exploratory",
        "shock_type": shock_type,
        "severity": severity,
        "cvar_alpha": alpha_val,
        "days_evaluated": len(days),
        "horizon_mode": "stratified_37d_interactive",
        "seeds": SEEDS,
        "scope": "Exploratory public DataCo historical reanalysis; not the frozen 147-day audit or new external validation",
        "optimal_buffers": dict(opt["optimal_buffers"]),
        "validation_selected_alpha": locked["selected"]["alpha"],
    }
