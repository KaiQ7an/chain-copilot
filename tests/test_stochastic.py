"""Unit, leakage, boundary, and API regression tests for probabilistic demand,
Monte Carlo simulation, Two-Stage SAA CP-SAT, and Pareto frontier analysis."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from eval.stochastic import compute_pareto_frontier
from src.api.main import app
from src.config import ROOT_DIR, settings
from src.reasoning.dispatch import dispatch, inputs, policy
from src.reasoning.stochastic import (
    _negbin_or_poisson_pmf,
    compare_day_stochastic,
    demand_artifacts,
    discrete_crps,
    dispatch_stochastic,
    pinball_loss,
    pmf_quantile,
    simulate_future_scenarios,
)


@pytest.fixture
def public():
    if (
        json.loads((settings.artifacts_path / "data_prep_report.json").read_text())["data_source"]
        != "kaggle_dataco_real_csv"
    ):
        pytest.skip("Requires public DataCo")
    return inputs()


def test_negbin_poisson_pmf_and_scoring_rules():
    # Overdispersed Negative Binomial matches target mean & variance
    pmf_nb = _negbin_or_poisson_pmf(mean=2.5, var=9.0, max_k=40)
    assert abs(sum(pmf_nb) - 1.0) < 1e-9
    ks = list(range(len(pmf_nb)))
    emp_mean = sum(k * p for k, p in zip(ks, pmf_nb, strict=True))
    assert abs(emp_mean - 2.5) < 0.05

    # Equidispersed Poisson branch
    pmf_pois = _negbin_or_poisson_pmf(mean=2.0, var=1.5, max_k=30)
    assert abs(sum(pmf_pois) - 1.0) < 1e-9
    assert pmf_quantile(pmf_pois, 0.5) >= 1

    # CRPS is 0 for an exact point mass and strictly positive otherwise
    assert discrete_crps([0.0, 0.0, 1.0], 2) == 0.0
    assert discrete_crps(pmf_nb, 3) > 0.0
    assert pinball_loss(5.0, 3.0, 0.9) == pytest.approx(1.8)
    assert pinball_loss(1.0, 3.0, 0.9) == pytest.approx(0.2)


def test_pareto_frontier_filters_dominated_and_excludes_oracle():
    policies = [
        {"id": "a", "completed_days": 129, "paired_loss_usd": 100.0, "is_oracle": False},
        {"id": "b", "completed_days": 130, "paired_loss_usd": 120.0, "is_oracle": False},
        {"id": "dom", "completed_days": 130, "paired_loss_usd": 150.0, "is_oracle": False},
        {"id": "c", "completed_days": 133, "paired_loss_usd": 140.0, "is_oracle": False},
        {"id": "ora", "completed_days": 133, "paired_loss_usd": 50.0, "is_oracle": True},
    ]
    assert compute_pareto_frontier(policies) == ["a", "b", "c"]


def test_training_cutoff_no_leakage_and_mc_reproducibility(public):
    art = demand_artifacts()
    prep = json.loads((settings.artifacts_path / "data_prep_report.json").read_text())
    val_min = pd.Timestamp(prep["splits"]["val_calibration"]["date_min"])
    assert pd.Timestamp(art["train_cutoff_boundary"]) <= val_min - pd.Timedelta(days=7)

    s1 = simulate_future_scenarios("2018-01-28", 7, n_scenarios=64, seed=42)
    s2 = simulate_future_scenarios("2018-01-28", 7, n_scenarios=64, seed=42)
    s3 = simulate_future_scenarios("2018-01-28", 7, n_scenarios=64, seed=101)
    assert s1 == s2
    assert s1["demand_counts"] != s3["demand_counts"]
    assert simulate_future_scenarios("2018-01-28", 23, n_scenarios=64, seed=42)["max_demand"] == 0


def test_stochastic_prefix_no_hindsight_and_carry_forward(public):
    rates, _, days = public
    day = "2018-01-28"
    rows = days[day]
    earlier = [r for r in rows if r["order_hour"] < 16]

    prefix = dispatch_stochastic(
        day, earlier, rates, policy(), shortage_penalty_usd=600.0, n_scenarios=128, seed=42
    )
    full = dispatch_stochastic(
        day, rows, rates, policy(), shortage_penalty_usd=600.0, n_scenarios=128, seed=42
    )
    assert prefix["waves"] == full["waves"][:2]
    assert full["complete"] is True
    for a, b in zip(full["waves"], full["waves"][1:], strict=False):
        assert a["budget_after"] == b["budget_before"]
        assert a["slots_after"] == b["slots_before"]


def test_lambda_zero_matches_wave_cp_and_boundary_cases(public):
    rates, _, days = public
    cfg = policy()

    # lambda=0 reduces identically to unreserved Wave CP-SAT
    for d in ("2017-09-11", "2017-10-24"):
        base = dispatch(days[d], rates, cfg, "cp_sat")
        saa0 = dispatch_stochastic(
            d, days[d], rates, cfg, shortage_penalty_usd=0.0, n_scenarios=64, seed=42
        )
        assert saa0["complete"] == base["complete"]
        assert saa0["loss_cents"] == base["loss_cents"]

    # Budget = 0 commits $0 and completes on normal day
    zero_cfg = policy()
    zero_cfg.budget_cents = 0
    z = dispatch_stochastic(
        "2017-09-11", days["2017-09-11"], rates, zero_cfg, shortage_penalty_usd=600.0, seed=42
    )
    assert z["complete"] is True
    assert z["committed_cents"] == 0

    # Baseline infeasible day stops cleanly with conflict reasons
    infeas = dispatch_stochastic(
        "2017-09-26", days["2017-09-26"], rates, cfg, shortage_penalty_usd=600.0, seed=42
    )
    assert infeas["complete"] is False
    assert infeas["loss_cents"] is None
    assert len(infeas["waves"][-1]["reason"]) >= 1

    # 2018-01-28: Static p90 fails, SAA (lambda=$600) succeeds, Oracle <= SAA loss
    cmp = compare_day_stochastic("2018-01-28", cfg, shortage_penalty_usd=600.0, n_scenarios=128, seed=42)
    assert cmp["cp"]["complete"] is False
    assert cmp["protected"]["complete"] is False
    assert cmp["saa"]["complete"] is True
    assert cmp["oracle"]["loss_cents"] <= cmp["saa"]["loss_cents"]


def test_stochastic_api_and_audit_artifact(public):
    audit_path: Path = ROOT_DIR / "docs/audit/stochastic.json"
    assert audit_path.exists()

    client = TestClient(app)
    r_sum = client.get("/api/stochastic/summary")
    assert r_sum.status_code == 200
    body = r_sum.json()
    assert body["version"] == "2.4.0"
    assert body["experiment_version"] == "v2.4"
    assert body["load_source"] == "frozen_docs_audit"
    assert len(body["data_digest"]) == 64
    assert body["scope"]["interior_test_days"] == 147
    assert body["scope"]["common_paired_days"] == 129
    assert body["scope"]["block_bootstrap_days"] == 7
    assert "saa_lambda_300" in body["pareto_frontier_ids"]
    assert "saa_lambda_600" in body["pareto_frontier_ids"]

    csa = body["common_sample_audit"]
    assert csa["total_interior_days"] == 147
    assert csa["common_paired_days"] == 129
    assert csa["all_policies_verified_zero_silent_skips"] is True

    for pol in body["policies"]:
        assert pol["evaluated_days"] == 129
        assert pol["expected_common_days"] == 129
        assert pol["skipped_common_days"] == 0
        assert pol["total_test_days"] == 147
        assert pol["loss_diff_vs_wave_cp"]["calendar_span_days"] == 147
        assert pol["loss_diff_vs_wave_cp"]["evaluated_common_days"] == 129
        assert pol["loss_diff_vs_static_p90"]["calendar_span_days"] == 147

    for item in body["seed_stability"]:
        assert item["valid_paired_seeds"] == len(item["runs"])
        assert item["failed_common_seed_events"] == 0
        assert item["skipped_common_days"] == 0
        for run in item["runs"]:
            assert run["evaluated_days"] == 129
            assert run["expected_common_days"] == 129
            assert run["skipped_common_days"] == 0

    vsr = body["validation_selected_results"]
    assert vsr["selected_lambda_usd"] == 2500.0
    assert vsr["selected_forecaster"] == "expanding_window"
    etr = body["exploratory_test_results"]
    assert etr["disclosure_label"] == "exploratory_not_val_selected"
    assert etr["exploratory_lambda_usd"] == 600.0

    r_day = client.get("/api/stochastic/2018-01-28?shortage_penalty=600&scenarios=128&seed=42")
    assert r_day.status_code == 200
    d = r_day.json()
    assert d["saa"]["complete"] is True
    assert d["protected"]["complete"] is False

    assert client.get("/api/stochastic/invalid-day").status_code == 422
    assert client.get("/api/stochastic/2018-01-28?shortage_penalty=-5").status_code == 422
    assert client.get("/api/stochastic/2018-01-28?scenarios=4").status_code == 422
