"""Tests for the CVaR95 risk-weight booking plateau diagnostic.

Uses synthetic unit tests (always runnable) and public DataCo integration tests
(when `CVAR_PUBLIC_PROCESSED` and `CVAR_PUBLIC_RAW` are provided).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src.reasoning import cvar_weight_diagnostic as diag
from src.reasoning.cvar_stress import CVAR_BETA, RESERVATION_COSTS_USD


def _synthetic_ensemble(n_scenarios: int = 20) -> list[dict]:
    """Build a small deterministic scenario ensemble with one severe tail scenario."""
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


def test_diagnostic_milp_matches_production_and_formula_identity():
    ens = _synthetic_ensemble(20)
    for alpha in (0.0, 0.5, 0.85):
        prod = diag.run_production_milp(ens, alpha, beta=CVAR_BETA, seed=2026)
        sol = diag.solve_diagnostic_milp(ens, alpha, beta=CVAR_BETA, mip_rel_gap=0.0)
        fixed = diag.evaluate_fixed_booking(ens, sol["optimal_buffers"], alphas=(alpha,))

        assert prod["solver_success"] is True
        assert prod["solver_status"] == 0
        assert sol["solver_success"] is True
        assert sol["solver_status"] == 0
        assert prod["optimal_buffers"]["standby"] == sol["optimal_buffers"]["standby"]
        assert abs(prod["objective_value_usd"] - sol["milp_objective_value_usd"]) < 0.02
        assert sol["formula_identity_residual_usd"] < 1e-5
        assert abs(sol["full_objective_value_usd"] - fixed["full_objectives_usd"][f"{alpha:.2f}"]) < 1e-3
        assert sol["max_integer_deviation"] < 1e-7

        coeffs = sol["objective_coefficients"]
        assert coeffs["eta_coeff"] == pytest.approx(alpha)
        assert coeffs["z_coeff"] == pytest.approx(alpha / ((1.0 - CVAR_BETA) * len(ens)))
        assert coeffs["recourse_weight_factor"] == pytest.approx((1.0 - alpha) / len(ens))
        if alpha > 0:
            assert sol["cvar_ru_vs_closed_diff_usd"] < 1e-5
            assert coeffs["nonzero_z_coeffs"] == len(ens)
        else:
            assert coeffs["nonzero_z_coeffs"] == 0


def test_cvar_translation_equivariance_and_fee_counterfactual_separation():
    ens = _synthetic_ensemble(20)
    # High standby fee forces separation between risk-neutral and risk-averse weights
    sol_0 = diag.solve_diagnostic_milp(
        ens, 0.0, c_res_override={"standby": 350.0}, mip_rel_gap=0.0
    )
    sol_85 = diag.solve_diagnostic_milp(
        ens, 0.85, c_res_override={"standby": 350.0}, mip_rel_gap=0.0
    )
    assert sol_85["optimal_buffers"]["standby"] > sol_0["optimal_buffers"]["standby"]

    # Translation equivariance: deterministic upfront fee commutes with (1-a)E + a*CVaR
    ev = diag.evaluate_fixed_booking(
        ens,
        {"standby": 10.0, "alt": 1.0, "spot": 0.0, "air_slots": 0.0, "air_kg": 0.0},
        alphas=(0.0, 0.5, 0.85),
    )
    expected_fee = 10.0 * RESERVATION_COSTS_USD["standby"] + 1.0 * RESERVATION_COSTS_USD["alt"]
    assert ev["upfront_reservation_cost_usd"] == pytest.approx(expected_fee)
    for alpha in (0.0, 0.5, 0.85):
        lhs = (1.0 - alpha) * (expected_fee + ev["expected_stage2_cost_usd"]) + alpha * (
            expected_fee + ev["stage2_cvar95_usd"]
        )
        assert ev["full_objectives_usd"][f"{alpha:.2f}"] == pytest.approx(lhs, abs=1e-3)


def test_cli_rejects_non_diagnostic_output_name(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "eval.cvar_weight_diagnostic",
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
    assert "weight_diagnostic" in proc.stderr


def test_public_dataco_isolated_plateau_reproduction_and_counterfactuals(tmp_path, monkeypatch):
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW to existing public DataCo files")

    # Copy splits into an isolated temp directory and guard against any test.csv read
    for name in ("train", "val", "test"):
        shutil.copyfile(Path(source) / f"{name}.csv", tmp_path / f"{name}.csv")
    original_read = diag.pd.read_csv

    def guarded_read(path, *args, **kwargs):
        assert Path(path).name != "test.csv", "Weight diagnostic must never read test.csv"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(diag.pd, "read_csv", guarded_read)

    frozen_path = Path("docs/audit/cvar_stress.json")
    report = diag.run_weight_diagnostic(
        tmp_path,
        Path(raw),
        n_scenarios=64,
        seed=2026,
        frozen_cvar_stress_path=frozen_path if frozen_path.exists() else None,
    )

    # 1. Causal tail sampling changes the ensemble relative to frozen V2.4
    iso = report["isolation_verification"]
    assert iso["test_csv_read"] is False
    assert iso["matches_v24_cvar_isolated_sha256"] is False
    assert iso["optimization_ensemble_sha256"] == (
        "21cdb0394d713fe57f8c25b5237893e9d427173fd51272a5898dc6937651f494"
    )
    assert iso["train_split"]["days"] == 796
    assert iso["train_split"]["orders"] == 45467
    assert iso["n_cancelled_scenarios_in_ensemble"] == 0

    # 2. All three alphas genuinely reproduce standby=24 and zeros elsewhere
    repro = report["audit_checks"]["production_reproduction"]
    assert len(repro) == 3
    for row in repro:
        assert row["solver_success"] is True
        assert row["solver_status"] == 0
        assert row["optimal_buffers"] == {
            "standby": 24,
            "alt": 0,
            "spot": 0,
            "air_slots": 0,
            "air_kg": 0.0,
        }
        assert row["matches_exact_mip0_buffers"] is True
        assert row["objective_diff_vs_exact_mip0_usd"] < 0.01

    # 3. Formula identity, coefficients active, and LP relaxation fractional spot discovery
    checks = report["audit_checks"]["lp_vs_milp_and_coefficients"]
    for chk in checks:
        assert chk["formula_identity_residual_usd"] < 1e-5
        assert chk["max_integer_deviation"] == 0.0
    assert checks[0]["lp_relaxation_raw_x"]["spot"] == 0.0
    assert checks[1]["lp_relaxation_raw_x"]["spot"] == pytest.approx(0.0985, abs=1e-4)
    assert checks[2]["lp_relaxation_raw_x"]["spot"] == pytest.approx(0.0985, abs=1e-4)
    assert checks[1]["cvar_ru_vs_closed_diff_usd"] < 1e-5
    assert checks[2]["cvar_ru_vs_closed_diff_usd"] < 1e-5

    # 4. Fixed-scenario adjacent delta at 23->24 proves boundary binding even at alpha=0
    d23_24 = report["fixed_scenario_decomposition"]["standby_adjacent_deltas"][23]
    assert d23_24["from_standby"] == 23 and d23_24["to_standby"] == 24
    assert d23_24["delta_expected_stage2_usd"] < -60.0
    assert d23_24["delta_cvar95_stage2_usd"] < -500.0
    for key in ("0.00", "0.50", "0.85"):
        assert d23_24["delta_full_objectives_usd"][key] < -50.0

    # Every integer non-standby perturbation from (24, 0, 0, 0, 0) worsens all three objectives
    perts = report["fixed_scenario_decomposition"]["non_standby_perturbations_from_x24"]
    for p in perts:
        if p["integer_feasible"]:
            for key in ("0.00", "0.50", "0.85"):
                assert p["delta_full_objectives_usd"][key] > 0.0
        else:
            # Fractional LP optimum improves alpha=0.50 and alpha=0.85
            assert p["delta_full_objectives_usd"]["0.50"] < 0.0
            assert p["delta_full_objectives_usd"]["0.85"] < 0.0

    # 5. Controlled counterfactuals prove risk weights separate decisions once barriers lift
    cf = report["controlled_counterfactuals"]
    # The causal tail shifts the default-gap discrepancy to alpha=0.
    cf1 = cf["cf1_relax_standby_ub_to_100"]
    assert cf1["analytical_alpha_threshold_42_to_43"] is None
    cf1_by_alpha = {r["alpha"]: r for r in cf1["rows"]}
    assert cf1_by_alpha[0.0]["exact_mip0_buffers"]["standby"] == 41
    assert cf1_by_alpha[0.5]["exact_mip0_buffers"]["standby"] == 42
    assert cf1_by_alpha[0.85]["exact_mip0_buffers"]["standby"] == 42
    assert cf1_by_alpha[0.0]["default_mip1e4_buffers"]["standby"] == 42
    assert cf1_by_alpha[0.0]["default_mip_suboptimality_usd"] == pytest.approx(0.0814)

    # CF2: raising standby fee separates all three alphas strictly at $400
    cf2_400 = next(r for r in cf["cf2_standby_reservation_fee_sweep"]["rows"] if r["c_standby_usd"] == 400.0)
    assert (
        cf2_400["by_alpha"]["0.00"]["standby"]
        < cf2_400["by_alpha"]["0.50"]["standby"]
        < cf2_400["by_alpha"]["0.85"]["standby"]
    )

    # CF3: +$50 daily budget ($1,250) unlocks spot=1 at alpha=0.85; $1,300 unlocks alpha=0.50 too
    cf3_by_bud = {r["daily_budget_usd"]: r["by_alpha"] for r in cf["cf3_daily_remediation_budget_sweep"]["rows"]}
    assert cf3_by_bud[1250.0]["0.00"]["spot"] == 0
    assert cf3_by_bud[1250.0]["0.50"]["spot"] == 0
    assert cf3_by_bud[1250.0]["0.85"]["spot"] == 1
    assert cf3_by_bud[1300.0]["0.50"]["spot"] == 1

    # CF4: marking 1 tail scenario cancelled separates all three alphas under default parameters
    cf4_1 = next(
        r for r in cf["cf4_sailing_cancellation_in_ensemble"]["rows"] if r["n_cancelled_scenarios"] == 1
    )
    assert cf4_1["by_alpha"]["0.00"]["spot"] == 0
    assert cf4_1["by_alpha"]["0.50"]["spot"] == 2
    assert cf4_1["by_alpha"]["0.85"]["spot"] == 3

    # 6. Frozen legacy artifact untouched
    if frozen_path.exists():
        assert hashlib.sha256(frozen_path.read_bytes()).hexdigest() == diag.LEGACY_FROZEN_CVAR_STRESS_SHA256
        assert report["frozen_legacy_comparison"]["matches_95a77d0_sha256"] is True
