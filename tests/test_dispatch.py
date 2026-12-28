import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.api.main import app
from src.config import settings
from src.reasoning.dispatch import SLA, Policy, compare, dispatch, inputs, matrix, policy


@pytest.fixture
def public():
    if (
        json.loads((settings.artifacts_path / "data_prep_report.json").read_text())["data_source"]
        != "kaggle_dataco_real_csv"
    ):
        pytest.skip("Requires public DataCo")
    return inputs()


@pytest.mark.parametrize(
    "name,value",
    [
        ("currency", "CNY"),
        ("budget_cents", -1),
        ("budget_cents", 0.3),
        ("penalty_bps", 10001),
        ("client_name", "invalid"),
        ("source", "verified"),
    ],
)
def test_policy_rejects_invalid(name, value):
    data = policy().model_dump()
    data[name] = value
    with pytest.raises(ValidationError):
        Policy.model_validate(data)


def test_local_policy(tmp_path):
    p = tmp_path / "rates.json"
    cfg = policy()
    p.write_text(cfg.model_dump_json())
    with pytest.raises(ValueError):
        policy(p)
    cfg.source = "local_unverified"
    p.write_text(cfg.model_dump_json())
    assert policy(p) == cfg
    cfg.tiers["Same Day"].price_cents = 1
    p.write_text(cfg.model_dump_json())
    with pytest.raises(ValueError):
        policy(p)


@pytest.mark.parametrize("method", ["cp_sat", "bang_for_buck_greedy"])
def test_prefix_no_hindsight(public, method):
    rates, reserves, days = public
    rows = days["2017-10-24"]
    earlier = [r for r in rows if r["order_hour"] < 16]
    for guard in [None, reserves]:
        prefix = dispatch(earlier, rates, policy(), method, reserve=guard)
        full = dispatch(rows, rates, policy(), method, reserve=guard)
        assert prefix["waves"] == full["waves"][:2]
        for a, b in zip(full["waves"], full["waves"][1:], strict=False):
            assert a["budget_after"] == b["budget_before"]
            assert a["slots_after"] == b["slots_before"]
            for m, n in b["market_remaining"].items():
                assert n == 3 - a["market_used"].get(m, 0)


def test_fixed_deadline_and_close(public):
    rates, _, days = public
    row = {**days["2017-09-11"][0], "Shipping Mode": "First Class", SLA: 1, "order_hour": 7}
    entry = matrix([row], rates, policy())[0][0]
    assert entry["options"]["Same Day"]["calibrated_prob"] == rates["Same Day", False, 1][0]
    # Morning rates coincide. Use an eligible afternoon quote to distinguish deadlines.
    late = policy()
    late.tiers["Same Day"].cutoff = 15
    pm = matrix([{**row, "order_hour": 13}], rates, late)[0][0]
    assert pm["options"]["Same Day"]["calibrated_prob"] == rates["Same Day", True, 1][0]
    assert rates["Same Day", True, 1] != rates["Same Day", True, 0]
    row["order_hour"] = 8
    assert "Same Day" not in matrix([row], rates, policy())[0][0]["options"]


def test_reservation_tradeoff(public):
    r = compare("2017-10-24", policy())
    assert r["cp"]["loss_cents"] is None
    assert not r["cp"]["waves"][-1]["decisions"]
    assert r["greedy"]["complete"] and r["protected"]["complete"]
    assert r["oracle"]["loss_cents"] <= r["protected"]["loss_cents"]
    assert not compare("2018-01-28", policy())["protected"]["complete"]


def test_api_day(public):
    client = TestClient(app)
    assert client.get("/api/dispatch/invalid").status_code == 422
    assert client.get("/api/dispatch/2017-09-11?slots=-1").status_code == 422
    r = client.get("/api/dispatch/2017-09-11?budget=0").json()
    assert r["cp"]["committed_cents"] == 0
    assert r["cp"]["complete"]
