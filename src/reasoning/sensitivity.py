"""Sequential, isolated one-factor public DataCo sensitivity reanalysis.

Context patches are process-local and restored even on failure. Do not serve this
module in an API process: the CLI is deliberately a separate offline process.
"""

from __future__ import annotations

import hashlib
import json
import time
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from src.reasoning import cvar_isolation as iso
from src.reasoning import cvar_stress as cs
from src.reasoning import remediation as rem

PRESETS = {
    "budget": (0.5, 1.0, 1.5),
    "capacity": (0.5, 1.0, 1.5),
    "delay_penalty": (0.5, 1.0, 1.5),
    "prediction_error": (-0.10, 0.0, 0.10),
    "risk_weight": (0.0, 0.5, 0.85),
    "temporary_procurement": (0.5, 1.0, 1.5),
}
MAPPINGS = {
    "budget": "daily_remediation_budget_usd: $600/$1200/$1800; reservation fees excluded",
    "capacity": "primary slots/CBM and all unreserved remediation pools x .5/1/1.5; protected booked capacity unchanged; slots use native rounding",
    "delay_penalty": "SOP03 deterministic SLA dollars x .5/1/1.5 in ensemble and replay; unresolved and probabilistic breach penalties unchanged",
    "prediction_error": "add -0.10/0/+0.10 to train-estimated base_delay_risk, clip [0,1]; scoring bias proxy, not measured forecast error or realized delay perturbation; aggregate Stage1 model ignores this field",
    "risk_weight": "fixed alpha 0/.5/.85; other factors retain nominal-validation selection over this same grid",
    "temporary_procurement": "unreserved C spot and F air rate multipliers x .5/1/1.5, stacked on five scenario shocks; contracted reserved execution and reservation fees unchanged",
}


@contextmanager
def parameters(factor: str, value: float):
    """Apply exactly one factor to both booking model and order-level replay."""
    pools = dict(rem.DEFAULT_REMEDIATION_POOLS)
    slots, cbm = dict(rem.PRIMARY_SLOT_CAPS), dict(rem.PRIMARY_CBM_CAPS)
    sla, solve, ensemble = (
        rem._compute_sop03_sla_penalty,
        cs.solve_day_remediation,
        iso.build_scenarios_from_panel,
    )
    if factor == "budget":
        pools["daily_remediation_budget_usd"] *= value
    if factor == "capacity":
        pools = {
            k: (v if k == "daily_remediation_budget_usd" else v * value) for k, v in pools.items()
        }
        slots = {k: max(1, int(v * value)) for k, v in slots.items()}
        cbm = {k: v * value for k, v in cbm.items()}

    def penalty(*args):
        return round(sla(*args) * (value if factor == "delay_penalty" else 1), 2)

    def replay(day, orders, **kwargs):
        if factor == "prediction_error":
            orders = [
                dict(o, base_delay_risk=max(0, min(1, o["base_delay_risk"] + value)))
                for o in orders
            ]
        if factor == "temporary_procurement":
            rates = dict(kwargs.get("rate_multipliers") or {})
            for key in ("C", "F"):
                rates[key] = rates.get(key, 1.0) * value
            kwargs["rate_multipliers"] = rates
        return solve(day, orders, **kwargs)

    def scenarios(*args, **kwargs):
        result = ensemble(*args, **kwargs)
        if factor == "temporary_procurement":
            for sc in result:
                sc["spot_rate_multiplier"] *= value
                sc["air_rate_multiplier"] *= value
        return result

    with (
        patch.dict(rem.DEFAULT_REMEDIATION_POOLS, pools),
        patch.dict(rem.PRIMARY_SLOT_CAPS, slots),
        patch.dict(rem.PRIMARY_CBM_CAPS, cbm),
        patch.object(rem, "_compute_sop03_sla_penalty", penalty),
        patch.object(cs, "_compute_sop03_sla_penalty", penalty),
        patch.object(cs, "solve_day_remediation", replay),
        patch.object(iso, "build_scenarios_from_panel", scenarios),
    ):
        yield


def comparisons(cell, comparator):
    """Strict signs, no composite winner or post-test tuning."""
    return {
        "mean_cost_delta_usd": round(
            cell["mean_total_cost_usd"] - comparator["mean_total_cost_usd"], 2
        ),
        "cvar95_delta_usd": round(
            cell["cvar95_total_cost_usd"] - comparator["cvar95_total_cost_usd"], 2
        ),
        "fulfillment_delta_pp": round(
            100 * (comparator["unfulfilled_order_ratio"] - cell["unfulfilled_order_ratio"]), 4
        ),
        "gross_margin_delta_pp": round(
            cell["net_gross_margin_pct"] - comparator["net_gross_margin_pct"], 2
        ),
    }


def render_markdown(report):
    lines = [
        "# Sensitivity audit at 95a77d0",
        "",
        "Public DataCo retrospective reanalysis; all dollars are modeled illustrative costs.",
        "Locked means fixed Stage-1 booking with daily recourse re-solved; reoptimized means train-only rebooking and nominal-validation selection before test access.",
        "Cost and CVaR are USD per day; fulfillment is an order ratio; margin is percent of fixed contracted revenue.",
        "",
        "| Factor | Low / medium / high | Mapping |",
        "|---|---|---|",
    ]
    for factor, values in report["presets"].items():
        lines.append(f"| {factor} | {values} | {report['mappings'][factor]} |")
    lines += [
        "",
        "## Rebooked decisions",
        "",
        "| Factor | Level | Selected/fixed alpha | Buffers | Reservation USD/day |",
        "|---|---|---:|---|---:|",
    ]
    for row in report["results"]:
        opt = row["reoptimized"]
        lines.append(
            f"| {row['factor']} | {row['level']} | {opt['alpha']} | "
            f"{opt['optimal_buffers']} | {opt['upfront_reservation_cost_per_day_usd']:.2f} |"
        )
    lines += [
        "",
        "## Full replay",
        "",
        "Each row reports both policies against the same setting-specific heuristic. Negative cost deltas favor the policy; positive fulfillment and margin deltas favor it.",
        "",
        "| Factor | Level | Scenario | Mode | Mean cost | CVaR95 | Fulfillment % | Margin % | Δ cost vs heuristic | Δ CVaR vs heuristic |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["results"]:
        for scenario, cells in row["scenarios"].items():
            for mode in ("locked", "reoptimized"):
                cell = cells[mode]
                delta = cell["vs_heuristic"]
                lines.append(
                    f"| {row['factor']} | {row['level']} ({row['value']}) | {scenario} | {mode} | "
                    f"{cell['mean_total_cost_usd']:.2f} | {cell['cvar95_total_cost_usd']:.2f} | "
                    f"{cell['fulfilled_order_ratio'] * 100:.4f} | {cell['net_gross_margin_pct']:.2f} | "
                    f"{delta['mean_cost_delta_usd']:+.2f} | {delta['cvar95_delta_usd']:+.2f} |"
                )
    lines += [
        "",
        "## Observed sign reversals",
        "",
        "Grid brackets only, not interpolated causal break-even estimates. Cost and CVaR signs are compared with the nominal-parameter setting in the same scenario and mode.",
        "",
    ]
    neutral = next(
        row for row in report["results"] if row["factor"] == "budget" and row["level"] == "medium"
    )
    flips = 0
    for row in report["results"]:
        for scenario, cells in row["scenarios"].items():
            for mode in ("locked", "reoptimized"):
                for metric in ("mean_cost_delta_usd", "cvar95_delta_usd"):
                    start = neutral["scenarios"][scenario][mode]["vs_heuristic"][metric]
                    end = cells[mode]["vs_heuristic"][metric]
                    if start * end < 0:
                        flips += 1
                        lines.append(
                            f"- {row['factor']} {row['level']}={row['value']}, {scenario}, {mode}, {metric}: {start:+.2f} → {end:+.2f}."
                        )
    if not flips:
        lines.append("No cost or CVaR sign reversal on this preset grid.")
    return "\n".join(lines) + "\n"


def run_sensitivity(root: Path, raw: Path, backend="highs"):
    started = time.perf_counter()
    baseline = iso.lock_policy(root, raw, 64, backend)
    # All settings are locked before the first test read, never selected on test.
    settings = []
    for factor, values in PRESETS.items():
        for level, value in zip(("low", "medium", "high"), values):
            with parameters(factor, value):
                locked = iso.lock_policy(root, raw, 64, backend)
            opt = (
                locked["candidates"][values.index(value)]
                if factor == "risk_weight"
                else locked["selected"]
            )
            settings.append((factor, level, value, opt, locked["validation"]))
    test = iso.interior(iso.read_split(root, "test"))
    iso.check_separation(baseline["train"], test)
    iso.check_separation(baseline["validation_frame"], test)
    orders = iso.panel(test, baseline["rates"])
    shocks = iso.stress_draws(list(orders), iso.SEEDS["test_stress"])
    rows, cache = [], {}
    for factor, level, value, opt, validation in settings:
        row = {
            "factor": factor,
            "level": level,
            "value": value,
            "reoptimized": opt,
            "validation": validation,
            "scenarios": {},
        }
        with parameters(factor, value):
            for scenario in cs.STRESS_SCENARIOS:
                cells = {}
                for mode, booking in (
                    ("locked", baseline["selected"]),
                    ("reoptimized", opt),
                    ("heuristic", None),
                    ("no_remediation", None),
                ):
                    policy = {
                        "heuristic": "static_heuristic_remediation",
                        "no_remediation": "baseline_no_remediation",
                    }.get(mode, "cvar95_balanced")
                    neutral = factor != "risk_weight" and value == (
                        0 if factor == "prediction_error" else 1
                    )
                    key = json.dumps(
                        [
                            "neutral" if neutral or factor == "risk_weight" else factor,
                            1 if neutral or factor == "risk_weight" else value,
                            scenario,
                            policy,
                            booking["optimal_buffers"] if booking else None,
                        ],
                        sort_keys=True,
                    )
                    if key not in cache:
                        cache[key] = cs.evaluate_policy_on_scenario(
                            policy,
                            scenario,
                            orders_by_day=orders,
                            shock_day_indices=shocks,
                            prebooked_buffers=booking["optimal_buffers"] if booking else None,
                            reservation_cost_usd=booking["upfront_reservation_cost_per_day_usd"]
                            if booking
                            else None,
                            alpha=booking["alpha"] if booking else None,
                            solver_backend=backend,
                        )
                    cells[mode] = deepcopy(cache[key])
                    cells[mode]["alpha"] = booking["alpha"] if booking else None
                    cells[mode]["policy"] = mode
                    cells[mode]["policy_label"] = (
                        f"{mode}; alpha={booking['alpha']}" if booking else mode
                    )
                    cells[mode]["fulfilled_order_ratio"] = round(
                        1 - cells[mode]["unfulfilled_order_ratio"], 6
                    )
                for mode in ("locked", "reoptimized"):
                    cells[mode]["vs_heuristic"] = comparisons(cells[mode], cells["heuristic"])
                row["scenarios"][scenario] = cells
        rows.append(row)
    return {
        "base_commit": "95a77d0",
        "scope": "Retrospective public DataCo reanalysis, illustrative business parameters, no external validation",
        "presets": PRESETS,
        "mappings": MAPPINGS,
        "seeds": iso.SEEDS,
        "criterion": iso.CRITERION,
        "n_optimization_scenarios": 64,
        "backend": backend,
        "baseline_selected": baseline["selected"],
        "baseline_validation": baseline["validation"],
        "splits": {
            "train": iso.split_summary(baseline["train"]),
            "validation": iso.split_summary(baseline["validation_frame"]),
            "test": iso.split_summary(test),
        },
        "source_sha256": {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (raw, *(root / f"{s}.csv" for s in ("train", "val", "test")))
        },
        "test_shock_indices": shocks,
        "results": rows,
        "unique_evaluations": len(cache),
        "runtime_seconds": round(time.perf_counter() - started, 3),
    }
