"""Raw-prefix and resource checks for the sequential simulator."""

from collections import Counter
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from src.reasoning import forecast_ablation as fa
from src.reasoning.arrival_process import business_assumptions, deterministic_streaming

GROUPS = ("normal_allocation", "remediation_actions", "unresolved_orders")
SCENARIOS = tuple(fa.cv.STRESS_SCENARIOS)


def verify_selection(root: Path, raw: Path):
    """Repeat real training and validation with only the test file replaced."""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for split in ("train.csv", "val.csv", "test.csv"):
            copyfile(root / split, folder / split)
        first = fa.iso.lock_policy(folder, raw)
        (folder / "test.csv").write_text("corrupted future data\n")
        second = fa.iso.lock_policy(folder, raw)
        for field in ("rates", "ensemble", "validation"):
            assert first[field] == second[field], field
        for key in ("alpha", "optimal_buffers"):
            assert first["selected"][key] == second["selected"][key]
        return first


def check_resources(result):
    fa.check_day_result(result)
    caps = result["carrier_capacity"]
    normal = result["normal_allocation"]
    for mode, limit in caps["effective_slot_caps"].items():
        group = [o for o in normal if o["shipping_mode"] == mode]
        assert limit - len(group) == caps["remaining_slots"][mode]
        remaining = caps["effective_cbm_caps"][mode] - sum(o["cbm"] for o in group)
        assert abs(remaining - caps["remaining_cbm"][mode]) < 1e-6
    spent = sum(o["extra_cost_usd"] for o in result["remediation_actions"])
    assert abs(spent - caps["budget_used_usd"]) < 1e-6
    assert spent <= caps["remediation_pools"]["daily_remediation_budget_usd"] + 1e-6


def audit_day(day, orders, scenario, seed=2028):
    """Exercise the active shock (day index zero), including actual cancellation."""
    if not __debug__:
        raise RuntimeError("Temporal audit requires Python assertions")
    kwargs = fa.cv._day_shock_kwargs(scenario, 0)
    multiplier = kwargs.pop("demand_multiplier", 1.0)

    def replay(rows):
        stream = deterministic_streaming(rows, multiplier, seed=seed)
        result = fa.solve_day_remediation_online(
            day, stream, arrival_mode="online_sequential", **kwargs
        )
        check_resources(result)
        groups = {key: result[key] for key in GROUPS}
        assert Counter(o["order_id"] for o in stream) == Counter(
            o["order_id"] for group in groups.values() for o in group
        )
        return stream, groups

    def through(run, hour):
        stream, groups = run
        return (
            [o for o in stream if o["order_hour"] <= hour],
            {k: [o for o in v if o["order_hour"] <= hour] for k, v in groups.items()},
        )

    morning = [o for o in orders if o["order_hour"] < 12]
    assert morning and len(morning) < len(orders)
    full = replay(orders)
    early = through(full, 11)
    assert replay(morning) == early
    assert replay(orders) == full
    for key in ("selling_rate", "customer_priority"):
        changed = []
        for o in orders:
            value = (
                o["selling_rate"] * 10
                if key == "selling_rate"
                else ("P1_VIP" if o[key] != "P1_VIP" else "P3_STANDARD")
            )
            changed.append({**o, key: value} if o["order_hour"] >= 12 else o)
        assert through(replay(changed), 11) == early
    hours = sorted({o["order_hour"] for o in orders})
    for hour in hours:
        prefix = replay([o for o in orders if o["order_hour"] <= hour])
        assert prefix == through(full, hour)
        assert all(o["order_hour"] <= hour for group in prefix[1].values() for o in group)
    return {
        "hours_checked": len(hours),
        "orders": len(full[0]),
        "business_assumptions": business_assumptions,
        "checks": dict.fromkeys(
            (
                "delete_future",
                "future_price",
                "future_priority",
                "seed_repeatability",
                "arrival_boundary",
                "immutable_and_conserved",
            ),
            True,
        ),
    }
