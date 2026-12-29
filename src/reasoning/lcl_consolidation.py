"""Deterministic 3D LCL Container Consolidation & FCL Economic Comparison Engine.

Implements an extreme-point 3D container loading solver tailored to ocean export
LCL (Less-than-Container-Load) consolidation workflows:
- Standard ISO dry container specifications (20GP / 40GP / 40HQ) with inner
  envelope and rear-door aperture validation.
- Deterministic 3D extreme-point placement supporting three operational strategies:
  ``space`` (maximize CBM), ``safety`` (heavy-on-bottom & CoG symmetry), and
  ``efficiency`` (LIFO unloading priority & shipment clustering).
- Physical constraints: zero 3D AABB overlap, minimum base support ratio,
  non-stackable / floor-no-load / top-only rules, fragile base protection,
  cumulative top-load limits (``max_load_above_kg``), max stack layers,
  horizontal/full rotation rules, and payload limits.
- Center-of-Gravity (CoG) & longitudinal/lateral weight distribution checks,
  topologically ordered warehouse loading steps, and CTU Code-aligned dunnage
  gap recommendations.
- Synthetic LCL vs FCL (20GP / 40GP / 40HQ) economic comparison with breakeven
  W/M (CBM) thresholds and three synthetic demonstration presets.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

ContainerType = Literal["20GP", "40GP", "40HQ"]
LoadingStrategy = Literal["space", "safety", "efficiency"]
PackageType = Literal["PLT", "CTN", "W/C", "PKG"]
StackabilityMode = Literal["stackable", "non-stackable", "floor-no-load", "top-only"]

SYNTHETIC_DATA_TAG = "synthetic_demo_data"
SYNTHETIC_RATE_TAG = "synthetic_demo_rates"
SYNTHETIC_RATE_DISCLAIMER = (
    "Synthetic reference ocean freight and CFS tariff rates for planning comparison only; "
    "confirm live carrier and consolidator quotations before booking."
)

CARGO_PALETTE: tuple[str, ...] = (
    "#38BDF8",  # Sky
    "#34D399",  # Emerald
    "#F59E0B",  # Amber
    "#A78BFA",  # Violet
    "#F472B6",  # Pink
    "#2DD4BF",  # Teal
    "#FB923C",  # Orange
    "#60A5FA",  # Blue
)


@dataclass(frozen=True)
class ContainerSpec:
    """ISO standard dry freight container inner dimensions and payload limits."""

    container_type: ContainerType
    name: str
    inner_length_cm: float
    inner_width_cm: float
    inner_height_cm: float
    door_width_cm: float
    door_height_cm: float
    max_payload_kg: float
    tare_weight_kg: float
    nominal_cbm: float

    @property
    def inner_volume_cbm(self) -> float:
        return round(
            (self.inner_length_cm * self.inner_width_cm * self.inner_height_cm) / 1_000_000.0, 3
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "container_type": self.container_type,
            "name": self.name,
            "inner_length_cm": self.inner_length_cm,
            "inner_width_cm": self.inner_width_cm,
            "inner_height_cm": self.inner_height_cm,
            "door_width_cm": self.door_width_cm,
            "door_height_cm": self.door_height_cm,
            "max_payload_kg": self.max_payload_kg,
            "tare_weight_kg": self.tare_weight_kg,
            "nominal_cbm": self.nominal_cbm,
            "inner_volume_cbm": self.inner_volume_cbm,
        }


CONTAINER_SPECS: dict[ContainerType, ContainerSpec] = {
    "20GP": ContainerSpec(
        container_type="20GP",
        name="20' Standard Dry (20GP)",
        inner_length_cm=589.0,
        inner_width_cm=235.0,
        inner_height_cm=239.0,
        door_width_cm=234.0,
        door_height_cm=228.0,
        max_payload_kg=21700.0,
        tare_weight_kg=2200.0,
        nominal_cbm=33.1,
    ),
    "40GP": ContainerSpec(
        container_type="40GP",
        name="40' Standard Dry (40GP)",
        inner_length_cm=1203.0,
        inner_width_cm=235.0,
        inner_height_cm=239.0,
        door_width_cm=234.0,
        door_height_cm=228.0,
        max_payload_kg=26600.0,
        tare_weight_kg=3750.0,
        nominal_cbm=67.6,
    ),
    "40HQ": ContainerSpec(
        container_type="40HQ",
        name="40' High Cube Dry (40HQ)",
        inner_length_cm=1203.0,
        inner_width_cm=235.0,
        inner_height_cm=269.0,
        door_width_cm=234.0,
        door_height_cm=258.0,
        max_payload_kg=26400.0,
        tare_weight_kg=3900.0,
        nominal_cbm=76.2,
    ),
}


@dataclass(frozen=True)
class TariffConfig:
    """Synthetic reference tariff parameters for LCL vs FCL comparison."""

    lcl_rate_per_wm_usd: float = 95.0
    lcl_fixed_fee_usd: float = 285.0
    lcl_var_cfs_per_wm_usd: float = 18.0
    lcl_min_wm: float = 1.0
    fcl_20gp_usd: float = 1850.0
    fcl_40gp_usd: float = 3100.0
    fcl_40hq_usd: float = 3350.0

    def fcl_rate(self, container_type: ContainerType) -> float:
        mapping: dict[ContainerType, float] = {
            "20GP": self.fcl_20gp_usd,
            "40GP": self.fcl_40gp_usd,
            "40HQ": self.fcl_40hq_usd,
        }
        return mapping[container_type]

    def to_dict(self) -> dict[str, Any]:
        return {
            "rate_basis": SYNTHETIC_RATE_TAG,
            "disclaimer": SYNTHETIC_RATE_DISCLAIMER,
            "lcl_rate_per_wm_usd": self.lcl_rate_per_wm_usd,
            "lcl_fixed_fee_usd": self.lcl_fixed_fee_usd,
            "lcl_var_cfs_per_wm_usd": self.lcl_var_cfs_per_wm_usd,
            "lcl_min_wm": self.lcl_min_wm,
            "fcl_20gp_usd": self.fcl_20gp_usd,
            "fcl_40gp_usd": self.fcl_40gp_usd,
            "fcl_40hq_usd": self.fcl_40hq_usd,
        }


DEFAULT_TARIFF = TariffConfig()


@dataclass
class CargoItem:
    """Validated cargo SKU line item for LCL consolidation."""

    item_id: str
    name: str
    length_cm: float
    width_cm: float
    height_cm: float
    quantity: int
    unit_weight_kg: float
    package_type: PackageType = "CTN"
    stackable: bool = True
    stackability: StackabilityMode | None = None
    max_stack_layers: int = 3
    max_load_above_kg: float | None = None
    fragile: bool = False
    allow_rotation: bool = True
    keep_upright: bool = True
    priority: int = 3
    destination_port: str = "NLRTM"
    color: str | None = None

    def resolved_stackability(self) -> StackabilityMode:
        if self.stackability is not None:
            return self.stackability
        return "stackable" if self.stackable else "non-stackable"

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "name": self.name,
            "length_cm": self.length_cm,
            "width_cm": self.width_cm,
            "height_cm": self.height_cm,
            "quantity": self.quantity,
            "unit_weight_kg": self.unit_weight_kg,
            "package_type": self.package_type,
            "stackable": self.stackable,
            "stackability": self.resolved_stackability(),
            "max_stack_layers": self.max_stack_layers,
            "max_load_above_kg": self.max_load_above_kg,
            "fragile": self.fragile,
            "allow_rotation": self.allow_rotation,
            "keep_upright": self.keep_upright,
            "priority": self.priority,
            "destination_port": self.destination_port,
            "color": self.color,
        }


@dataclass
class _ExpandedUnit:
    box_id: str
    item_id: str
    name: str
    piece_index: int
    item_quantity: int
    package_type: PackageType
    color: str
    orig_l: float
    orig_w: float
    orig_h: float
    occ_l: float
    occ_w: float
    occ_h: float
    weight_kg: float
    volume_cm3: float
    density_kg_per_cbm: float
    stackability: StackabilityMode
    max_stack_layers: int
    max_load_above_kg: float | None
    fragile: bool
    allow_rotation: bool
    keep_upright: bool
    priority: int
    destination_port: str


@dataclass
class _PlacedBoxState:
    box_id: str
    item_id: str
    name: str
    piece_index: int
    item_quantity: int
    package_type: PackageType
    destination_port: str
    priority: int
    color: str
    x: float
    y: float
    z: float
    l: float
    w: float
    h: float
    occ_l: float
    occ_w: float
    occ_h: float
    orig_l: float
    orig_w: float
    orig_h: float
    weight_kg: float
    rotated: bool
    stack_layer: int
    stackability: StackabilityMode
    max_load_above_kg: float | None
    fragile: bool
    supported_by: list[str] = field(default_factory=list)
    support_shares: list[tuple[str, float]] = field(default_factory=list)
    step_number: int = 1

    @property
    def volume_cbm(self) -> float:
        return (self.orig_l * self.orig_w * self.orig_h) / 1_000_000.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "box_id": self.box_id,
            "item_id": self.item_id,
            "name": self.name,
            "piece_index": self.piece_index,
            "item_quantity": self.item_quantity,
            "package_type": self.package_type,
            "destination_port": self.destination_port,
            "priority": self.priority,
            "color": self.color,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "z": round(self.z, 2),
            "l": round(self.l, 2),
            "w": round(self.w, 2),
            "h": round(self.h, 2),
            "orig_l": round(self.orig_l, 2),
            "orig_w": round(self.orig_w, 2),
            "orig_h": round(self.orig_h, 2),
            "weight_kg": round(self.weight_kg, 2),
            "volume_cbm": round(self.volume_cbm, 4),
            "rotated": self.rotated,
            "stack_layer": self.stack_layer,
            "stackability": self.stackability,
            "fragile": self.fragile,
            "supported_by": list(self.supported_by),
            "step_number": self.step_number,
        }


def validate_cargo_items(items: list[CargoItem]) -> None:
    """Validate cargo item list; raises ValueError on physically invalid inputs."""
    if not items:
        raise ValueError("Cargo items list must not be empty.")
    total_units = 0
    seen_ids: set[str] = set()
    for idx, item in enumerate(items):
        if not item.item_id or not item.item_id.strip():
            raise ValueError(f"Item at index {idx} has an empty item_id.")
        if item.item_id in seen_ids:
            raise ValueError(f"Duplicate item_id detected: '{item.item_id}'.")
        seen_ids.add(item.item_id)

        for field_name, val in (
            ("length_cm", item.length_cm),
            ("width_cm", item.width_cm),
            ("height_cm", item.height_cm),
            ("unit_weight_kg", item.unit_weight_kg),
        ):
            if not math.isfinite(val) or val <= 0:
                raise ValueError(
                    f"Item '{item.item_id}' field '{field_name}' must be a finite positive number."
                )

        if item.quantity < 1 or item.quantity > 500:
            raise ValueError(
                f"Item '{item.item_id}' quantity must be between 1 and 500 (got {item.quantity})."
            )
        if item.max_stack_layers < 1 or item.max_stack_layers > 12:
            raise ValueError(
                f"Item '{item.item_id}' max_stack_layers must be between 1 and 12."
            )
        if item.max_load_above_kg is not None and (
            not math.isfinite(item.max_load_above_kg) or item.max_load_above_kg < 0
        ):
            raise ValueError(
                f"Item '{item.item_id}' max_load_above_kg must be >= 0 when specified."
            )
        if item.priority < 1 or item.priority > 5:
            raise ValueError(f"Item '{item.item_id}' priority must be between 1 and 5.")
        total_units += item.quantity

    if total_units > 1500:
        raise ValueError(
            f"Total cargo piece count ({total_units}) exceeds deterministic solver limit of 1500."
        )


def _overlap_1d(a1: float, a2: float, b1: float, b2: float) -> float:
    return max(0.0, min(a2, b2) - max(a1, b1))


def _collides(
    x: float,
    y: float,
    z: float,
    dx: float,
    dy: float,
    dz: float,
    placed: list[_PlacedBoxState],
) -> bool:
    eps = 1e-4
    for b in placed:
        if (
            x < b.x + b.occ_l - eps
            and x + dx > b.x + eps
            and y < b.y + b.occ_w - eps
            and y + dy > b.y + eps
            and z < b.z + b.occ_h - eps
            and z + dz > b.z + eps
        ):
            return True
    return False


def _get_orientations(
    unit: _ExpandedUnit,
) -> list[tuple[float, float, float, float, float, float, bool]]:
    """Return candidate (occ_l, occ_w, occ_h, phys_l, phys_w, phys_h, rotated) tuples."""
    ol, ow, oh = unit.occ_l, unit.occ_w, unit.occ_h
    pl, pw, ph = unit.orig_l, unit.orig_w, unit.orig_h
    orientations: list[tuple[float, float, float, float, float, float, bool]] = [
        (ol, ow, oh, pl, pw, ph, False)
    ]
    if not unit.allow_rotation:
        return orientations
    if abs(pl - pw) > 1e-6 or abs(ol - ow) > 1e-6:
        orientations.append((ow, ol, oh, pw, pl, ph, True))
    if not unit.keep_upright:
        gap_l = ol - pl
        gap_w = ow - pw
        extras = [
            (pl + gap_l, ph + gap_w, pw, pl, ph, pw, True),
            (ph + gap_l, pl + gap_w, pw, ph, pl, pw, True),
            (pw + gap_l, ph + gap_w, pl, pw, ph, pl, True),
            (ph + gap_l, pw + gap_w, pl, ph, pw, pl, True),
        ]
        seen = {(round(o[3], 3), round(o[4], 3), round(o[5], 3)) for o in orientations}
        for ext in extras:
            sig = (round(ext[3], 3), round(ext[4], 3), round(ext[5], 3))
            if sig not in seen:
                orientations.append(ext)
                seen.add(sig)
    return orientations


def _check_ingress(
    phys_l: float,
    phys_w: float,
    phys_h: float,
    container: ContainerSpec,
) -> tuple[bool, str, str]:
    """Validate that cargo fits inside inner walls and can enter via rear container doors."""
    if phys_l > container.inner_length_cm + 1e-6:
        return (
            False,
            "exceeds_inner_length",
            f"Exceeds {container.container_type} inner length ({phys_l:.1f} > {container.inner_length_cm:.1f} cm)",
        )
    if phys_w > container.inner_width_cm + 1e-6:
        return (
            False,
            "exceeds_inner_width",
            f"Exceeds {container.container_type} inner width ({phys_w:.1f} > {container.inner_width_cm:.1f} cm)",
        )
    if phys_h > container.inner_height_cm + 1e-6:
        return (
            False,
            "exceeds_inner_height",
            f"Exceeds {container.container_type} inner height ({phys_h:.1f} > {container.inner_height_cm:.1f} cm)",
        )
    if phys_h > container.door_height_cm + 1e-6:
        return (
            False,
            "exceeds_door_height",
            f"Exceeds {container.container_type} rear door height ({phys_h:.1f} > {container.door_height_cm:.1f} cm)",
        )
    if phys_w > container.door_width_cm + 1e-6:
        return (
            False,
            "exceeds_door_width",
            f"Exceeds {container.container_type} rear door width ({phys_w:.1f} > {container.door_width_cm:.1f} cm)",
        )
    return True, "", ""


def _is_light_fill(unit: _ExpandedUnit) -> bool:
    return unit.stackability == "top-only" or (
        unit.package_type == "CTN" and unit.weight_kg <= 25.0
    )


def _check_support_and_stacking(
    x: float,
    y: float,
    z: float,
    phys_l: float,
    phys_w: float,
    unit: _ExpandedUnit,
    placed: list[_PlacedBoxState],
    load_above_by_box: dict[str, float],
    strict_heavy_on_bottom: bool,
    min_support_ratio: float,
) -> tuple[
    bool,
    list[_PlacedBoxState],
    int,
    list[tuple[str, float]],
    list[tuple[str, float]],
]:
    """Validate physical gravity support, stacking modes, fragility, layers, and top-load caps."""
    if z <= 0.1:
        if unit.stackability == "top-only":
            return False, [], 1, [], []
        return True, [], 1, [], []

    if unit.stackability == "non-stackable":
        return False, [], 1, [], []

    footprint = phys_l * phys_w
    supported_area = 0.0
    supporters: list[_PlacedBoxState] = []
    overlap_areas: list[tuple[_PlacedBoxState, float]] = []
    max_supporter_layer = 0
    same_item_layer = 0

    for b in placed:
        if abs((b.z + b.h) - z) < 0.6:
            ox = _overlap_1d(x, x + phys_l, b.x, b.x + b.l)
            oy = _overlap_1d(y, y + phys_w, b.y, b.y + b.w)
            if ox > 0.5 and oy > 0.5:
                if b.stackability in ("non-stackable", "floor-no-load"):
                    return False, [], 1, [], []
                if b.stackability == "top-only" and (
                    unit.stackability != "top-only" or unit.weight_kg > b.weight_kg * 1.4 + 3.0
                ):
                    return False, [], 1, [], []
                max_ratio = 1.05 if strict_heavy_on_bottom else 1.25
                if unit.weight_kg > b.weight_kg * max_ratio + 5.0:
                    return False, [], 1, [], []
                if b.fragile and (unit.package_type != "CTN" or unit.weight_kg > 25.0):
                    return False, [], 1, [], []

                area = ox * oy
                supported_area += area
                supporters.append(b)
                overlap_areas.append((b, area))
                max_supporter_layer = max(max_supporter_layer, b.stack_layer)
                if b.item_id == unit.item_id:
                    same_item_layer = max(same_item_layer, b.stack_layer)

    if not supporters or footprint <= 0:
        return False, [], 1, [], []

    support_ratio = supported_area / footprint
    if support_ratio < min_support_ratio - 1e-6:
        return False, [], 1, [], []

    is_light_carton = _is_light_fill(unit)
    new_layer = (
        (same_item_layer + 1 if same_item_layer > 0 else 1)
        if is_light_carton
        else max_supporter_layer + 1
    )
    if new_layer > max(1, unit.max_stack_layers):
        return False, [], new_layer, [], []

    # Propagate vertical load transitively through the support DAG to verify max_load_above_kg
    by_id = {b.box_id: b for b in placed}
    direct_shares: list[tuple[str, float]] = [
        (b.box_id, area / supported_area) for b, area in overlap_areas
    ]
    delta_by_box: dict[str, float] = {}
    stack: list[tuple[str, float]] = [
        (bid, unit.weight_kg * frac) for bid, frac in direct_shares
    ]
    while stack:
        cur_id, load_kg = stack.pop()
        delta_by_box[cur_id] = delta_by_box.get(cur_id, 0.0) + load_kg
        cur_box = by_id[cur_id]
        for parent_id, p_frac in cur_box.support_shares:
            stack.append((parent_id, load_kg * p_frac))

    for anc_id, add_kg in delta_by_box.items():
        anc = by_id[anc_id]
        if anc.max_load_above_kg is not None:
            current_above = load_above_by_box.get(anc_id, 0.0)
            if current_above + add_kg > anc.max_load_above_kg + 1e-6:
                return False, [], new_layer, [], []

    return True, supporters, new_layer, list(delta_by_box.items()), direct_shares


def _expand_units(items: list[CargoItem], clearance_cm: float) -> list[_ExpandedUnit]:
    gap = max(0.0, clearance_cm)
    units: list[_ExpandedUnit] = []
    for idx, item in enumerate(items):
        color = item.color or CARGO_PALETTE[idx % len(CARGO_PALETTE)]
        vol_cm3 = item.length_cm * item.width_cm * item.height_cm
        vol_cbm = vol_cm3 / 1_000_000.0
        density = item.unit_weight_kg / vol_cbm if vol_cbm > 0 else 0.0
        apply_gap = item.length_cm > 75.0 or item.width_cm > 75.0
        stackability = item.resolved_stackability()

        for piece_idx in range(1, item.quantity + 1):
            units.append(
                _ExpandedUnit(
                    box_id=f"{item.item_id}#{piece_idx:03d}",
                    item_id=item.item_id,
                    name=item.name,
                    piece_index=piece_idx,
                    item_quantity=item.quantity,
                    package_type=item.package_type,
                    color=color,
                    orig_l=item.length_cm,
                    orig_w=item.width_cm,
                    orig_h=item.height_cm,
                    occ_l=item.length_cm + (gap if apply_gap else 0.0),
                    occ_w=item.width_cm + (gap if apply_gap else 0.0),
                    occ_h=item.height_cm,
                    weight_kg=item.unit_weight_kg,
                    volume_cm3=vol_cm3,
                    density_kg_per_cbm=density,
                    stackability=stackability,
                    max_stack_layers=max(1, item.max_stack_layers),
                    max_load_above_kg=item.max_load_above_kg,
                    fragile=item.fragile,
                    allow_rotation=item.allow_rotation,
                    keep_upright=item.keep_upright,
                    priority=item.priority,
                    destination_port=item.destination_port,
                )
            )
    return units


def _sort_units(units: list[_ExpandedUnit], strategy: LoadingStrategy) -> list[_ExpandedUnit]:
    if strategy == "space":
        return sorted(
            units,
            key=lambda u: (
                1 if _is_light_fill(u) else 0,
                -(round((u.orig_l * u.orig_w) / 100.0) * 100.0),
                -round(u.weight_kg, 2),
                -round(u.volume_cm3, 2),
                u.item_id,
                u.piece_index,
            ),
        )
    if strategy == "safety":
        return sorted(
            units,
            key=lambda u: (
                1 if _is_light_fill(u) else 0,
                0 if u.stackability == "non-stackable" else 1,
                -round(u.weight_kg, 2),
                -round(u.density_kg_per_cbm, 2),
                u.item_id,
                u.piece_index,
            ),
        )
    # efficiency: LIFO unloading priority (higher priority number deep inside, priority=1 near door)
    return sorted(
        units,
        key=lambda u: (
            1 if _is_light_fill(u) else 0,
            -u.priority,
            u.item_id,
            -round(u.volume_cm3, 2),
            u.piece_index,
        ),
    )


def _build_topological_steps(
    placed: list[_PlacedBoxState], container: ContainerSpec
) -> tuple[list[dict[str, Any]], int]:
    """Compute topologically valid warehouse loading steps with 0 gravity support violations."""
    if not placed:
        return [], 0

    by_id = {b.box_id: b for b in placed}
    children: dict[str, list[str]] = {b.box_id: [] for b in placed}
    in_degree: dict[str, int] = {b.box_id: 0 for b in placed}

    for upper in placed:
        upper.supported_by = []
        if upper.z <= 0.5:
            continue
        for lower in placed:
            if lower.box_id == upper.box_id:
                continue
            if abs((lower.z + lower.h) - upper.z) < 0.8:
                ox = _overlap_1d(upper.x, upper.x + upper.l, lower.x, lower.x + lower.l)
                oy = _overlap_1d(upper.y, upper.y + upper.w, lower.y, lower.y + lower.w)
                if ox > 0.5 and oy > 0.5:
                    upper.supported_by.append(lower.box_id)
                    children[lower.box_id].append(upper.box_id)
                    in_degree[upper.box_id] += 1

    topo_level: dict[str, int] = {}
    queue = [b.box_id for b in placed if in_degree[b.box_id] == 0]
    for bid in queue:
        topo_level[bid] = 0
    temp_deg = dict(in_degree)
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        lvl = topo_level[cur]
        for child_id in children[cur]:
            topo_level[child_id] = max(topo_level.get(child_id, 0), lvl + 1)
            temp_deg[child_id] -= 1
            if temp_deg[child_id] == 0:
                queue.append(child_id)

    remaining = {b.box_id for b in placed}
    step_of_box: dict[str, int] = {}
    steps_out: list[dict[str, Any]] = []

    while remaining:
        ready = [
            by_id[bid]
            for bid in sorted(remaining)
            if all(sup in step_of_box for sup in by_id[bid].supported_by)
        ]
        if not ready:
            ready = [by_id[min(remaining)]]

        ready.sort(
            key=lambda b: (
                int(b.x // 120.0),
                topo_level.get(b.box_id, 0),
                round(b.x, 2),
                round(b.z, 2),
                round(b.y, 2),
                b.box_id,
            )
        )
        seed = ready[0]
        seed_layer = "floor" if seed.z < 5.0 else "stacked"
        step_num = len(steps_out) + 1
        group = [seed]
        in_step = {seed.box_id}
        remaining.remove(seed.box_id)

        absorbed = True
        while absorbed:
            absorbed = False
            candidates = sorted(
                (
                    by_id[bid]
                    for bid in remaining
                    if by_id[bid].item_id == seed.item_id
                    and (("floor" if by_id[bid].z < 5.0 else "stacked") == seed_layer)
                    and abs(by_id[bid].x - seed.x) <= 250.0
                    and all(
                        (sup in step_of_box or sup in in_step) for sup in by_id[bid].supported_by
                    )
                ),
                key=lambda b: (round(b.z, 2), round(b.x, 2), round(b.y, 2), b.box_id),
            )
            for cand in candidates:
                group.append(cand)
                in_step.add(cand.box_id)
                remaining.remove(cand.box_id)
                absorbed = True

        dep_steps: set[int] = set()
        for b in group:
            b.step_number = step_num
            step_of_box[b.box_id] = step_num
            for sup in b.supported_by:
                s_step = step_of_box.get(sup)
                if s_step is not None and s_step < step_num:
                    dep_steps.add(s_step)

        x1 = min(b.x for b in group)
        y1 = min(b.y for b in group)
        z1 = min(b.z for b in group)
        x2 = max(b.x + b.l for b in group)
        y2 = max(b.y + b.w for b in group)
        z2 = max(b.z + b.h for b in group)
        mid_x = (x1 + x2) / 2.0
        zone_x = (
            "front"
            if mid_x < container.inner_length_cm * 0.36
            else ("middle" if mid_x < container.inner_length_cm * 0.72 else "door")
        )
        total_wt = sum(b.weight_kg for b in group)
        total_vol = sum(b.volume_cbm for b in group)
        steps_out.append(
            {
                "step_number": step_num,
                "item_id": seed.item_id,
                "name": seed.name,
                "package_type": seed.package_type,
                "color": seed.color,
                "count": len(group),
                "layer": seed_layer,
                "zone_x": zone_x,
                "depends_on_steps": sorted(dep_steps),
                "total_weight_kg": round(total_wt, 2),
                "total_volume_cbm": round(total_vol, 4),
                "bbox_cm": {
                    "x1": round(x1, 1),
                    "y1": round(y1, 1),
                    "z1": round(z1, 1),
                    "x2": round(x2, 1),
                    "y2": round(y2, 1),
                    "z2": round(z2, 1),
                },
            }
        )

    violations = 0
    for b in placed:
        for sup_id in b.supported_by:
            if by_id[sup_id].step_number > b.step_number:
                violations += 1

    return steps_out, violations


def _detect_dunnage_recommendations(
    placed: list[_PlacedBoxState], container: ContainerSpec
) -> list[dict[str, Any]]:
    """Identify collision-free door/lateral voids and heavy floor anti-slip zones (CTU Code)."""
    if not placed:
        return []

    recs: list[dict[str, Any]] = []
    max_x = max(b.x + b.l for b in placed)
    door_gap_l = round(container.inner_length_cm - max_x, 1)
    if door_gap_l >= 12.0:
        has_heavy_near_door = any(
            (b.x + b.l >= max_x - 40.0) and (b.weight_kg >= 200.0 or b.package_type == "W/C")
            for b in placed
        )
        material = (
            "timber_blocking"
            if has_heavy_near_door
            else ("empty_pallet_brace" if door_gap_l >= 60.0 else "door_barrier")
        )
        recs.append(
            {
                "zone": "door_end_void",
                "dimensions_cm": {
                    "l": door_gap_l,
                    "w": container.inner_width_cm,
                    "h": round(max(b.z + b.h for b in placed), 1),
                },
                "recommended_material": material,
                "ctu_guidance": (
                    "CTU Code Annex 7 §2.3.8: Do not press unrestrained air bags against container "
                    "doors; use timber blocking, lashing straps, or a door barrier."
                ),
            }
        )

    max_y = max(b.y + b.w for b in placed)
    lateral_gap_w = round(container.inner_width_cm - max_y, 1)
    if 12.0 <= lateral_gap_w <= 60.0:
        recs.append(
            {
                "zone": "internal_lateral_void",
                "dimensions_cm": {
                    "l": round(max_x, 1),
                    "w": lateral_gap_w,
                    "h": 120.0,
                },
                "recommended_material": "dunnage_air_bag"
                if lateral_gap_w <= 35.0
                else "honeycomb_board",
                "ctu_guidance": (
                    "Internal cargo-to-wall void: suitable for dunnage air bags with corrugated "
                    "edge protection or rigid honeycomb spacers."
                ),
            }
        )

    heavy_floor = [b for b in placed if b.z < 5.0 and (b.weight_kg >= 300.0 or b.package_type == "W/C")]
    if heavy_floor:
        recs.append(
            {
                "zone": "heavy_floor_antislip",
                "dimensions_cm": {
                    "l": round(max(b.x + b.l for b in heavy_floor) - min(b.x for b in heavy_floor), 1),
                    "w": round(max(b.y + b.w for b in heavy_floor) - min(b.y for b in heavy_floor), 1),
                    "h": 1.0,
                },
                "recommended_material": "anti_slip_mat_and_chocking",
                "ctu_guidance": (
                    f"{len(heavy_floor)} heavy floor unit(s) detected: place anti-slip mats under "
                    "wooden crates/skids and verify lashing to container floor rings."
                ),
            }
        )

    return recs


def _compute_weight_balance(
    placed: list[_PlacedBoxState],
    container: ContainerSpec,
    requested_weight_kg: float,
    effective_max_payload_kg: float,
) -> dict[str, Any]:
    """Compute 3D Center of Gravity, front/rear & left/right axle balance, and safety warnings."""
    half_l = container.inner_length_cm / 2.0
    half_w = container.inner_width_cm / 2.0

    total_w = sum(b.weight_kg for b in placed)
    if total_w <= 0:
        return {
            "cog_x_cm": round(half_l, 1),
            "cog_y_cm": round(half_w, 1),
            "cog_z_cm": 0.0,
            "cog_x_offset_pct": 0.0,
            "cog_y_offset_pct": 0.0,
            "cog_x_dev_pct": 0.0,
            "cog_y_dev_pct": 0.0,
            "front_half_weight_kg": 0.0,
            "rear_half_weight_kg": 0.0,
            "left_half_weight_kg": 0.0,
            "right_half_weight_kg": 0.0,
            "front_share_pct": 50.0,
            "left_share_pct": 50.0,
            "is_longitudinal_balanced": True,
            "is_lateral_balanced": True,
            "is_balanced": True,
            "safety_score": 100,
            "warnings": [],
        }

    sum_wx = 0.0
    sum_wy = 0.0
    sum_wz = 0.0
    front_w = 0.0
    rear_w = 0.0
    left_w = 0.0
    right_w = 0.0

    for b in placed:
        cx = b.x + b.l / 2.0
        cy = b.y + b.w / 2.0
        cz = b.z + b.h / 2.0
        sum_wx += b.weight_kg * cx
        sum_wy += b.weight_kg * cy
        sum_wz += b.weight_kg * cz

        # Distribute box weight proportionally across longitudinal and lateral midlines
        front_frac = _overlap_1d(b.x, b.x + b.l, 0.0, half_l) / max(b.l, 1e-6)
        front_w += b.weight_kg * front_frac
        rear_w += b.weight_kg * (1.0 - front_frac)

        left_frac = _overlap_1d(b.y, b.y + b.w, 0.0, half_w) / max(b.w, 1e-6)
        left_w += b.weight_kg * left_frac
        right_w += b.weight_kg * (1.0 - left_frac)

    cog_x = sum_wx / total_w
    cog_y = sum_wy / total_w
    cog_z = sum_wz / total_w

    cog_x_offset_pct = ((cog_x - half_l) / half_l) * 100.0
    cog_y_offset_pct = ((cog_y - half_w) / half_w) * 100.0
    cog_x_dev_pct = abs(cog_x_offset_pct)
    cog_y_dev_pct = abs(cog_y_offset_pct)

    is_long_bal = cog_x_dev_pct <= 22.0
    is_lat_bal = cog_y_dev_pct <= 14.0
    is_balanced = is_long_bal and is_lat_bal

    warnings: list[str] = []
    if requested_weight_kg > effective_max_payload_kg + 1e-6:
        warnings.append(
            f"Requested cargo gross weight ({requested_weight_kg:,.1f} kg) exceeds "
            f"{container.container_type} payload cap ({effective_max_payload_kg:,.1f} kg)."
        )
    if not is_long_bal:
        side = "front (nose-heavy)" if cog_x_offset_pct < 0 else "rear (door-heavy)"
        warnings.append(
            f"Longitudinal CoG offset {cog_x_dev_pct:.1f}% ({side}) exceeds 22% tolerance."
        )
    if not is_lat_bal:
        side = "left wall" if cog_y_offset_pct < 0 else "right wall"
        warnings.append(
            f"Lateral CoG offset {cog_y_dev_pct:.1f}% toward {side} exceeds 14% tolerance."
        )
    if cog_z > container.inner_height_cm * 0.52:
        warnings.append(
            f"Elevated vertical CoG ({cog_z:.1f} cm > 52% of inner height); verify heavy-on-bottom stowage."
        )

    safety_score = int(
        max(
            45,
            min(
                99,
                round(
                    100.0
                    - cog_x_dev_pct * 0.45
                    - cog_y_dev_pct * 0.9
                    - (cog_z / container.inner_height_cm) * 18.0
                ),
            ),
        )
    )

    return {
        "cog_x_cm": round(cog_x, 1),
        "cog_y_cm": round(cog_y, 1),
        "cog_z_cm": round(cog_z, 1),
        "cog_x_offset_pct": round(cog_x_offset_pct, 1),
        "cog_y_offset_pct": round(cog_y_offset_pct, 1),
        "cog_x_dev_pct": round(cog_x_dev_pct, 1),
        "cog_y_dev_pct": round(cog_y_dev_pct, 1),
        "front_half_weight_kg": round(front_w, 1),
        "rear_half_weight_kg": round(rear_w, 1),
        "left_half_weight_kg": round(left_w, 1),
        "right_half_weight_kg": round(right_w, 1),
        "front_share_pct": round((front_w / total_w) * 100.0, 1),
        "left_share_pct": round((left_w / total_w) * 100.0, 1),
        "is_longitudinal_balanced": is_long_bal,
        "is_lateral_balanced": is_lat_bal,
        "is_balanced": is_balanced,
        "safety_score": safety_score,
        "warnings": warnings,
    }


def plan_lcl_consolidation(
    items: list[CargoItem],
    container_type: ContainerType = "20GP",
    strategy: LoadingStrategy = "space",
    clearance_cm: float = 1.0,
    max_payload_kg: float | None = None,
    min_support_ratio: float = 0.72,
) -> dict[str, Any]:
    """Run deterministic 3D extreme-point container consolidation packing."""
    if container_type not in CONTAINER_SPECS:
        raise ValueError(f"Unsupported container_type '{container_type}'.")
    if strategy not in ("space", "safety", "efficiency"):
        raise ValueError(f"Unsupported strategy '{strategy}'.")
    if not math.isfinite(clearance_cm) or clearance_cm < 0.0 or clearance_cm > 10.0:
        raise ValueError("clearance_cm must be between 0 and 10.")
    if not math.isfinite(min_support_ratio) or min_support_ratio < 0.5 or min_support_ratio > 1.0:
        raise ValueError("min_support_ratio must be between 0.5 and 1.0.")
    if max_payload_kg is not None and (not math.isfinite(max_payload_kg) or max_payload_kg <= 0):
        raise ValueError("max_payload_kg must be positive when provided.")

    validate_cargo_items(items)
    container = CONTAINER_SPECS[container_type]
    effective_max_payload = (
        min(container.max_payload_kg, max_payload_kg)
        if max_payload_kg is not None
        else container.max_payload_kg
    )

    units = _sort_units(_expand_units(items, clearance_cm), strategy)
    placed: list[_PlacedBoxState] = []
    load_above_by_box: dict[str, float] = {}
    unplaced_map: dict[tuple[str, str], dict[str, Any]] = {}
    points: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)]
    current_weight = 0.0
    sum_wy = 0.0

    def add_point(px: float, py: float, pz: float) -> None:
        if (
            px < -1e-6
            or py < -1e-6
            or pz < -1e-6
            or px >= container.inner_length_cm - 0.5
            or py >= container.inner_width_cm - 0.5
            or pz >= container.inner_height_cm - 0.5
        ):
            return
        for qx, qy, qz in points:
            if abs(qx - px) < 0.8 and abs(qy - py) < 0.8 and abs(qz - pz) < 0.8:
                return
        points.append((round(px, 3), round(py, 3), round(pz, 3)))

    def record_unplaced(unit: _ExpandedUnit, code: str, reason: str) -> None:
        key = (unit.item_id, code)
        if key in unplaced_map:
            entry = unplaced_map[key]
            entry["quantity"] += 1
            entry["total_weight_kg"] = round(entry["total_weight_kg"] + unit.weight_kg, 2)
            entry["total_volume_cbm"] = round(
                entry["total_volume_cbm"] + unit.volume_cm3 / 1_000_000.0, 4
            )
        else:
            unplaced_map[key] = {
                "item_id": unit.item_id,
                "name": unit.name,
                "package_type": unit.package_type,
                "quantity": 1,
                "unit_dims_cm": f"{unit.orig_l:g}x{unit.orig_w:g}x{unit.orig_h:g}",
                "total_weight_kg": round(unit.weight_kg, 2),
                "total_volume_cbm": round(unit.volume_cm3 / 1_000_000.0, 4),
                "reason_code": code,
                "reason": reason,
            }

    for unit in units:
        if current_weight + unit.weight_kg > effective_max_payload + 1e-6:
            record_unplaced(
                unit,
                "overweight",
                f"Exceeds effective payload limit ({effective_max_payload:,.1f} kg).",
            )
            continue

        orientations = _get_orientations(unit)
        feasible_oris: list[tuple[float, float, float, float, float, float, bool]] = []
        first_ingress_err: tuple[str, str] | None = None
        for ori in orientations:
            ok, code, reason = _check_ingress(ori[3], ori[4], ori[5], container)
            if ok:
                feasible_oris.append(ori)
            elif first_ingress_err is None:
                first_ingress_err = (code, reason)

        if not feasible_oris:
            err_code, err_reason = first_ingress_err or (
                "geometry_exceeded",
                "Exceeds container dimensions or door opening.",
            )
            record_unplaced(unit, err_code, err_reason)
            continue

        best_score = float("inf")
        best_choice: tuple[
            float,
            float,
            float,
            float,
            float,
            float,
            float,
            float,
            float,
            bool,
            list[_PlacedBoxState],
            int,
            list[tuple[str, float]],
            list[tuple[str, float]],
        ] | None = None

        prefer_top = _is_light_fill(unit)
        same_item_xs = (
            [b.x for b in placed if b.item_id == unit.item_id] if strategy == "efficiency" else []
        )
        avg_item_x = sum(same_item_xs) / len(same_item_xs) if same_item_xs else None

        sorted_points = sorted(points, key=lambda p: (p[0], p[2], p[1]))

        for occ_l, occ_w, occ_h, phys_l, phys_w, phys_h, rotated in feasible_oris:
            for px, py, pz in sorted_points:
                if (
                    px + phys_l > container.inner_length_cm + 1e-6
                    or py + phys_w > container.inner_width_cm + 1e-6
                    or pz + phys_h > container.inner_height_cm + 1e-6
                ):
                    continue
                eff_occ_l = min(occ_l, container.inner_length_cm - px)
                eff_occ_w = min(occ_w, container.inner_width_cm - py)
                if eff_occ_l < phys_l - 1e-6 or eff_occ_w < phys_w - 1e-6:
                    continue
                if _collides(px, py, pz, eff_occ_l, eff_occ_w, occ_h, placed):
                    continue

                sup_ok, supporters, stack_layer, load_incs, direct_shares = (
                    _check_support_and_stacking(
                        px,
                        py,
                        pz,
                        phys_l,
                        phys_w,
                        unit,
                        placed,
                        load_above_by_box,
                        strict_heavy_on_bottom=(strategy == "safety"),
                        min_support_ratio=min_support_ratio,
                    )
                )
                if not sup_ok:
                    continue

                top_bonus = -220.0 if (prefer_top and pz > 5.0) else 0.0
                if strategy == "space":
                    score = px * 2.6 + py * 0.15 + pz * 0.12 + top_bonus
                elif strategy == "safety":
                    new_cog_y = (sum_wy + unit.weight_kg * (py + phys_w / 2.0)) / max(
                        1.0, current_weight + unit.weight_kg
                    )
                    lat_pen = abs(new_cog_y - container.inner_width_cm / 2.0) * (
                        6.0 if unit.weight_kg > 150.0 else 1.2
                    )
                    ht_pen = pz * (1.8 if unit.weight_kg > 100.0 else 0.25)
                    score = px * 2.1 + ht_pen + lat_pen + top_bonus
                else:
                    cluster_pen = abs(px - avg_item_x) * 1.1 if avg_item_x is not None else 0.0
                    near_door_bonus = -(px + phys_l) * 1.6 if unit.priority == 1 else 0.0
                    score = px * 2.4 + py * 0.2 + pz * 0.15 + cluster_pen + top_bonus + near_door_bonus

                if score < best_score - 1e-9:
                    best_score = score
                    best_choice = (
                        px,
                        py,
                        pz,
                        eff_occ_l,
                        eff_occ_w,
                        occ_h,
                        phys_l,
                        phys_w,
                        phys_h,
                        rotated,
                        supporters,
                        stack_layer,
                        load_incs,
                        direct_shares,
                    )

        if best_choice is not None:
            (
                px,
                py,
                pz,
                eff_occ_l,
                eff_occ_w,
                occ_h,
                phys_l,
                phys_w,
                phys_h,
                rotated,
                supporters,
                stack_layer,
                load_incs,
                direct_shares,
            ) = best_choice
            box = _PlacedBoxState(
                box_id=unit.box_id,
                item_id=unit.item_id,
                name=unit.name,
                piece_index=unit.piece_index,
                item_quantity=unit.item_quantity,
                package_type=unit.package_type,
                destination_port=unit.destination_port,
                priority=unit.priority,
                color=unit.color,
                x=px,
                y=py,
                z=pz,
                l=phys_l,
                w=phys_w,
                h=phys_h,
                occ_l=eff_occ_l,
                occ_w=eff_occ_w,
                occ_h=occ_h,
                orig_l=unit.orig_l,
                orig_w=unit.orig_w,
                orig_h=unit.orig_h,
                weight_kg=unit.weight_kg,
                rotated=rotated,
                stack_layer=stack_layer,
                stackability=unit.stackability,
                max_load_above_kg=unit.max_load_above_kg,
                fragile=unit.fragile,
                supported_by=[s.box_id for s in supporters],
                support_shares=direct_shares,
            )
            placed.append(box)
            current_weight += unit.weight_kg
            sum_wy += unit.weight_kg * (py + phys_w / 2.0)
            for sup_id, add_kg in load_incs:
                load_above_by_box[sup_id] = load_above_by_box.get(sup_id, 0.0) + add_kg

            top_z = box.z + box.h
            add_point(box.x + box.occ_l, box.y, box.z)
            add_point(box.x, box.y + box.occ_w, box.z)
            add_point(box.x, box.y, top_z)
            add_point(box.x + box.l, box.y, top_z)
            add_point(box.x, box.y + box.w, top_z)
            add_point(box.x + box.occ_l, box.y, 0.0)
            add_point(box.x, box.y + box.occ_w, 0.0)
            add_point(box.x, max(0.0, container.inner_width_cm - box.occ_w), box.z)
            if strategy == "efficiency" and unit.priority == 1:
                add_point(max(0.0, container.inner_length_cm - box.occ_l), box.y, 0.0)

            for other in placed:
                oz = other.z + other.h
                if 0.0 < oz < container.inner_height_cm - 10.0:
                    if other.x <= box.x + box.occ_l < other.x + other.l:
                        add_point(box.x + box.occ_l, other.y, oz)
                    if other.y <= box.y + box.occ_w < other.y + other.w:
                        add_point(other.x, box.y + box.occ_w, oz)
        else:
            reason = (
                "Top-only support surface or max stack layers exhausted."
                if unit.stackability == "top-only"
                else "Insufficient remaining container space or stacking/load-bearing constraints."
            )
            record_unplaced(unit, "space_or_stack_constraint", reason)

    steps, support_violations = _build_topological_steps(placed, container)
    dunnage = _detect_dunnage_recommendations(placed, container)

    requested_units = len(units)
    requested_cbm = sum(u.volume_cm3 for u in units) / 1_000_000.0
    requested_weight = sum(u.weight_kg for u in units)
    placed_cbm = sum(b.volume_cbm for b in placed)
    placed_weight = sum(b.weight_kg for b in placed)
    used_length = max((b.x + b.l for b in placed), default=0.0)

    balance = _compute_weight_balance(placed, container, requested_weight, effective_max_payload)
    unplaced_list = sorted(unplaced_map.values(), key=lambda u: (u["item_id"], u["reason_code"]))
    unplaced_units = sum(int(u["quantity"]) for u in unplaced_list)

    return {
        "data_source": SYNTHETIC_DATA_TAG,
        "strategy": strategy,
        "container": container.to_dict(),
        "parameters": {
            "clearance_cm": round(clearance_cm, 2),
            "effective_max_payload_kg": round(effective_max_payload, 1),
            "min_support_ratio": round(min_support_ratio, 2),
        },
        "summary": {
            "requested_units": requested_units,
            "placed_units": len(placed),
            "unplaced_units": unplaced_units,
            "requested_volume_cbm": round(requested_cbm, 3),
            "placed_volume_cbm": round(placed_cbm, 3),
            "container_volume_cbm": container.inner_volume_cbm,
            "volume_utilization_pct": round((placed_cbm / container.inner_volume_cbm) * 100.0, 1),
            "requested_weight_kg": round(requested_weight, 1),
            "placed_weight_kg": round(placed_weight, 1),
            "effective_max_payload_kg": round(effective_max_payload, 1),
            "weight_utilization_pct": round((placed_weight / effective_max_payload) * 100.0, 1),
            "used_length_cm": round(used_length, 1),
            "remaining_length_cm": round(max(0.0, container.inner_length_cm - used_length), 1),
            "is_overweight_request": requested_weight > effective_max_payload + 1e-6,
            "has_unplaced": unplaced_units > 0,
            "support_violation_count": support_violations,
        },
        "weight_balance": balance,
        "placements": [b.to_dict() for b in placed],
        "unplaced_items": unplaced_list,
        "loading_steps": steps,
        "dunnage_recommendations": dunnage,
    }


def compare_lcl_vs_fcl(
    items: list[CargoItem],
    strategy: LoadingStrategy = "space",
    clearance_cm: float = 1.0,
    max_payload_kg: float | None = None,
    min_support_ratio: float = 0.72,
    tariff: TariffConfig = DEFAULT_TARIFF,
) -> dict[str, Any]:
    """Compare LCL consolidation economics vs 20GP / 40GP / 40HQ FCL options with 3D packing."""
    validate_cargo_items(items)

    total_cbm = sum(
        (it.length_cm * it.width_cm * it.height_cm * it.quantity) / 1_000_000.0 for it in items
    )
    total_weight_kg = sum(it.unit_weight_kg * it.quantity for it in items)
    total_units = sum(it.quantity for it in items)

    # Ocean LCL revenue ton (W/M): greater of CBM or metric tons (1000 kg = 1 W/M)
    chargeable_wm = max(tariff.lcl_min_wm, total_cbm, total_weight_kg / 1000.0)
    lcl_ocean_usd = chargeable_wm * tariff.lcl_rate_per_wm_usd
    lcl_cfs_usd = tariff.lcl_fixed_fee_usd + chargeable_wm * tariff.lcl_var_cfs_per_wm_usd
    lcl_total_usd = lcl_ocean_usd + lcl_cfs_usd

    per_wm_marginal = max(1e-6, tariff.lcl_rate_per_wm_usd + tariff.lcl_var_cfs_per_wm_usd)
    breakeven_cbm: dict[str, float] = {}
    fcl_options: list[dict[str, Any]] = []

    for ctype in ("20GP", "40GP", "40HQ"):
        spec = CONTAINER_SPECS[ctype]
        fcl_unit_rate = tariff.fcl_rate(ctype)
        breakeven_cbm[ctype] = round(
            max(0.0, (fcl_unit_rate - tariff.lcl_fixed_fee_usd) / per_wm_marginal), 2
        )

        plan = plan_lcl_consolidation(
            items=items,
            container_type=ctype,
            strategy=strategy,
            clearance_cm=clearance_cm,
            max_payload_kg=max_payload_kg,
            min_support_ratio=min_support_ratio,
        )
        summary = plan["summary"]
        fits_single = not summary["has_unplaced"]

        # Estimate container count if overflow occurs due to volume/weight (and not hard door rejection)
        hard_dim_reject = any(
            u["reason_code"]
            in (
                "exceeds_inner_length",
                "exceeds_inner_width",
                "exceeds_inner_height",
                "exceeds_door_height",
                "exceeds_door_width",
            )
            for u in plan["unplaced_items"]
        )
        if fits_single:
            containers_needed = 1
        elif hard_dim_reject:
            containers_needed = None
        else:
            est_by_vol = math.ceil(total_cbm / max(1.0, spec.inner_volume_cbm * 0.85))
            est_by_wt = math.ceil(total_weight_kg / max(1.0, summary["effective_max_payload_kg"]))
            containers_needed = max(2, est_by_vol, est_by_wt)

        est_total_usd = (
            round(fcl_unit_rate * containers_needed, 2) if containers_needed is not None else None
        )
        savings_vs_lcl = (
            round(lcl_total_usd - est_total_usd, 2) if est_total_usd is not None else None
        )
        cost_per_cbm = (
            round(est_total_usd / max(total_cbm, 0.01), 2) if est_total_usd is not None else None
        )

        fcl_options.append(
            {
                "container_type": ctype,
                "name": spec.name,
                "fits_single_container": fits_single,
                "feasible_for_cargo_dimensions": not hard_dim_reject,
                "containers_needed": containers_needed,
                "placed_units_single": summary["placed_units"],
                "requested_units": summary["requested_units"],
                "unplaced_units_single": summary["unplaced_units"],
                "volume_utilization_pct": summary["volume_utilization_pct"],
                "weight_utilization_pct": summary["weight_utilization_pct"],
                "is_balanced": plan["weight_balance"]["is_balanced"],
                "unit_rate_usd": round(fcl_unit_rate, 2),
                "estimated_total_usd": est_total_usd,
                "cost_per_cbm_usd": cost_per_cbm,
                "savings_vs_lcl_usd": savings_vs_lcl,
                "breakeven_wm_threshold": breakeven_cbm[ctype],
                "unplaced_reasons": [u["reason"] for u in plan["unplaced_items"]],
            }
        )

    # Choose optimal recommendation: compare LCL against feasible FCL options
    candidates: list[tuple[float, str, str]] = [
        (
            lcl_total_usd,
            "LCL",
            (
                f"Cargo volume ({total_cbm:.2f} CBM / {chargeable_wm:.2f} W/M) is below single-FCL "
                f"breakeven ({breakeven_cbm['20GP']:.1f} W/M for 20GP); LCL minimizes total freight spend."
            ),
        )
    ]
    for opt in fcl_options:
        if opt["feasible_for_cargo_dimensions"] and opt["estimated_total_usd"] is not None:
            ctype = opt["container_type"]
            count = opt["containers_needed"]
            label = ctype if count == 1 else f"{count}x{ctype}"
            if opt["fits_single_container"]:
                rationale = (
                    f"1 x {ctype} fits all {total_units} pieces ({opt['volume_utilization_pct']}% vol, "
                    f"{opt['weight_utilization_pct']}% wt) at ${opt['estimated_total_usd']:,.0f} "
                    f"vs LCL ${lcl_total_usd:,.0f}."
                )
            else:
                rationale = (
                    f"{count} x {ctype} estimated at ${opt['estimated_total_usd']:,.0f} "
                    f"vs LCL ${lcl_total_usd:,.0f} (single container overflow)."
                )
            candidates.append((float(opt["estimated_total_usd"]), label, rationale))

    candidates.sort(key=lambda c: c[0])
    best_cost, rec_mode, rec_rationale = candidates[0]

    return {
        "rate_basis": SYNTHETIC_RATE_TAG,
        "disclaimer": SYNTHETIC_RATE_DISCLAIMER,
        "shipment_totals": {
            "total_units": total_units,
            "total_volume_cbm": round(total_cbm, 3),
            "total_weight_kg": round(total_weight_kg, 1),
            "chargeable_wm": round(chargeable_wm, 3),
            "chargeable_basis": "weight_ton"
            if (total_weight_kg / 1000.0) > total_cbm
            else "volume_cbm",
        },
        "lcl_estimate": {
            "chargeable_wm": round(chargeable_wm, 3),
            "ocean_freight_usd": round(lcl_ocean_usd, 2),
            "cfs_and_docs_usd": round(lcl_cfs_usd, 2),
            "estimated_total_usd": round(lcl_total_usd, 2),
            "cost_per_cbm_usd": round(lcl_total_usd / max(total_cbm, 0.01), 2),
        },
        "breakeven_wm_thresholds": breakeven_cbm,
        "fcl_options": fcl_options,
        "recommendation": {
            "mode": rec_mode,
            "estimated_total_usd": round(best_cost, 2),
            "savings_vs_lcl_usd": round(lcl_total_usd - best_cost, 2),
            "rationale": rec_rationale,
        },
        "tariff": tariff.to_dict(),
    }


def get_lcl_presets() -> list[dict[str, Any]]:
    """Return 3 synthetic ocean-export LCL consolidation presets (zero real customer data)."""
    presets_raw: list[tuple[str, str, str, ContainerType, LoadingStrategy, str, str, list[CargoItem]]] = [
        (
            "machinery_consolidation_20gp",
            "Machinery & Electronics Mix (20GP)",
            (
                "Synthetic export consolidation combining heavy floor-base transmission crates, "
                "wrapped industrial pallets, fragile top-stack sensor cartons, and a non-stackable "
                "calibration skid prioritized near the container door."
            ),
            "20GP",
            "safety",
            "CNSHA",
            "DEHAM",
            [
                CargoItem(
                    item_id="SYN-MCH-01",
                    name="Heavy Gearbox Wooden Crate",
                    length_cm=105,
                    width_cm=90,
                    height_cm=55,
                    quantity=4,
                    unit_weight_kg=540.0,
                    package_type="W/C",
                    stackable=True,
                    max_stack_layers=2,
                    max_load_above_kg=750.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=5,
                    destination_port="DEHAM",
                    color="#38BDF8",
                ),
                CargoItem(
                    item_id="SYN-MCH-02",
                    name="Wrapped Spare Parts Pallet",
                    length_cm=115,
                    width_cm=105,
                    height_cm=140,
                    quantity=6,
                    unit_weight_kg=420.0,
                    package_type="PLT",
                    stackable=True,
                    max_stack_layers=2,
                    max_load_above_kg=320.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=4,
                    destination_port="DEHAM",
                    color="#34D399",
                ),
                CargoItem(
                    item_id="SYN-MCH-03",
                    name="Sensor Module Cartons (Light/Fragile)",
                    length_cm=60,
                    width_cm=50,
                    height_cm=45,
                    quantity=48,
                    unit_weight_kg=10.5,
                    package_type="CTN",
                    stackable=True,
                    stackability="stackable",
                    max_stack_layers=4,
                    max_load_above_kg=60.0,
                    fragile=True,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=3,
                    destination_port="DEHAM",
                    color="#F59E0B",
                ),
                CargoItem(
                    item_id="SYN-MCH-04",
                    name="Precision Calibration Unit (Non-Stackable)",
                    length_cm=95,
                    width_cm=85,
                    height_cm=90,
                    quantity=1,
                    unit_weight_kg=480.0,
                    package_type="W/C",
                    stackable=False,
                    stackability="non-stackable",
                    max_stack_layers=1,
                    max_load_above_kg=0.0,
                    fragile=True,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=1,
                    destination_port="DEHAM",
                    color="#A78BFA",
                ),
            ],
        ),
        (
            "multipallet_highcube_benchmark",
            "Multi-Pallet & Tall Rack Benchmark (40HQ vs 20GP/40GP)",
            (
                "Synthetic multi-shipper retail & warehouse consolidation featuring standard ISO "
                "pallets, replenishment cartons, and 236 cm tall display racks that exceed 20GP/40GP "
                "door height (228 cm) and demonstrate 40HQ equipment selection."
            ),
            "40HQ",
            "space",
            "CNNGB",
            "NLRTM",
            [
                CargoItem(
                    item_id="SYN-PLT-01",
                    name="Standard ISO Consumer Pallet",
                    length_cm=120,
                    width_cm=100,
                    height_cm=125,
                    quantity=12,
                    unit_weight_kg=380.0,
                    package_type="PLT",
                    stackable=True,
                    max_stack_layers=2,
                    max_load_above_kg=420.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=4,
                    destination_port="NLRTM",
                    color="#38BDF8",
                ),
                CargoItem(
                    item_id="SYN-PLT-02",
                    name="High-Cube Display Rack Frame (236cm)",
                    length_cm=115,
                    width_cm=95,
                    height_cm=236,
                    quantity=4,
                    unit_weight_kg=290.0,
                    package_type="W/C",
                    stackable=False,
                    stackability="non-stackable",
                    max_stack_layers=1,
                    max_load_above_kg=0.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=3,
                    destination_port="NLRTM",
                    color="#F472B6",
                ),
                CargoItem(
                    item_id="SYN-PLT-03",
                    name="Apparel & Footwear Master Cartons",
                    length_cm=60,
                    width_cm=45,
                    height_cm=42,
                    quantity=48,
                    unit_weight_kg=12.0,
                    package_type="CTN",
                    stackable=True,
                    max_stack_layers=5,
                    max_load_above_kg=80.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=2,
                    destination_port="NLRTM",
                    color="#34D399",
                ),
                CargoItem(
                    item_id="SYN-PLT-04",
                    name="Priority Transshipment Boxes",
                    length_cm=70,
                    width_cm=55,
                    height_cm=50,
                    quantity=10,
                    unit_weight_kg=18.5,
                    package_type="CTN",
                    stackable=True,
                    max_stack_layers=3,
                    max_load_above_kg=60.0,
                    fragile=True,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=1,
                    destination_port="BEANR",
                    color="#F59E0B",
                ),
            ],
        ),
        (
            "heavy_nonstack_constraints",
            "Heavy & Non-Stackable Constraints (LCL vs 20GP)",
            (
                "Synthetic sub-container consolidation (~11.6 CBM, 6.2 tons) mixing non-stackable "
                "hydraulic pump skids, fragile laboratory enclosures with tight top-load caps, and "
                "lightweight accessory cartons near the LCL/20GP breakeven zone."
            ),
            "20GP",
            "efficiency",
            "CNSHA",
            "SGSIN",
            [
                CargoItem(
                    item_id="SYN-HVY-01",
                    name="Hydraulic Pump Steel Skid (Non-Stackable)",
                    length_cm=130,
                    width_cm=105,
                    height_cm=105,
                    quantity=4,
                    unit_weight_kg=1150.0,
                    package_type="W/C",
                    stackable=False,
                    stackability="non-stackable",
                    max_stack_layers=1,
                    max_load_above_kg=0.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=5,
                    destination_port="SGSIN",
                    color="#FB923C",
                ),
                CargoItem(
                    item_id="SYN-HVY-02",
                    name="Fragile Optical Enclosure Crate",
                    length_cm=110,
                    width_cm=95,
                    height_cm=115,
                    quantity=2,
                    unit_weight_kg=310.0,
                    package_type="W/C",
                    stackable=True,
                    max_stack_layers=1,
                    max_load_above_kg=40.0,
                    fragile=True,
                    allow_rotation=False,
                    keep_upright=True,
                    priority=2,
                    destination_port="SGSIN",
                    color="#A78BFA",
                ),
                CargoItem(
                    item_id="SYN-HVY-03",
                    name="Seal Kit & Valve Cartons",
                    length_cm=55,
                    width_cm=45,
                    height_cm=40,
                    quantity=24,
                    unit_weight_kg=14.0,
                    package_type="CTN",
                    stackable=True,
                    max_stack_layers=4,
                    max_load_above_kg=60.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=1,
                    destination_port="SGSIN",
                    color="#2DD4BF",
                ),
                CargoItem(
                    item_id="SYN-HVY-04",
                    name="Heavy Counterweight Base Pallet",
                    length_cm=100,
                    width_cm=100,
                    height_cm=65,
                    quantity=2,
                    unit_weight_kg=740.0,
                    package_type="PLT",
                    stackable=True,
                    max_stack_layers=2,
                    max_load_above_kg=500.0,
                    fragile=False,
                    allow_rotation=True,
                    keep_upright=True,
                    priority=4,
                    destination_port="SGSIN",
                    color="#38BDF8",
                ),
            ],
        ),
    ]

    result: list[dict[str, Any]] = []
    for preset_id, title, description, ctype, strat, pol, pod, cargo_items in presets_raw:
        total_cbm = sum(
            (c.length_cm * c.width_cm * c.height_cm * c.quantity) / 1_000_000.0
            for c in cargo_items
        )
        total_wt = sum(c.unit_weight_kg * c.quantity for c in cargo_items)
        total_pcs = sum(c.quantity for c in cargo_items)
        result.append(
            {
                "preset_id": preset_id,
                "title": title,
                "description": description,
                "data_source": SYNTHETIC_DATA_TAG,
                "origin_port": pol,
                "destination_port": pod,
                "recommended_container_type": ctype,
                "recommended_strategy": strat,
                "total_units": total_pcs,
                "total_volume_cbm": round(total_cbm, 3),
                "total_weight_kg": round(total_wt, 1),
                "items": [c.to_dict() for c in cargo_items],
            }
        )
    return result
