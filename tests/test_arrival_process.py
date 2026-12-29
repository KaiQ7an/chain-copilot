import json

import numpy as np
import pytest

from src.reasoning.arrival_process import (
    PROFILES,
    DeterministicStreaming,
    NegativeBinomial,
    NonHomogeneousPoissonProcess,
    deterministic_streaming,
    legacy_benchmark,
)
from src.reasoning.experiment_registry import Experiment, save_registry
from src.reasoning.remediation import _apply_demand_multiplier


def test_explicit_legacy_only():
    orders = [{"order_id": str(h), "order_hour": h} for h in (8, 9, 10, 15)]
    before = legacy_benchmark(orders[:3], 1.56)
    assert before != legacy_benchmark(orders, 1.56)[:-1]
    assert _apply_demand_multiplier(orders, 1.56) == deterministic_streaming(orders, 1.56)
    assert deterministic_streaming(orders, 1.56)[:-1] == deterministic_streaming(orders[:3], 1.56)


@pytest.mark.parametrize("profile", PROFILES.values())
def test_independent_streams(profile):
    orders = [{"order_id": str(i), "order_hour": i // 10} for i in range(240)]

    def run(seed, rows):
        return DeterministicStreaming(seed).generate(rows, 1.56, profile=profile)

    full = run(1, orders)
    assert full == run(1, orders) != run(2, orders)
    assert run(1, orders[:120]) == [o for o in full if o["order_hour"] < 12]
    assert profile.parameter_source == "simulated_assumption"
    for model in (NegativeBinomial, NonHomogeneousPoissonProcess):
        series = model(42).generate(profile, 240)
        assert series == model(42).generate(profile, 240)
        assert series[:17] == model(42).generate(profile, 17)
        assert series != model(43).generate(profile, 240)


def test_overdispersion_at_fixed_hour():
    weekday = PROFILES["weekday"]
    nhpp, nb = [
        np.array(model(1).generate(weekday, 24000))[::24]
        for model in (NonHomogeneousPoissonProcess, NegativeBinomial)
    ]
    assert abs(nhpp.mean() - 3) < 0.3 and abs(nb.mean() - 3) < 0.3
    assert nb.var() > 1.7 * nhpp.var()


def test_registry(tmp_path):
    entry = Experiment(
        "id",
        "commit",
        "digest",
        [],
        [],
        [],
        1,
        "solver",
        {"OK": 1},
        1,
        0,
        None,
        {"parameter_source": "simulated_assumption"},
    )
    path = tmp_path / "audit.json"
    save_registry(path, [entry], {})
    assert json.loads(path.read_text())["experiments"] == [vars(entry)]
    with pytest.raises(ValueError):
        save_registry(path, [entry, entry], {})
