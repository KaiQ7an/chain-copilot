"""Standalone FastAPI router for Chain-Copilot V3.2 Online Decision Lab.

Exports:
    router = APIRouter(prefix="/api/v1/online-decision", tags=["Online Decision Lab"])

Endpoints:
- GET  /api/v1/online-decision/study   : V3.2 147-day benchmark, 10-regime sweep & provenance.
- POST /api/v1/online-decision/replay  : Live causal intraday replay & counterfactual comparison.

Never modifies `src/reasoning/remediation.py`, never invokes paid LLM APIs, and never
exposes local host absolute paths in responses or error payloads.
"""

from __future__ import annotations

import json
import math
import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.config import ROOT_DIR, settings
from src.ops.public_reports import public_metadata
from src.optimization.online_allocation import (
    PolicyConfig,
    build_historical_prior,
    trace_day_online_policy,
)
from src.reasoning import forecast_ablation as fa
from src.reasoning import isolation_ablation_support as iso
from src.reasoning import remediation_ablation_support as rem

router = APIRouter(prefix="/api/v1/online-decision", tags=["Online Decision Lab"])

STUDY_JSON_PATH = ROOT_DIR / "docs" / "audit" / "v32_online_allocation_study.json"
STANDBY_SLOTS_E = 24
RESERVATION_FEE_E_USD = 192.0
BASE_DAILY_BUDGET_USD = float(rem.DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"])
ROLLING_WINDOW_DAYS = 30

POLICY_ALIASES: dict[str, str] = {
    "myopic_online": "myopic_online",
    "greedy": "myopic_online",
    "myopic": "myopic_online",
    "dynamic_budget_pacing": "dynamic_budget_pacing",
    "pacing": "dynamic_budget_pacing",
    "budget_pacing": "dynamic_budget_pacing",
    "nested_protection_emsrb": "nested_protection_emsrb",
    "priority_reservation": "nested_protection_emsrb",
    "emsrb": "nested_protection_emsrb",
    "online_dual_bid_price": "online_dual_bid_price",
    "shadow_price": "online_dual_bid_price",
    "dual": "online_dual_bid_price",
    "rolling_horizon_mpc": "rolling_horizon_mpc",
    "mpc": "rolling_horizon_mpc",
    "hybrid_dual_protection": "hybrid_dual_protection",
    "hybrid": "hybrid_dual_protection",
    "offline_clairvoyant": "offline_clairvoyant",
    "oracle": "offline_clairvoyant",
    "offline_oracle": "offline_clairvoyant",
    "offline_accounting_oracle": "offline_accounting_oracle",
    "accounting_oracle": "offline_accounting_oracle",
    "cash_oracle": "offline_accounting_oracle",
}

POLICY_DISPLAY_ORDER: tuple[str, ...] = (
    "myopic_online",
    "dynamic_budget_pacing",
    "nested_protection_emsrb",
    "online_dual_bid_price",
    "rolling_horizon_mpc",
    "hybrid_dual_protection",
    "offline_clairvoyant",
    "offline_accounting_oracle",
)

POLICY_META: dict[str, dict[str, str]] = {
    "myopic_online": {"label": "Greedy (Myopic Online)", "family": "baseline"},
    "dynamic_budget_pacing": {"label": "Dynamic Budget Pacing", "family": "pacing"},
    "nested_protection_emsrb": {"label": "Priority Reservation (EMSR-b)", "family": "revenue_mgmt"},
    "online_dual_bid_price": {"label": "Shadow Price (Online Dual)", "family": "primal_dual"},
    "rolling_horizon_mpc": {"label": "Rolling-Horizon MPC", "family": "mpc"},
    "hybrid_dual_protection": {"label": "Hybrid Dual + Protection", "family": "hybrid"},
    "offline_clairvoyant": {"label": "Offline Risk-Adjusted Ref (CP-SAT)", "family": "risk_oracle"},
    "offline_accounting_oracle": {"label": "Offline Accounting Oracle (Cash Optimal)", "family": "accounting_oracle"},
    "online_wave_8h": {"label": "8h Micro-Batch Wave", "family": "wave_ref"},
    "online_wave_4h": {"label": "4h Micro-Batch Wave", "family": "wave_ref"},
}


def _resolve_policy_id(raw: str) -> str:
    key = raw.strip().lower()
    if key not in POLICY_ALIASES:
        valid = ", ".join(POLICY_DISPLAY_ORDER)
        raise ValueError(f"Unsupported policy '{raw}'. Allowed policies: {valid}")
    return POLICY_ALIASES[key]


def _load_study_json_safe(study_path: Path | None = None) -> dict[str, Any] | None:
    target = study_path or STUDY_JSON_PATH
    if not target.exists():
        return None
    try:
        return public_metadata(json.loads(target.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return None


def _locked_policy_config(policy_id: str, study_data: dict[str, Any] | None) -> PolicyConfig:
    if policy_id == "offline_clairvoyant":
        return PolicyConfig(name="offline_clairvoyant", oracle_solver_backend="cp_sat")
    if policy_id == "offline_accounting_oracle":
        return PolicyConfig(name="offline_accounting_oracle", oracle_solver_backend="highs")
    if policy_id == "myopic_online":
        return PolicyConfig(name="myopic_online")
    if study_data:
        pol_cfg = (
            study_data.get("validation_tuning", {})
            .get("policies", {})
            .get(policy_id, {})
            .get("selected_config")
        )
        if isinstance(pol_cfg, dict):
            cleaned = dict(pol_cfg)
            if isinstance(cleaned.get("mpc_demand_quantiles"), list):
                cleaned["mpc_demand_quantiles"] = tuple(float(x) for x in cleaned["mpc_demand_quantiles"])
            return PolicyConfig(**cleaned)
    return PolicyConfig(name=policy_id)


def _resolve_dataco_paths() -> tuple[Path | None, Path | None]:
    env_proc = os.environ.get("CVAR_PUBLIC_PROCESSED")
    env_raw = os.environ.get("CVAR_PUBLIC_RAW")
    candidates_proc = [
        Path(env_proc) if env_proc else None,
        settings.processed_path,
    ]
    candidates_raw = [
        Path(env_raw) if env_raw else None,
        settings.raw_dataco_path,
    ]
    proc = next((p for p in candidates_proc if p is not None and (p / "test.csv").exists() and (p / "train.csv").exists()), None)
    raw = next((p for p in candidates_raw if p is not None and p.exists()), None)
    return proc, raw


def _build_synthetic_fallback_panels() -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    """Deterministic fallback panels when external DataCo CSVs are absent (e.g. CI).

    Preserves exact 147-day test window (`2017-09-06..2018-01-30`) and schema without 500s.
    """
    start_val = date(2017, 8, 5)
    start_test = date(2017, 9, 6)

    def _gen_day(d_obj: date, day_idx: int, heavy_regime: bool) -> list[dict[str, Any]]:
        d_str = d_obj.isoformat()
        etd_str = (d_obj + timedelta(days=1)).isoformat()
        eta_str = (d_obj + timedelta(days=33)).isoformat()
        n_orders = 28 + (day_idx % 9)
        orders: list[dict[str, Any]] = []
        for k in range(n_orders):
            hour = (k * 23) // max(1, n_orders - 1)
            mod = (k + day_idx) % 7
            if mod == 0:
                prio, sell, buy, cbm = "P1_VIP", 1650.0 if heavy_regime else 680.0, 1220.0 if heavy_regime else 510.0, 2.3 if heavy_regime else 1.2
            elif mod == 1:
                prio, sell, buy, cbm = "P2_CORPORATE", 980.0 if heavy_regime else 460.0, 740.0 if heavy_regime else 350.0, 1.9 if heavy_regime else 1.0
            else:
                prio = "P3_STANDARD"
                cbm = round((1.8 if heavy_regime else 0.85) + 0.12 * (mod - 2), 2)
                buy = round(35.0 + cbm * 145.0, 2)
                sell = round(buy * 1.2 + 8.0, 2)
            orders.append(
                {
                    "order_id": f"SYN-{d_str.replace('-', '')}-{k:03d}",
                    "order_date": f"{d_str} {hour:02d}:{(k * 13) % 60:02d}:00",
                    "day": d_str,
                    "order_hour": hour,
                    "shipping_mode": "Standard Class",
                    "scheduled_days": 4,
                    "market": "Europe",
                    "order_region": "Western Europe",
                    "category_name": "Computers",
                    "customer_segment": "Corporate" if prio != "P3_STANDARD" else "Consumer",
                    "quantity": 2 if heavy_regime else 1,
                    "item_count": 2 if heavy_regime else 1,
                    "sales_usd": sell,
                    "cbm": cbm,
                    "gross_weight_kg": round(cbm * 280.0, 1),
                    "chargeable_weight_kg": round(cbm * 280.0, 1),
                    "ocean_revenue_ton": cbm,
                    "buying_rate": buy,
                    "selling_rate": sell,
                    "baseline_gross_profit": round(sell - buy, 2),
                    "baseline_gross_margin_pct": round((sell - buy) / sell * 100.0, 2),
                    "etd": etd_str,
                    "eta": eta_str,
                    "original_eta": eta_str,
                    "promised_transit_days": 32,
                    "customer_priority": prio,
                    "base_delay_risk": 0.81 if (k % 2 == 0 or mod < 2) else 0.42,
                    "lane": rem.LANE_NAME,
                }
            )
        return orders

    val_panel = {
        (start_val + timedelta(days=i)).isoformat(): _gen_day(start_val + timedelta(days=i), i, True)
        for i in range(30)
    }
    test_panel = {
        (start_test + timedelta(days=i)).isoformat(): _gen_day(start_test + timedelta(days=i), i, i < 25)
        for i in range(147)
    }
    return val_panel, test_panel


@lru_cache(maxsize=2)
def _load_replay_panels_cached(
    proc_str: str | None,
    raw_str: str | None,
) -> dict[str, Any]:
    """Load and cache the 147-day test panel + pre-test history panel."""
    if proc_str and raw_str:
        proc_p, raw_p = Path(proc_str), Path(raw_str)
        lock = iso.lock_policy(proc_p, raw_p, n_scenarios=64, backend="cp_sat")
        val_panel = iso.panel(lock["validation_frame"], lock["rates"])
        test_df = iso.interior(iso.read_split(proc_p, "test"))
        test_panel = iso.panel(test_df, lock["rates"])
        source_mode = "historical_reanalysis_dataco_147d"
    else:
        val_panel, test_panel = _build_synthetic_fallback_panels()
        source_mode = "synthetic_fallback_panel"

    test_days = sorted(test_panel)
    day_catalog: list[dict[str, Any]] = []
    exc_counts: list[int] = []
    for idx, d in enumerate(test_days):
        _, exc, _ = rem.allocate_primary_day(test_panel[d])
        exc_counts.append(len(exc))
        tag = "heavy_cargo_sep2017" if d < "2017-10-01" else "post_shift_oct_jan"
        day_catalog.append(
            {
                "day_index": idx,
                "date": d,
                "order_count": len(test_panel[d]),
                "exception_count": len(exc),
                "regime_tag": tag,
                "recommended_preset": idx in (5, 14, 42, 95),
            }
        )

    return {
        "source_mode": source_mode,
        "val_panel": val_panel,
        "test_panel": test_panel,
        "test_days": test_days,
        "day_catalog": day_catalog,
    }


def _get_replay_panels() -> dict[str, Any]:
    proc, raw = _resolve_dataco_paths()
    return _load_replay_panels_cached(
        str(proc) if proc is not None else None,
        str(raw) if raw is not None else None,
    )


class OnlineReplayRequest(BaseModel):
    """Request payload for POST /api/v1/online-decision/replay."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "day_index": 5,
                "policy": "online_dual_bid_price",
                "compare_policy": "myopic_online",
                "budget_scale": 1.0,
                "capacity_scale": 1.0,
            }
        }
    )

    day_index: int | None = Field(default=None, ge=0, le=146)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    policy: str = Field(default="online_dual_bid_price", min_length=2, max_length=60)
    compare_policy: str = Field(default="myopic_online", min_length=2, max_length=60)
    budget_scale: float = Field(default=1.0, ge=0.25, le=3.0)
    capacity_scale: float = Field(default=1.0, ge=0.25, le=2.0)

    @field_validator("policy", "compare_policy")
    @classmethod
    def _validate_policy(cls, value: str) -> str:
        return _resolve_policy_id(value)


def _compute_recovery_pct(
    summary_map: dict[str, dict[str, Any]],
    policy_id: str,
    *,
    explicit_key: str,
    oracle_key: str,
) -> float | None:
    """Return explicit recovery percentage or recompute strictly from its own oracle denominator.

    Never falls back to another objective's denominator; returns None if unavailable.
    """
    row = summary_map.get(policy_id, {})
    if row.get(explicit_key) is not None:
        return round(float(row[explicit_key]), 2)
    myo = summary_map.get("myopic_online", {}).get("mean_total_cost_usd")
    ora = summary_map.get(oracle_key, {}).get("mean_total_cost_usd")
    cur = row.get("mean_total_cost_usd")
    if myo is None or ora is None or cur is None:
        return None
    denom = float(myo) - float(ora)
    if abs(denom) <= 1e-9:
        return 0.0
    return round((float(myo) - float(cur)) / denom * 100.0, 2)


@router.get(
    "/study",
    summary="Get V3.2 147-day online allocation benchmark, 10-regime sweep & provenance",
)
def read_online_decision_study() -> dict[str, Any]:
    """Return out-of-sample 147-day benchmark table, 10-regime sweep, statistical tests,
    honest negative findings, and explicit historical_reanalysis provenance.
    Gracefully degrades when static study JSON is missing (never returns HTTP 500).
    """
    study = _load_study_json_safe()
    panels = _get_replay_panels()
    is_synthetic = panels["source_mode"] != "historical_reanalysis_dataco_147d"
    replay_mode = "synthetic_fallback_simulation" if is_synthetic else "historical_reanalysis"

    if study is None:
        return {
            "status": "degraded_fallback",
            "data_available": False,
            "provenance": {
                "mode": "historical_reanalysis",
                "label": "Historical Reanalysis (147-day DataCo)",
                "sample_business_parameters": True,
                "days_evaluated": len(panels["test_days"]),
                "audit_artifact": "docs/audit/v32_online_allocation_study.json",
                "replay_data_source": panels["source_mode"],
                "replay_mode": replay_mode,
                "replay_is_synthetic": is_synthetic,
            },
            "message": "Static V3.2 study JSON unavailable; live replay remains operational.",
            "policies": [],
            "wave_references": [],
            "regime_sweep": [],
            "stratified_summary": {},
            "solver_gap_disclosure": {},
            "three_way_attribution_ablation": {},
            "six_scenario_joint_comparison": {},
            "honest_negative_findings": [],
            "available_days": panels["day_catalog"],
        }

    main_sum = study.get("main_benchmark_147d", {}).get("summaries", {})
    stats_myo = study.get("statistical_tests", {}).get("vs_myopic_online", {})
    stats_w8 = study.get("statistical_tests", {}).get("vs_online_wave_8h", {})
    ic = study.get("integrity_checks", {})
    hard_viols = ic.get("hard_constraint_violations", {})
    total_viols = int(
        hard_viols.get("budget_violations", 0)
        + hard_viols.get("capacity_violations", 0)
        + hard_viols.get("approval_violations", 0)
    )

    def _format_policy_row(pid: str) -> dict[str, Any]:
        s = main_sum.get(pid, {})
        meta = POLICY_META.get(pid, {"label": pid, "family": "other"})
        stat_c = stats_myo.get(pid, {}).get("total_cost_usd", {})
        stat_w = stats_w8.get(pid, {}).get("total_cost_usd", {})
        same_rec = _compute_recovery_pct(
            main_sum,
            pid,
            explicit_key="same_objective_accounting_recovery_pct",
            oracle_key="offline_accounting_oracle",
        )
        cross_ref = _compute_recovery_pct(
            main_sum,
            pid,
            explicit_key="cross_objective_risk_ref_gap_closure_pct",
            oracle_key="offline_clairvoyant",
        )
        blk_lo = stat_c.get("block_bootstrap_ci95_low", stat_c.get("bootstrap_ci95_low"))
        blk_hi = stat_c.get("block_bootstrap_ci95_high", stat_c.get("bootstrap_ci95_high"))
        return {
            "policy_id": pid,
            "display_name": meta["label"],
            "family": meta["family"],
            "mean_daily_cost_usd": s.get("mean_total_cost_usd", 0.0),
            "mean_solver_obj_usd": s.get("mean_solver_obj_usd", 0.0),
            "savings_vs_myopic_usd_per_day": s.get("cost_savings_vs_myopic_usd_per_day", 0.0),
            "savings_vs_myopic_pct": s.get("cost_savings_vs_myopic_pct", 0.0),
            "same_objective_accounting_recovery_pct": same_rec,
            "cross_objective_risk_ref_gap_closure_pct": cross_ref,
            "gap_closure_cost_pct": same_rec,
            "gap_closure_obj_pct": s.get("gap_closure_obj_pct", 0.0),
            "empirical_accounting_cost_ratio": s.get(
                "empirical_accounting_cost_ratio", s.get("competitive_ratio_cost", 1.0)
            ),
            "empirical_risk_obj_ratio": s.get(
                "empirical_risk_obj_ratio", s.get("competitive_ratio_obj", 1.0)
            ),
            "competitive_ratio_cost": s.get("competitive_ratio_cost", 1.0),
            "competitive_ratio_obj": s.get("competitive_ratio_obj", 1.0),
            "daily_loss_cvar95_usd": s.get("daily_loss_cvar95_usd", 0.0),
            "fulfillment_rate_pct": s.get("fulfillment_rate_pct", 0.0),
            "vip_fulfillment_rate_pct": s.get("vip_fulfillment_rate_pct", 0.0),
            "early_exhaustion_rate_pct": s.get("premature_budget_depletion_rate_pct", 0.0),
            "decision_latency_p50_ms": s.get("decision_latency_p50_ms"),
            "decision_latency_p95_ms": s.get("decision_latency_p95_ms"),
            "day_solve_p95_ms": s.get("day_solve_p95_ms"),
            "days_cheaper_than_cpsat_ref": s.get("days_cheaper_than_cpsat_ref"),
            "solver_status_counts": s.get("solver_status_counts"),
            "nonzero_gap_days": s.get("nonzero_gap_days", 0),
            "max_mip_gap": s.get("max_mip_gap"),
            "constraint_violations": total_viols,
            "wilcoxon_p_value_vs_myopic": stat_c.get("wilcoxon_p_value_descriptive", stat_c.get("wilcoxon_p_value")),
            "wilcoxon_p_value_vs_wave8h": stat_w.get("wilcoxon_p_value_descriptive", stat_w.get("wilcoxon_p_value")),
            "block_bootstrap_ci95_vs_myopic": [blk_lo, blk_hi] if blk_lo is not None and blk_hi is not None else None,
            "bootstrap_ci95_vs_myopic": [blk_lo, blk_hi] if blk_lo is not None and blk_hi is not None else None,
        }

    policies_out = [_format_policy_row(pid) for pid in POLICY_DISPLAY_ORDER if pid in main_sum]
    waves_out = [_format_policy_row(pid) for pid in ("online_wave_8h", "online_wave_4h") if pid in main_sum]

    regime_out: list[dict[str, Any]] = []
    for reg_id, reg_blk in study.get("regime_sweep", {}).items():
        rm = reg_blk.get("summaries", {})
        adv = [
            p
            for p in (
                "dynamic_budget_pacing",
                "nested_protection_emsrb",
                "online_dual_bid_price",
                "rolling_horizon_mpc",
                "hybrid_dual_protection",
            )
            if p in rm
        ]
        best_cost = min(adv, key=lambda p: rm[p]["mean_total_cost_usd"]) if adv else ""
        best_obj = min(adv, key=lambda p: rm[p]["mean_solver_obj_usd"]) if adv else ""
        acct_oracle_cost = rm.get("offline_accounting_oracle", {}).get("mean_total_cost_usd")
        risk_ref_cost = rm.get("offline_clairvoyant", {}).get("mean_total_cost_usd")
        regime_out.append(
            {
                "regime_id": reg_id,
                "description": reg_blk.get("description", reg_id),
                "oracle_cost_usd": acct_oracle_cost,
                "risk_ref_cost_usd": risk_ref_cost,
                "myopic_cost_usd": rm.get("myopic_online", {}).get("mean_total_cost_usd", 0.0),
                "best_cost_policy": best_cost,
                "best_obj_policy": best_obj,
                "policies": {
                    p: {
                        "mean_daily_cost_usd": rm[p]["mean_total_cost_usd"],
                        "same_objective_accounting_recovery_pct": _compute_recovery_pct(
                            rm,
                            p,
                            explicit_key="same_objective_accounting_recovery_pct",
                            oracle_key="offline_accounting_oracle",
                        ),
                        "cross_objective_risk_ref_gap_closure_pct": _compute_recovery_pct(
                            rm,
                            p,
                            explicit_key="cross_objective_risk_ref_gap_closure_pct",
                            oracle_key="offline_clairvoyant",
                        ),
                        "gap_closure_cost_pct": _compute_recovery_pct(
                            rm,
                            p,
                            explicit_key="same_objective_accounting_recovery_pct",
                            oracle_key="offline_accounting_oracle",
                        ),
                        "gap_closure_obj_pct": rm[p]["gap_closure_obj_pct"],
                        "competitive_ratio_obj": rm[p]["competitive_ratio_obj"],
                        "fulfillment_rate_pct": rm[p]["fulfillment_rate_pct"],
                        "vip_fulfillment_rate_pct": rm[p]["vip_fulfillment_rate_pct"],
                        "early_exhaustion_rate_pct": rm[p]["premature_budget_depletion_rate_pct"],
                    }
                    for p in POLICY_DISPLAY_ORDER
                    if p in rm
                },
            }
        )

    splits = study.get("splits", {})
    test_split = splits.get("test", {})
    return {
        "status": "ok",
        "data_available": True,
        "provenance": {
            "mode": "historical_reanalysis",
            "label": "Historical Reanalysis (147-day DataCo)",
            "sample_business_parameters": True,
            "lane": rem.LANE_NAME,
            "days_evaluated": int(test_split.get("days", 147)),
            "total_orders": int(test_split.get("orders", 9766)),
            "test_window": f"{test_split.get('first_day', '2017-09-06')}..{test_split.get('last_day', '2018-01-30')}",
            "audit_artifact": "docs/audit/v32_online_allocation_study.json",
            "replay_data_source": panels["source_mode"],
            "replay_mode": replay_mode,
            "replay_is_synthetic": is_synthetic,
            "statistical_inference": study.get("statistical_tests", {}).get(
                "primary_method", "circular_block_bootstrap_7d_crn"
            ),
            "causal_prefix_invariance_passed": bool(
                ic.get("causal_prefix_invariance", {}).get("all_passed", False)
            ),
            "oracle_lower_bound_passed": bool(
                ic.get("oracle_exact_lower_bound_147d", {}).get("all_passed", False)
            ),
            "accounting_oracle_lower_bound_passed": bool(
                ic.get("accounting_oracle_lower_bound_147d", {}).get("all_passed", False)
            ),
            "v26_parity_exact": bool(ic.get("v26_baseline_parity", {}).get("all_exact_match", False)),
        },
        "policies": policies_out,
        "wave_references": waves_out,
        "regime_sweep": regime_out,
        "solver_gap_disclosure": study.get("solver_gap_disclosure", {}),
        "three_way_attribution_ablation": study.get("three_way_attribution_ablation", {}),
        "six_scenario_joint_comparison": study.get("six_scenario_joint_comparison", {}),
        "stratified_summary": {
            k: {
                "n_days": blk.get("n_days", 0),
                "definition": blk.get("definition", ""),
                "oracle_cost_usd": blk.get("summaries", {}).get("offline_accounting_oracle", {}).get("mean_total_cost_usd"),
                "risk_ref_cost_usd": blk.get("summaries", {}).get("offline_clairvoyant", {}).get("mean_total_cost_usd"),
                "myopic_cost_usd": blk.get("summaries", {}).get("myopic_online", {}).get("mean_total_cost_usd", 0.0),
                "dual_cost_usd": blk.get("summaries", {}).get("online_dual_bid_price", {}).get("mean_total_cost_usd", 0.0),
                "pacing_cost_usd": blk.get("summaries", {}).get("dynamic_budget_pacing", {}).get("mean_total_cost_usd", 0.0),
                "mpc_cost_usd": blk.get("summaries", {}).get("rolling_horizon_mpc", {}).get("mean_total_cost_usd", 0.0),
            }
            for k, blk in study.get("stratified_analysis", {}).items()
        },
        "honest_negative_findings": study.get("honest_limitations_and_negative_findings", []),
        "available_days": panels["day_catalog"],
    }


@router.post(
    "/replay",
    summary="Replay a single day under a causal online policy vs. a counterfactual comparator",
)
def replay_online_decision_day(payload: OnlineReplayRequest) -> dict[str, Any]:
    """Run live, offline, zero-LLM chronological replay on a chosen test day and return
    hourly resource trajectories, per-order decision traces, and What-if counterfactuals.
    """
    panels = _get_replay_panels()
    test_days: list[str] = panels["test_days"]
    test_panel: dict[str, list[dict[str, Any]]] = panels["test_panel"]
    val_panel: dict[str, list[dict[str, Any]]] = panels["val_panel"]

    # Resolve target day strictly
    if payload.date is not None:
        if payload.date not in test_panel:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Date '{payload.date}' is outside the 147-day DataCo test horizon "
                    f"({test_days[0]}..{test_days[-1]})."
                ),
            )
        target_day = payload.date
        day_index = test_days.index(target_day)
    else:
        day_index = 5 if payload.day_index is None else int(payload.day_index)
        if day_index < 0 or day_index >= len(test_days):
            raise HTTPException(
                status_code=422,
                detail=f"day_index must be between 0 and {len(test_days) - 1}.",
            )
        target_day = test_days[day_index]

    study = _load_study_json_safe()
    cfg_main = _locked_policy_config(payload.policy, study)
    cfg_cmp = _locked_policy_config(payload.compare_policy, study)

    e_buf = fa.fixed_standby_buffers(STANDBY_SLOTS_E)
    budget_usd = round(BASE_DAILY_BUDGET_USD * float(payload.budget_scale), 2)
    cap_ov: dict[str, Any] | None = (
        {"slot_multiplier": float(payload.capacity_scale), "pool_multiplier": float(payload.capacity_scale)}
        if abs(float(payload.capacity_scale) - 1.0) > 1e-9
        else None
    )

    # Strictly causal historical window: val_panel + completed test days strictly < target_day
    causal_history = {**val_panel, **{d: test_panel[d] for d in test_days if d < target_day}}
    init_pools = rem._resolve_effective_pools(
        capacity_overrides=cap_ov,
        prebooked_buffers=e_buf,
        budget_override_usd=budget_usd,
        sailing_cancelled=False,
    )
    eff_p_slots = (
        {m: max(1, math.floor(c * float(payload.capacity_scale))) for m, c in rem.PRIMARY_SLOT_CAPS.items()}
        if cap_ov
        else None
    )
    eff_p_cbm = (
        {m: round(c * float(payload.capacity_scale), 2) for m, c in rem.PRIMARY_CBM_CAPS.items()}
        if cap_ov
        else None
    )
    prior = build_historical_prior(
        causal_history,
        init_pools=init_pools,
        primary_slot_caps=eff_p_slots,
        primary_cbm_caps=eff_p_cbm,
        window_days=ROLLING_WINDOW_DAYS,
    )

    day_orders = test_panel[target_day]
    trace_main = trace_day_online_policy(
        target_day,
        day_orders,
        policy=cfg_main,
        prior=prior,
        capacity_overrides=cap_ov,
        prebooked_buffers=e_buf,
        budget_override_usd=budget_usd,
        reservation_cost_usd=RESERVATION_FEE_E_USD,
    )
    trace_cmp = trace_day_online_policy(
        target_day,
        day_orders,
        policy=cfg_cmp,
        prior=prior,
        capacity_overrides=cap_ov,
        prebooked_buffers=e_buf,
        budget_override_usd=budget_usd,
        reservation_cost_usd=RESERVATION_FEE_E_USD,
    )
    # Exact Same-Objective Accounting Oracle (HiGHS gap=0) AND Cross-Objective Risk Reference (CP-SAT)
    trace_accounting_oracle = (
        trace_main
        if payload.policy == "offline_accounting_oracle"
        else (
            trace_cmp
            if payload.compare_policy == "offline_accounting_oracle"
            else trace_day_online_policy(
                target_day,
                day_orders,
                policy=PolicyConfig(name="offline_accounting_oracle", oracle_solver_backend="highs"),
                prior=prior,
                capacity_overrides=cap_ov,
                prebooked_buffers=e_buf,
                budget_override_usd=budget_usd,
                reservation_cost_usd=RESERVATION_FEE_E_USD,
            )
        )
    )
    trace_risk_ref = (
        trace_main
        if payload.policy == "offline_clairvoyant"
        else (
            trace_cmp
            if payload.compare_policy == "offline_clairvoyant"
            else trace_day_online_policy(
                target_day,
                day_orders,
                policy=PolicyConfig(name="offline_clairvoyant", oracle_solver_backend="cp_sat"),
                prior=prior,
                capacity_overrides=cap_ov,
                prebooked_buffers=e_buf,
                budget_override_usd=budget_usd,
                reservation_cost_usd=RESERVATION_FEE_E_USD,
            )
        )
    )

    # Merge hourly trajectories
    merged_hourly: list[dict[str, Any]] = []
    for h_m, h_c in zip(trace_main["hourly_timeline"], trace_cmp["hourly_timeline"], strict=True):
        merged_hourly.append(
            {
                **h_m,
                "compare_remaining_budget_usd": h_c["remaining_budget_usd"],
                "compare_remaining_capacity_slots": h_c["remaining_capacity_slots"],
                "compare_remaining_standby_slots": h_c["remaining_standby_slots"],
            }
        )

    # Attach per-order What-if counterfactual from compare_policy
    cmp_by_order = {s["order_id"]: s for s in trace_cmp["steps"]}
    merged_steps: list[dict[str, Any]] = []
    divergent_steps = 0
    for st in trace_main["steps"]:
        cst = cmp_by_order.get(st["order_id"])
        if cst is not None:
            main_cash = float(st["estimated_cost_usd"]) + float(st["sla_penalty_usd"]) + float(st["unfulfilled_penalty_usd"])
            cmp_cash = float(cst["estimated_cost_usd"]) + float(cst["sla_penalty_usd"]) + float(cst["unfulfilled_penalty_usd"])
            differs = st["recommended_action"] != cst["recommended_action"]
            if differs:
                divergent_steps += 1
            cf = {
                "compare_policy": payload.compare_policy,
                "compare_policy_label": POLICY_META.get(payload.compare_policy, {}).get("label", payload.compare_policy),
                "compare_action": cst["recommended_action"],
                "compare_action_label": cst["recommended_action_label"],
                "compare_estimated_cost_usd": cst["estimated_cost_usd"],
                "compare_sla_penalty_usd": cst["sla_penalty_usd"],
                "compare_unfulfilled_penalty_usd": cst["unfulfilled_penalty_usd"],
                "compare_solver_obj_usd": cst["solver_obj_cost_usd"],
                "compare_remaining_budget_usd": cst["remaining_budget_usd"],
                "compare_approval_required": cst["approval_required"],
                "cost_delta_usd": round(main_cash - cmp_cash, 2),
                "obj_delta_usd": round(float(st["solver_obj_cost_usd"]) - float(cst["solver_obj_cost_usd"]), 2),
                "action_differs": differs,
            }
        else:
            cf = None
        merged_steps.append({**st, "counterfactual": cf})

    is_synthetic = panels["source_mode"] != "historical_reanalysis_dataco_147d"
    is_stress = abs(float(payload.budget_scale) - 1.0) > 1e-9 or abs(float(payload.capacity_scale) - 1.0) > 1e-9
    if is_synthetic:
        prov_mode = "synthetic_fallback_simulation"
        prov_label = (
            f"Synthetic Fallback Stress Simulation (Budget {payload.budget_scale:.2f}x, Cap {payload.capacity_scale:.2f}x)"
            if is_stress
            else "Synthetic Fallback Simulation (No Local DataCo CSV)"
        )
    elif is_stress:
        prov_mode = "historical_stress_counterfactual"
        prov_label = f"Historical Stress Counterfactual (Budget {payload.budget_scale:.2f}x, Cap {payload.capacity_scale:.2f}x)"
    else:
        prov_mode = "historical_reanalysis"
        prov_label = "Historical Reanalysis (147-day DataCo)"

    acct_oracle_summary = {
        "total_cost_usd": trace_accounting_oracle["total_cost_usd"],
        "solver_obj_total_usd": trace_accounting_oracle["solver_obj_total_usd"],
        "fulfillment_rate_pct": trace_accounting_oracle["fulfillment_rate_pct"],
        "vip_fulfillment_rate_pct": trace_accounting_oracle["vip_fulfillment_rate_pct"],
        "unresolved_count": trace_accounting_oracle["unresolved_count"],
        "objective_basis": "accounting_cost_min",
    }
    risk_ref_summary = {
        "total_cost_usd": trace_risk_ref["total_cost_usd"],
        "solver_obj_total_usd": trace_risk_ref["solver_obj_total_usd"],
        "fulfillment_rate_pct": trace_risk_ref["fulfillment_rate_pct"],
        "vip_fulfillment_rate_pct": trace_risk_ref["vip_fulfillment_rate_pct"],
        "unresolved_count": trace_risk_ref["unresolved_count"],
        "objective_basis": "risk_adjusted_j_min",
    }

    return {
        "provenance": {
            "mode": prov_mode,
            "label": prov_label,
            "is_synthetic": is_synthetic,
            "is_stress_counterfactual": is_stress,
            "replay_data_source": panels["source_mode"],
            "prior_window": f"{prior.first_day}..{prior.last_day} ({prior.window_days}d causal)",
        },
        "request": {
            "day_index": day_index,
            "date": target_day,
            "policy": payload.policy,
            "policy_label": POLICY_META.get(payload.policy, {}).get("label", payload.policy),
            "compare_policy": payload.compare_policy,
            "compare_policy_label": POLICY_META.get(payload.compare_policy, {}).get("label", payload.compare_policy),
            "budget_scale": payload.budget_scale,
            "capacity_scale": payload.capacity_scale,
            "effective_budget_usd": budget_usd,
            "effective_total_slots": trace_main["init_total_slots"],
            "effective_standby_slots": trace_main["init_standby_slots"],
        },
        "summary": {
            "total_orders": trace_main["total_orders"],
            "normal_count": trace_main["normal_count"],
            "exception_count": trace_main["exception_count"],
            "divergent_decision_count": divergent_steps,
            "policy": {
                "total_cost_usd": trace_main["total_cost_usd"],
                "solver_obj_total_usd": trace_main["solver_obj_total_usd"],
                "fulfillment_rate_pct": trace_main["fulfillment_rate_pct"],
                "vip_fulfillment_rate_pct": trace_main["vip_fulfillment_rate_pct"],
                "remediated_count": trace_main["remediated_count"],
                "unresolved_count": trace_main["unresolved_count"],
                "total_remediation_cost_usd": trace_main["total_remediation_cost_usd"],
                "total_unresolved_penalty_usd": trace_main["total_unresolved_penalty_usd"],
            },
            "compare_policy": {
                "total_cost_usd": trace_cmp["total_cost_usd"],
                "solver_obj_total_usd": trace_cmp["solver_obj_total_usd"],
                "fulfillment_rate_pct": trace_cmp["fulfillment_rate_pct"],
                "vip_fulfillment_rate_pct": trace_cmp["vip_fulfillment_rate_pct"],
                "remediated_count": trace_cmp["remediated_count"],
                "unresolved_count": trace_cmp["unresolved_count"],
                "total_remediation_cost_usd": trace_cmp["total_remediation_cost_usd"],
                "total_unresolved_penalty_usd": trace_cmp["total_unresolved_penalty_usd"],
            },
            "offline_oracle": dict(acct_oracle_summary),
            "offline_accounting_oracle": acct_oracle_summary,
            "offline_risk_reference": risk_ref_summary,
            "cost_delta_vs_compare_usd": round(
                float(trace_main["total_cost_usd"]) - float(trace_cmp["total_cost_usd"]), 2
            ),
            "obj_delta_vs_compare_usd": round(
                float(trace_main["solver_obj_total_usd"]) - float(trace_cmp["solver_obj_total_usd"]), 2
            ),
        },
        "exhaustion": {
            "policy_budget_exhausted_hour": trace_main["budget_exhausted_hour"],
            "policy_budget_exhausted_step": trace_main["budget_exhausted_step"],
            "policy_capacity_exhausted_hour": trace_main["capacity_exhausted_hour"],
            "compare_budget_exhausted_hour": trace_cmp["budget_exhausted_hour"],
            "compare_budget_exhausted_step": trace_cmp["budget_exhausted_step"],
        },
        "hourly_timeline": merged_hourly,
        "steps": merged_steps,
    }
