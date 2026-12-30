"""Single-container maximum packed volume, integer mm and kg, door at x=0.

Straight extraction through a centred aperture. Floor and load-bearing contacts
are exempt from handling gaps. Each support carries every reachable upper
box once, including offset loads and reconverging support paths. Stops start at one.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import pairwise, permutations
from math import isfinite, prod
from time import perf_counter

from ortools.sat.python import cp_model

Vec = tuple[int, int, int]
ALGORITHMS = ("FFD", "BFD", "EP", "GA", "CP-SAT")
RULES = ("rotation", "fragile", "weight", "support", "cog", "door", "lifo", "clearance", "access")


def _integer(value, minimum=0, maximum=2**31 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected integer in [{minimum}, {maximum}]")


def _vector(value, minimum=1, maximum=2**31 - 1):
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError("Expected three coordinates")
    for x in value:
        _integer(x, minimum, maximum)
    return tuple(value)


@dataclass(frozen=True)
class Container:
    size: Vec
    max_weight_kg: int
    door_width_mm: int
    door_height_mm: int
    clearance_mm: int = 0
    min_support_pct: int = 75
    cog_limit_pct: Vec = (50, 50, 50)

    def __post_init__(self):
        object.__setattr__(self, "size", _vector(self.size))
        object.__setattr__(self, "cog_limit_pct", _vector(self.cog_limit_pct, 0, 100))
        for value in (self.max_weight_kg, self.door_width_mm, self.door_height_mm):
            _integer(value, 1)
        _integer(self.clearance_mm)
        _integer(self.min_support_pct, 1, 100)


@dataclass(frozen=True)
class Cargo:
    id: str
    size: Vec
    weight_kg: int
    upright_only: bool = False
    fragile: bool = False
    max_top_load_kg: int = 1000000
    stop_index: int = 1

    def __post_init__(self):
        object.__setattr__(self, "size", _vector(self.size))
        _integer(self.weight_kg, 1)
        _integer(self.stop_index, 1)
        _integer(self.max_top_load_kg)
        if (
            not isinstance(self.id, str)
            or not self.id.strip()
            or type(self.fragile) is not bool
            or type(self.upright_only) is not bool
        ):
            raise ValueError("Invalid cargo")

    def orientations(self):
        l, w, h = self.size
        return tuple(
            dict.fromkeys(((l, w, h), (w, l, h)) if self.upright_only else permutations(self.size))
        )


@dataclass(frozen=True)
class Placement:
    cargo: Cargo
    pos: Vec
    size: Vec

    def __post_init__(self):
        if not isinstance(self.cargo, Cargo):
            raise TypeError("Expected Cargo")
        object.__setattr__(self, "pos", _vector(self.pos, 0))
        object.__setattr__(self, "size", _vector(self.size))

    @property
    def end(self):
        return tuple(a + b for a, b in zip(self.pos, self.size))


@dataclass(frozen=True)
class Audit:
    violations: dict[str, int]
    rehandling_moves: int
    unload_order: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    placements: tuple[Placement, ...]
    status: str
    elapsed_ms: float
    volume: int
    bound: int | None
    gap_pct: float | None
    audit: Audit
    budget_exhausted: bool
    ga_evaluations: int


def _walls(c):
    g = c.clearance_mm
    return (g, g, 0), tuple(d - g for d in c.size)


def _relations(a, b):
    return tuple(min(u, v) - max(x, y) for x, y, u, v in zip(a.pos, b.pos, a.end, b.end))


def _support_union(top, bases):
    """For intersecting (invalid) supports, count covered cells only once."""
    rectangles = [
        (
            max(top.pos[0], b.pos[0]),
            min(top.end[0], b.end[0]),
            max(top.pos[1], b.pos[1]),
            min(top.end[1], b.end[1]),
        )
        for b in bases
    ]
    xs = sorted({x for rect in rectangles for x in rect[:2]})
    total = 0
    for left, right in pairwise(xs):
        end = 0
        for lo, hi in sorted((y, v) for x, u, y, v in rectangles if x <= left < u):
            total += (right - left) * max(0, hi - max(end, lo))
            end = max(end, hi)
    return total


def validate_packing_plan(c: Container, plan: list[Placement] | tuple[Placement, ...]) -> Audit:
    """Count bad items/pairs. One move stages a later-stop blocker ashore
    until delivery. Its transitive prerequisites must also be removed.
    """
    v = dict.fromkeys(RULES, 0)
    low, high = _walls(c)
    n = len(plan)
    deps = [set() for _ in plan]
    supported_by = [set() for _ in plan]
    sources = [set() for _ in plan]
    g = c.clearance_mm
    area = [0] * n
    intersecting = False
    weight = sum(p.cargo.weight_kg for p in plan)
    v["weight"] += weight > c.max_weight_kg
    if len({p.cargo.id for p in plan}) != n:
        raise ValueError("Duplicate cargo id")
    for k, d in enumerate(c.size):
        moment = sum(p.cargo.weight_kg * (2 * p.pos[k] + p.size[k] - d) for p in plan)
        v["cog"] += 50 * abs(moment) > weight * d * c.cog_limit_pct[k]
    for i, a in enumerate(plan):
        v["rotation"] += a.size not in a.cargo.orientations()
        v["clearance"] += any(x < l or y > h for x, y, l, h in zip(a.pos, a.end, low, high))
        v["door"] += a.size[1] + 2 * g > c.door_width_mm or a.size[2] + g > c.door_height_mm
        if (
            2 * (a.pos[1] - g) < c.size[1] - c.door_width_mm
            or 2 * (a.end[1] + g) > c.size[1] + c.door_width_mm
            or a.end[2] + g > c.door_height_mm
        ):
            v["access"] += 1
        for j, b in enumerate(plan[:i]):
            x, y, z = _relations(a, b)
            if min(x, y, z) > 0:
                intersecting = True
                v["access"] += 1
            if not (min(x, y, z) <= -c.clearance_mm or (min(x, y) > 0 and z == 0)):
                v["clearance"] += 1
            if y > -g and z > -g and x <= 0:
                front, back = (i, j) if a.pos[0] < b.pos[0] else (j, i)
                deps[back].add(front)
            if min(x, y) > 0 and z <= 0:
                bottom, top = (i, j) if a.pos[2] < b.pos[2] else (j, i)
                v["fragile"] += plan[bottom].cargo.fragile
                if z == 0:
                    supported_by[top].add(bottom)
                    deps[bottom].add(top)
                    area[top] += x * y
    # Strictly decreasing height is a topological order of load transfer.
    # Never propagate the extraction edges, which represent no vertical force.
    for top in sorted(range(n), key=lambda i: -plan[i].pos[2]):
        for bottom in supported_by[top]:
            sources[bottom].add(top)
            sources[bottom].update(sources[top])
    for i, a in enumerate(plan):
        v["weight"] += sum(plan[j].cargo.weight_kg for j in sources[i]) > a.cargo.max_top_load_kg
        if intersecting and len(supported_by[i]) > 1:
            area[i] = _support_union(a, [plan[j] for j in supported_by[i]])
        v["support"] += a.pos[2] > 0 and 100 * area[i] < c.min_support_pct * prod(a.size[:2])
        v["lifo"] += sum(plan[j].cargo.stop_index > a.cargo.stop_index for j in deps[i])
    remaining = set(range(n))
    order = []
    moves = 0
    while remaining:
        stop = min(plan[i].cargo.stop_index for i in remaining)
        needed = {i for i in remaining if plan[i].cargo.stop_index == stop}
        pending = list(needed)
        while pending:
            for j in deps[pending.pop()] & remaining - needed:
                needed.add(j)
                pending.append(j)
        ready = [i for i in needed if not deps[i] & remaining]
        if not ready:
            v["access"] += 1
            break
        i = min(ready)
        moves += plan[i].cargo.stop_index > stop
        order.append(plan[i].cargo.id)
        remaining.remove(i)
    return Audit(v, moves, tuple(order))


def _points(c, plan, points, a, project):
    """Positive face pivots, plus six negative-axis ray projections for EP."""
    g = c.clearance_mm
    floor = (g, g + max(0, (c.size[1] - c.door_width_mm + 1) // 2), 0)
    for axis in range(3):
        p = list(a.pos)
        p[axis] = a.end[axis] + (g if axis != 2 else 0)
        points.add(tuple(p))
        if project:
            for k in range(3):
                if k == axis:
                    continue
                q = p.copy()
                q[k] = max(
                    (
                        b.end[k] + (g if k != 2 else 0)
                        for b in plan
                        if b.end[k] <= p[k]
                        and all(b.pos[t] <= p[t] < b.end[t] for t in range(3) if t != k)
                    ),
                    default=floor[k],
                )
                points.add(tuple(q))
    return {
        p
        for p in points
        if all(x < d for x, d in zip(p, c.size))
        and not all(l <= x < h for x, l, h in zip(p, a.pos, a.end))
    }


def _decode(c, genes, method, deadline):
    g = c.clearance_mm
    points = {(g, g + max(0, (c.size[1] - c.door_width_mm + 1) // 2), 0)}
    plan = []
    best = ()
    high = _walls(c)[1]
    weight = 0
    for item, r in genes:
        if perf_counter() >= deadline:
            break
        if weight + item.weight_kg > c.max_weight_kg:
            continue
        choices = item.orientations()
        choices = choices[r:] + choices[:r]
        chosen = None
        score = None
        for p in sorted(points, key=lambda p: (p[2], p[0], p[1])):
            if perf_counter() >= deadline:
                break
            for size in choices:
                a = Placement(item, p, size)
                end = a.end
                if (
                    any(x > d for x, d in zip(end, high))
                    or 2 * (end[1] + g) > c.size[1] + c.door_width_mm
                    or end[2] + g > c.door_height_mm
                ):
                    continue
                if any(min(_relations(a, b)) > 0 for b in plan):
                    continue
                audit = validate_packing_plan(c, [*plan, a])
                if sum(audit.violations.values()) > audit.violations["cog"]:
                    continue
                # Minimise enclosing volume, then waste at the nearest wall.
                s = (
                    prod(max([end[k]] + [b.end[k] for b in plan]) for k in range(3)),
                    min(h - e for h, e in zip(high, end)),
                )
                if score is None or s < score:
                    chosen, score = a, s
                if method != "BFD":
                    break
            if chosen and method != "BFD":
                break
        if chosen:
            plan.append(chosen)
            weight += item.weight_kg
            points = _points(c, plan, points, chosen, method in ("EP", "GA"))
            if not validate_packing_plan(c, plan).violations["cog"]:
                best = tuple(plan)
    return best


def _volume(plan):
    return sum(prod(a.size) for a in plan)


def _genetic(c, items, rng, deadline, generations):
    def shuffled():
        return [(a, rng.randrange(len(a.orientations()))) for a in rng.sample(items, len(items))]

    population = [[(a, 0) for a in items]] + [shuffled() for _ in range(7)]
    best = ()
    cache = {}
    for _ in range(generations + 1):
        for genes in population:
            if perf_counter() >= deadline:
                return best, len(cache)
            if tuple(genes) not in cache:
                plan = _decode(c, genes, "GA", deadline)
                cache[tuple(genes)] = _volume(plan)
                if _volume(plan) > _volume(best):
                    best = plan
        elite = sorted(population, key=lambda g: -cache[tuple(g)])[:3]
        population = elite.copy()
        while len(population) < 8:
            a, b = rng.sample(elite, 2)
            child = a[: rng.randrange(len(items) + 1)]
            seen = {x for x, _ in child}
            child.extend(g for g in b if g[0] not in seen)
            i, j = rng.choices(range(len(items)), k=2)
            child[i], child[j] = child[j], child[i]
            x = child[i][0]
            child[i] = (x, rng.randrange(len(x.orientations())))
            population.append(child)
    return best, len(cache)


def _exact(c, items, seed, deadline):
    """Optional orthotopes on the full mm lattice. Pairwise overlap lengths
    give exact contact areas. Removal ranks certify a topological ordering.
    """
    m = cp_model.CpModel()
    limit = max(c.size)
    n = len(items)
    g = c.clearance_mm
    low, high = _walls(c)
    use = [m.new_bool_var("") for _ in items]
    rank = [m.new_int_var(0, n, "") for _ in items]
    pos, end = [], []
    moments = [[] for _ in range(3)]
    support = [[] for _ in items]
    contacts = {}
    required = []

    def flag(expr):
        b = m.new_bool_var("")
        m.add(expr >= 0).only_enforce_if(b)
        m.add(expr < 0).only_enforce_if(~b)
        return b

    def conjunction(*terms):
        b = m.new_bool_var("")
        m.add_bool_and(terms).only_enforce_if(b)
        m.add_bool_or([~t for t in terms]).only_enforce_if(~b)
        return b

    for i, a in enumerate(items):
        if perf_counter() >= deadline:
            return (), "TIME_LIMIT", None
        p = [m.new_int_var(0, d, "") for d in c.size]
        e = [m.new_int_var(0, d, "") for d in c.size]
        pos.append(p)
        end.append(e)
        orientations = a.orientations()
        rot = [m.new_bool_var("") for _ in orientations]
        m.add(sum(rot) == use[i])
        for k, d in enumerate(c.size):
            m.add(e[k] == p[k] + sum(r * s[k] for r, s in zip(rot, orientations)))
            m.add(p[k] >= low[k] * use[i])
            m.add(e[k] <= high[k] * use[i])
            moments[k].append(a.weight_kg * (p[k] + e[k] - d * use[i]))
        m.add(2 * p[1] >= (c.size[1] - c.door_width_mm + 2 * g) * use[i])
        m.add(2 * e[1] + 2 * g * use[i] <= c.size[1] + c.door_width_mm)
        m.add(e[2] + g * use[i] <= c.door_height_mm)
        required.append(sum(r * s[0] * s[1] for r, s in zip(rot, orientations)))
    weight = sum(a.weight_kg * u for a, u in zip(items, use))
    m.add(weight <= c.max_weight_kg)
    for k, d in enumerate(c.size):
        for sign in (1, -1):
            m.add(sign * 50 * sum(moments[k]) <= c.cog_limit_pct[k] * d * weight)
    for i in range(n):
        for j in range(i):
            if perf_counter() >= deadline:
                return (), "TIME_LIMIT", None
            overlap = []
            for k in range(3):
                left, right = [m.new_int_var(0, limit, "") for _ in range(2)]
                m.add_max_equality(left, [pos[i][k], pos[j][k]])
                m.add_min_equality(right, [end[i][k], end[j][k]])
                overlap.append(right - left)
            x, y, z = overlap
            xy = conjunction(use[i], use[j], flag(x - 1), flag(y - 1))
            yz = conjunction(use[i], use[j], flag(y + g - 1), flag(z + g - 1))
            contact = conjunction(xy, flag(z), flag(-z))
            m.add_bool_or([~use[i], ~use[j], contact, *[flag(-d - g) for d in overlap]])
            area = m.new_int_var(0, limit**2, "")
            lengths = []
            for d in (x, y):
                length = m.new_int_var(0, limit, "")
                m.add_max_equality(length, [0, d])
                lengths.append(length)
            m.add_multiplication_equality(area, lengths)
            for a, b in ((i, j), (j, i)):
                above = conjunction(xy, flag(pos[a][2] - end[b][2]))
                touching = conjunction(above, contact)
                if items[b].fragile:
                    m.add(above == 0)
                contacts[a, b] = touching
                contribution = m.new_int_var(0, limit**2, "")
                m.add(contribution == area).only_enforce_if(touching)
                m.add(contribution == 0).only_enforce_if(~touching)
                support[a].append(contribution)
                front = conjunction(yz, flag(pos[b][0] - end[a][0]))
                for edge in (front, touching):
                    m.add(rank[a] < rank[b]).only_enforce_if(edge)
                    if items[a].stop_index > items[b].stop_index:
                        m.add(edge == 0)
    # A source is charged at most once per base. Implications force every
    # reachable source into the set. The least such set always satisfies the
    # upper bound if any superset does, so no reverse implications are needed.
    min_heights = sorted(a.size[2] if a.upright_only else min(a.size) for a in items)
    multilayer = n >= 3 and sum(min_heights[:3]) <= min(high[2], c.door_height_mm - g)
    for i, a in enumerate(items):
        if perf_counter() >= deadline:
            return (), "TIME_LIMIT", None
        if (
            not a.fragile
            and a.max_top_load_kg
            < min(c.max_weight_kg, sum(t.weight_kg for t in items)) - a.weight_kg
        ):
            direct = {j: contacts[j, i] for j in range(n) if j != i}
            if multilayer:
                reached = {j: m.new_bool_var("") for j in direct}
                for j, edge in direct.items():
                    m.add_implication(edge, reached[j])
                    for k in direct:
                        if k != j:
                            m.add_bool_or([~reached[k], ~contacts[j, k], reached[j]])
            else:
                reached = direct
            m.add(
                sum(items[j].weight_kg * edge for j, edge in reached.items()) <= a.max_top_load_kg
            )
        m.add(100 * sum(support[i]) >= c.min_support_pct * required[i]).only_enforce_if(
            flag(pos[i][2] - 1)
        )
    volume = sum(prod(a.size) * u for a, u in zip(items, use))
    m.add(volume <= prod(c.size))
    m.maximize(volume)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = max(0, deadline - perf_counter())
    status = solver.solve(m)
    if status == cp_model.UNKNOWN:
        return (), "TIME_LIMIT", None
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(solver.status_name(status))
    plan = tuple(
        Placement(
            a,
            tuple(map(solver.value, pos[i])),
            tuple(solver.value(e - p) for e, p in zip(end[i], pos[i])),
        )
        for i, a in enumerate(items)
        if solver.value(use[i])
    )
    return plan, solver.status_name(status), round(solver.best_objective_bound)


def solve(
    c: Container,
    cargo: list[Cargo],
    algorithm: str = "EP",
    *,
    seed: int = 35,
    time_limit_s: float = 5,
    generations: int = 5,
) -> Result:
    """Wall budget covers search and model construction, excluding final audit."""
    start = perf_counter()
    _integer(seed)
    _integer(generations)
    if (
        type(time_limit_s) not in (int, float)
        or time_limit_s < 0
        or (type(time_limit_s) is int and time_limit_s.bit_length() > 1023)
        or not isfinite(time_limit_s)
    ):
        raise ValueError("Expected a finite non-negative time budget")
    if (
        not isinstance(c, Container)
        or not isinstance(cargo, (list, tuple))
        or not all(isinstance(a, Cargo) for a in cargo)
    ):
        raise ValueError("Expected a container and cargo sequence")
    # Preserve integer objective bounds (CP-SAT exposes the bound as a double)
    # and avoid overflow in signed 64-bit linear expressions.
    if (
        max(c.size) ** 2 * max(600, len(cargo)) >= 2**61
        or prod(c.size) >= 2**61
        or sum(prod(a.size) for a in cargo) >= 2**53
        or 300 * max(c.size) * sum(a.weight_kg for a in cargo) >= 2**61
    ):
        raise ValueError("Instance exceeds safe integer solver range")
    deadline = start + time_limit_s
    if algorithm not in ALGORITHMS or len({a.id for a in cargo}) != len(cargo):
        raise ValueError("Invalid algorithm, duplicate id or negative budget")
    items = sorted(cargo, key=lambda a: (-prod(a.size), -prod(a.size[:2])))
    bound = None
    status = "FEASIBLE"
    evaluations = 0
    if algorithm == "CP-SAT":
        plan, status, bound = _exact(c, items, seed, deadline)
    elif algorithm == "GA" and items:
        plan, evaluations = _genetic(c, items, random.Random(seed), deadline, generations)
    else:
        plan = _decode(c, [(a, 0) for a in items], algorithm, deadline)
    exhausted = status != "OPTIMAL" if algorithm == "CP-SAT" else perf_counter() >= deadline
    audit = validate_packing_plan(c, plan)
    if any(audit.violations.values()):
        raise RuntimeError(audit)
    volume = _volume(plan)
    gap = None if bound is None else 100 * (bound - volume) / max(1, bound)
    return Result(
        plan,
        status,
        (perf_counter() - start) * 1000,
        volume,
        bound,
        gap,
        audit,
        exhausted,
        evaluations,
    )
