"""Isolation regression, using only existing public data when explicitly provided."""
import os
import shutil
from pathlib import Path

import pandas as pd
import pytest

from eval.policy_ablation import lock_ablation
from src.reasoning import cvar_ablation_support as cvar
from src.reasoning import isolation_ablation_support as audit


def test_panels_reject_day_and_order_overlap():
    left = pd.DataFrame({"day": ["2020-01-01"], "order_id": ["a"], "Order Id": [1]})
    for right in (
        pd.DataFrame({"day": ["2020-01-01"], "order_id": ["b"], "Order Id": [2]}),
        pd.DataFrame({"day": ["2020-01-02"], "order_id": ["a"], "Order Id": [2]}),
        pd.DataFrame({"day": ["2020-01-02"], "order_id": ["b"], "Order Id": [1]}),
    ):
        with pytest.raises(ValueError, match="disjoint"):
            audit.check_separation(left, right)


def test_stress_streams_reproducible_and_independent():
    days = [f"2020-01-{day:02}" for day in range(1, 20)]
    assert audit.stress_draws(days, 2028) == audit.stress_draws(days[::-1], 2028)
    assert audit.stress_draws(days, 2028) != audit.stress_draws(days, 2027)


def test_explicit_ensemble_never_calls_legacy_loader(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Legacy test loader reached")
    monkeypatch.setattr(cvar, "_build_scenario_ensemble_cached", forbidden)
    with pytest.raises(ValueError, match="Empty scenario"):
        cvar.optimize_cvar_buffers(scenario_ensemble=[])


def test_test_file_perturbation_cannot_change_bookings_or_selection(tmp_path, monkeypatch):
    source = os.environ.get("CVAR_PUBLIC_PROCESSED")
    raw = os.environ.get("CVAR_PUBLIC_RAW")
    if not source or not raw:
        pytest.skip("Set CVAR_PUBLIC_PROCESSED and CVAR_PUBLIC_RAW to existing public DataCo files")
    for name in ("train", "val", "test"):
        shutil.copyfile(Path(source) / f"{name}.csv", tmp_path / f"{name}.csv")
    original_read = audit.pd.read_csv

    def guarded_read(path, *args, **kwargs):
        assert Path(path).name != "test.csv", "Test read before policy lock"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(audit.pd, "read_csv", guarded_read)
    first, first_forecast, first_opt = lock_ablation(tmp_path, Path(raw))
    # Destroy test rows, timestamps, demand and financial fields together. The
    # second lock must still run and reproduce every candidate reservation.
    (tmp_path / "test.csv").write_text("invalid test timestamps,changed demand and prices\n")
    second, second_forecast, second_opt = lock_ablation(tmp_path, Path(raw))
    assert first_forecast == second_forecast
    assert first_opt["optimal_buffers"] == second_opt["optimal_buffers"]
    assert first_opt["objective_value_usd"] == second_opt["objective_value_usd"]
    assert first["ensemble"] == second["ensemble"]
    assert first["rates"] == second["rates"]
    for left, right in zip(first["candidates"], second["candidates"], strict=True):
        assert left["optimal_buffers"] == right["optimal_buffers"]
        assert left["objective_value_usd"] == right["objective_value_usd"]
    assert first["validation"] == second["validation"]
    assert first["selected"]["alpha"] == second["selected"]["alpha"]
    assert first["selected"]["optimal_buffers"] == second["selected"]["optimal_buffers"]
