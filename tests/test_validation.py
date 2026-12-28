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
from src.reasoning.provenance import (
    EXPERIMENT_VERSION,
    SCHEMA_VERSION,
    build_experiment_metadata,
    compute_data_digest,
    load_audit_artifact,
)
from src.reasoning.stochastic import DEFAULT_SHORTAGE_PENALTY_USD, _solve_saa_wave
from src.reasoning.validation import (
    FORECAST_METHODS,
    audit_common_sample_coverage,
    build_walk_forward_pmfs,
    calendar_block_bootstrap_ci,
    chronological_panel,
    compute_psi,
    compute_wave_decision_consistency,
    dispatch_exact_pmf,
    evaluate_true_pmf_objective_cents,
    expected_shortage_from_pmf,
    paired_block_bootstrap_ci,
    solve_exact_pmf_wave,
    verify_exact_pmf_vs_saa_equivalence,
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
    assert body["version"] == SCHEMA_VERSION == "2.4.0"
    assert body["experiment_version"] == EXPERIMENT_VERSION == "v2.4"
    assert body["load_source"] == "frozen_docs_audit"
    assert len(body["data_digest"]) == 64
    assert body["scope"]["num_mc_seeds"] == 30
    assert len(body["saa_convergence"]) == 6
    assert len(body["walk_forward_forecasts"]["test_split"]["7"]) == len(FORECAST_METHODS)
    assert "7" in body["demand_drift"] and "15" in body["demand_drift"]

    # P0 equivalence, expanded convergence, common-sample audit, calendar bootstrap & val/exploratory
    eq = body["exact_pmf_equivalence_audit"]
    assert eq["equivalence_verified"] is True
    assert eq["random_instances_tested"] >= 1000
    assert eq["exhaustive_instances_tested"] >= 24
    assert eq["tie_boundary_instances_tested"] >= 50
    assert eq["cent_rounding_error_report"]["theoretical_bound_cents"] == 0.5
    assert eq["cent_rounding_error_report"]["max_abs_cents"] <= 0.5

    csa = body["common_sample_audit"]
    assert csa["total_interior_days"] == 147
    assert csa["common_paired_days"] == 129
    assert csa["all_policies_verified_zero_silent_skips"] is True
    for row in body["walk_forward_operational"]:
        assert row["evaluated_days"] == 129
        assert row["expected_common_days"] == 129
        assert row["skipped_common_days"] == 0
        assert row["total_test_days"] == 147

    for conv_row in body["saa_convergence"]:
        assert conv_row["valid_paired_seeds"] == 30
        assert conv_row["failed_common_seed_events"] == 0
        assert "wave1_per_order_agreement_pct" in conv_row
        assert "wave1_upgraded_jaccard_mean" in conv_row
        assert "wave1_market_alloc_l1_mean" in conv_row
        assert "wave1_per_market_abs_diff_mean" in conv_row
        assert "wave1_equal_obj_diff_plan_pct" in conv_row

    bbs = body["block_bootstrap_sensitivity"]
    assert bbs["block_lengths"] == [3, 5, 7, 10, 14]
    assert "exact_adaptive_val_selected_vs_static_p90" in bbs["contrasts"]

    vsr = body["validation_selected_results"]
    assert vsr["selected_forecaster"] == "expanding_window"
    assert vsr["selected_lambda_usd"] == 2500.0
    assert vsr["test_performance"]["block_ci_vs_static_p90"]["total_diff_usd"] == pytest.approx(1954.78)

    etr = body["exploratory_test_results"]
    assert etr["disclosure_label"] == "exploratory_not_val_selected"
    assert etr["exploratory_forecaster"] == "rolling_90d"
    assert etr["exploratory_lambda_usd"] == 600.0


def test_provenance_data_digest_and_artifact_loading(tmp_path, monkeypatch, public):
    d1 = compute_data_digest()
    d2 = compute_data_digest()
    assert d1 == d2
    assert d1["algorithm"] == "sha256"
    assert len(d1["digest"]) == 64
    assert d1["short_digest"] == d1["digest"][:12]
    assert {f["name"] for f in d1["files"]} == {
        "train.csv",
        "val.csv",
        "test.csv",
        "data_prep_report.json",
    }

    # Custom directory with subset of files and no data_prep_report.json
    sub_dir = tmp_path / "subset_processed"
    sub_dir.mkdir()
    (sub_dir / "train.csv").write_text("order_id\n1\n", encoding="utf-8")
    d_sub = compute_data_digest(sub_dir)
    assert len(d_sub["digest"]) == 64
    assert [f["name"] for f in d_sub["files"]] == ["train.csv"]

    empty_dir = tmp_path / "empty_processed"
    empty_dir.mkdir()
    d_empty = compute_data_digest(empty_dir)
    assert len(d_empty["digest"]) == 64
    assert d_empty["files"] == []

    meta = build_experiment_metadata(artifact_role="frozen_docs_audit")
    assert meta["experiment_version"] == "v2.4"
    assert meta["version"] == "2.4.0"
    assert meta["load_source"] == "frozen_docs_audit"

    # Frozen loading does not mutate on-disk file
    frozen_bytes_before = (ROOT_DIR / "docs/audit/validation.json").read_bytes()
    frozen_loaded = load_audit_artifact("validation.json", source="frozen")
    assert frozen_loaded["load_source"] == "frozen_docs_audit"
    assert (ROOT_DIR / "docs/audit/validation.json").read_bytes() == frozen_bytes_before

    # Rebuilt source resolution & FileNotFoundError when missing
    rebuilt_dir = tmp_path / "rebuilt_artifacts"
    rebuilt_dir.mkdir()
    monkeypatch.setattr(settings, "artifacts_dir", str(rebuilt_dir))
    with pytest.raises(FileNotFoundError):
        load_audit_artifact("validation.json", source="rebuilt")

    # Auto falls back to frozen when rebuilt is absent
    auto_fallback = load_audit_artifact("validation.json", source="auto")
    assert auto_fallback["load_source"] == "frozen_docs_audit"

    # Auto picks rebuilt when overridden ARTIFACTS_DIR has the file
    (rebuilt_dir / "validation.json").write_text(
        json.dumps({"version": "2.4.0", "marker": "rebuilt"}), encoding="utf-8"
    )
    auto_rebuilt = load_audit_artifact("validation.json", source="auto")
    assert auto_rebuilt["load_source"] == "rebuilt_artifacts_dir"
    assert auto_rebuilt["marker"] == "rebuilt"

    with pytest.raises(ValueError):
        load_audit_artifact("validation.json", source="invalid")  # type: ignore[arg-type]


def test_exact_pmf_vs_saa_equivalence_audit():
    audit = verify_exact_pmf_vs_saa_equivalence(
        n_random_instances=1000,
        n_exhaustive_instances=24,
        n_tie_boundary_instances=60,
        seed=2026,
    )
    assert audit["equivalence_verified"] is True
    assert audit["random_instances_tested"] == 1000
    assert audit["exhaustive_instances_tested"] == 24
    assert audit["tie_boundary_instances_tested"] == 60
    assert audit["saa_vs_bruteforce_max_float_gap_cents"] == 0.0
    assert audit["exact_pmf_vs_bruteforce_int_max_gap_cents"] == 0.0
    assert audit["exact_pmf_vs_saa_max_float_gap_cents"] <= 1.0
    assert audit["cent_rounding_error_report"]["max_abs_cents"] <= 0.5


def test_wave_decision_consistency_and_zero_silent_skip_audit():
    current = {"O1": "Standard Class", "O2": "Standard Class", "O3": "Second Class"}
    markets = {"O1": "Europe", "O2": "Pacific Asia", "O3": "Europe"}
    ref = {"O1": "Same Day", "O2": "Standard Class", "O3": "Second Class"}
    saa_same = dict(ref)
    saa_tie_diff = {"O1": "Standard Class", "O2": "Same Day", "O3": "Second Class"}

    c_eq = compute_wave_decision_consistency(
        saa_same, ref, current, markets, 500.0, 500.0
    )
    assert c_eq["rem_sd_match"] is True
    assert c_eq["per_order_agreement"] == 1.0
    assert c_eq["upgraded_set_jaccard"] == 1.0
    assert c_eq["market_l1_diff"] == 0
    assert c_eq["equal_obj_different_plan"] is False

    c_diff = compute_wave_decision_consistency(
        saa_tie_diff, ref, current, markets, 500.0, 500.0
    )
    assert c_diff["rem_sd_match"] is True
    assert c_diff["per_order_agreement"] == pytest.approx(1.0 / 3.0)
    assert c_diff["upgraded_set_jaccard"] == 0.0
    assert c_diff["market_l1_diff"] == 2
    assert c_diff["per_market_abs_delta"] == {"Europe": 1, "Pacific Asia": 1}
    assert c_diff["equal_obj_different_plan"] is True

    # Zero-silent-skip audit passes when complete and raises RuntimeError on missing common day
    interior = ["2017-09-06", "2017-09-07", "2017-09-08"]
    common = ["2017-09-06", "2017-09-08"]
    good_map = {
        "p1": {
            "2017-09-06": {"complete": True, "loss_cents": 100},
            "2017-09-07": {"complete": False, "loss_cents": None},
            "2017-09-08": {"complete": True, "loss_cents": 200},
        }
    }
    res = audit_common_sample_coverage(good_map, interior, common)
    assert res["all_policies_verified_zero_silent_skips"] is True
    assert res["policy_coverage"]["p1"]["skipped_common_days"] == 0

    bad_map = {
        "p1": {
            "2017-09-06": {"complete": True, "loss_cents": 100},
            "2017-09-07": {"complete": True, "loss_cents": 150},
            "2017-09-08": {"complete": False, "loss_cents": None},
        }
    }
    with pytest.raises(RuntimeError, match="Common-sample violation"):
        audit_common_sample_coverage(bad_map, interior, common)


def test_calendar_block_bootstrap_preserves_gaps_and_ratio_normalizes():
    # 14-day calendar with 3-day gap (days 6, 7, 8 excluded)
    cal = [f"2017-09-{d:02d}" for d in range(6, 20)]
    excluded = {"2017-09-11", "2017-09-12", "2017-09-13"}
    constant_deltas = {d: 100 for d in cal if d not in excluded}  # 11 valid days * $1.00 = $11.00

    ci_const = calendar_block_bootstrap_ci(constant_deltas, cal, block_size=5, n_boot=200, seed=42)
    assert ci_const["calendar_span_days"] == 14
    assert ci_const["evaluated_common_days"] == 11
    # Ratio normalization keeps constant per-day delta exact across varying gap-day counts
    assert ci_const["total_diff_usd"] == 11.0
    assert ci_const["ci95_low_usd"] == 11.0
    assert ci_const["ci95_high_usd"] == 11.0
    assert ci_const["mean_valid_days_per_boot"] < 14.0

    varying = {
        d: (500 if i < 5 else -100) for i, d in enumerate(d for d in cal if d not in excluded)
    }
    ci1 = calendar_block_bootstrap_ci(varying, cal, block_size=4, n_boot=500, seed=7)
    ci2 = calendar_block_bootstrap_ci(varying, cal, block_size=4, n_boot=500, seed=7)
    assert ci1 == ci2
    assert ci1["ci95_width_usd"] == round(ci1["ci95_high_usd"] - ci1["ci95_low_usd"], 2)

