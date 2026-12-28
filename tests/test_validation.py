"""Unit, causality/leakage, solver-status, Exact-PMF equivalence, and API tests for V2.3."""

from __future__ import annotations

import json
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient
from ortools.sat.python import cp_model

from eval.validation import _empirical_pmf_from_draws
from src.api.main import app
from src.config import ROOT_DIR, settings
from src.reasoning.dispatch import ENDS, inputs, matrix, policy
from src.reasoning.stochastic import DEFAULT_SHORTAGE_PENALTY_USD, _solve_saa_wave
from src.reasoning.validation import (
    FORECAST_METHODS,
    build_walk_forward_pmfs,
    chronological_panel,
    compute_psi,
    dispatch_exact_pmf,
    evaluate_true_pmf_objective_cents,
    expected_shortage_from_pmf,
    paired_block_bootstrap_ci,
    solve_exact_pmf_wave,
)


@pytest.fixture
def public():
    if (
        json.loads((settings.artifacts_path / "data_prep_report.json").read_text())["data_source"]
        != "kaggle_dataco_real_csv"
    ):
        pytest.skip("Requires public DataCo")
    return inputs()


def test_solver_status_distinguishes_unknown_from_infeasible(public):
    rates, _, days = public
    cfg = policy()
    wave = [r for r in days["2017-09-11"] if ENDS[r["order_hour"] // 8] == 7]
    entries, _ = matrix(wave, rates, cfg)
    slots = {m: q.slots for m, q in cfg.tiers.items()}
    caps = {r["Market"]: cfg.market_limit for r in wave}

    # Simulate solver timeout (UNKNOWN) -> MUST NOT be labeled INFEASIBLE
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.UNKNOWN):
        res_saa = _solve_saa_wave(entries, slots, cfg.budget_cents, caps, [2, 3, 4], 60000)
        res_ex = solve_exact_pmf_wave(entries, slots, cfg.budget_cents, caps, [0.2, 0.5, 0.3], 60000)
    assert res_saa["status"] == "UNKNOWN"
    assert res_saa["feasible"] is False
    assert "not proven infeasible" in res_saa["reason"][0].lower()
    assert res_ex["status"] == "UNKNOWN"
    assert res_ex["feasible"] is False

    # Simulate MODEL_INVALID -> MUST NOT be labeled INFEASIBLE
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.MODEL_INVALID):
        res_inv = _solve_saa_wave(entries, slots, cfg.budget_cents, caps, [2, 3], 60000)
    assert res_inv["status"] == "MODEL_INVALID"
    assert res_inv["feasible"] is False


def test_exact_pmf_matches_explicit_saa_objective_on_empirical_draws(public):
    rates, _, days = public
    cfg = policy()
    wave = [r for r in days["2017-10-24"] if ENDS[r["order_hour"] // 8] == 7]
    entries, _ = matrix(wave, rates, cfg)
    slots = {m: q.slots for m, q in cfg.tiers.items()}
    caps = {r["Market"]: cfg.market_limit for r in wave}

    rng = np.random.default_rng(7)
    draws = rng.integers(0, 10, size=64)
    emp_pmf = _empirical_pmf_from_draws(draws, max_k=12)
    lam_cents = 60000

    res_saa = _solve_saa_wave(
        entries, slots, cfg.budget_cents, caps, [int(x) for x in draws], lam_cents
    )
    res_ex = solve_exact_pmf_wave(entries, slots, cfg.budget_cents, caps, emp_pmf, lam_cents)

    assert res_saa["feasible"] and res_ex["feasible"]
    obj_saa = evaluate_true_pmf_objective_cents(
        res_saa["stage1_loss_cents"], res_saa["remaining_sd_slots"], emp_pmf, lam_cents
    )
    obj_ex = evaluate_true_pmf_objective_cents(
        res_ex["stage1_loss_cents"], res_ex["remaining_sd_slots"], emp_pmf, lam_cents
    )
    # Exact match within 1 cent integer rounding
    assert abs(obj_saa - obj_ex) <= 1.0


def test_walk_forward_strict_causality_no_future_leakage(public):
    cp = chronological_panel()
    panel = cp["panel"].copy()
    target_day = cp["test_interior_days"][40]

    # Corrupt all counts on and AFTER `target_day` to extreme values
    corrupted = panel.copy()
    corrupted.loc[corrupted["day"] >= target_day, "rem_7"] = 999
    corrupted.loc[corrupted["day"] >= target_day, "rem_15"] = 999

    for method in FORECAST_METHODS:
        orig = build_walk_forward_pmfs(panel, [target_day], 7, method)[target_day]
        pert = build_walk_forward_pmfs(corrupted, [target_day], 7, method)[target_day]
        assert orig == pert, f"Future leakage detected in walk-forward method '{method}'!"


def test_psi_expected_shortage_and_block_bootstrap():
    ref = np.array([0, 1, 1, 2, 2, 3, 4, 5, 0, 1], dtype=float)
    assert compute_psi(ref, ref) < 1e-9
    shifted = ref + 5.0
    assert compute_psi(ref, shifted) > 0.25

    exp_sh, prob_sh = expected_shortage_from_pmf([0.2, 0.3, 0.3, 0.2], rem_slots=1)
    assert exp_sh == pytest.approx(0.3 * 1 + 0.2 * 2)
    assert prob_sh == pytest.approx(0.5)

    assert paired_block_bootstrap_ci([0] * 21, block_size=7, seed=42)["total_diff_usd"] == 0.0
    ci1 = paired_block_bootstrap_ci([100, 200, 150, 50, 100, 200, 300] * 4, block_size=7, seed=42)
    ci2 = paired_block_bootstrap_ci([100, 200, 150, 50, 100, 200, 300] * 4, block_size=7, seed=42)
    assert ci1 == ci2
    assert ci1["ci95_low_usd"] > 0.0


def test_exact_pmf_dispatch_prefix_invariance(public):
    rates, _, days = public
    cfg = policy()
    rows = days["2018-01-28"]
    earlier = [r for r in rows if r["order_hour"] < 16]
    pmfs = {7: [0.1, 0.2, 0.3, 0.2, 0.1, 0.1], 15: [0.3, 0.3, 0.2, 0.2], 23: [1.0]}

    prefix = dispatch_exact_pmf(earlier, rates, cfg, pmfs, shortage_penalty_usd=600.0)
    full = dispatch_exact_pmf(rows, rates, cfg, pmfs, shortage_penalty_usd=600.0)
    assert prefix["waves"] == full["waves"][:2]


def test_validation_api_and_default_lambda_consistency(public):
    assert DEFAULT_SHORTAGE_PENALTY_USD == 600.0
    audit_path = ROOT_DIR / "docs/audit/validation.json"
    assert audit_path.exists()

    client = TestClient(app)
    r = client.get("/api/validation/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == "2.3.0"
    assert body["scope"]["num_mc_seeds"] == 30
    assert len(body["saa_convergence"]) == 6
    assert len(body["walk_forward_forecasts"]["test_split"]["7"]) == len(FORECAST_METHODS)
    assert "7" in body["demand_drift"] and "15" in body["demand_drift"]
