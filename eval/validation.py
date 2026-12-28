"""ChainCopilot V2.3 — Stochastic Decision Validation Benchmark.

Runs four strictly causal, reproducible validation studies on public DataCo data
with illustrative policy rates (`docs/example-policy.json`):
1. Walk-Forward Forecast Validation (7 models: static pooled/weekday, expanding,
   rolling 30/60/90d, EWMA half-life 30d) on BOTH chronological validation split
   (for model & lambda selection) and 147 interior test days.
2. Demand Drift Detection & Coverage Monitoring (train -> val -> test KS, Mann-Whitney U,
   PSI, plus rolling 30d CRPS, Pinball(p90), P80/P90/P95 coverage & interval failure alerts).
3. Exact-PMF vs Monte Carlo SAA Convergence Analysis across S in {16, 32, 64, 128, 256, 512}
   and 30 independent random seeds (decision agreement, true-PMF optimality gap,
   completed-days distribution, and explicit-SAA vs Exact-PMF runtime scaling).
4. 30-Seed Pareto Frontier Stability across all 8 lambda levels + static reserves + Greedy +
   Exact-PMF, with Paired Moving-Block Bootstrap (7-day blocks) 95% CIs.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any, Literal

import numpy as np
import pandas as pd

from src.config import settings
from src.reasoning.dispatch import ENDS, dispatch, inputs, matrix, policy
from src.reasoning.provenance import build_experiment_metadata, infer_artifact_role
from src.reasoning.stochastic import (
    _solve_saa_wave,
    demand_artifacts,
    discrete_crps,
    pinball_loss,
    pmf_quantile,
)
from src.reasoning.validation import (
    FORECAST_METHODS,
    audit_common_sample_coverage,
    build_walk_forward_pmfs,
    calendar_block_bootstrap_ci,
    chronological_panel,
    compute_wave_decision_consistency,
    detect_demand_drift,
    dispatch_exact_pmf,
    evaluate_true_pmf_objective_cents,
    paired_block_bootstrap_ci,
    solve_exact_pmf_wave,
    verify_exact_pmf_vs_saa_equivalence,
)

SAA_LAMBDAS: tuple[float, ...] = (0.0, 50.0, 150.0, 300.0, 600.0, 1200.0, 2500.0, 5000.0)
STATIC_QUANTILES: tuple[int, ...] = (75, 85, 90, 95, 99)
SCENARIO_COUNTS: tuple[int, ...] = (16, 32, 64, 128, 256, 512)
NUM_SEEDS = 30


def _empirical_pmf_from_draws(draws: np.ndarray, max_k: int) -> list[float]:
    """Exact empirical PMF of Monte Carlo draws so indicator Exact-PMF solver yields
    the exact same mathematical optimum as explicit S-variable SAA."""
    counts = np.bincount(draws, minlength=max_k + 1)
    probs = counts / max(1, len(draws))
    return [float(p) for p in probs]


def _draw_mc_counts(pmf: list[float], day: str, end: int, n_scenarios: int, seed: int) -> np.ndarray:
    if end == 23:
        return np.zeros(n_scenarios, dtype=int)
    day_int = int(day.replace("-", ""))
    rng = np.random.default_rng(int(seed) * 1000003 + day_int * 31 + int(end))
    p = np.asarray(pmf, dtype=float)
    p /= p.sum()
    return rng.choice(np.arange(len(p), dtype=int), size=n_scenarios, replace=True, p=p)


def _eval_forecast_table(
    panel: pd.DataFrame,
    target_days: list[str],
    pmfs_by_method: dict[str, dict[int, dict[str, dict[str, Any]]]],
) -> dict[str, Any]:
    """Score all 7 forecasters separately on CRPS, NLL, Pinball, and P80/P90/P95 coverage."""
    day_map = panel.set_index("day")
    out: dict[str, Any] = {}
    for end in (7, 15):
        col = f"rem_{end}"
        actuals = [int(day_map.loc[d, col]) for d in target_days]
        rows: list[dict[str, Any]] = []
        for method in FORECAST_METHODS:
            crps_l, nll_l = [], []
            pin: dict[str, list[float]] = {k: [] for k in ("p50", "p80", "p90", "p95")}
            cov: dict[str, list[int]] = {k: [] for k in ("p80", "p90", "p95")}
            for d, y in zip(target_days, actuals, strict=True):
                pmf = pmfs_by_method[method][end][d]["pmf"]
                crps_l.append(discrete_crps(pmf, y))
                p_y = pmf[y] if y < len(pmf) else 1e-12
                nll_l.append(-math.log(max(p_y, 1e-12)))
                for qv, qk in ((0.50, "p50"), (0.80, "p80"), (0.90, "p90"), (0.95, "p95")):
                    qh = pmf_quantile(pmf, qv)
                    pin[qk].append(pinball_loss(y, qh, qv))
                    if qk in cov:
                        cov[qk].append(1 if y <= qh else 0)
            rows.append(
                {
                    "method": method,
                    "mean_crps": round(float(np.mean(crps_l)), 4),
                    "mean_nll": round(float(np.mean(nll_l)), 4),
                    "pinball_p50": round(float(np.mean(pin["p50"])), 4),
                    "pinball_p90": round(float(np.mean(pin["p90"])), 4),
                    "cov_p80": round(float(np.mean(cov["p80"])), 4),
                    "cov_p90": round(float(np.mean(cov["p90"])), 4),
                    "cov_p95": round(float(np.mean(cov["p95"])), 4),
                }
            )
        out[str(end)] = rows
    return out


def _pareto_ids_from_points(points: list[dict[str, Any]]) -> list[str]:
    online = [p for p in points if not p.get("is_oracle") and p["paired_loss_usd"] is not None]
    frontier: list[str] = []
    for p in online:
        dominated = False
        for q in online:
            if q["id"] == p["id"]:
                continue
            if (
                q["completed_days"] >= p["completed_days"]
                and q["paired_loss_usd"] <= p["paired_loss_usd"] + 1e-9
                and (
                    q["completed_days"] > p["completed_days"]
                    or q["paired_loss_usd"] < p["paired_loss_usd"] - 1e-9
                )
            ):
                dominated = True
                break
        if not dominated:
            frontier.append(p["id"])
    return frontier


def run_validation_suite(
    *,
    num_seeds: int = NUM_SEEDS,
    scenario_counts: tuple[int, ...] = SCENARIO_COUNTS,
    convergence_lambda: float = 600.0,
    artifact_role: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"] = "rebuilt_artifacts_dir",
) -> dict[str, Any]:
    """Execute complete ChainCopilot V2.4 Stochastic Decision Validation study."""
    cfg = policy()
    rates, reserves_p90, _ = inputs()
    art = demand_artifacts()
    cp = chronological_panel()
    panel: pd.DataFrame = cp["panel"]
    val_interior: list[str] = cp["val_interior_days"]
    test_interior: list[str] = cp["test_interior_days"]
    val_days: dict[str, list[dict[str, Any]]] = cp["val_days"]
    test_days: dict[str, list[dict[str, Any]]] = cp["test_days"]

    # =========================================================================
    # 1. Walk-Forward Forecast Evaluation (Val for selection + Test for audit)
    # =========================================================================
    val_pmfs: dict[str, dict[int, dict[str, dict[str, Any]]]] = {
        m: {end: build_walk_forward_pmfs(panel, val_interior, end, m) for end in (7, 15)}
        for m in FORECAST_METHODS
    }
    test_pmfs: dict[str, dict[int, dict[str, dict[str, Any]]]] = {
        m: {end: build_walk_forward_pmfs(panel, test_interior, end, m) for end in (7, 15)}
        for m in FORECAST_METHODS
    }

    val_forecast_eval = _eval_forecast_table(panel, val_interior, val_pmfs)
    test_forecast_eval = _eval_forecast_table(panel, test_interior, test_pmfs)

    # Select best adaptive forecaster strictly on VALIDATION split (lowest combined wave 7+15 CRPS)
    adaptive_candidates = [m for m in FORECAST_METHODS if not m.startswith("static_")]
    val_crps_by_method = {
        m: (
            next(r["mean_crps"] for r in val_forecast_eval["7"] if r["method"] == m)
            + next(r["mean_crps"] for r in val_forecast_eval["15"] if r["method"] == m)
        )
        / 2.0
        for m in adaptive_candidates
    }
    selected_adaptive_method = min(val_crps_by_method, key=val_crps_by_method.__getitem__)

    # Select best lambda strictly on VALIDATION split using Exact-PMF with `selected_adaptive_method`
    # Criterion: highest completion days on val, tie-broken by lowest paired val loss
    val_lambda_scan: list[dict[str, Any]] = []
    val_runs_by_lam: dict[float, dict[str, dict[str, Any]]] = {}
    for lam in SAA_LAMBDAS:
        day_res = {}
        for d in val_interior:
            pmfs_d = {7: val_pmfs[selected_adaptive_method][7][d]["pmf"], 15: val_pmfs[selected_adaptive_method][15][d]["pmf"], 23: [1.0]}
            day_res[d] = dispatch_exact_pmf(val_days[d], rates, cfg, pmfs_d, shortage_penalty_usd=lam)
        val_runs_by_lam[lam] = day_res

    val_common = [d for d in val_interior if all(val_runs_by_lam[lam][d]["complete"] for lam in SAA_LAMBDAS)]
    for lam in SAA_LAMBDAS:
        comp = sum(1 for d in val_interior if val_runs_by_lam[lam][d]["complete"])
        p_loss = round(sum(val_runs_by_lam[lam][d]["loss_cents"] for d in val_common) / 100.0, 2) if val_common else None
        val_lambda_scan.append(
            {
                "shortage_penalty_usd": lam,
                "val_completed_days": comp,
                "val_total_days": len(val_interior),
                "val_paired_days": len(val_common),
                "val_paired_loss_usd": p_loss,
            }
        )
    best_val_entry = min(
        val_lambda_scan,
        key=lambda r: (-r["val_completed_days"], r["val_paired_loss_usd"] or 1e12),
    )
    selected_val_lambda = float(best_val_entry["shortage_penalty_usd"])

    # =========================================================================
    # 2. Demand Drift Detection & Rolling 30-Day Coverage Monitoring
    # =========================================================================
    drift_report = detect_demand_drift(
        panel,
        static_pmfs=test_pmfs["static_train_pooled"],
        adaptive_pmfs=test_pmfs[selected_adaptive_method],
        adaptive_label=selected_adaptive_method,
        rolling_window=30,
    )

    # =========================================================================
    # 3. Walk-Forward Operational Comparison (Exact-PMF across all 7 forecasters at selected_val_lambda)
    # =========================================================================
    # Also compute baselines on the 147 test days once
    base_wave_cp = {d: dispatch(test_days[d], rates, cfg, "cp_sat") for d in test_interior}
    base_wave_greedy = {d: dispatch(test_days[d], rates, cfg, "bang_for_buck_greedy") for d in test_interior}
    base_oracle = {d: dispatch(test_days[d], rates, cfg, "cp_sat", oracle=True) for d in test_interior}
    base_static_reserves: dict[str, dict[str, dict[str, Any]]] = {
        "reserve_p90_greedy": {
            d: dispatch(test_days[d], rates, cfg, "bang_for_buck_greedy", reserve=reserves_p90)
            for d in test_interior
        }
    }
    for q in STATIC_QUANTILES:
        res_map = {end: art["empirical_quantiles"][end][f"p{q}"] for end in (7, 15, 23)}
        base_static_reserves[f"reserve_p{q}_cp"] = {
            d: dispatch(test_days[d], rates, cfg, "cp_sat", reserve=res_map) for d in test_interior
        }

    wf_ops_by_method: dict[str, dict[str, dict[str, Any]]] = {}
    for method in FORECAST_METHODS:
        wf_ops_by_method[method] = {
            d: dispatch_exact_pmf(
                test_days[d],
                rates,
                cfg,
                {7: test_pmfs[method][7][d]["pmf"], 15: test_pmfs[method][15][d]["pmf"], 23: [1.0]},
                shortage_penalty_usd=selected_val_lambda,
            )
            for d in test_interior
        }

    # Exact-PMF sweep across all 8 lambdas using `static_train_weekday` (fair baseline for SAA comparison)
    # AND using `selected_adaptive_method` (walk-forward adaptive Exact-PMF)
    exact_static_by_lam: dict[float, dict[str, dict[str, Any]]] = {}
    exact_adaptive_by_lam: dict[float, dict[str, dict[str, Any]]] = {}
    for lam in SAA_LAMBDAS:
        exact_static_by_lam[lam] = {
            d: dispatch_exact_pmf(
                test_days[d],
                rates,
                cfg,
                {
                    7: test_pmfs["static_train_weekday"][7][d]["pmf"],
                    15: test_pmfs["static_train_weekday"][15][d]["pmf"],
                    23: [1.0],
                },
                shortage_penalty_usd=lam,
            )
            for d in test_interior
        }
        exact_adaptive_by_lam[lam] = {
            d: dispatch_exact_pmf(
                test_days[d],
                rates,
                cfg,
                {
                    7: test_pmfs[selected_adaptive_method][7][d]["pmf"],
                    15: test_pmfs[selected_adaptive_method][15][d]["pmf"],
                    23: [1.0],
                },
                shortage_penalty_usd=lam,
            )
            for d in test_interior
        }

    # Common paired days across ALL deterministic policies (baselines, walk-forward, Exact-PMF)
    common_days = [
        d
        for d in test_interior
        if base_wave_cp[d]["complete"]
        and base_wave_greedy[d]["complete"]
        and base_oracle[d]["complete"]
        and all(base_static_reserves[k][d]["complete"] for k in base_static_reserves)
        and all(wf_ops_by_method[m][d]["complete"] for m in FORECAST_METHODS)
        and all(exact_static_by_lam[lam][d]["complete"] for lam in SAA_LAMBDAS)
        and all(exact_adaptive_by_lam[lam][d]["complete"] for lam in SAA_LAMBDAS)
    ]

    det_policy_maps: dict[str, dict[str, dict[str, Any]]] = {
        "wave_cp": base_wave_cp,
        "wave_greedy": base_wave_greedy,
        "oracle_cp": base_oracle,
        **base_static_reserves,
        **{f"wf_{m}": wf_ops_by_method[m] for m in FORECAST_METHODS},
        **{f"exact_static_lambda_{int(lam)}": exact_static_by_lam[lam] for lam in SAA_LAMBDAS},
        **{f"exact_adaptive_lambda_{int(lam)}": exact_adaptive_by_lam[lam] for lam in SAA_LAMBDAS},
    }
    common_sample_audit = audit_common_sample_coverage(
        det_policy_maps, test_interior, common_days
    )

    wf_operational_table: list[dict[str, Any]] = []
    for method in FORECAST_METHODS:
        m_res = wf_ops_by_method[method]
        comp = sum(1 for d in test_interior if m_res[d]["complete"])
        p_loss = round(sum(int(m_res[d]["loss_cents"]) for d in common_days) / 100.0, 2)
        deltas_cp_map = {
            d: int(m_res[d]["loss_cents"] - base_wave_cp[d]["loss_cents"])
            for d in common_days
        }
        deltas_p90_map = {
            d: int(m_res[d]["loss_cents"] - base_static_reserves["reserve_p90_cp"][d]["loss_cents"])
            for d in common_days
        }
        wf_operational_table.append(
            {
                "method": method,
                "selected_on_val": method == selected_adaptive_method,
                "shortage_penalty_usd": selected_val_lambda,
                "completed_days": comp,
                "completion_rate_pct": round(comp / len(test_interior) * 100.0, 2),
                "evaluated_days": len(common_days),
                "expected_common_days": len(common_days),
                "skipped_common_days": 0,
                "total_test_days": len(test_interior),
                "paired_loss_usd": p_loss,
                "block_ci_vs_wave_cp": calendar_block_bootstrap_ci(
                    deltas_cp_map, test_interior, block_size=7, seed=42
                ),
                "block_ci_vs_static_p90": calendar_block_bootstrap_ci(
                    deltas_p90_map, test_interior, block_size=7, seed=42
                ),
            }
        )

    # =========================================================================
    # 4. SAA Convergence Analysis vs Exact-PMF (6 scenario counts x 30 seeds)
    # =========================================================================
    # Precompute wave-1 (07:59) Exact-PMF reference on all 147 days at `convergence_lambda`
    # (Wave 1 is the active Same Day upgrade window under cutoff=14h)
    conv_lam_cents = round(convergence_lambda * 100)
    wave1_exact_ref: dict[str, dict[str, Any]] = {}
    wave1_entries_cache: dict[str, tuple[list[dict[str, Any]], dict[str, int]]] = {}
    for d in test_interior:
        wave = [r for r in test_days[d] if ENDS[r["order_hour"] // 8] == 7]
        if not wave:
            continue
        entries, _ = matrix(wave, rates, cfg)
        caps = {r["Market"]: cfg.market_limit for r in wave}
        wave1_entries_cache[d] = (entries, caps)
        pmf7 = test_pmfs["static_train_weekday"][7][d]["pmf"]
        slots0 = {m: q.slots for m, q in cfg.tiers.items()}
        ref = solve_exact_pmf_wave(entries, slots0, cfg.budget_cents, caps, pmf7, conv_lam_cents)
        if ref["feasible"]:
            ref["true_obj_cents"] = evaluate_true_pmf_objective_cents(
                ref["stage1_loss_cents"], ref["remaining_sd_slots"], pmf7, conv_lam_cents
            )
            ref["current_modes"] = {
                e["order"]["order_id"]: e["current_mode"] for e in entries
            }
            ref["order_markets"] = {
                e["order"]["order_id"]: e["market"] for e in entries
            }
            wave1_exact_ref[d] = ref

    # Honest runtime benchmark: compare explicit S-variable `_solve_saa_wave` vs Exact-PMF on 30 days
    timing_days = [d for d in test_interior[:35] if d in wave1_exact_ref][:30]
    exact_pmf_wave_ms = [wave1_exact_ref[d]["runtime_ms"] for d in timing_days]

    seeds = list(range(num_seeds))
    convergence_rows: list[dict[str, Any]] = []
    for n_scen in scenario_counts:
        # Measure explicit S-variable SAA solve latency on timing_days (seed=0)
        explicit_ms: list[float] = []
        slots0 = {m: q.slots for m, q in cfg.tiers.items()}
        for d in timing_days:
            entries, caps = wave1_entries_cache[d]
            pmf7 = test_pmfs["static_train_weekday"][7][d]["pmf"]
            draws = _draw_mc_counts(pmf7, d, 7, n_scen, seed=0)
            res_exp = _solve_saa_wave(
                entries, slots0, cfg.budget_cents, caps, [int(x) for x in draws], conv_lam_cents
            )
            explicit_ms.append(res_exp["runtime_ms"])

        # Across all 30 seeds: measure full 147-day operational convergence & Wave-1 gap vs Exact-PMF
        comp_per_seed: list[int] = []
        loss_per_seed: list[float | None] = []
        failed_common_seed_events = 0
        failed_common_dates: set[str] = set()

        rem_sd_matches = 0
        decision_total = 0
        obj_gaps_usd: list[float] = []
        per_order_agreements: list[float] = []
        upgraded_jaccards: list[float] = []
        market_l1_diffs: list[int] = []
        per_market_abs_sum: Counter[str] = Counter()
        per_market_count: Counter[str] = Counter()
        equal_obj_diff_plans = 0
        near_tie_1cent_diff_plans = 0

        for s in seeds:
            comp_s = 0
            day_res_s: dict[str, dict[str, Any]] = {}
            for d in test_interior:
                pmf7 = test_pmfs["static_train_weekday"][7][d]["pmf"]
                pmf15 = test_pmfs["static_train_weekday"][15][d]["pmf"]
                d7 = _draw_mc_counts(pmf7, d, 7, n_scen, seed=s)
                d15 = _draw_mc_counts(pmf15, d, 15, n_scen, seed=s)
                emp_pmfs = {
                    7: _empirical_pmf_from_draws(d7, len(pmf7) - 1),
                    15: _empirical_pmf_from_draws(d15, len(pmf15) - 1),
                    23: [1.0],
                }
                day_res = dispatch_exact_pmf(
                    test_days[d], rates, cfg, emp_pmfs, shortage_penalty_usd=convergence_lambda
                )
                day_res_s[d] = day_res
                if day_res["complete"]:
                    comp_s += 1

                # Compare Wave-1 decision & true-PMF objective against Exact-PMF reference
                if d in wave1_exact_ref and day_res["waves"]:
                    w0 = day_res["waves"][0]
                    if w0["end"] == 7 and "slots_after" in w0:
                        rem_sd_saa = int(w0["slots_after"]["Same Day"])
                        stage1_saa = int(w0["loss_cents"])
                        ref = wave1_exact_ref[d]
                        saa_true_obj = evaluate_true_pmf_objective_cents(
                            stage1_saa, rem_sd_saa, pmf7, conv_lam_cents
                        )
                        saa_chosen = {dec["id"]: dec["selected"] for dec in w0["decisions"]}
                        consistency = compute_wave_decision_consistency(
                            saa_chosen=saa_chosen,
                            ref_chosen=ref["chosen"],
                            current_modes=ref["current_modes"],
                            order_markets=ref["order_markets"],
                            saa_true_obj_cents=saa_true_obj,
                            ref_true_obj_cents=ref["true_obj_cents"],
                        )
                        decision_total += 1
                        if consistency["rem_sd_match"]:
                            rem_sd_matches += 1
                        per_order_agreements.append(consistency["per_order_agreement"])
                        upgraded_jaccards.append(consistency["upgraded_set_jaccard"])
                        market_l1_diffs.append(consistency["market_l1_diff"])
                        for mkt, m_diff in consistency["per_market_abs_delta"].items():
                            per_market_abs_sum[mkt] += m_diff
                            per_market_count[mkt] += 1
                        if consistency["equal_obj_different_plan"]:
                            equal_obj_diff_plans += 1
                        if consistency["near_tie_1cent_different_plan"]:
                            near_tie_1cent_diff_plans += 1

                        gap_usd = max(0.0, (saa_true_obj - ref["true_obj_cents"]) / 100.0)
                        obj_gaps_usd.append(gap_usd)

            failed_common = [
                d
                for d in common_days
                if not (day_res_s[d]["complete"] and day_res_s[d]["loss_cents"] is not None)
            ]
            if failed_common:
                failed_common_seed_events += 1
                failed_common_dates.update(failed_common)
                loss_per_seed.append(None)
            else:
                loss_s_cents = sum(int(day_res_s[d]["loss_cents"]) for d in common_days)
                loss_per_seed.append(round(loss_s_cents / 100.0, 2))
            comp_per_seed.append(comp_s)

        valid_losses = [x for x in loss_per_seed if x is not None]
        convergence_rows.append(
            {
                "n_scenarios": n_scen,
                "num_seeds": num_seeds,
                "valid_paired_seeds": len(valid_losses),
                "failed_common_seed_events": failed_common_seed_events,
                "failed_common_dates": sorted(failed_common_dates),
                "evaluated_common_days_per_valid_seed": len(common_days),
                "skipped_common_days": 0,
                "completed_days_mean": round(float(np.mean(comp_per_seed)), 2),
                "completed_days_std": round(float(np.std(comp_per_seed, ddof=0)), 3),
                "completed_days_min": int(min(comp_per_seed)),
                "completed_days_max": int(max(comp_per_seed)),
                "pct_seeds_reaching_oracle_133": round(
                    sum(1 for c in comp_per_seed if c >= 133) / num_seeds * 100.0, 1
                ),
                "paired_loss_mean_usd": round(float(np.mean(valid_losses)), 2) if valid_losses else None,
                "paired_loss_std_usd": round(float(np.std(valid_losses, ddof=0)), 2) if valid_losses else None,
                "wave1_rem_sd_agreement_pct": round(
                    rem_sd_matches / max(1, decision_total) * 100.0, 2
                ),
                "wave1_per_order_agreement_pct": round(
                    float(np.mean(per_order_agreements)) * 100.0, 2
                ) if per_order_agreements else 100.0,
                "wave1_upgraded_jaccard_mean": round(
                    float(np.mean(upgraded_jaccards)), 4
                ) if upgraded_jaccards else 1.0,
                "wave1_market_alloc_l1_mean": round(
                    float(np.mean(market_l1_diffs)), 4
                ) if market_l1_diffs else 0.0,
                "wave1_per_market_abs_diff_mean": {
                    mkt: round(per_market_abs_sum[mkt] / max(1, per_market_count[mkt]), 4)
                    for mkt in sorted(per_market_abs_sum)
                },
                "wave1_equal_obj_diff_plan_pct": round(
                    equal_obj_diff_plans / max(1, decision_total) * 100.0, 2
                ),
                "wave1_within_1cent_diff_plan_pct": round(
                    near_tie_1cent_diff_plans / max(1, decision_total) * 100.0, 2
                ),
                "wave1_mean_true_obj_gap_usd": round(float(np.mean(obj_gaps_usd)), 4),
                "wave1_p95_true_obj_gap_usd": round(float(np.percentile(obj_gaps_usd, 95)), 4),
                "explicit_saa_median_wave_ms": round(float(median(explicit_ms)), 2),
                "explicit_saa_p95_wave_ms": round(float(np.percentile(explicit_ms, 95)), 2),
            }
        )

    # =========================================================================
    # 5. 30-Seed Pareto Frontier Stability (at S=128 across all 8 lambdas + baselines)
    # =========================================================================
    pareto_freq: Counter[str] = Counter()
    policy_seed_comp: dict[str, list[int]] = {f"saa_lambda_{int(lam)}": [] for lam in SAA_LAMBDAS}
    policy_seed_loss: dict[str, list[float | None]] = {
        f"saa_lambda_{int(lam)}": [] for lam in SAA_LAMBDAS
    }
    policy_failed_common_events: Counter[str] = Counter()
    policy_failed_common_dates: dict[str, set[str]] = {
        f"saa_lambda_{int(lam)}": set() for lam in SAA_LAMBDAS
    }

    # Static baseline points (deterministic across seeds)
    static_points: list[dict[str, Any]] = [
        {
            "id": "wave_greedy",
            "completed_days": sum(1 for d in test_interior if base_wave_greedy[d]["complete"]),
            "paired_loss_usd": round(sum(int(base_wave_greedy[d]["loss_cents"]) for d in common_days) / 100.0, 2),
            "is_oracle": False,
        },
        {
            "id": "wave_cp",
            "completed_days": sum(1 for d in test_interior if base_wave_cp[d]["complete"]),
            "paired_loss_usd": round(sum(int(base_wave_cp[d]["loss_cents"]) for d in common_days) / 100.0, 2),
            "is_oracle": False,
        },
    ]
    for k, m_res in base_static_reserves.items():
        static_points.append(
            {
                "id": k,
                "completed_days": sum(1 for d in test_interior if m_res[d]["complete"]),
                "paired_loss_usd": round(sum(int(m_res[d]["loss_cents"]) for d in common_days) / 100.0, 2),
                "is_oracle": False,
            }
        )

    for s in seeds:
        seed_points = list(static_points)
        # Pre-draw empirical PMFs per day once for this seed (S=128)
        emp_pmfs_s = {}
        for d in test_interior:
            pmf7 = test_pmfs["static_train_weekday"][7][d]["pmf"]
            pmf15 = test_pmfs["static_train_weekday"][15][d]["pmf"]
            d7 = _draw_mc_counts(pmf7, d, 7, 128, seed=s)
            d15 = _draw_mc_counts(pmf15, d, 15, 128, seed=s)
            emp_pmfs_s[d] = {
                7: _empirical_pmf_from_draws(d7, len(pmf7) - 1),
                15: _empirical_pmf_from_draws(d15, len(pmf15) - 1),
                23: [1.0],
            }

        for lam in SAA_LAMBDAS:
            pid = f"saa_lambda_{int(lam)}"
            if lam == 0.0:
                comp_n = static_points[1]["completed_days"]
                p_loss: float | None = static_points[1]["paired_loss_usd"]
            else:
                day_runs_lam = {
                    d: dispatch_exact_pmf(
                        test_days[d], rates, cfg, emp_pmfs_s[d], shortage_penalty_usd=lam
                    )
                    for d in test_interior
                }
                comp_n = sum(1 for d in test_interior if day_runs_lam[d]["complete"])
                failed_common = [
                    d
                    for d in common_days
                    if not (
                        day_runs_lam[d]["complete"]
                        and day_runs_lam[d]["loss_cents"] is not None
                    )
                ]
                if failed_common:
                    policy_failed_common_events[pid] += 1
                    policy_failed_common_dates[pid].update(failed_common)
                    p_loss = None
                else:
                    loss_c = sum(int(day_runs_lam[d]["loss_cents"]) for d in common_days)
                    p_loss = round(loss_c / 100.0, 2)
            policy_seed_comp[pid].append(comp_n)
            policy_seed_loss[pid].append(p_loss)
            seed_points.append(
                {"id": pid, "completed_days": comp_n, "paired_loss_usd": p_loss, "is_oracle": False}
            )

        for pid in _pareto_ids_from_points(seed_points):
            pareto_freq[pid] += 1

    # Summarize 30-seed Pareto appearance frequency
    pareto_stability: list[dict[str, Any]] = []
    for sp in static_points:
        pid = sp["id"]
        pareto_stability.append(
            {
                "id": pid,
                "completed_days_mean": float(sp["completed_days"]),
                "completed_days_range": [sp["completed_days"], sp["completed_days"]],
                "evaluated_days": len(common_days),
                "expected_common_days": len(common_days),
                "skipped_common_days": 0,
                "total_test_days": len(test_interior),
                "paired_loss_mean_usd": sp["paired_loss_usd"],
                "paired_loss_std_usd": 0.0,
                "pareto_count": int(pareto_freq[pid]),
                "pareto_freq_pct": round(pareto_freq[pid] / num_seeds * 100.0, 1),
            }
        )
    for lam in SAA_LAMBDAS:
        if lam == 0.0:
            continue
        pid = f"saa_lambda_{int(lam)}"
        cs = policy_seed_comp[pid]
        valid_ls = [x for x in policy_seed_loss[pid] if x is not None]
        pareto_stability.append(
            {
                "id": pid,
                "shortage_penalty_usd": lam,
                "completed_days_mean": round(float(np.mean(cs)), 2),
                "completed_days_range": [int(min(cs)), int(max(cs))],
                "valid_paired_seeds": len(valid_ls),
                "failed_common_seed_events": int(policy_failed_common_events[pid]),
                "failed_common_dates": sorted(policy_failed_common_dates[pid]),
                "evaluated_days": len(common_days) if len(valid_ls) == num_seeds else None,
                "expected_common_days": len(common_days),
                "skipped_common_days": 0,
                "total_test_days": len(test_interior),
                "paired_loss_mean_usd": round(float(np.mean(valid_ls)), 2) if valid_ls else None,
                "paired_loss_std_usd": round(float(np.std(valid_ls, ddof=0)), 2) if valid_ls else None,
                "pareto_count": int(pareto_freq[pid]),
                "pareto_freq_pct": round(pareto_freq[pid] / num_seeds * 100.0, 1),
            }
        )

    # Exact-PMF deterministic curve (zero MC noise) with Calendar-Preserving Block Bootstrap (7d)
    exact_pmf_curve: list[dict[str, Any]] = []
    for label_prefix, res_map_by_lam in (
        ("exact_static", exact_static_by_lam),
        ("exact_adaptive", exact_adaptive_by_lam),
    ):
        for lam in SAA_LAMBDAS:
            m_res = res_map_by_lam[lam]
            comp = sum(1 for d in test_interior if m_res[d]["complete"])
            p_loss = round(sum(int(m_res[d]["loss_cents"]) for d in common_days) / 100.0, 2)
            deltas_cp_map = {
                d: int(m_res[d]["loss_cents"] - base_wave_cp[d]["loss_cents"])
                for d in common_days
            }
            deltas_p90_map = {
                d: int(m_res[d]["loss_cents"] - base_static_reserves["reserve_p90_cp"][d]["loss_cents"])
                for d in common_days
            }
            exact_pmf_curve.append(
                {
                    "id": f"{label_prefix}_lambda_{int(lam)}",
                    "forecaster": "static_train_weekday" if label_prefix == "exact_static" else selected_adaptive_method,
                    "shortage_penalty_usd": lam,
                    "completed_days": comp,
                    "completion_rate_pct": round(comp / len(test_interior) * 100.0, 2),
                    "evaluated_days": len(common_days),
                    "expected_common_days": len(common_days),
                    "skipped_common_days": 0,
                    "total_test_days": len(test_interior),
                    "paired_loss_usd": p_loss,
                    "block_ci_vs_wave_cp": calendar_block_bootstrap_ci(
                        deltas_cp_map, test_interior, block_size=7, seed=42
                    ),
                    "block_ci_vs_static_p90": calendar_block_bootstrap_ci(
                        deltas_p90_map, test_interior, block_size=7, seed=42
                    ),
                }
            )

    # =========================================================================
    # 6. P0 Equivalence Audit, Block Bootstrap Sensitivity & Val vs Exploratory
    # =========================================================================
    exact_pmf_equivalence_audit = verify_exact_pmf_vs_saa_equivalence()

    bootstrap_contrasts: dict[str, dict[str, int]] = {
        "exact_adaptive_val_selected_vs_static_p90": {
            d: int(
                exact_adaptive_by_lam[selected_val_lambda][d]["loss_cents"]
                - base_static_reserves["reserve_p90_cp"][d]["loss_cents"]
            )
            for d in common_days
        },
        "exact_adaptive_val_selected_vs_wave_cp": {
            d: int(
                exact_adaptive_by_lam[selected_val_lambda][d]["loss_cents"]
                - base_wave_cp[d]["loss_cents"]
            )
            for d in common_days
        },
        "exact_adaptive_exploratory_600_vs_static_p90": {
            d: int(
                exact_adaptive_by_lam[600.0][d]["loss_cents"]
                - base_static_reserves["reserve_p90_cp"][d]["loss_cents"]
            )
            for d in common_days
        },
    }
    block_bootstrap_sensitivity: dict[str, Any] = {
        "calendar_span_days": len(test_interior),
        "evaluated_common_days": len(common_days),
        "excluded_gap_days": len(test_interior) - len(common_days),
        "block_lengths": [3, 5, 7, 10, 14],
        "contrasts": {},
    }
    for contrast_name, delta_map in bootstrap_contrasts.items():
        naive_deltas = [delta_map[d] for d in common_days]
        rows_l: list[dict[str, Any]] = []
        for blk in (3, 5, 7, 10, 14):
            cal_ci = calendar_block_bootstrap_ci(
                delta_map, test_interior, block_size=blk, seed=42
            )
            naive_ci = paired_block_bootstrap_ci(naive_deltas, block_size=blk, seed=42)
            naive_width = round(naive_ci["ci95_high_usd"] - naive_ci["ci95_low_usd"], 2)
            cal_width = cal_ci["ci95_width_usd"]
            rows_l.append(
                {
                    "block_length_days": blk,
                    "calendar_preserving": cal_ci,
                    "naive_index_slice": {
                        **naive_ci,
                        "ci95_width_usd": naive_width,
                    },
                    "width_diff_usd": round(cal_width - naive_width, 2),
                    "width_ratio_calendar_over_naive": round(
                        cal_width / max(1e-6, naive_width), 4
                    ),
                }
            )
        block_bootstrap_sensitivity["contrasts"][contrast_name] = rows_l

    val_exact_entry = next(
        r
        for r in exact_pmf_curve
        if r["id"] == f"exact_adaptive_lambda_{int(selected_val_lambda)}"
    )
    val_saa_entry = next(
        r
        for r in pareto_stability
        if r["id"] == f"saa_lambda_{int(selected_val_lambda)}"
    )
    exp_exact_600 = next(
        r for r in exact_pmf_curve if r["id"] == "exact_adaptive_lambda_600"
    )
    exp_saa_600 = next(r for r in pareto_stability if r["id"] == "saa_lambda_600")
    exp_wf_r90 = next(r for r in wf_operational_table if r["method"] == "rolling_90d")

    validation_selected_results = {
        "selection_criterion": (
            "Lowest validation mean CRPS (wave 7+15 avg) for forecaster; "
            "highest validation completion days tie-broken by lowest validation paired loss for lambda"
        ),
        "selected_forecaster": selected_adaptive_method,
        "selected_lambda_usd": selected_val_lambda,
        "test_performance": {
            "completed_days": val_exact_entry["completed_days"],
            "total_test_days": len(test_interior),
            "paired_loss_usd": val_exact_entry["paired_loss_usd"],
            "block_ci_vs_wave_cp": val_exact_entry["block_ci_vs_wave_cp"],
            "block_ci_vs_static_p90": val_exact_entry["block_ci_vs_static_p90"],
            "exact_pmf": val_exact_entry,
            "saa_s128": val_saa_entry,
            "disclosure": (
                f"Validation-selected lambda=${int(selected_val_lambda)} achieves "
                f"{val_exact_entry['completed_days']}/{len(test_interior)} completion "
                f"but incurs {val_exact_entry['block_ci_vs_static_p90']['total_diff_usd']:+.2f} USD "
                f"higher cost than Static p90 and is Pareto-dominated on the test set "
                f"({val_saa_entry['pareto_count']}/{num_seeds} seeds on Pareto frontier)."
            ),
        },
    }

    exploratory_test_results = {
        "disclosure_label": "exploratory_not_val_selected",
        "exploratory_forecaster": "rolling_90d",
        "exploratory_forecaster_test_metrics": {
            "wave_7": next(r for r in test_forecast_eval["7"] if r["method"] == "rolling_90d"),
            "wave_15": next(r for r in test_forecast_eval["15"] if r["method"] == "rolling_90d"),
            "operational_at_val_lambda": exp_wf_r90,
        },
        "exploratory_lambda_usd": 600.0,
        "exact_pmf_600": exp_exact_600,
        "saa_s128_600": exp_saa_600,
        "lambda_sweep_exact_adaptive": [
            r for r in exact_pmf_curve if r["id"].startswith("exact_adaptive_")
        ],
        "note": "Post-hoc test sensitivity analysis; NOT selected via chronological validation.",
    }

    meta = build_experiment_metadata(artifact_role=artifact_role)

    return {
        **meta,
        "generated_at": meta["generated_at_utc"],
        "study_title": "ChainCopilot V2.4 — Stochastic Decision Validation",
        "data_source": "kaggle_dataco_real_csv",
        "policy_source": cfg.source,
        "scope": {
            "train_interior_days": len(cp["train_interior_days"]),
            "val_interior_days": len(val_interior),
            "test_interior_days": len(test_interior),
            "common_paired_test_days": len(common_days),
            "num_mc_seeds": num_seeds,
            "scenario_counts_tested": list(scenario_counts),
            "convergence_lambda_usd": convergence_lambda,
            "block_bootstrap_days": 7,
        },
        "methodological_notes": [
            "The 147-day DataCo test split was previously inspected in Rounds 2–3; it is reported here as a walk-forward historical evaluation, NOT an untouched final holdout.",
            "Model selection (best adaptive forecaster) and penalty selection (best lambda) are performed strictly on the chronological validation split before evaluating on test days.",
            "Because Stage 2 has a single scalar shortage recourse variable, Exact-PMF CP-SAT computes the analytical expected shortage E[max(0, D - r)] with zero Monte Carlo variance and serves as the gold-standard convergence reference for MC-SAA.",
            "Default Same Day cutoff is 14:00 (recorded_hour), so active upgrades into Same Day occur primarily in Wave 1 (07:59); Wave 2 (15:59) carries forward remaining Same Day slots for already-booked evening orders.",
            "All monetary figures use illustrative rates (docs/example-policy.json) on public DataCo data and do NOT represent DSV production validation.",
        ],
        "validation_selection": {
            "selected_adaptive_forecaster": selected_adaptive_method,
            "val_mean_crps_by_adaptive_method": {
                k: round(v, 4) for k, v in val_crps_by_method.items()
            },
            "selected_lambda_usd": selected_val_lambda,
            "val_lambda_scan": val_lambda_scan,
        },
        "validation_selected_results": validation_selected_results,
        "exploratory_test_results": exploratory_test_results,
        "walk_forward_forecasts": {
            "val_split": val_forecast_eval,
            "test_split": test_forecast_eval,
        },
        "walk_forward_operational": wf_operational_table,
        "demand_drift": drift_report,
        "common_sample_audit": common_sample_audit,
        "exact_pmf_equivalence_audit": exact_pmf_equivalence_audit,
        "block_bootstrap_sensitivity": block_bootstrap_sensitivity,
        "exact_pmf_reference": {
            "convergence_lambda_usd": convergence_lambda,
            "completed_days": sum(
                1 for d in test_interior if exact_static_by_lam[convergence_lambda][d]["complete"]
            ),
            "paired_loss_usd": round(
                sum(int(exact_static_by_lam[convergence_lambda][d]["loss_cents"]) for d in common_days) / 100.0,
                2,
            ),
            "median_wave_ms": round(float(median(exact_pmf_wave_ms)), 2),
            "p95_wave_ms": round(float(np.percentile(exact_pmf_wave_ms, 95)), 2),
            "curves": exact_pmf_curve,
        },
        "saa_convergence": convergence_rows,
        "pareto_stability_30_seeds": pareto_stability,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ChainCopilot V2.4 Stochastic Decision Validation.")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Explicit output JSON path. Defaults to $ARTIFACTS_DIR/validation.json (requires audit-env.sh).",
    )
    parser.add_argument("--seeds", type=int, default=NUM_SEEDS)
    args = parser.parse_args()

    out_path = args.out
    if out_path is None:
        if settings.artifacts_path.resolve() == Path("artifacts").resolve():
            raise SystemExit(
                "Source scripts/audit-env.sh first or pass --out explicitly so published docs/audit/ is protected."
            )
        out_path = settings.artifacts_path / "validation.json"

    artifact_role = infer_artifact_role(out_path)
    report = run_validation_suite(num_seeds=args.seeds, artifact_role=artifact_role)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")

    print(f"Saved V2.4 validation report -> {out_path} (load_source={report['load_source']})")
    print(
        f"Validation selected: forecaster={report['validation_selection']['selected_adaptive_forecaster']}, "
        f"lambda=${report['validation_selection']['selected_lambda_usd']}"
    )
    eq = report["exact_pmf_equivalence_audit"]
    print(
        f"Exact-PMF equivalence: {eq['total_instances_tested']} instances "
        f"(max_float_gap={eq['exact_pmf_vs_saa_max_float_gap_cents']}c, "
        f"max_round_err={eq['cent_rounding_error_report']['max_abs_cents']}c)"
    )
    print("\n=== Demand Drift (Train -> Test) ===")
    for end, d in report["demand_drift"].items():
        st = d["split_stats"]
        dt = d["drift_tests_train_vs_test"]
        print(
            f"  end={end}: mean {st['train']['mean']:.2f} -> {st['test']['mean']:.2f} "
            f"({st['train_to_test_mean_change_pct']:+.1f}%), var ratio={st['train_to_test_var_ratio']:.2f}x | "
            f"KS={dt['ks_statistic']:.4f} (p={dt['ks_p_value']:.4f}), PSI={dt['psi']:.4f} ({dt['psi_severity']}) | "
            f"P90 alert windows: static={d['static_p90_alert_windows']}/{d['total_rolling_windows']}, "
            f"adaptive={d['adaptive_p90_alert_windows']}/{d['total_rolling_windows']}"
        )
    print("\n=== SAA Convergence vs Exact-PMF (30 seeds, λ=$600) ===")
    ep = report["exact_pmf_reference"]
    print(
        f"  Exact-PMF: comp={ep['completed_days']}/147 | paired_loss=${ep['paired_loss_usd']:.2f} "
        f"| wave_ms={ep['median_wave_ms']}ms"
    )
    for row in report["saa_convergence"]:
        print(
            f"  S={row['n_scenarios']:3d}: comp={row['completed_days_mean']:.2f} [{row['completed_days_min']}-{row['completed_days_max']}] "
            f"(133d in {row['pct_seeds_reaching_oracle_133']:4.1f}% seeds) | "
            f"loss=${row['paired_loss_mean_usd']:.2f} ± ${row['paired_loss_std_usd']:.2f} | "
            f"agree={row['wave1_rem_sd_agreement_pct']:5.1f}% | gap=${row['wave1_mean_true_obj_gap_usd']:.3f} | "
            f"explicit_ms={row['explicit_saa_median_wave_ms']}ms"
        )
    print("\n=== 30-Seed Pareto Appearance Frequency (S=128) ===")
    for row in report["pareto_stability_30_seeds"]:
        loss_str = f"${row['paired_loss_mean_usd']:.2f}" if row["paired_loss_mean_usd"] is not None else "None"
        std_str = f"${row['paired_loss_std_usd']:.2f}" if row["paired_loss_std_usd"] is not None else "None"
        print(
            f"  {row['id']:20s}: pareto={row['pareto_count']:2d}/30 ({row['pareto_freq_pct']:5.1f}%) | "
            f"comp={row['completed_days_mean']:6.2f} {row['completed_days_range']} | "
            f"loss={loss_str} ± {std_str}"
        )


if __name__ == "__main__":
    main()
