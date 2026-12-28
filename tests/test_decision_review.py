import json
from itertools import product
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eval.decision_audit import verify
from src.api.main import app
from src.config import settings
from src.reasoning import optimizer as opt


def first(i=0, hour=14):
    return {
        **opt.load_batch_orders(1)[0],
        "order_id": str(i),
        "Shipping Mode": "First Class",
        "Days for shipment (scheduled)": 1,
        "order_hour": hour,
        "Sales": 1.0,
    }


def test_top30_archived_scenarios():
    if (
        json.loads((settings.artifacts_path / "data_prep_report.json").read_text())["data_source"]
        != "kaggle_dataco_real_csv"
    ):
        pytest.skip("DataCo only")
    old = json.loads(Path("docs/audit/legacy.json").read_text())
    for expected in old["scenarios"]:
        r = opt.solve_batch_optimization(penalty_multiplier=expected["penalty_multiplier"])
        verify(r)
        assert r["status"] == "OPTIMAL" and r["combinatorial_gain_vs_strong_greedy_usd"] == 0
        assert r["cp_sat"]["expected_savings_usd"] == expected["cp_sat_savings_usd"]
        assert r["constraints"]["cutoff_blocked_candidates"] == 8
        assert r["cp_sat"]["total_upgrade_cost_usd"] == expected["plan"]["total_upgrade_cost_usd"]
        assert {a["order_id"]: a["options"] for a in r["allocations"]} == {
            a["id"]: a["options"] for a in expected["decisions"]
        }


@pytest.mark.parametrize(
    "hour,budget,hub,status",
    [
        (14, 24, 1, "OPTIMAL"),
        (15, 24, 1, "INFEASIBLE"),
        (14, 23.99, 1, "INFEASIBLE"),
        (14, 24, 0, "INFEASIBLE"),
    ],
)
def test_mandatory_move(hour, budget, hub, status):
    r = opt.solve_batch_optimization(
        orders=[first(hour=hour)],
        capacity_overrides={"First Class": 0},
        total_budget=budget,
        market_express_cap=hub,
    )
    assert r["status"] == status and not r["baseline"]["feasible"]
    assert not r["bang_for_buck_greedy"]["feasible"]
    assert r["combinatorial_gain_vs_strong_greedy_usd"] is None
    if status == "OPTIMAL":
        assert (
            r["cp_sat"]["total_upgrade_cost_usd"] == 24 and r["cp_sat"]["expected_savings_usd"] < 0
        )
        verify(r)


def test_unknown_is_not_infeasibility(monkeypatch):
    monkeypatch.setattr(opt.cp_model.CpSolver, "Solve", lambda *args: opt.cp_model.UNKNOWN)
    r = opt.solve_batch_optimization(orders=[first()])
    assert r["status"] == r["solver_metadata"]["cp_sat_status"] == "UNKNOWN"
    assert r["cp_sat"] is None and r["combinatorial_gain_vs_strong_greedy_usd"] is None


def test_small_oracle():
    orders = opt.load_batch_orders(6, "mixed_tier_high_risk")
    r = opt.solve_batch_optimization(orders=orders, total_budget=52, market_express_cap=1)
    verify(r)
    rows = r["allocations"]

    def valid(costs):
        hubs = [a["market"] for a, x in zip(rows, costs, strict=True) if x["is_upgrade"]]
        return len(set(hubs)) == len(hubs) and sum(x["upgrade_cost_cents"] for x in costs) <= 5200

    choices = product(*(a["options"].values() for a in rows))
    assert (
        r["cp_sat"]["total_expected_loss_usd"]
        == min(sum(x["expected_loss_cents"] for x in plan) for plan in choices if valid(plan)) / 100
    )


def test_reject_mismatch_duplicate_and_missing_items():
    client = TestClient(app)
    one = first()
    for rows in [
        [one, one],
        [{**one, "Days for shipment (scheduled)": 4}],
        [{**one, "order_hour": 25}],
        [],
    ]:
        assert client.post("/api/optimize/batch", json={"custom_orders": rows}).status_code == 422
    res = client.post(
        "/api/orders/upload", json={"csv_text": "order_id,Shipping Mode,Sales\na,First Class,500"}
    )
    assert res.status_code == 200 and res.json()["items"][0]["item_count"] == 1
    assert "Late_delivery_risk" not in res.json()["items"][0]


def test_target_invariance():
    row = first()
    scores = opt.get_predictor().predict_batch_calibrated(
        [
            row,
            {
                **row,
                "Late_delivery_risk": 1 - row["Late_delivery_risk"],
                "Days for shipping (real)": 999,
            },
        ]
    )
    assert scores[0] == scores[1]


def test_historical_waves():
    if (
        json.loads((settings.artifacts_path / "data_prep_report.json").read_text())["data_source"]
        != "kaggle_dataco_real_csv"
    ):
        pytest.skip("DataCo only")
    client = TestClient(app)
    for day, gain in [("2017-09-11", 47.86), ("2017-09-26", None)]:
        r = client.post("/api/optimize/batch", json={"replay_day": day}).json()
        assert sum(r["waves"]) == r["batch_size"] == 61
        assert r["combinatorial_gain_vs_strong_greedy_usd"] == gain
        if gain is None:
            assert r["status"] == "INFEASIBLE" and "17 booked" in r["conflict_diagnosis"][0]
        else:
            verify(r)


def test_sub_dollar_fee_is_not_inflated():
    catalog = opt.load_shipping_options()
    catalog[-1]["base_upgrade_cost_usd"] = catalog[-2]["base_upgrade_cost_usd"] + 0.25
    matrix, _ = opt._build_option_matrix([first()], catalog, 0.15)
    assert matrix[0]["options"]["Same Day"]["upgrade_cost_cents"] == 25
