from dataclasses import replace

import pytest

from src.optimization.bin_packing_3d import (
    ALGORITHMS,
    RULES,
    Cargo,
    Container,
    Placement,
    solve,
    validate_packing_plan,
)

BOX = Container((12, 10, 10), 100, 10, 10)


def place(name="a", pos=(0, 0, 0), size=(4, 4, 4), **kwargs):
    return Placement(Cargo(name, size, 5, **kwargs), pos, size)


@pytest.mark.parametrize("alg", ALGORITHMS)
def test_seed_and_upper_bound(alg):
    c = Container((8, 4, 4), 20, 4, 4)
    items = [Cargo(str(i), (4, 4, 4), 5) for i in range(3)]
    exact = solve(c, items, "CP-SAT")
    assert exact.status == "OPTIMAL" and exact.volume == exact.bound == 128 and exact.gap_pct == 0
    r = solve(c, items, alg, seed=42)
    assert r.placements == solve(c, items, alg, seed=42).placements
    assert 0 < r.volume <= exact.volume
    assert validate_packing_plan(c, r.placements).violations == dict.fromkeys(RULES, 0)


@pytest.mark.parametrize("alg", ALGORITHMS)
def test_mixed_stops_and_rotation(alg):
    c = Container((14, 8, 9), 20, 6, 8, 1)
    items = [Cargo(str(i), (4, 6, 3), 5, stop_index=i % 2 + 1, fragile=i == 0) for i in range(4)]
    r = solve(c, items, alg)
    assert r.volume > 0 and not any(r.audit.violations.values())
    assert r.audit.rehandling_moves == 0


@pytest.mark.parametrize(
    ("rule", "c", "plan"),
    [
        ("rotation", BOX, [replace(place(size=(2, 3, 4), upright_only=True), size=(4, 3, 2))]),
        ("fragile", BOX, [place(fragile=True), place("b", (0, 0, 4))]),
        ("weight", replace(BOX, max_weight_kg=4), [place()]),
        ("weight", BOX, [place(max_top_load_kg=4), place("b", (0, 0, 4))]),
        ("support", BOX, [place(), place("b", (2, 0, 4))]),
        ("support", BOX, [place(pos=(0, 0, 1))]),
        ("cog", replace(BOX, cog_limit_pct=(10, 50, 50)), [place()]),
        ("door", replace(BOX, door_width_mm=3), [place()]),
        ("door", replace(BOX, door_height_mm=3), [place()]),
        ("lifo", BOX, [place(stop_index=2), place("b", (4, 0, 0))]),
        ("clearance", replace(BOX, clearance_mm=1), [place(pos=(1, 1, 0)), place("b", (5, 1, 0))]),
        ("clearance", replace(BOX, clearance_mm=1), [place()]),
        ("clearance", BOX, [place(), place("b", (3, 0, 0))]),
        ("access", replace(BOX, door_width_mm=8), [place()]),
    ],
)
def test_violation(rule, c, plan):
    assert validate_packing_plan(c, plan).violations[rule] > 0


def test_cycle_without_overlap():
    # Tall post blocks upper beam; two support edges lead back to a foot
    # blocking the post. Low threshold isolates topology from area violations.
    plan = [
        place("post", (2, 0, 0), (1, 4, 3)),
        place("beam", (4, 0, 2), (1, 6, 1)),
        place("bridge", (0, 5, 1), (6, 1, 1)),
        place("foot", (0, 2, 0), (1, 4, 1)),
    ]
    v = validate_packing_plan(replace(BOX, min_support_pct=15), plan).violations
    assert v["access"] == sum(v.values()) == 1


def test_exact_support_threshold_and_transitive_load():
    plan = [place(max_top_load_kg=9), place("b", (1, 0, 4)), place("c", (1, 0, 8), (4, 4, 2))]
    v = validate_packing_plan(BOX, plan).violations
    assert v["weight"] == sum(v.values()) == 1
    assert validate_packing_plan(replace(BOX, min_support_pct=76), plan).violations["support"] == 1


def test_bridge_area_and_unload_order():
    plan = [place(), place("b", (4, 0, 0)), place("c", (0, 0, 4), (8, 4, 4))]
    r = validate_packing_plan(replace(BOX, min_support_pct=100), plan)
    assert not any(r.violations.values())
    assert r.unload_order == ("c", "a", "b")


def test_staged_blockers_count_once():
    plan = [place(stop_index=3), place("b", (4, 0, 0), stop_index=2), place("c", (8, 0, 0))]
    r = validate_packing_plan(BOX, plan)
    assert r.violations["lifo"] == 3 and r.rehandling_moves == 2


def test_exact_forced_stack():
    c = Container((4, 4, 8), 10, 4, 8)
    for limits in ({}, {"fragile": True}, {"max_top_load_kg": 4}):
        items = [Cargo(str(i), (4, 4, 4), 5, **limits) for i in range(2)]
        r = solve(c, items, "CP-SAT")
        assert r.status == "OPTIMAL" and len(r.placements) == (1 if limits else 2)


def test_timeout_and_duplicate():
    a = place().cargo
    r = solve(BOX, [a], "CP-SAT", time_limit_s=0)
    assert r.status == "TIME_LIMIT" and r.gap_pct is None
    with pytest.raises(ValueError):
        solve(BOX, [a, a])


def test_offset_load_reaches_base():
    box = Container((8, 4, 8), 100, 4, 8)
    items = [
        Cargo("C", (6, 4, 4), 5, upright_only=True, max_top_load_kg=10),
        Cargo("B", (8, 4, 2), 10, upright_only=True, max_top_load_kg=2),
        Cargo("A", (2, 4, 2), 2, upright_only=True, fragile=True, max_top_load_kg=0),
    ]
    plan = [Placement(a, p, a.size) for a, p in zip(items, [(0, 0, 0), (0, 0, 4), (6, 0, 6)])]
    for order in (plan, plan[::-1]):
        v = validate_packing_plan(box, order).violations
        assert v["weight"] == sum(v.values()) == 1
    for alg in ALGORITHMS:
        r = solve(box, items, alg)
        assert r.volume == 160 and not any(r.audit.violations.values())
        if alg == "CP-SAT":
            assert r.status == "OPTIMAL" and r.bound == 160
    items[0] = replace(items[0], max_top_load_kg=12)
    assert solve(box, items, "CP-SAT").volume == 176


def test_reconverging_load_paths_charge_each_source_once():
    box = Container((8, 4, 6), 20, 4, 6)
    plan = [
        place("base", size=(8, 4, 2), max_top_load_kg=15, upright_only=True),
        place("left", (0, 0, 2), (4, 4, 2), max_top_load_kg=5, upright_only=True),
        place("right", (4, 0, 2), (4, 4, 2), max_top_load_kg=5, upright_only=True),
        place("cap", (0, 0, 4), (8, 4, 2), fragile=True, upright_only=True),
    ]
    assert not any(validate_packing_plan(box, plan).violations.values())
    exact = solve(box, [p.cargo for p in plan], "CP-SAT")
    assert exact.volume == 192 and exact.status == "OPTIMAL"
    plan[0] = replace(plan[0], cargo=replace(plan[0].cargo, max_top_load_kg=14))
    assert validate_packing_plan(box, plan).violations["weight"] == 1
    assert solve(box, [p.cargo for p in plan], "CP-SAT").volume < 192


def test_lateral_sweep_gap():
    box = Container((7, 6, 4), 100, 6, 4, 1)
    front = place("front", (1, 1, 0), (2, 2, 2), stop_index=2)
    back = place("back", (4, 3, 0), (2, 2, 2))
    audit = validate_packing_plan(box, [front, back])
    assert audit.violations["clearance"] == 0
    assert audit.violations["lifo"] == audit.rehandling_moves == 1
    assert audit.unload_order == ("front", "back")
    assert not any(
        validate_packing_plan(replace(box, clearance_mm=0), [front, back]).violations.values()
    )
    # A six-mm interior door leaves no room for a side gap. The exact
    # solver must place stop 1 at the front, regardless of input order.
    exact = solve(box, [front.cargo, back.cargo], "CP-SAT")
    assert exact.volume == 16
    assert min(exact.placements, key=lambda p: p.pos[0]).cargo.stop_index == 1


@pytest.mark.parametrize("alg", ALGORITHMS)
def test_door_clearance(alg):
    box = Container((7, 6, 4), 100, 4, 2, 1)
    item = Cargo("wide", (2, 4, 2), 1, upright_only=True)
    assert validate_packing_plan(box, [Placement(item, (1, 1, 0), item.size)]).violations["door"]
    assert solve(box, [item], alg).volume == 0
    assert solve(replace(box, door_width_mm=6, door_height_mm=3), [item], alg).volume == 16


@pytest.mark.parametrize("bad", [True, 1.5, float("nan"), float("inf"), -1, "1"])
def test_integer_domain(bad):
    for factory in (
        lambda: replace(BOX, size=(bad, 2, 2)),
        lambda: replace(BOX, clearance_mm=bad),
        lambda: replace(BOX, cog_limit_pct=(0, 0, bad)),
        lambda: Cargo("a", (bad, 2, 2), 1),
        lambda: Cargo("a", (2, 2, 2), bad),
        lambda: replace(place(), pos=(bad, 0, 0)),
        lambda: replace(place(), size=(bad, 2, 2)),
        lambda: solve(BOX, [], seed=bad),
        lambda: solve(BOX, [], generations=bad),
    ):
        with pytest.raises(ValueError):
            factory()


@pytest.mark.parametrize("budget", [True, float("nan"), float("inf"), -1, "1"])
def test_invalid_time_limit(budget):
    with pytest.raises(ValueError):
        solve(BOX, [], time_limit_s=budget)


def test_dimensions_and_flags():
    with pytest.raises(ValueError):
        replace(BOX, size=(1, 2))
    with pytest.raises(ValueError):
        replace(place(), pos=(0, 0, 0, 0))
    with pytest.raises(ValueError):
        replace(place().cargo, fragile=1)
    with pytest.raises(ValueError):
        replace(place().cargo, max_top_load_kg=-1)


def test_intersecting_supports_count_union():
    plan = [
        place("a", size=(3, 4, 2)),
        place("b", (1, 0, 0), (3, 4, 2)),
        place("top", (0, 0, 2), (8, 4, 2)),
    ]
    v = validate_packing_plan(BOX, plan).violations
    assert v["support"] == v["clearance"] == 1


@pytest.mark.parametrize("alg", ALGORITHMS)
def test_zero_budget_is_reported(alg):
    r = solve(BOX, [place().cargo], alg, time_limit_s=0)
    assert r.budget_exhausted and r.volume == r.ga_evaluations == 0
