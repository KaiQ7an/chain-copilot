"""Parameter propagation, isolation and comparison regressions."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from src.reasoning import cvar_isolation as iso
from src.reasoning import cvar_stress as cs
from src.reasoning import remediation as rem
from src.reasoning.sensitivity import PRESETS, comparisons, parameters


def test_presets_and_exception_restore():
    before = deepcopy(rem.DEFAULT_REMEDIATION_POOLS)
    slots = dict(rem.PRIMARY_SLOT_CAPS)
    penalty = rem._compute_sop03_sla_penalty
    with pytest.raises(RuntimeError), parameters("budget", 0.5):
        assert rem.DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"] == 600
        raise RuntimeError("abort")
    assert rem.DEFAULT_REMEDIATION_POOLS == before
    assert rem.PRIMARY_SLOT_CAPS == slots
    assert rem._compute_sop03_sla_penalty is penalty
    assert len(PRESETS) == 6


def test_capacity_and_sla_mapping():
    before = deepcopy(rem.DEFAULT_REMEDIATION_POOLS)
    penalty = rem._compute_sop03_sla_penalty(400, "P3_STANDARD", 7)
    with parameters("capacity", 0.5):
        assert rem.DEFAULT_REMEDIATION_POOLS["air_conversion_kg_cap"] == 1750
        assert cs.DEFAULT_REMEDIATION_POOLS["daily_remediation_budget_usd"] == 1200
    with parameters("delay_penalty", 1.5):
        assert rem._compute_sop03_sla_penalty(400, "P3_STANDARD", 7) == penalty * 1.5
        assert cs._compute_sop03_sla_penalty(400, "P3_STANDARD", 7) == penalty * 1.5
    assert rem.DEFAULT_REMEDIATION_POOLS == before


def test_rate_stacking_and_prediction_clipping(monkeypatch):
    calls = []
    monkeypatch.setattr(cs, "solve_day_remediation", lambda *a, **kw: calls.append((a, kw)))
    orders = [{"base_delay_risk": 0.97}]
    with parameters("prediction_error", 0.10):
        cs.solve_day_remediation("day", orders)
    assert calls[-1][0][1][0]["base_delay_risk"] == 1
    assert orders[0]["base_delay_risk"] == 0.97
    with parameters("temporary_procurement", 1.5):
        cs.solve_day_remediation("day", orders, rate_multipliers={"C": 2.5, "F": 1.75})
    assert calls[-1][1]["rate_multipliers"] == {"C": 3.75, "F": 2.625}


def test_ensemble_rate_mapping_and_restore(monkeypatch):
    def build(*args, **kwargs):
        return [{"spot_rate_multiplier": 2.5, "air_rate_multiplier": 1.75}]

    monkeypatch.setattr(iso, "build_scenarios_from_panel", build)
    with parameters("temporary_procurement", 0.5):
        assert iso.build_scenarios_from_panel()[0]["spot_rate_multiplier"] == 1.25
    assert iso.build_scenarios_from_panel is build


def test_comparison_signs():
    a = {
        "mean_total_cost_usd": 110,
        "cvar95_total_cost_usd": 200,
        "unfulfilled_order_ratio": 0.1,
        "net_gross_margin_pct": 5,
    }
    b = {**a, "mean_total_cost_usd": 100, "unfulfilled_order_ratio": 0.2}
    assert comparisons(a, b) == {
        "mean_cost_delta_usd": 10,
        "cvar95_delta_usd": 0,
        "fulfillment_delta_pp": 10,
        "gross_margin_delta_pp": 0,
    }


def test_all_bookings_locked_before_test_read(monkeypatch, tmp_path):
    from src.reasoning.sensitivity import run_sensitivity

    calls = []
    candidate = {"optimal_buffers": {}, "alpha": 0}

    def lock(*args):
        calls.append("lock")
        return {"selected": candidate, "candidates": [candidate] * 3, "validation": []}

    def read(*args):
        assert args[1] == "test"
        assert len(calls) == 19
        raise RuntimeError("first test read after baseline plus 18 settings")

    monkeypatch.setattr(iso, "lock_policy", lock)
    monkeypatch.setattr(iso, "read_split", read)
    with pytest.raises(RuntimeError, match="first test read"):
        run_sensitivity(tmp_path, tmp_path / "raw.csv")


def test_recorded_audit_reconciles_accounting():
    path = Path(__file__).parents[1] / "docs/audit/sensitivity_95a77d0.json"
    if not path.exists():
        pytest.skip("full public-data audit has not been generated")
    report = json.loads(path.read_text())
    assert len(report["results"]) == 18
    for row in report["results"]:
        assert len(row["scenarios"]) == 5
        for cells in row["scenarios"].values():
            revenues = {cell["total_selling_revenue_usd"] for cell in cells.values()}
            assert len(revenues) == 1
            for cell in cells.values():
                assert cell["days_evaluated"] == 147
                assert cell["skipped_days"] == 0
                costs = sum(
                    cell[key]
                    for key in (
                        "total_buying_cost_usd",
                        "total_remediation_cost_usd",
                        "total_sla_penalty_usd",
                        "total_unresolved_penalty_usd",
                        "total_reservation_cost_usd",
                    )
                )
                assert costs == pytest.approx(cell["total_cost_horizon_usd"], abs=0.03)
                assert cell["net_gross_profit_usd"] == pytest.approx(
                    cell["total_selling_revenue_usd"] - costs, abs=0.03
                )
                assert cell["cvar95_total_cost_usd"] >= cell["p95_total_cost_usd"]
