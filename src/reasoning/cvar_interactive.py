"""Exploratory stress on train-booked buffers, separate from the frozen audit."""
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


def simulate_isolated_stress(shock_type: str, severity: float, alpha: float) -> dict:
    locked = lock_policy(settings.processed_path, settings.raw_dataco_path, 64, "cp_sat")
    # User alpha is exploratory; it never changes the published validation selection.
    opt = optimize_cvar_buffers(alpha=alpha, scenario_ensemble=locked["ensemble"],
                                seed=SEEDS["optimization"])
    test = interior(read_split(settings.processed_path, "test"))
    for name in ("train", "validation_frame"):
        check_separation(locked[name], test)
    orders = panel(test, locked["rates"])
    days = sorted(orders)[::4]
    shocks = stress_draws(list(orders), SEEDS["test_stress"])
    results = {}
    for name in ("baseline_no_remediation", "static_heuristic_remediation", "cvar95_balanced"):
        custom = name == "cvar95_balanced"
        results["custom_cvar_policy" if custom else name] = evaluate_policy_on_scenario(
            name, shock_type, orders_by_day=orders, shock_day_indices=shocks,
            days_subset=days, severity=severity, solver_backend="cp_sat",
            prebooked_buffers=opt["optimal_buffers"] if custom else None,
            reservation_cost_usd=opt["upfront_reservation_cost_per_day_usd"] if custom else None,
            alpha=alpha if custom else None,
        )
    return {**results, "audit_mode": "isolated_exploratory", "shock_type": shock_type,
            "severity": severity, "cvar_alpha": alpha, "days_evaluated": len(days),
            "horizon_mode": "stratified_37d_interactive", "seeds": SEEDS,
            "scope": "Exploratory public DataCo historical reanalysis; not the frozen 147-day audit or new external validation",
            "optimal_buffers": opt["optimal_buffers"],
            "validation_selected_alpha": locked["selected"]["alpha"]}
