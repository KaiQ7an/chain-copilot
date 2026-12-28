"""Unit, non-leakage, determinism, and online-arrival tests for V2.6 Track B."""
from __future__ import annotations

import itertools
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from src.reasoning import forecast_ablation as fa
from src.reasoning import isolation_ablation_support as iso
from src.reasoning import remediation_ablation_support as rem


def _make_synthetic_order(
    order_id: str,
    order_hour: int,
    *,
    selling_rate: float = 400.0,
    buying_rate: float = 300.0,
    cbm: float = 1.0,
    priority: str = "P3_STANDARD",
    mode: str = "Standard Class",
    base_delay_risk: float = 0.85,
) -> dict:
    return {
        "order_id": order_id,
        "order_date": f"2020-01-10 {order_hour:02d}:00:00",
        "day": "2020-01-10",
        "order_hour": order_hour,
        "shipping_mode": mode,
        "scheduled_days": 4,
        "market": "Europe",
        "order_region": "Western Europe",
        "category_name": "Books ",
        "customer_segment": "Corporate" if priority != "P3_STANDARD" else "Consumer",
        "quantity": 2,
        "item_count": 1,
        "sales_usd": selling_rate,
        "cbm": cbm,
        "gross_weight_kg": round(cbm * 280.0, 1),
        "chargeable_weight_kg": round(cbm * 280.0, 1),
        "ocean_revenue_ton": cbm,
        "buying_rate": buying_rate,
        "selling_rate": selling_rate,
        "baseline_gross_profit": round(selling_rate - buying_rate, 2),
        "baseline_gross_margin_pct": round((selling_rate - buying_rate) / selling_rate * 100.0, 2),
        "etd": "2020-01-11",
        "eta": "2020-02-12",
        "original_eta": "2020-02-12",
        "promised_transit_days": 32,
        "customer_priority": priority,
        "base_delay_risk": base_delay_risk,
        "lane": rem.LANE_NAME,
    }


def test_fixed_standby_buffers_and_bounds():
    buf = fa.fixed_standby_buffers(12)
    assert buf == {"standby": 12, "alt": 0, "spot": 0, "air_slots": 0, "air_kg": 0.0}
    with pytest.raises(ValueError):
        fa.fixed_standby_buffers(-1)
    with pytest.raises(ValueError):
        fa.fixed_standby_buffers(25)


def test_causal_features_and_rolling_models_have_zero_future_leakage():
    rng = np.random.Generator(np.random.PCG64(42))
    n = 160
    dow = np.arange(n) % 7
    doy = (np.arange(n) % 365) + 1
    me = ((np.arange(n) % 30) >= 27).astype(int)
    y = np.maximum(1.0, 20.0 + 3.0 * np.sin(np.arange(n) / 10.0) + rng.normal(0, 2.0, n))

    probe = 120
    y_pert = y.copy()
    y_pert[probe:] = 5000.0

    # Causal feature at `probe` must only depend on `y[:probe]`
    f_orig = fa._causal_feature_row(y[:probe], int(dow[probe]), int(doy[probe]), int(me[probe]))
    f_pert = fa._causal_feature_row(y_pert[:probe], int(dow[probe]), int(doy[probe]), int(me[probe]))
    assert np.array_equal(f_orig, f_pert)

    # Seasonal EWMA
    p1 = fa._predict_seasonal_ewma_series(y, dow, alpha=0.15, gamma=0.05)
    p2 = fa._predict_seasonal_ewma_series(y_pert, dow, alpha=0.15, gamma=0.05)
    assert np.allclose(p1[: probe + 1], p2[: probe + 1], atol=1e-12, rtol=0.0)

    # Expanding Ridge
    r1 = fa._predict_expanding_sklearn_series(
        y, dow, doy, me, model_kind="ridge", alpha=10.0, start_idx=90, refit_stride=1
    )
    r2 = fa._predict_expanding_sklearn_series(
        y_pert, dow, doy, me, model_kind="ridge", alpha=10.0, start_idx=90, refit_stride=1
    )
    assert np.allclose(r1[90 : probe + 1], r2[90 : probe + 1], atol=1e-12, rtol=0.0)

    # Expanding Poisson
    g1 = fa._predict_expanding_sklearn_series(
        y, dow, doy, me, model_kind="poisson", alpha=1.0, start_idx=90, refit_stride=1
    )
    g2 = fa._predict_expanding_sklearn_series(
        y_pert, dow, doy, me, model_kind="poisson", alpha=1.0, start_idx=90, refit_stride=1
    )
    assert np.allclose(g1[90 : probe + 1], g2[90 : probe + 1], atol=1e-12, rtol=0.0)


def test_walk_forward_fold_partition_covers_147_days_disjointly():
    days = [f"2017-09-{i:02d}" for i in range(1, 31)] + [f"2017-10-{i:02d}" for i in range(1, 32)]
    days += [f"2017-11-{i:02d}" for i in range(1, 31)] + [f"2017-12-{i:02d}" for i in range(1, 32)]
    days += [f"2018-01-{i:02d}" for i in range(1, 26)]
    assert len(days) == 147
    folds = fa.partition_walk_forward_folds(days, n_folds=5)
    assert [len(f) for f in folds] == [30, 30, 29, 29, 29]
    flat = [d for f in folds for d in f]
    assert flat == sorted(days)
    for left, right in itertools.pairwise(folds):
        assert left[-1] < right[0]


def test_online_sequential_and_wave_zero_lookahead_and_batch_gap():
    # Early low-value standard orders at hour 1..2 consume scarce slots before late P1_VIP orders at hour 14..15.
    early_orders = [
        _make_synthetic_order(f"EARLY-{i}", 1, selling_rate=120.0, buying_rate=90.0, priority="P3_STANDARD")
        for i in range(3)
    ]
    late_vip_orders = [
        _make_synthetic_order(f"LATE-VIP-{i}", 14, selling_rate=2500.0, buying_rate=1800.0, priority="P1_VIP")
        for i in range(3)
    ]
    all_orders = early_orders + late_vip_orders
    tight_pools = {
        "remediation_pools": {
            "wait_standby_slots": 2,
            "alt_carrier_slots": 0,
            "spot_slots": 0,
            "next_sailing_slots": 0,
            "split_express_slots": 0,
            "air_conversion_slots": 0,
            "air_conversion_kg_cap": 0.0,
            "daily_remediation_budget_usd": 200.0,
        },
        "max_supervisor_approvals": 0,
        "max_manager_approvals": 0,
    }

    batch_res = fa.solve_day_remediation_online(
        "2020-01-10", all_orders, arrival_mode="oracle_batch", capacity_overrides=tight_pools
    )
    seq_res = fa.solve_day_remediation_online(
        "2020-01-10", all_orders, arrival_mode="online_sequential", capacity_overrides=tight_pools
    )
    w4_res = fa.solve_day_remediation_online(
        "2020-01-10", all_orders, arrival_mode="online_wave_4h", capacity_overrides=tight_pools
    )
    fa.check_day_result(batch_res)
    fa.check_day_result(seq_res)
    fa.check_day_result(w4_res)

    # Batch prioritizes late high-penalty VIP orders -> strictly lower total cost than online sequential/wave
    assert seq_res["accounting"]["total_cost_usd"] > batch_res["accounting"]["total_cost_usd"]
    assert w4_res["accounting"]["total_cost_usd"] > batch_res["accounting"]["total_cost_usd"]

    # Zero-lookahead: removing late orders cannot alter early-order decisions in sequential or 4h wave
    seq_early_only = fa.solve_day_remediation_online(
        "2020-01-10", early_orders, arrival_mode="online_sequential", capacity_overrides=tight_pools
    )
    w4_early_only = fa.solve_day_remediation_online(
        "2020-01-10", early_orders, arrival_mode="online_wave_4h", capacity_overrides=tight_pools
    )
    for full_r, trunc_r in ((seq_res, seq_early_only), (w4_res, w4_early_only)):
        full_early = {
            o["order_id"]: o["action_code"]
            for g in ("normal_allocation", "remediation_actions", "unresolved_orders")
            for o in full_r[g]
            if o["order_id"].startswith("EARLY-")
        }
        trunc_early = {
            o["order_id"]: o["action_code"]
            for g in ("normal_allocation", "remediation_actions", "unresolved_orders")
            for o in trunc_r[g]
            if o["order_id"].startswith("EARLY-")
        }
        assert full_early == trunc_early


def test_lock_before_test_never_reads_test_and_ignores_test_corruption(tmp_path, monkeypatch):
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW to existing public DataCo files")
    for name in ("train", "val", "test"):
        shutil.copyfile(Path(source) / f"{name}.csv", tmp_path / f"{name}.csv")

    original_read = iso.pd.read_csv

    def guarded_read(path, *args, **kwargs):
        assert Path(path).name != "test.csv", "test.csv must not be read during lock_before_test"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(iso.pd, "read_csv", guarded_read)
    first = fa.lock_before_test(tmp_path, Path(raw))
    (tmp_path / "test.csv").write_text("corrupted_future_data\n")
    second = fa.lock_before_test(tmp_path, Path(raw))

    assert first["v25_forecast_opt"]["optimal_buffers"] == second["v25_forecast_opt"]["optimal_buffers"]
    assert first["tuned_params"] == second["tuned_params"]
    assert first["lock"]["rates"] == second["lock"]["rates"]


def test_public_data_clean_ablation_and_integrity_checks():
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW to existing public DataCo files")

    report = fa.run_forecast_ablation(
        Path(source),
        Path(raw),
        v25_policy_ablation_json=Path("docs/audit/policy_ablation_95a77d0.json"),
        v25_sensitivity_json=Path("docs/audit/sensitivity_95a77d0.json"),
        scenarios=("nominal",),
        n_walk_forward_folds=5,
        verbose=False,
    )
    assert report["v25_parity"]["all_exact_match"] is True
    assert all(report["integrity_checks"]["forecast_future_perturbation_invariance"].values())
    assert report["integrity_checks"]["online_sequential_zero_lookahead"] is True
    assert report["integrity_checks"]["online_wave_4h_zero_lookahead"] is True
    assert report["integrity_checks"]["determinism_forecast_and_solver"] is True

    # D+_cap must match V2.5 E identically (100% paid-capacity attribution)
    dec = report["clean_ablation"]["decomposition"]["nominal"]
    assert dec["forecast_E_minus_Dplus_cap"]["total_cost_delta_usd"] == 0.0
    assert dec["paid_capacity_share_of_E_minus_D_pct"] == 100.0
