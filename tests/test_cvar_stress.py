"""Tests for ChainCopilot V2.4 — P2 CVaR95 Optimization & Extreme Stress Testing."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from src.config import ROOT_DIR, settings
from src.reasoning.cvar_stress import (
    CVAR_BETA,
    POLICY_NAMES,
    RESERVATION_COSTS_USD,
    STRESS_SCENARIOS,
    build_cvar_scenario_ensemble,
    compute_cvar95_lp,
    compute_discrete_cvar95,
    compute_tail_risk_metrics,
    optimize_cvar_buffers,
    simulate_custom_stress,
)
from src.reasoning.provenance import EXPERIMENT_VERSION, SCHEMA_VERSION, load_audit_artifact
from src.reasoning.remediation import IS_SAMPLE_BUSINESS_PARAMETERS, PARAMETER_SOURCE


@pytest.fixture
def public_data_available():
    prep_path = settings.artifacts_path / "data_prep_report.json"
    if not prep_path.exists():
        pytest.skip("Requires prepared DataCo artifacts")
    if json.loads(prep_path.read_text())["data_source"] != "kaggle_dataco_real_csv":
        pytest.skip("Requires public DataCo split")


def test_discrete_cvar95_equivalence_with_rockafellar_uryasev_lp():
    rng = np.random.Generator(np.random.PCG64(1234))
    test_vectors = [
        np.array([10.0, 20.0, 30.0, 40.0, 50.0]),
        np.array([100.0] * 20),  # ties
        rng.lognormal(mean=9.5, sigma=0.75, size=20),
        rng.lognormal(mean=9.5, sigma=0.75, size=147),
        rng.uniform(8000.0, 95000.0, size=64),
    ]
    for losses in test_vectors:
        closed = compute_discrete_cvar95(losses, beta=CVAR_BETA)
        lp_val, _ = compute_cvar95_lp(losses, beta=CVAR_BETA)
        p95 = float(np.quantile(losses, CVAR_BETA, method="linear"))
        metrics = compute_tail_risk_metrics(losses, beta=CVAR_BETA)

        assert closed == pytest.approx(lp_val, rel=1e-7, abs=1e-6)
        assert closed + 1e-9 >= p95
        assert metrics["cvar95_total_cost_usd"] >= metrics["p95_total_cost_usd"]
        assert metrics["cvar95_total_cost_usd"] == round(closed, 2)


def test_reproducible_ensemble_and_cvar_milp_monotonicity(public_data_available):
    ens1 = build_cvar_scenario_ensemble(n_scenarios=64, seed=2026)
    ens2 = build_cvar_scenario_ensemble(n_scenarios=64, seed=2026)
    assert len(ens1) == 64
    assert ens1 == ens2

    opt_0 = optimize_cvar_buffers(alpha=0.0, n_scenarios=64, seed=2026)
    opt_50 = optimize_cvar_buffers(alpha=0.50, n_scenarios=64, seed=2026)
    opt_85 = optimize_cvar_buffers(alpha=0.85, n_scenarios=64, seed=2026)

    for opt in (opt_0, opt_50, opt_85):
        assert opt["solver_success"] is True
        assert opt["n_scenarios"] == 64
        assert opt["reservation_costs_usd"] == RESERVATION_COSTS_USD
        assert opt["stage2_cvar95_usd"] + 1e-4 >= opt["stage2_cvar95_closed_form_usd"] - 1e-2

    # Non-degeneracy and monotonicity across alpha = 0.0 -> 0.50 -> 0.85
    fee_0 = opt_0["upfront_reservation_cost_per_day_usd"]
    fee_50 = opt_50["upfront_reservation_cost_per_day_usd"]
    fee_85 = opt_85["upfront_reservation_cost_per_day_usd"]
    assert fee_85 >= fee_50 >= fee_0 > 0.0
    assert fee_85 > fee_0 or sum(opt_85["optimal_buffers"].values()) > sum(
        opt_0["optimal_buffers"].values()
    )


def test_interactive_simulate_custom_stress_fast_and_complete(public_data_available):
    required_metrics = {
        "mean_total_cost_usd",
        "p95_total_cost_usd",
        "cvar95_total_cost_usd",
        "unfulfilled_order_ratio",
        "gross_margin_change_pct",
    }
    for shock in ("demand_surge", "slot_reduction", "freight_rate_spike", "sailing_cancellation"):
        t0 = time.perf_counter()
        sim = simulate_custom_stress(shock_type=shock, severity=1.0, cvar_alpha=0.50)
        elapsed = time.perf_counter() - t0
        assert elapsed < 5.0
        assert sim["is_sample_business_parameters"] is IS_SAMPLE_BUSINESS_PARAMETERS
        assert sim["parameter_source"] == PARAMETER_SOURCE
        assert sim["shock_type"] == shock
        assert sim["days_evaluated"] > 0
        for key in ("baseline_no_remediation", "static_heuristic_remediation", "custom_cvar_policy"):
            cell = sim[key]
            assert required_metrics.issubset(cell.keys())
            assert cell["cvar95_total_cost_usd"] >= cell["p95_total_cost_usd"]
            assert 0.0 <= cell["unfulfilled_order_ratio"] <= 1.0


def test_eval_cli_guard_and_frozen_cvar_stress_artifact(public_data_available):
    proc = subprocess.run(
        [sys.executable, "-m", "eval.cvar_stress"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "ARTIFACTS_DIR": "artifacts"},
    )
    assert proc.returncode != 0
    assert "audit-env.sh" in proc.stderr or "audit-env.sh" in proc.stdout

    audit = load_audit_artifact("cvar_stress.json", source="frozen")
    assert audit["experiment_version"] == EXPERIMENT_VERSION
    assert audit["version"] == SCHEMA_VERSION
    assert audit["load_source"] == "frozen_docs_audit"
    assert audit["is_sample_business_parameters"] is True
    assert audit["parameter_source"] == PARAMETER_SOURCE
    assert audit["days_evaluated"] == 147
    assert audit["skipped_days"] == 0

    required_metrics = {
        "mean_total_cost_usd",
        "p95_total_cost_usd",
        "cvar95_total_cost_usd",
        "unfulfilled_order_ratio",
        "gross_margin_change_pct",
    }

    assert set(audit["matrix"].keys()) == set(STRESS_SCENARIOS.keys())
    for pmap in audit["matrix"].values():
        assert set(pmap.keys()) == set(POLICY_NAMES)
        for cell in pmap.values():
            assert cell["days_evaluated"] == 147
            assert required_metrics.issubset(cell.keys())
            assert cell["cvar95_total_cost_usd"] >= cell["p95_total_cost_usd"]
            assert 0.0 <= cell["unfulfilled_order_ratio"] <= 1.0

        # Proactive CVaR95 conservative policy materially beats no-remediation baseline
        base_cell = pmap["baseline_no_remediation"]
        cons_cell = pmap["cvar95_conservative"]
        assert cons_cell["cvar95_total_cost_usd"] < base_cell["cvar95_total_cost_usd"]
        assert cons_cell["unfulfilled_order_ratio"] < base_cell["unfulfilled_order_ratio"]

    # Conservative policy lowers CVaR95 vs risk-neutral under nominal & demand_surge
    for sname in ("nominal", "demand_surge"):
        rn = audit["matrix"][sname]["risk_neutral_expected"]
        cons = audit["matrix"][sname]["cvar95_conservative"]
        assert cons["cvar95_total_cost_usd"] <= rn["cvar95_total_cost_usd"]
        assert cons["unfulfilled_order_ratio"] <= rn["unfulfilled_order_ratio"]
