"""Tests for V2.6 Research Line A: training-phase tail prior + strict HiGHS tolerance.

Includes always-runnable synthetic unit tests and public DataCo integration tests
(activated when `CVAR_PUBLIC_PROCESSED` and `CVAR_PUBLIC_RAW` are set).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

from src.reasoning import cvar_isolation as iso
from src.reasoning import tail_cvar as tc
from src.reasoning.cvar_stress import CVAR_BETA, compute_discrete_cvar95


def _synthetic_ensemble(n_scenarios: int = 20) -> list[dict]:
    ens = []
    for idx in range(n_scenarios):
        is_tail = idx == n_scenarios - 1
        ens.append(
            {
                "scenario_idx": idx,
                "day": f"2020-01-{idx + 1:02d}",
                "regime": "demand_surge_tail" if is_tail else "nominal",
                "demand_multiplier": 2.2 if is_tail else 1.0,
                "slot_multiplier": 0.5 if is_tail else 1.0,
                "pool_multiplier": 0.5 if is_tail else 1.0,
                "spot_rate_multiplier": 2.5 if is_tail else 1.0,
                "air_rate_multiplier": 1.75 if is_tail else 1.0,
                "cancelled": False,
                "base_buying": 10000.0 if is_tail else 15000.0,
                "n_normal": 40,
                "n_small": 8 if is_tail else 4,
                "n_large": 80 if is_tail else 22,
                "sm": (0.55, 150.0, 120.0, 340.0, 18.0, 12.0, 4.0),
                "lg": (3.20, 900.0, 600.0, 1800.0, 40.0, 25.0, 8.0),
            }
        )
    return ens


def _weighted_cvar_lp(losses: np.ndarray, weights: np.ndarray, beta: float) -> float:
    n = len(losses)
    c = np.zeros(1 + n)
    c[0] = 1.0
    c[1:] = weights / (1.0 - beta)
    rows = np.concatenate([np.arange(n), np.arange(n)])
    cols = np.concatenate([np.zeros(n, dtype=int), 1 + np.arange(n)])
    vals = np.full(2 * n, -1.0)
    res = linprog(
        c=c,
        A_ub=csc_matrix((vals, (rows, cols)), shape=(n, 1 + n)),
        b_ub=-losses,
        bounds=[(None, None)] + [(0.0, None)] * n,
        method="highs",
    )
    assert res.success
    return float(res.fun)


def test_weighted_discrete_cvar_matches_uniform_and_lp():
    rng = np.random.Generator(np.random.PCG64(12345))
    losses = rng.uniform(1000.0, 90000.0, size=64)
    # Uniform weights match canonical compute_discrete_cvar95
    assert tc.compute_weighted_discrete_cvar(losses, None, beta=CVAR_BETA) == pytest.approx(
        compute_discrete_cvar95(losses, beta=CVAR_BETA), abs=1e-8
    )

    # Non-uniform mixture weights match weighted Rockafellar-Uryasev LP
    weights = np.array([0.85 / 32] * 32 + [0.15 / 32] * 32, dtype=float)
    closed = tc.compute_weighted_discrete_cvar(losses, weights, beta=CVAR_BETA)
    lp_val = _weighted_cvar_lp(losses, weights, CVAR_BETA)
    assert closed == pytest.approx(lp_val, abs=1e-6)

    with pytest.raises(ValueError, match="sum to 1.0"):
        tc.compute_weighted_discrete_cvar(losses, weights * 0.5)


def test_tail_prior_ensemble_weights_and_validation():
    base = _synthetic_ensemble(20)
    ens0, w0 = tc.build_tail_prior_ensemble({}, base, 0.0)
    assert len(ens0) == 20
    assert len(w0) == 20
    assert sum(w0) == pytest.approx(1.0)
    assert all(not sc["cancelled"] for sc in ens0)

    fake_cancelled = [{**sc, "scenario_idx": 20 + i, "cancelled": True} for i, sc in enumerate(base)]
    ens10, w10 = tc.build_tail_prior_ensemble(
        {}, base, 0.10, cached_cancelled_branch=fake_cancelled
    )
    assert len(ens10) == 40
    assert sum(w10) == pytest.approx(1.0)
    canc_mass = sum(w for sc, w in zip(ens10, w10, strict=True) if sc["cancelled"])
    non_canc_mass = sum(w for sc, w in zip(ens10, w10, strict=True) if not sc["cancelled"])
    assert canc_mass == pytest.approx(0.10)
    assert non_canc_mass == pytest.approx(0.90)

    with pytest.raises(ValueError, match="p_cancel"):
        tc.build_tail_prior_ensemble({}, base, -0.01)
    with pytest.raises(ValueError, match="p_cancel"):
        tc.build_tail_prior_ensemble({}, base, 1.0)


def test_weighted_milp_formula_identity_and_strict_tolerance():
    base = _synthetic_ensemble(20)
    fake_cancelled = [
        {**sc, "scenario_idx": 20 + i, "cancelled": True, "n_large": sc["n_large"] + 15}
        for i, sc in enumerate(base)
    ]
    ens, weights = tc.build_tail_prior_ensemble(
        {}, base, 0.10, cached_cancelled_branch=fake_cancelled
    )
    for alpha in (0.0, 0.5, 0.85):
        sol = tc.solve_tail_cvar_milp(
            ens, alpha, scenario_weights=weights, mip_rel_gap=0.0
        )
        assert sol["solver_success"] is True
        assert sol["solver_status"] == 0
        assert sol["cancelled_weight_sum"] == pytest.approx(0.10)
        assert sol["formula_identity_residual_usd"] < 1e-4
        assert sol["max_integer_deviation"] < 1e-7
        if alpha > 0:
            assert sol["cvar_ru_vs_closed_diff_usd"] < 1e-4


def test_cli_rejects_non_tail_cvar_output_filenames(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "eval.tail_cvar",
            "--processed",
            str(tmp_path),
            "--raw",
            str(tmp_path / "raw.csv"),
            "--out",
            str(tmp_path / "cvar_stress.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "tail_cvar" in proc.stderr


def test_public_dataco_strict_isolation_and_tolerance_fix(tmp_path, monkeypatch):
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW to existing public DataCo files")

    for name in ("train", "val", "test"):
        shutil.copyfile(Path(source) / f"{name}.csv", tmp_path / f"{name}.csv")

    original_read = iso.pd.read_csv

    def guarded_read(path, *args, **kwargs):
        assert Path(path).name != "test.csv", "test.csv must never be read before policy locking"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(iso.pd, "read_csv", guarded_read)

    # Lock across a representative subset of regimes & p_cancel values with test.csv guarded
    subset_regimes = {
        "regime_1_current": tc.REGIMES["regime_1_current"],
        "regime_2a_relaxed_ub": tc.REGIMES["regime_2a_relaxed_ub"],
    }
    subset_p = (0.0, 0.10)

    first = tc.lock_tail_cvar_policies(
        tmp_path,
        Path(raw),
        n_scenarios=64,
        backend="highs",
        p_cancel_grid=subset_p,
        regimes=subset_regimes,
    )
    # Corrupt test.csv completely; second lock must reproduce every result identically
    (tmp_path / "test.csv").write_text("corrupted test rows,invalid dates,999999\n")
    second = tc.lock_tail_cvar_policies(
        tmp_path,
        Path(raw),
        n_scenarios=64,
        backend="highs",
        p_cancel_grid=subset_p,
        regimes=subset_regimes,
    )

    assert first["base_ensemble_sha256"] == tc.ISOLATION_REFERENCE_ENSEMBLE_SHA256
    assert first["base_ensemble_sha256"] == second["base_ensemble_sha256"]
    assert first["rates"] == second["rates"]

    for reg_key in subset_regimes:
        for p_key in ("0.00", "0.10"):
            l1 = first["locked_regimes"][reg_key]["by_p_cancel"][p_key]
            l2 = second["locked_regimes"][reg_key]["by_p_cancel"][p_key]
            assert l1["ensemble_sha256"] == l2["ensemble_sha256"]
            assert l1["selected"]["alpha"] == l2["selected"]["alpha"]
            assert l1["selected"]["optimal_buffers"] == l2["selected"]["optimal_buffers"]
            for c1, c2 in zip(l1["candidates"], l2["candidates"], strict=True):
                assert c1["optimal_buffers"] == c2["optimal_buffers"]
                assert c1["full_objective_value_usd"] == c2["full_objective_value_usd"]

    # Verify strict HiGHS tolerance eliminates ub_standby=100, alpha=0.50 suboptimal 43 -> 42
    ub100_by_a = {
        r["alpha"]: r
        for r in first["tolerance_benchmark"]["ub100_p0_reproduction"]["rows"]
    }
    assert ub100_by_a[0.5]["default_buffers"]["standby"] == 43
    assert ub100_by_a[0.5]["strict_0_buffers"]["standby"] == 42
    assert ub100_by_a[0.5]["strict_1e9_buffers"]["standby"] == 42
    assert ub100_by_a[0.5]["default_vs_strict_0_suboptimality_usd"] > 0.5
    assert first["tolerance_benchmark"]["ub100_p0_reproduction"]["all_strict_1e9_match_strict_0"]

    # Verify genuine alpha separation under p_cancel=0.10 in both regimes
    r1_p10 = first["locked_regimes"]["regime_1_current"]["by_p_cancel"]["0.10"]
    assert r1_p10["alphas_produce_distinct_bookings"] is True
    assert r1_p10["candidates"][0]["optimal_buffers"]["spot"] == 0
    assert r1_p10["candidates"][2]["optimal_buffers"]["spot"] == 1

    r2_p10 = first["locked_regimes"]["regime_2a_relaxed_ub"]["by_p_cancel"]["0.10"]
    assert r2_p10["alphas_produce_distinct_bookings"] is True
    assert (
        r2_p10["candidates"][0]["optimal_buffers"]["standby"]
        < r2_p10["candidates"][1]["optimal_buffers"]["standby"]
        < r2_p10["candidates"][2]["optimal_buffers"]["standby"]
    )

    # Verify frozen legacy baseline remains untouched
    frozen_path = Path("docs/audit/cvar_stress.json")
    if frozen_path.exists():
        assert (
            hashlib.sha256(frozen_path.read_bytes()).hexdigest()
            == tc.LEGACY_FROZEN_CVAR_STRESS_SHA256
        )
