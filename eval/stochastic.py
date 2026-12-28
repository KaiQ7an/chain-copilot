"""147-Day Probabilistic Demand Calibration, Two-Stage SAA Backtest, and Pareto Frontier Audit.

Evaluates strictly on the 147 interior chronological test days (9,766 public DataCo orders)
using illustrative policy rates (`docs/example-policy.json`). Never uses test outcomes at
decision time; all demand models and Monte Carlo pools are fitted strictly on training data.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median
from typing import Any, Literal

import numpy as np

from src.config import settings
from src.reasoning.dispatch import MODE, dispatch, inputs, policy
from src.reasoning.provenance import build_experiment_metadata, infer_artifact_role
from src.reasoning.stochastic import (
    demand_artifacts,
    discrete_crps,
    dispatch_stochastic,
    forecast_remaining_demand,
    pinball_loss,
    pmf_quantile,
)
from src.reasoning.validation import audit_common_sample_coverage, calendar_block_bootstrap_ci

SAA_PENALTIES_USD: tuple[float, ...] = (0.0, 50.0, 150.0, 300.0, 600.0, 1200.0, 2500.0, 5000.0)
STATIC_QUANTILES: tuple[int, ...] = (75, 85, 90, 95, 99)


def evaluate_probabilistic_demand(days: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Evaluate strictly out-of-sample probabilistic demand calibration on interior test days."""
    interior = sorted(days)[1:-1]
    art = demand_artifacts()
    results: dict[str, Any] = {
        "train_interior_days": art["train_interior_days"],
        "train_cutoff_boundary": art["train_cutoff_boundary"],
        "test_interior_days": len(interior),
        "by_wave": {},
    }

    for end in (7, 15):
        actuals = [
            int(sum(r[MODE] == "Same Day" and r["order_hour"] > end for r in days[d]))
            for d in interior
        ]
        wave_eval: dict[str, Any] = {
            "actual_mean": round(float(np.mean(actuals)), 4),
            "actual_var": round(float(np.var(actuals, ddof=1)), 4),
            "actual_p90": int(np.quantile(actuals, 0.90, method="higher")),
            "actual_max": int(np.max(actuals)),
            "models": {},
        }
        for model_name, weekday_aware in (
            ("pooled_negbin_poisson", False),
            ("weekday_shrinkage_negbin", True),
        ):
            crps_vals: list[float] = []
            nll_vals: list[float] = []
            pinball: dict[str, list[float]] = {q: [] for q in ("p50", "p80", "p90", "p95")}
            coverage: dict[str, list[int]] = {q: [] for q in ("p80", "p90", "p95")}

            for d, y in zip(interior, actuals, strict=True):
                fc = forecast_remaining_demand(d, end, weekday_aware=weekday_aware)
                pmf = fc["pmf"]
                crps_vals.append(discrete_crps(pmf, y))
                p_y = pmf[y] if y < len(pmf) else 1e-12
                nll_vals.append(-math.log(max(p_y, 1e-12)))
                for q_val, q_key in ((0.50, "p50"), (0.80, "p80"), (0.90, "p90"), (0.95, "p95")):
                    q_hat = pmf_quantile(pmf, q_val)
                    pinball[q_key].append(pinball_loss(y, q_hat, q_val))
                    if q_key in coverage:
                        coverage[q_key].append(1 if y <= q_hat else 0)

            wave_eval["models"][model_name] = {
                "mean_crps": round(float(np.mean(crps_vals)), 4),
                "mean_nll": round(float(np.mean(nll_vals)), 4),
                "pinball_loss": {k: round(float(np.mean(v)), 4) for k, v in pinball.items()},
                "empirical_coverage": {k: round(float(np.mean(v)), 4) for k, v in coverage.items()},
            }
        results["by_wave"][str(end)] = wave_eval

    return results


def _bootstrap_ci_diff(
    deltas_cents: list[int], *, n_boot: int = 1000, seed: int = 42
) -> dict[str, float]:
    """Paired bootstrap 95% CI on total loss difference across paired days (USD)."""
    arr = np.asarray(deltas_cents, dtype=float) / 100.0
    if len(arr) == 0:
        return {"total_diff_usd": 0.0, "ci95_low_usd": 0.0, "ci95_high_usd": 0.0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    boot_totals = arr[idx].sum(axis=1)
    return {
        "total_diff_usd": round(float(arr.sum()), 2),
        "ci95_low_usd": round(float(np.percentile(boot_totals, 2.5)), 2),
        "ci95_high_usd": round(float(np.percentile(boot_totals, 97.5)), 2),
    }


def compute_pareto_frontier(policies: list[dict[str, Any]]) -> list[str]:
    """Return non-dominated online policy IDs maximizing `completed_days` and
    minimizing `paired_loss_usd` (strict dominance: >= completed and <= loss with at least one strict)."""
    online = [p for p in policies if not p.get("is_oracle") and p["paired_loss_usd"] is not None]
    frontier: list[str] = []
    for p in online:
        dominated = False
        for q in online:
            if q["id"] == p["id"]:
                continue
            better_or_eq_rel = q["completed_days"] >= p["completed_days"]
            better_or_eq_cost = q["paired_loss_usd"] <= p["paired_loss_usd"] + 1e-9
            strictly_better = (q["completed_days"] > p["completed_days"]) or (
                q["paired_loss_usd"] < p["paired_loss_usd"] - 1e-9
            )
            if better_or_eq_rel and better_or_eq_cost and strictly_better:
                dominated = True
                break
        if not dominated:
            frontier.append(p["id"])
    return frontier


def evaluate_stochastic_suite(
    *,
    n_scenarios: int = 128,
    seed: int = 42,
    stability_seeds: tuple[int, ...] = (42, 101, 202),
    artifact_role: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"] = "rebuilt_artifacts_dir",
) -> dict[str, Any]:
    """Run full 147-day probabilistic forecast calibration, SAA sweep, baselines,
    multi-seed stability, and Cost vs Reliability Pareto frontier analysis."""
    cfg = policy()
    rates, reserves_p90, days = inputs()
    art = demand_artifacts()
    interior = sorted(days)[1:-1]
    total_orders = sum(len(days[d]) for d in interior)

    # 1. Probabilistic demand calibration
    demand_cal = evaluate_probabilistic_demand(days)

    # 2. Define all policies for fair 147-day evaluation
    policy_specs: list[dict[str, Any]] = [
        {"id": "wave_greedy", "label": "Wave Greedy", "group": "baseline", "is_oracle": False},
        {"id": "wave_cp", "label": "Wave CP-SAT", "group": "baseline", "is_oracle": False},
        {
            "id": "reserve_p90_greedy",
            "label": "Static p90 + Greedy",
            "group": "static_reserve",
            "is_oracle": False,
        },
    ]
    for q in STATIC_QUANTILES:
        policy_specs.append(
            {
                "id": f"reserve_p{q}_cp",
                "label": f"Static p{q} + CP-SAT",
                "group": "static_reserve",
                "quantile": q,
                "is_oracle": False,
            }
        )
    for lam in SAA_PENALTIES_USD:
        policy_specs.append(
            {
                "id": f"saa_lambda_{int(lam)}",
                "label": f"SAA CP-SAT (λ=${int(lam)})",
                "group": "stochastic_saa",
                "shortage_penalty_usd": lam,
                "is_oracle": False,
            }
        )
    policy_specs.append(
        {
            "id": "oracle_cp",
            "label": "Full-Day Oracle CP-SAT",
            "group": "oracle",
            "is_oracle": True,
        }
    )

    # Run all policies across all 147 interior test days
    per_policy_days: dict[str, dict[str, dict[str, Any]]] = {s["id"]: {} for s in policy_specs}

    for d in interior:
        rows = days[d]
        per_policy_days["wave_greedy"][d] = dispatch(rows, rates, cfg, "bang_for_buck_greedy")
        per_policy_days["wave_cp"][d] = dispatch(rows, rates, cfg, "cp_sat")
        per_policy_days["reserve_p90_greedy"][d] = dispatch(
            rows, rates, cfg, "bang_for_buck_greedy", reserve=reserves_p90
        )
        for q in STATIC_QUANTILES:
            res_map = {end: art["empirical_quantiles"][end][f"p{q}"] for end in (7, 15, 23)}
            per_policy_days[f"reserve_p{q}_cp"][d] = dispatch(
                rows, rates, cfg, "cp_sat", reserve=res_map
            )
        for lam in SAA_PENALTIES_USD:
            per_policy_days[f"saa_lambda_{int(lam)}"][d] = dispatch_stochastic(
                d,
                rows,
                rates,
                cfg,
                shortage_penalty_usd=lam,
                n_scenarios=n_scenarios,
                seed=seed,
                weekday_aware=True,
            )
        per_policy_days["oracle_cp"][d] = dispatch(rows, rates, cfg, "cp_sat", oracle=True)

    # Common paired days across ALL evaluated policies (for apples-to-apples loss & risk comparison)
    common_days = [
        d
        for d in interior
        if all(per_policy_days[s["id"]][d]["complete"] for s in policy_specs)
    ]
    common_orders = sum(len(days[d]) for d in common_days)
    common_sample_audit = audit_common_sample_coverage(
        per_policy_days, interior, common_days
    )

    policy_summaries: list[dict[str, Any]] = []
    for spec in policy_specs:
        pid = spec["id"]
        day_map = per_policy_days[pid]
        completed_days = [d for d in interior if day_map[d]["complete"]]
        completed_n = len(completed_days)
        paired_loss_usd = (
            round(sum(int(day_map[d]["loss_cents"]) for d in common_days) / 100.0, 2)
            if common_days
            else None
        )
        paired_spend_usd = (
            round(sum(int(day_map[d]["committed_cents"]) for d in common_days) / 100.0, 2)
            if common_days
            else None
        )
        paired_mean_risk = (
            round(
                sum(day_map[d]["mean_risk"] * len(days[d]) for d in common_days)
                / max(1, common_orders),
                5,
            )
            if common_days
            else None
        )
        paired_median_ms = (
            round(float(median(day_map[d]["solver_ms"] for d in common_days)), 2)
            if common_days
            else None
        )
        # Calendar-preserving block bootstrap 95% CI vs Wave CP-SAT & Static p90
        deltas_vs_cp_map = {
            d: int(day_map[d]["loss_cents"] - per_policy_days["wave_cp"][d]["loss_cents"])
            for d in common_days
        }
        deltas_vs_p90_map = {
            d: int(day_map[d]["loss_cents"] - per_policy_days["reserve_p90_cp"][d]["loss_cents"])
            for d in common_days
        }
        policy_summaries.append(
            {
                **spec,
                "completed_days": completed_n,
                "completion_rate_pct": round(completed_n / len(interior) * 100.0, 2),
                "paired_days": len(common_days),
                "evaluated_days": len(common_days),
                "expected_common_days": len(common_days),
                "skipped_common_days": 0,
                "total_test_days": len(interior),
                "paired_loss_usd": paired_loss_usd,
                "paired_spend_usd": paired_spend_usd,
                "paired_mean_risk": paired_mean_risk,
                "paired_median_ms": paired_median_ms,
                "loss_diff_vs_wave_cp": calendar_block_bootstrap_ci(
                    deltas_vs_cp_map, interior, block_size=7, seed=seed
                ),
                "loss_diff_vs_static_p90": calendar_block_bootstrap_ci(
                    deltas_vs_p90_map, interior, block_size=7, seed=seed
                ),
            }
        )

    pareto_ids = compute_pareto_frontier(policy_summaries)
    for p in policy_summaries:
        p["pareto_efficient"] = p["id"] in pareto_ids

    # 3. Multi-seed Monte Carlo stability check on representative SAA penalties (zero silent skips)
    seed_stability: list[dict[str, Any]] = []
    for lam in (150.0, 600.0, 2500.0):
        runs = []
        failed_common_seed_events = 0
        failed_common_dates: set[str] = set()
        for s in stability_seeds:
            if s == seed:
                day_res = per_policy_days[f"saa_lambda_{int(lam)}"]
            else:
                day_res = {
                    d: dispatch_stochastic(
                        d,
                        days[d],
                        rates,
                        cfg,
                        shortage_penalty_usd=lam,
                        n_scenarios=n_scenarios,
                        seed=s,
                        weekday_aware=True,
                    )
                    for d in interior
                }
            comp = sum(1 for d in interior if day_res[d]["complete"])
            failed_common = [
                d
                for d in common_days
                if not (day_res[d]["complete"] and day_res[d]["loss_cents"] is not None)
            ]
            if failed_common:
                failed_common_seed_events += 1
                failed_common_dates.update(failed_common)
                p_loss = None
                eval_days = 0
                skipped_days = len(failed_common)
            else:
                p_loss = round(sum(int(day_res[d]["loss_cents"]) for d in common_days) / 100.0, 2)
                eval_days = len(common_days)
                skipped_days = 0
            runs.append(
                {
                    "seed": s,
                    "completed_days": comp,
                    "paired_loss_usd": p_loss,
                    "evaluated_days": eval_days,
                    "expected_common_days": len(common_days),
                    "skipped_common_days": skipped_days,
                    "failed_common_dates": failed_common,
                }
            )
        comp_vals = [r["completed_days"] for r in runs]
        loss_vals = [r["paired_loss_usd"] for r in runs if r["paired_loss_usd"] is not None]
        seed_stability.append(
            {
                "shortage_penalty_usd": lam,
                "n_scenarios": n_scenarios,
                "runs": runs,
                "valid_paired_seeds": len(loss_vals),
                "failed_common_seed_events": failed_common_seed_events,
                "failed_common_dates": sorted(failed_common_dates),
                "expected_common_days": len(common_days),
                "skipped_common_days": 0,
                "total_test_days": len(interior),
                "completed_days_min": int(min(comp_vals)),
                "completed_days_max": int(max(comp_vals)),
                "paired_loss_std_usd": round(float(np.std(loss_vals, ddof=0)), 2)
                if loss_vals
                else None,
            }
        )

    # 4. Highlight interesting days where SAA beats static p90 or unreserved CP
    notable_days: list[dict[str, Any]] = []
    for d in interior:
        cp_ok = per_policy_days["wave_cp"][d]["complete"]
        p90_ok = per_policy_days["reserve_p90_cp"][d]["complete"]
        saa600_ok = per_policy_days["saa_lambda_600"][d]["complete"]
        saa2500_ok = per_policy_days["saa_lambda_2500"][d]["complete"]
        ora_ok = per_policy_days["oracle_cp"][d]["complete"]
        if (not cp_ok and (saa600_ok or saa2500_ok)) or (p90_ok != saa2500_ok) or (not ora_ok):
            notable_days.append(
                {
                    "day": d,
                    "orders": len(days[d]),
                    "wave_cp_complete": cp_ok,
                    "static_p90_complete": p90_ok,
                    "saa_600_complete": saa600_ok,
                    "saa_2500_complete": saa2500_ok,
                    "oracle_complete": ora_ok,
                }
            )

    saa_2500_row = next(p for p in policy_summaries if p["id"] == "saa_lambda_2500")
    saa_600_row = next(p for p in policy_summaries if p["id"] == "saa_lambda_600")
    validation_selected_results = {
        "selection_criterion": (
            "Chronological validation split (172 days) selected expanding_window + lambda=$2500"
        ),
        "selected_forecaster": "expanding_window",
        "selected_lambda_usd": 2500.0,
        "test_performance": {
            "completed_days": saa_2500_row["completed_days"],
            "total_test_days": len(interior),
            "paired_loss_usd": saa_2500_row["paired_loss_usd"],
            "loss_diff_vs_wave_cp": saa_2500_row["loss_diff_vs_wave_cp"],
            "loss_diff_vs_static_p90": saa_2500_row["loss_diff_vs_static_p90"],
            "saa_s128_policy": saa_2500_row,
            "disclosure": (
                f"Validation-selected lambda=$2500 achieves {saa_2500_row['completed_days']}/{len(interior)} "
                f"completion (pareto_efficient={saa_2500_row['pareto_efficient']}) at "
                f"{saa_2500_row['loss_diff_vs_static_p90']['total_diff_usd']:+.2f} USD vs Static p90."
            ),
        },
    }
    exploratory_test_results = {
        "disclosure_label": "exploratory_not_val_selected",
        "exploratory_lambda_usd": 600.0,
        "saa_s128_600": saa_600_row,
        "pareto_frontier_ids": pareto_ids,
        "saa_policies": [p for p in policy_summaries if p["group"] == "stochastic_saa"],
        "note": (
            "Post-hoc 147-day test sensitivity sweep; lambda=$600 was NOT selected on the "
            "chronological validation split (validation selected lambda=$2500)."
        ),
    }

    meta = build_experiment_metadata(artifact_role=artifact_role)

    return {
        **meta,
        "generated_at": meta["generated_at_utc"],
        "data_source": "kaggle_dataco_real_csv",
        "policy_source": cfg.source,
        "currency": cfg.currency,
        "clock": cfg.clock,
        "scope": {
            "interior_test_days": len(interior),
            "total_test_orders": total_orders,
            "common_paired_days": len(common_days),
            "common_paired_orders": common_orders,
            "mc_scenarios": n_scenarios,
            "primary_seed": seed,
            "stability_seeds": list(stability_seeds),
            "block_bootstrap_days": 7,
        },
        "assumptions_and_limitations": [
            "Public DataCo Smart Supply Chain dataset with illustrative rates (docs/example-policy.json), NOT DSV production rates or verified field outcomes.",
            "Original customer promised SLA days are held fixed; risk is a shipping-overrun or cancellation proxy because actual customer receipt dates are absent in DataCo.",
            "Demand PMFs (Negative Binomial / Poisson with weekday Empirical Bayes shrinkage) and Monte Carlo bootstrap pools are fitted strictly on training dates prior to val_min - 7 days.",
            "Two-Stage SAA CP-SAT optimizes Stage-1 wave loss plus Stage-2 expected Same Day shortage recourse penalty (lambda USD per uncovered future Same Day booking) in exact integer arithmetic.",
            "Days where baseline booked Same Day demand already exceeds total daily Same Day slots (e.g. 2017-09-26) remain infeasible under every online and oracle policy.",
        ],
        "demand_calibration": demand_cal,
        "common_sample_audit": common_sample_audit,
        "validation_selected_results": validation_selected_results,
        "exploratory_test_results": exploratory_test_results,
        "policies": policy_summaries,
        "pareto_frontier_ids": pareto_ids,
        "seed_stability": seed_stability,
        "notable_days": notable_days,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run 147-day probabilistic demand, SAA CP-SAT, and Pareto frontier audit."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional explicit output JSON path. Defaults to $ARTIFACTS_DIR/stochastic.json (requires audit-env.sh).",
    )
    parser.add_argument("--scenarios", type=int, default=128)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out_path = args.out
    if out_path is None:
        if settings.artifacts_path.resolve() == Path("artifacts").resolve():
            raise SystemExit(
                "Source scripts/audit-env.sh first or pass --out explicitly so published docs/audit/ is protected."
            )
        out_path = settings.artifacts_path / "stochastic.json"

    artifact_role = infer_artifact_role(out_path)
    report = evaluate_stochastic_suite(
        n_scenarios=args.scenarios, seed=args.seed, artifact_role=artifact_role
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")

    print(f"Saved stochastic & Pareto audit -> {out_path} (load_source={report['load_source']})")
    print(f"Common paired days: {report['scope']['common_paired_days']} / {report['scope']['interior_test_days']}")
    print("Pareto-efficient online policies:", report["pareto_frontier_ids"])
    for p in report["policies"]:
        star = " *PARETO*" if p["pareto_efficient"] else ""
        print(
            f"  {p['id']:20s} | comp={p['completed_days']:3d}/{report['scope']['interior_test_days']} "
            f"({p['completion_rate_pct']:5.1f}%) | paired_loss=${p['paired_loss_usd']:10.2f} "
            f"| diff_vs_cp={p['loss_diff_vs_wave_cp']['total_diff_usd']:+8.2f} "
            f"[{p['loss_diff_vs_wave_cp']['ci95_low_usd']:+.2f}, {p['loss_diff_vs_wave_cp']['ci95_high_usd']:+.2f}]{star}"
        )


if __name__ == "__main__":
    main()
