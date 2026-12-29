"""Raw-arrival truncation must commute with generating the stress stream."""

import pytest

from src.reasoning import cvar_stress, forecast_ablation, remediation
from src.reasoning.remediation import _apply_demand_multiplier as scale


def test_afternoon_order_cannot_change_morning_clones():
    orders = [{"order_id": f"{h:02d}", "order_hour": h} for h in (8, 9, 10, 15)]
    morning = scale(orders[:3], 1.56)
    assert [o["order_id"] for o in morning] == [
        "08",
        "08-SURGE1-000",
        "09",
        "10",
        "10-SURGE1-002",
    ]
    assert morning == [o for o in scale(orders, 1.56) if o["order_hour"] < 12]


@pytest.mark.parametrize("multiplier", [0.01, 0.5, 0.99, 1, 1.01, 1.5, 1.56, 1.65, 2, 2.2, 3.75])
def test_every_prefix_matches_full_stream(multiplier):
    # Reverse IDs within each hour to distinguish arrival order from lexical order.
    orders = [
        {"order_id": str(100 - i), "order_hour": i // 5, "source": i, "cbm": 0.5 + i}
        for i in range(97)
    ]
    full = scale(orders, multiplier)
    assert full == scale(iter(orders), multiplier)
    assert len({o["order_id"] for o in full}) == len(full)
    for k in range(len(orders) + 1):
        prefix = scale(orders[:k], multiplier)
        assert prefix == [o for o in full if o["source"] < k]
        assert prefix == full[: len(prefix)]
        assert len(prefix) == (max(1, round(k * multiplier)) if k else 0)


def test_large_stream_consumed_in_arrival_order():
    # Reuse a single mutable input buffer. Reading ahead would overwrite the source.
    def arrivals(n):
        row = {}
        for i in range(n):
            row.update(order_id=str(i), order_hour=i // 500, source=i)
            yield row

    full = scale(arrivals(10_000), 2.2)
    assert len(full) == 22_000
    assert {o["source"] for o in full} == set(range(10_000))
    for k in (1, 499, 500, 4097, 9999):
        assert scale(arrivals(k), 2.2) == [o for o in full if o["source"] < k]


@pytest.mark.parametrize("invalid", [0, -1, float("nan"), float("inf")])
def test_invalid_multiplier(invalid):
    with pytest.raises(ValueError):
        scale([], invalid)


@pytest.mark.parametrize("scenario", [*cvar_stress.STRESS_SCENARIOS, "combined"])
def test_online_decisions_after_truncating_raw_orders(scenario):
    day = "2020-01-10"
    mode = "Standard Class"
    orders = [
        remediation.enrich_order(
            {
                "order_id": f"ID{i:03d}",
                "order_date": f"{day} {h:02d}:00:00",
                "order_hour": h,
                remediation.MODE: mode,
                remediation.SLA: 4,
                "Category Name": "Books",
                "Market": "Europe",
                "Order Region": "Western Europe",
                "Sales": 300 + i,
            },
            {(mode, h >= 12, 4): (0.85 if i % 2 else 0.3, 100)},
        )
        for i, h in enumerate([8, 9, 10, 15] + [16] * 36 + [19] * 20)
    ]
    if scenario == "combined":
        kwargs = {}
        for name in ("demand_surge", "slot_reduction", "freight_rate_spike"):
            kwargs.update(cvar_stress._day_shock_kwargs(name, 0))
    else:
        kwargs = cvar_stress._day_shock_kwargs(scenario, 1 if scenario == "demand_surge" else 0)

    def solve(stream):
        return forecast_ablation.solve_day_remediation_online(
            day, stream, arrival_mode="online_sequential", **kwargs
        )

    full = solve(orders)
    for hour in (8, 9, 10, 15, 16):
        prefix = solve([o for o in orders if o["order_hour"] <= hour])
        for group in ("normal_allocation", "remediation_actions", "unresolved_orders"):
            assert prefix[group] == [o for o in full[group] if o["order_hour"] <= hour]
