"""ChainCopilot V2.4 — P1 Freight Forwarding Exception Remediation Engine.

Models Tianjin-to-Europe (CNTSN -> NLRTM/DEHAM) LCL freight forwarding orders
built deterministically on the 147 interior DataCo test days (2017-09-06..2018-01-30,
9,766 orders) using clearly labeled illustrative sample business parameters.

Key capabilities:
1. Strictly causal order enrichment (using train-only delay probabilities) and
   chronological intraday primary allocation sorted by `(order_hour, order_id)`.
2. All 6 remediation actions (A-F):
   - A: WAIT_SLOT_RELEASE (Wait for original carrier slot release)
   - B: SWITCH_CARRIER (Switch to alternate ocean carrier)
   - C: BUY_SPOT_SLOTS (Buy extra spot ocean slots)
   - D: DEFER_NEXT_SAILING (Defer to next weekly sailing)
   - E: SPLIT_SHIPMENT (Split urgent vs deferred cargo)
   - F: SEA_TO_AIR (Sea-to-air cargo conversion)
3. Daily OR-Tools CP-SAT (and optional HiGHS MILP / greedy heuristic / no-remediation)
   remediation optimizer respecting pool slot caps, air chargeable-weight kg cap,
   remediation budget, Action E/F eligibility, and SOP-02-adapted approval caps.
4. Reusable stress/buffer hooks (`capacity_overrides`, `rate_multipliers`,
   `disabled_actions`, `prebooked_buffers`, `demand_multiplier`, `sailing_cancelled`)
   so P2 CVaR optimization builds directly on P1 without duplicating business rules.
5. Fixed-Denominator Contracted Revenue & Unresolved Accounting Convention across
   all 147 interior test days (`days_evaluated == 147`, zero skipped days).
"""

from __future__ import annotations

import math
import time
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from typing import Any, Literal

import numpy as np
import pandas as pd
from ortools.sat.python import cp_model
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

from src.config import settings
from src.data.leakage_audit import SHIPPING_MODE_TIERS as TIERS
from src.reasoning.dispatch import MODE, SLA, inputs
from src.reasoning.validation import chronological_panel

# =============================================================================
# Sample Business Parameter Disclosures (Non-Negotiable)
# =============================================================================

IS_SAMPLE_BUSINESS_PARAMETERS = True
PARAMETER_SOURCE = "illustrative_tianjin_europe_sample"
SAMPLE_PARAMETERS_NOTICE = (
    "Illustrative Tianjin-to-Europe (CNTSN -> NLRTM/DEHAM) LCL freight forwarding "
    "sample business parameters (buying/selling rates, CBM/chargeable weight, carrier "
    "pools, and Tianjin-Europe LCL approval thresholds $35/$150/>$150 adapted from SOP-02 "
    "domestic parcel tiers) used until authorized production rate cards are provided."
)

LANE_NAME = "CNTSN -> NLRTM/DEHAM"
ACTION_CODES: tuple[str, ...] = ("A", "B", "C", "D", "E", "F")

ACTION_METADATA: dict[str, dict[str, Any]] = {
    "A": {
        "code": "A",
        "name": "WAIT_SLOT_RELEASE",
        "label": "Wait for Original Carrier Slot Release",
        "transit_delta_days": 3,
        "pool_key": "wait_standby_slots",
        "risk_multiplier": 0.95,
    },
    "B": {
        "code": "B",
        "name": "SWITCH_CARRIER",
        "label": "Switch Carrier",
        "transit_delta_days": 1,
        "pool_key": "alt_carrier_slots",
        "risk_multiplier": 0.65,
    },
    "C": {
        "code": "C",
        "name": "BUY_SPOT_SLOTS",
        "label": "Buy Extra Spot Slots",
        "transit_delta_days": 0,
        "pool_key": "spot_slots",
        "risk_multiplier": 0.45,
    },
    "D": {
        "code": "D",
        "name": "DEFER_NEXT_SAILING",
        "label": "Defer to Next Sailing",
        "transit_delta_days": 7,
        "pool_key": "next_sailing_slots",
        "risk_multiplier": 1.00,
    },
    "E": {
        "code": "E",
        "name": "SPLIT_SHIPMENT",
        "label": "Split Cargo Shipment",
        "transit_delta_days": 4,
        "weighted_transit_delta_days": 3.5,
        "pool_key": "split_express_slots",
        "risk_multiplier": 0.50,
    },
    "F": {
        "code": "F",
        "name": "SEA_TO_AIR",
        "label": "Sea-to-Air Conversion",
        "transit_delta_days": "-(promised_transit_days - 5)",
        "pool_key": "air_conversion_slots",
        "target_air_transit_days": 5,
        "fixed_residual_risk": 0.03,
    },
}

PRIMARY_SLOT_CAPS: dict[str, int] = {
    "Standard Class": 60,
    "Second Class": 35,
    "First Class": 35,
    "Same Day": 8,
}

PRIMARY_CBM_CAPS: dict[str, float] = {
    "Standard Class": 140.0,
    "Second Class": 80.0,
    "First Class": 80.0,
    "Same Day": 18.0,
}

TIER_CUTOFFS: dict[str, int] = {
    "Standard Class": 23,
    "Second Class": 21,
    "First Class": 18,
    "Same Day": 14,
}

PROMISED_TRANSIT_DAYS: dict[str, int] = {
    "Standard Class": 32,
    "Second Class": 26,
    "First Class": 21,
    "Same Day": 14,
}

BASE_DOC_FEE_USD: dict[str, float] = {
    "Standard Class": 35.0,
    "Second Class": 45.0,
    "First Class": 55.0,
    "Same Day": 75.0,
}

OCEAN_BUY_PER_CBM_USD: dict[str, float] = {
    "Standard Class": 145.0,
    "Second Class": 175.0,
    "First Class": 215.0,
    "Same Day": 295.0,
}

TARGET_MARGIN_RATE: dict[str, float] = {
    "P1_VIP": 0.25,
    "P2_CORPORATE": 0.23,
    "P3_STANDARD": 0.20,
}

CUSTOMER_SERVICE_FEE_USD: dict[str, float] = {
    "P1_VIP": 18.0,
    "P2_CORPORATE": 12.0,
    "P3_STANDARD": 8.0,
}

UNFULFILLED_PENALTY_FACTOR: dict[str, float] = {
    "P1_VIP": 1.50,
    "P2_CORPORATE": 1.35,
    "P3_STANDARD": 1.25,
}

BREACH_EXPOSURE_MULT: dict[str, float] = {
    "P1_VIP": 1.15,
    "P2_CORPORATE": 0.90,
    "P3_STANDARD": 0.65,
}

DEFAULT_REMEDIATION_POOLS: dict[str, float] = {
    "wait_standby_slots": 6,
    "alt_carrier_slots": 8,
    "spot_slots": 6,
    "next_sailing_slots": 20,
    "split_express_slots": 4,
    "air_conversion_slots": 4,
    "air_conversion_kg_cap": 3500.0,
    "daily_remediation_budget_usd": 1200.0,
}

APPROVAL_LIMITS: dict[str, Any] = {
    "auto_max_extra_cost_usd": 35.0,
    "supervisor_max_extra_cost_usd": 150.0,
    "max_supervisor_approvals": 8,
    "max_manager_approvals": 4,
    "note": (
        "Tianjin-Europe LCL sample thresholds (Auto <=$35, Supervisor $35-$150 max 8/day, "
        "Manager >$150 or Action F max 4/day) adapted from SOP-02 §2.2 domestic parcel tiers."
    ),
}

# Deterministic sample category CBM/unit and cargo density (kg/CBM) mappings
DEFAULT_UNIT_CBM = 0.65
DEFAULT_DENSITY_KG_PER_CBM = 280.0

CATEGORY_UNIT_CBM: dict[str, float] = {
    "As Seen on  TV!": 0.45,
    "Baby ": 0.55,
    "Basketball": 0.70,
    "Books ": 0.45,
    "Boxing & MMA": 0.75,
    "CDs ": 0.40,
    "Cameras ": 0.42,
    "Camping & Hiking": 0.85,
    "Cardio Equipment": 0.95,
    "Children's Clothing": 0.50,
    "Cleats": 0.55,
    "Computers": 0.50,
    "Consumer Electronics": 0.48,
    "Crafts": 0.50,
    "DVDs": 0.40,
    "Fishing": 0.80,
    "Fitness Accessories": 0.72,
    "Garden": 0.85,
    "Golf Gloves": 0.45,
    "Golf Shoes": 0.55,
    "Health and Beauty": 0.48,
    "Hockey": 0.78,
    "Hunting & Shooting": 0.82,
    "Indoor/Outdoor Games": 0.75,
    "Kids' Golf Clubs": 0.70,
    "Lacrosse": 0.75,
    "Men's Clothing": 0.55,
    "Men's Footwear": 0.58,
    "Men's Golf Clubs": 0.80,
    "Music": 0.42,
    "Pet Supplies": 0.65,
    "Shop By Sport": 0.70,
    "Soccer": 0.65,
    "Sporting Goods": 0.75,
    "Strength Training": 0.90,
    "Toys": 0.62,
    "Trade-In": 0.55,
    "Video Games": 0.42,
    "Water Sports": 0.88,
    "Women's Apparel": 0.52,
    "Women's Clothing": 0.52,
    "Women's Golf Clubs": 0.78,
}

CATEGORY_DENSITY_KG_PER_CBM: dict[str, float] = {
    "Books ": 360.0,
    "Cameras ": 250.0,
    "Camping & Hiking": 240.0,
    "Cardio Equipment": 370.0,
    "Computers": 290.0,
    "Consumer Electronics": 270.0,
    "Fishing": 230.0,
    "Garden": 310.0,
    "Men's Footwear": 260.0,
    "Strength Training": 380.0,
    "Water Sports": 220.0,
    "Women's Apparel": 235.0,
}

SAMPLE_BUSINESS_PARAMETERS: dict[str, Any] = {
    "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
    "parameter_source": PARAMETER_SOURCE,
    "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
    "lane": LANE_NAME,
    "currency": "USD",
    "primary_slot_caps": dict(PRIMARY_SLOT_CAPS),
    "primary_cbm_caps": dict(PRIMARY_CBM_CAPS),
    "tier_cutoffs": dict(TIER_CUTOFFS),
    "promised_transit_days": dict(PROMISED_TRANSIT_DAYS),
    "base_doc_fee_usd": dict(BASE_DOC_FEE_USD),
    "ocean_buy_per_cbm_usd": dict(OCEAN_BUY_PER_CBM_USD),
    "target_margin_rate": dict(TARGET_MARGIN_RATE),
    "customer_service_fee_usd": dict(CUSTOMER_SERVICE_FEE_USD),
    "unfulfilled_penalty_factor": dict(UNFULFILLED_PENALTY_FACTOR),
    "remediation_pools": dict(DEFAULT_REMEDIATION_POOLS),
    "approval_limits": dict(APPROVAL_LIMITS),
    "high_delay_risk_threshold": 0.70,
    "iata_volumetric_kg_per_cbm": 167.0,
    "air_rate_per_chargeable_kg_usd": 1.85,
    "actions": ACTION_METADATA,
}

_POOL_ACTION_MAP: dict[str, str] = {
    "A": "wait_standby_slots",
    "B": "alt_carrier_slots",
    "C": "spot_slots",
    "D": "next_sailing_slots",
    "E": "split_express_slots",
    "F": "air_conversion_slots",
}

_PRIORITY_RANK: dict[str, int] = {
    "P1_VIP": 0,
    "P2_CORPORATE": 1,
    "P3_STANDARD": 2,
}

_TEST_ORDER_FIELDS: tuple[str, ...] = (
    "order_id",
    "order_date",
    MODE,
    SLA,
    "order_hour",
    "Market",
    "Order Region",
    "Category Name",
    "Customer Segment",
    "Order Item Quantity",
    "item_count",
    "Sales",
)


def classify_customer_priority(customer_segment: str, sales_usd: float, shipping_mode: str) -> str:
    if (customer_segment == "Corporate" and sales_usd >= 500.0) or shipping_mode == "Same Day":
        return "P1_VIP"
    if customer_segment == "Corporate":
        return "P2_CORPORATE"
    return "P3_STANDARD"


def enrich_order(row: dict[str, Any], rates: dict[tuple[str, bool, int], tuple[float, int]]) -> dict[str, Any]:
    """Deterministically enrich a single DataCo order into a Tianjin->Europe freight record."""
    mode = str(row[MODE])
    if mode not in TIERS:
        raise ValueError(f"Unsupported shipping mode: {mode!r}")
    order_date_str = str(row["order_date"])
    day_str = order_date_str[:10]
    order_hour = int(row["order_hour"])
    scheduled_days = int(row[SLA])
    category = str(row["Category Name"])
    segment = str(row.get("Customer Segment", "Consumer"))
    qty = max(1, int(row.get("Order Item Quantity", 1)))
    item_count = max(1, int(row.get("item_count", 1)))
    sales_usd = round(float(row["Sales"]), 2)

    unit_cbm = CATEGORY_UNIT_CBM.get(category, DEFAULT_UNIT_CBM)
    cbm = round(max(0.45, qty * unit_cbm * (1.0 + 0.05 * (item_count - 1))), 2)
    density = CATEGORY_DENSITY_KG_PER_CBM.get(category, DEFAULT_DENSITY_KG_PER_CBM)
    gross_weight_kg = round(cbm * density, 1)
    chargeable_weight_kg = round(max(gross_weight_kg, cbm * 167.0), 1)
    ocean_revenue_ton = round(max(cbm, gross_weight_kg / 1000.0), 3)

    priority = classify_customer_priority(segment, sales_usd, mode)
    buying_rate = round(BASE_DOC_FEE_USD[mode] + cbm * OCEAN_BUY_PER_CBM_USD[mode], 2)
    selling_rate = round(
        buying_rate * (1.0 + TARGET_MARGIN_RATE[priority]) + CUSTOMER_SERVICE_FEE_USD[priority],
        2,
    )
    baseline_gross_profit = round(selling_rate - buying_rate, 2)
    baseline_gross_margin_pct = round(baseline_gross_profit / selling_rate * 100.0, 2)

    cutoff = TIER_CUTOFFS[mode]
    etd_offset = 2 if order_hour > cutoff else 1
    etd_date = date.fromisoformat(day_str) + timedelta(days=etd_offset)
    promised_transit = PROMISED_TRANSIT_DAYS[mode]
    eta_date = etd_date + timedelta(days=promised_transit)

    base_delay_risk = round(float(rates[mode, order_hour >= 12, scheduled_days][0]), 4)

    return {
        "order_id": str(row["order_id"]),
        "order_date": order_date_str,
        "day": day_str,
        "order_hour": order_hour,
        "shipping_mode": mode,
        "scheduled_days": scheduled_days,
        "market": str(row["Market"]),
        "order_region": str(row["Order Region"]),
        "category_name": category,
        "customer_segment": segment,
        "quantity": qty,
        "item_count": item_count,
        "sales_usd": sales_usd,
        "cbm": cbm,
        "gross_weight_kg": gross_weight_kg,
        "chargeable_weight_kg": chargeable_weight_kg,
        "ocean_revenue_ton": ocean_revenue_ton,
        "buying_rate": buying_rate,
        "selling_rate": selling_rate,
        "baseline_gross_profit": baseline_gross_profit,
        "baseline_gross_margin_pct": baseline_gross_margin_pct,
        "etd": etd_date.isoformat(),
        "eta": eta_date.isoformat(),
        "original_eta": eta_date.isoformat(),
        "promised_transit_days": promised_transit,
        "customer_priority": priority,
        "base_delay_risk": base_delay_risk,
        "lane": LANE_NAME,
        "carrier_capacity": {
            "primary_tier_slot_cap": PRIMARY_SLOT_CAPS[mode],
            "primary_tier_cbm_cap": PRIMARY_CBM_CAPS[mode],
            "tier_cutoff_hour": cutoff,
            "remediation_pools": dict(DEFAULT_REMEDIATION_POOLS),
        },
    }


@lru_cache(maxsize=1)
def _load_enriched_panel_cached() -> tuple[tuple[str, ...], dict[str, tuple[dict[str, Any], ...]]]:
    cp = chronological_panel()
    test_interior_days = tuple(cp["test_interior_days"])
    rates, _, _ = inputs()

    test_df = pd.read_csv(settings.processed_path / "test.csv", usecols=list(_TEST_ORDER_FIELDS))
    test_df["day"] = test_df["order_date"].str[:10]
    day_set = set(test_interior_days)
    sub = test_df[test_df["day"].isin(day_set)].copy()
    sub = sub.sort_values(["day", "order_hour", "order_id"], kind="mergesort")

    by_day: dict[str, tuple[dict[str, Any], ...]] = {}
    for d, grp in sub.groupby("day", sort=True):
        enriched = [enrich_order(rec, rates) for rec in grp.to_dict("records")]
        enriched.sort(key=lambda o: (o["order_hour"], o["order_id"]))
        by_day[str(d)] = tuple(enriched)

    if len(by_day) != len(test_interior_days):
        missing = sorted(day_set - set(by_day.keys()))
        raise RuntimeError(f"Missing enriched orders for test interior days: {missing}")
    return test_interior_days, by_day


def get_test_interior_days() -> list[str]:
    days, _ = _load_enriched_panel_cached()
    return list(days)


def load_enriched_test_orders_by_day() -> dict[str, list[dict[str, Any]]]:
    """Return deep-copied enriched orders keyed by the 147 interior test days."""
    _, by_day = _load_enriched_panel_cached()
    return {d: [dict(o) for o in orders] for d, orders in by_day.items()}


def _apply_demand_multiplier(
    orders: list[dict[str, Any]],
    demand_multiplier: float,
) -> list[dict[str, Any]]:
    """Deterministically scale order volume by `demand_multiplier` without future leakage."""
    if abs(demand_multiplier - 1.0) <= 1e-9:
        return [dict(o) for o in orders]
    if demand_multiplier <= 0.0:
        raise ValueError(f"demand_multiplier must be > 0, got {demand_multiplier}")

    sorted_base = sorted(orders, key=lambda o: (o["order_hour"], o["order_id"]))
    n = len(sorted_base)
    if n == 0:
        return []

    target_n = max(1, round(n * demand_multiplier))
    if target_n <= n:
        # Deterministic strided subsample
        indices = [min(n - 1, int(i * n / target_n)) for i in range(target_n)]
        out = [dict(sorted_base[idx]) for idx in indices]
        out.sort(key=lambda o: (o["order_hour"], o["order_id"]))
        return out

    out = [dict(o) for o in sorted_base]
    extra_needed = target_n - n
    copy_idx = 1
    while extra_needed > 0:
        take = min(n, extra_needed)
        # Evenly strided deterministic indices across intraday arrivals
        if take == n:
            chosen_indices = list(range(n))
        else:
            chosen_indices = [int(i * n / take) for i in range(take)]
        for k, idx in enumerate(chosen_indices):
            clone = dict(sorted_base[idx])
            clone["order_id"] = f"{clone['order_id']}-SURGE{copy_idx}-{k:03d}"
            out.append(clone)
        extra_needed -= take
        copy_idx += 1

    out.sort(key=lambda o: (o["order_hour"], o["order_id"]))
    return out


def allocate_primary_day(
    orders: list[dict[str, Any]],
    *,
    primary_slot_caps: dict[str, int] | None = None,
    primary_cbm_caps: dict[str, float] | None = None,
    sailing_cancelled: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Strictly causal primary ocean allocation sorted by `(order_hour, order_id)` ascending."""
    ordered = sorted(orders, key=lambda o: (o["order_hour"], o["order_id"]))
    slot_caps = dict(primary_slot_caps or PRIMARY_SLOT_CAPS)
    cbm_caps = dict(primary_cbm_caps or PRIMARY_CBM_CAPS)

    if sailing_cancelled:
        slot_caps = {m: max(1, math.floor(cap * 0.25)) for m, cap in slot_caps.items()}
        cbm_caps = {m: round(cap * 0.25, 2) for m, cap in cbm_caps.items()}

    rem_slots = dict(slot_caps)
    rem_cbm = dict(cbm_caps)

    normal_allocation: list[dict[str, Any]] = []
    exception_queue: list[dict[str, Any]] = []

    for o in ordered:
        mode = o["shipping_mode"]
        cutoff = TIER_CUTOFFS[mode]
        if rem_slots[mode] < 1:
            reason = "sailing_cancelled" if sailing_cancelled else "slot_shortage"
        elif rem_cbm[mode] + 1e-9 < o["cbm"]:
            reason = "cbm_cap_shortage"
        elif o["order_hour"] > cutoff:
            reason = "cutoff_missed"
        elif o["base_delay_risk"] >= 0.70 and mode != "Same Day":
            reason = "high_delay_risk"
        else:
            reason = ""

        if not reason:
            rem_slots[mode] -= 1
            rem_cbm[mode] = round(rem_cbm[mode] - o["cbm"], 2)
            rec = dict(o)
            rec.update(
                {
                    "status": "NORMAL",
                    "action": "NORMAL",
                    "action_code": "NORMAL",
                    "action_label": "Normal Primary Allocation",
                    "exception_reason": None,
                    "remediated_eta": o["original_eta"],
                    "transit_delta_days": 0,
                    "residual_delay_risk": o["base_delay_risk"],
                    "extra_cost_usd": 0.0,
                    "sla_penalty_usd": 0.0,
                    "unfulfilled_penalty_usd": 0.0,
                    "gross_profit_usd": o["baseline_gross_profit"],
                    "gross_margin_pct": o["baseline_gross_margin_pct"],
                    "approval_authority": "None (Primary Allocation)",
                    "approval_status": "PRIMARY_ALLOCATED",
                    "used_prebooked_buffer": False,
                }
            )
            normal_allocation.append(rec)
        else:
            exc = dict(o)
            exc["exception_reason"] = reason
            exception_queue.append(exc)

    primary_diag = {
        "effective_slot_caps": slot_caps,
        "effective_cbm_caps": cbm_caps,
        "remaining_slots": rem_slots,
        "remaining_cbm": rem_cbm,
    }
    return normal_allocation, exception_queue, primary_diag


def _compute_sop03_sla_penalty(
    selling_rate: float,
    priority: str,
    transit_delta_days: int,
) -> float:
    """Compute deterministic SOP-03 §3.2 transit-delay SLA compensation."""
    if transit_delta_days <= 0:
        return 0.0
    if transit_delta_days <= 2:
        if priority in ("P1_VIP", "P2_CORPORATE"):
            return round(min(50.0, selling_rate * 0.05), 2)
        return 0.0
    if transit_delta_days <= 4:
        if priority in ("P1_VIP", "P2_CORPORATE"):
            return round(min(150.0, selling_rate * 0.15), 2)
        return round(min(150.0, max(15.0, selling_rate * 0.10)), 2)
    # 5+ days delay
    if priority == "P1_VIP":
        return round(min(250.0, selling_rate * 0.20), 2)
    if priority == "P2_CORPORATE":
        return round(min(200.0, selling_rate * 0.18), 2)
    return round(min(150.0, selling_rate * 0.15), 2)


def classify_approval_authority(action_code: str, extra_cost_usd: float) -> tuple[str, str]:
    """Classify Tianjin-Europe LCL sample approval tier (adapted from SOP-02 §2.2)."""
    if action_code == "F" or extra_cost_usd > APPROVAL_LIMITS["supervisor_max_extra_cost_usd"]:
        return "Regional Ops Manager", "MANAGER_APPROVED"
    if extra_cost_usd > APPROVAL_LIMITS["auto_max_extra_cost_usd"]:
        return "Shift Supervisor", "SUPERVISOR_APPROVED"
    return "Ops Specialist (Auto)", "AUTO_APPROVED"


def generate_action_options(
    order: dict[str, Any],
    *,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] = frozenset(),
    sailing_cancelled: bool = False,
    allow_reserved_spot: bool = False,
    allow_reserved_air: bool = False,
) -> list[dict[str, Any]]:
    """Generate all feasible remediation option specs for an exception order.

    Returns a list of option dicts. When spot/air rate multipliers > 1.0 and
    pre-booked reserved capacity exists (`allow_reserved_spot` / `allow_reserved_air`),
    also emits locked-rate `*_RESERVED` variants (`action_code` still `"C"` / `"F"`).
    """
    rm = dict(rate_multipliers or {})
    mult_a = float(rm.get("A", 1.0))
    mult_b = float(rm.get("B", 1.0))
    mult_c = float(rm.get("C", 1.0))
    mult_d = float(rm.get("D", 1.0))
    mult_e = float(rm.get("E", 1.0))
    mult_f = float(rm.get("F", 1.0))

    cbm = float(order["cbm"])
    cw = float(order["chargeable_weight_kg"])
    buying = float(order["buying_rate"])
    selling = float(order["selling_rate"])
    priority = str(order["customer_priority"])
    sales_usd = float(order["sales_usd"])
    risk = float(order["base_delay_risk"])
    orig_eta_date = date.fromisoformat(str(order["original_eta"]))
    etd_date = date.fromisoformat(str(order["etd"]))
    promised_days = int(order["promised_transit_days"])

    breach_exposure = selling * BREACH_EXPOSURE_MULT[priority] + sales_usd * 0.25
    exp_ocean_breach_penalty = risk * breach_exposure

    sla_d_days = 10 if sailing_cancelled else 7
    sla_d = _compute_sop03_sla_penalty(selling, priority, sla_d_days)
    sla_a = _compute_sop03_sla_penalty(selling, priority, 3)
    sla_b = _compute_sop03_sla_penalty(selling, priority, 1)

    options: list[dict[str, Any]] = []

    def _make_opt(
        option_id: str,
        action_code: str,
        extra_cost: float,
        transit_delta: int,
        sla_pen: float,
        res_risk: float,
        *,
        used_reserved: bool = False,
        extra_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        extra_cost_r = round(extra_cost, 2)
        sla_r = round(sla_pen, 2)
        authority, app_status = classify_approval_authority(action_code, extra_cost_r)
        rem_eta = (orig_eta_date + timedelta(days=transit_delta)).isoformat()
        meta = ACTION_METADATA[action_code]
        obj_cost = round(extra_cost_r + sla_r + res_risk * breach_exposure, 4)
        opt = {
            "option_id": option_id,
            "action_code": action_code,
            "action": meta["name"],
            "action_label": meta["label"],
            "extra_cost_usd": extra_cost_r,
            "sla_penalty_usd": sla_r,
            "residual_delay_risk": round(res_risk, 4),
            "transit_delta_days": transit_delta,
            "remediated_eta": rem_eta,
            "approval_authority": authority,
            "approval_status": app_status,
            "used_prebooked_buffer": used_reserved,
            "breach_exposure_usd": round(breach_exposure, 2),
            "solver_obj_cost_usd": obj_cost,
        }
        if extra_fields:
            opt.update(extra_fields)
        return opt

    # A: WAIT_SLOT_RELEASE (unavailable when sailing is cancelled)
    if "A" not in disabled_actions and not sailing_cancelled:
        options.append(
            _make_opt(
                "A",
                "A",
                (15.0 + 3.0 * cbm) * mult_a,
                3,
                sla_a,
                risk * 0.95,
            )
        )

    # B: SWITCH_CARRIER
    if "B" not in disabled_actions:
        options.append(
            _make_opt(
                "B",
                "B",
                (25.0 + 42.0 * cbm) * mult_b,
                1,
                sla_b,
                risk * 0.65,
            )
        )

    # C: BUY_SPOT_SLOTS
    if "C" not in disabled_actions:
        if allow_reserved_spot and mult_c > 1.0 + 1e-9:
            options.append(
                _make_opt(
                    "C_RESERVED",
                    "C",
                    35.0 + 78.0 * cbm,
                    0,
                    0.0,
                    risk * 0.45,
                    used_reserved=True,
                )
            )
        options.append(
            _make_opt(
                "C",
                "C",
                (35.0 + 78.0 * cbm) * mult_c,
                0,
                0.0,
                risk * 0.45,
            )
        )

    # D: DEFER_NEXT_SAILING
    if "D" not in disabled_actions:
        options.append(
            _make_opt(
                "D",
                "D",
                (25.0 + 6.0 * cbm) * mult_d,
                sla_d_days,
                sla_d,
                risk * 1.00,
            )
        )

    # E: SPLIT_SHIPMENT
    if "E" not in disabled_actions and (
        cbm >= 1.2 or int(order["item_count"]) >= 2 or int(order["quantity"]) >= 2
    ):
        split_cost = (60.0 + 0.5 * (78.0 * cbm) * mult_c + 0.5 * (6.0 * cbm)) * mult_e
        options.append(
            _make_opt(
                "E",
                "E",
                split_cost,
                4,
                round(0.5 * sla_d, 2),
                risk * 0.50,
                extra_fields={
                    "urgent_eta": orig_eta_date.isoformat(),
                    "deferred_eta": (orig_eta_date + timedelta(days=sla_d_days)).isoformat(),
                    "weighted_transit_delta_days": 3.5 if not sailing_cancelled else 5.0,
                },
            )
        )

    # F: SEA_TO_AIR
    if "F" not in disabled_actions:
        air_cost_contract = max(45.0, cw * 1.85 - buying * 0.45)
        air_cost_market = max(45.0, cw * 1.85 * mult_f - buying * 0.45)
        # Eligibility evaluated against best available air cost (locked or market)
        min_air_cost = air_cost_contract if allow_reserved_air else air_cost_market
        eligible_f = (
            priority in ("P1_VIP", "P2_CORPORATE")
            or sales_usd >= 400.0
            or exp_ocean_breach_penalty >= 0.5 * min_air_cost
        )
        if eligible_f:
            air_eta_days = 5
            air_delta = -(promised_days - air_eta_days)
            # Ensure remediated_eta equals etd + 5 days identically
            assert (orig_eta_date + timedelta(days=air_delta)) == (
                etd_date + timedelta(days=air_eta_days)
            )
            if allow_reserved_air and mult_f > 1.0 + 1e-9:
                options.append(
                    _make_opt(
                        "F_RESERVED",
                        "F",
                        air_cost_contract,
                        air_delta,
                        0.0,
                        0.03,
                        used_reserved=True,
                    )
                )
            options.append(
                _make_opt(
                    "F",
                    "F",
                    air_cost_market,
                    air_delta,
                    0.0,
                    0.03,
                )
            )

    return options


def _resolve_effective_pools(
    *,
    capacity_overrides: dict[str, Any] | None,
    prebooked_buffers: dict[str, float] | None,
    budget_override_usd: float | None,
    sailing_cancelled: bool,
) -> dict[str, Any]:
    ov = dict(capacity_overrides or {})
    pool_mult = float(ov.get("pool_multiplier", 1.0))
    base_pools = dict(DEFAULT_REMEDIATION_POOLS)
    if "remediation_pools" in ov and isinstance(ov["remediation_pools"], dict):
        for k, v in ov["remediation_pools"].items():
            base_pools[k] = v

    unres_standby = 0 if sailing_cancelled else round(base_pools["wait_standby_slots"] * pool_mult)
    unres_alt = round(base_pools["alt_carrier_slots"] * pool_mult)
    unres_spot = round(base_pools["spot_slots"] * pool_mult)
    unres_next = round(base_pools["next_sailing_slots"] * pool_mult)
    unres_split = round(base_pools["split_express_slots"] * pool_mult)
    unres_air_slots = round(base_pools["air_conversion_slots"] * pool_mult)
    unres_air_kg = float(base_pools["air_conversion_kg_cap"] * pool_mult)

    buf = dict(prebooked_buffers or {})
    res_standby = 0 if sailing_cancelled else max(0, round(float(buf.get("standby", 0.0))))
    res_alt = max(0, round(float(buf.get("alt", 0.0))))
    res_spot = max(0, round(float(buf.get("spot", 0.0))))
    res_air_slots = max(0, round(float(buf.get("air_slots", 0.0))))
    res_air_kg = max(0.0, float(buf.get("air_kg", 0.0)))

    budget_usd = float(
        budget_override_usd
        if budget_override_usd is not None
        else ov.get("daily_remediation_budget_usd", base_pools["daily_remediation_budget_usd"])
    )
    max_sup = int(ov.get("max_supervisor_approvals", APPROVAL_LIMITS["max_supervisor_approvals"]))
    max_mgr = int(ov.get("max_manager_approvals", APPROVAL_LIMITS["max_manager_approvals"]))

    return {
        "unreserved_slots": {
            "A": max(0, unres_standby),
            "B": max(0, unres_alt),
            "C": max(0, unres_spot),
            "D": max(0, unres_next),
            "E": max(0, unres_split),
            "F": max(0, unres_air_slots),
        },
        "reserved_slots": {
            "A": res_standby,
            "B": res_alt,
            "C": res_spot,
            "D": 0,
            "E": 0,
            "F": res_air_slots,
        },
        "total_slots": {
            "A": max(0, unres_standby) + res_standby,
            "B": max(0, unres_alt) + res_alt,
            "C": max(0, unres_spot) + res_spot,
            "D": max(0, unres_next),
            "E": max(0, unres_split),
            "F": max(0, unres_air_slots) + res_air_slots,
        },
        "unreserved_air_kg_cap": max(0.0, unres_air_kg),
        "reserved_air_kg_cap": res_air_kg,
        "total_air_kg_cap": max(0.0, unres_air_kg) + res_air_kg,
        "daily_remediation_budget_usd": max(0.0, budget_usd),
        "max_supervisor_approvals": max(0, max_sup),
        "max_manager_approvals": max(0, max_mgr),
    }


def _build_unresolved_record(order: dict[str, Any]) -> dict[str, Any]:
    priority = str(order["customer_priority"])
    selling = float(order["selling_rate"])
    unful_pen = round(selling * UNFULFILLED_PENALTY_FACTOR[priority], 2)
    net_profit = round(selling - unful_pen, 2)
    rec = dict(order)
    rec.update(
        {
            "status": "UNRESOLVED",
            "action": "UNRESOLVED",
            "action_code": "UNRESOLVED",
            "action_label": "Unresolved (Capacity/Budget/Approval Exhausted)",
            "remediated_eta": None,
            "transit_delta_days": None,
            "residual_delay_risk": 1.0,
            "extra_cost_usd": 0.0,
            "sla_penalty_usd": 0.0,
            "unfulfilled_penalty_usd": unful_pen,
            "gross_profit_usd": net_profit,
            "gross_margin_pct": round(net_profit / selling * 100.0, 2),
            "approval_authority": "Escalated (Unresolved)",
            "approval_status": "UNRESOLVED",
            "used_prebooked_buffer": False,
        }
    )
    return rec


def _build_remediated_record(order: dict[str, Any], opt: dict[str, Any]) -> dict[str, Any]:
    buying = float(order["buying_rate"])
    selling = float(order["selling_rate"])
    extra = float(opt["extra_cost_usd"])
    sla = float(opt["sla_penalty_usd"])
    net_profit = round(selling - buying - extra - sla, 2)
    rec = dict(order)
    rec.update(
        {
            "status": "REMEDIATED",
            "action": opt["action"],
            "action_code": opt["action_code"],
            "action_label": opt["action_label"],
            "remediated_eta": opt["remediated_eta"],
            "transit_delta_days": opt["transit_delta_days"],
            "residual_delay_risk": opt["residual_delay_risk"],
            "extra_cost_usd": extra,
            "sla_penalty_usd": sla,
            "unfulfilled_penalty_usd": 0.0,
            "gross_profit_usd": net_profit,
            "gross_margin_pct": round(net_profit / selling * 100.0, 2),
            "approval_authority": opt["approval_authority"],
            "approval_status": opt["approval_status"],
            "used_prebooked_buffer": bool(opt["used_prebooked_buffer"]),
        }
    )
    for k in ("urgent_eta", "deferred_eta", "weighted_transit_delta_days"):
        if k in opt:
            rec[k] = opt[k]
    return rec


def _solve_exceptions_heuristic(
    exception_queue: list[dict[str, Any]],
    options_per_order: list[list[dict[str, Any]]],
    pools: dict[str, Any],
) -> tuple[list[dict[str, Any] | None], str]:
    """Greedy immediate-cost heuristic preferring cheapest available option A/D first."""
    rem_slots = dict(pools["total_slots"])
    rem_unres_c = int(pools["unreserved_slots"]["C"])
    rem_res_c = int(pools["reserved_slots"]["C"])
    rem_unres_f = int(pools["unreserved_slots"]["F"])
    rem_res_f = int(pools["reserved_slots"]["F"])
    rem_air_kg_total = float(pools["total_air_kg_cap"])
    rem_air_kg_res = float(pools["reserved_air_kg_cap"])
    rem_budget = float(pools["daily_remediation_budget_usd"])
    rem_sup = int(pools["max_supervisor_approvals"])
    rem_mgr = int(pools["max_manager_approvals"])

    # Static heuristic processes in arrival/priority order (greedy immediate extra_cost + sla)
    order_indices = sorted(
        range(len(exception_queue)),
        key=lambda i: (
            _PRIORITY_RANK[exception_queue[i]["customer_priority"]],
            -float(exception_queue[i]["selling_rate"]),
            int(exception_queue[i]["order_hour"]),
            str(exception_queue[i]["order_id"]),
        ),
    )

    chosen: list[dict[str, Any] | None] = [None] * len(exception_queue)
    for i in order_indices:
        order = exception_queue[i]
        cw = float(order["chargeable_weight_kg"])
        # Prefer cheapest immediate out-of-pocket action (A/D first, then B/C/E/F)
        candidates = sorted(
            options_per_order[i],
            key=lambda opt: (
                opt["extra_cost_usd"] + 0.25 * opt["sla_penalty_usd"],
                opt["extra_cost_usd"],
                opt["action_code"],
            ),
        )
        for opt in candidates:
            oid = opt["option_id"]
            ac = opt["action_code"]
            extra = float(opt["extra_cost_usd"])
            if extra > rem_budget + 1e-9:
                continue
            auth = opt["approval_authority"]
            if auth == "Shift Supervisor" and rem_sup < 1:
                continue
            if auth == "Regional Ops Manager" and rem_mgr < 1:
                continue
            if oid == "C_RESERVED":
                if rem_res_c < 1:
                    continue
            elif oid == "C" and (pools["reserved_slots"]["C"] > 0 and rem_unres_c < 1 and rem_res_c >= 1) or oid == "F_RESERVED" and (rem_res_f < 1 or cw > rem_air_kg_res + 1e-9):
                continue
            if rem_slots[ac] < 1:
                continue
            if ac == "F" and cw > rem_air_kg_total + 1e-9:
                continue

            # Commit
            chosen[i] = opt
            rem_slots[ac] -= 1
            if oid == "C_RESERVED":
                rem_res_c -= 1
            elif ac == "C":
                rem_unres_c = max(0, rem_unres_c - 1)
            if oid == "F_RESERVED":
                rem_res_f -= 1
                rem_air_kg_res = max(0.0, rem_air_kg_res - cw)
            elif ac == "F":
                rem_unres_f = max(0, rem_unres_f - 1)
            if ac == "F":
                rem_air_kg_total = max(0.0, rem_air_kg_total - cw)
            rem_budget = round(rem_budget - extra, 2)
            if auth == "Shift Supervisor":
                rem_sup -= 1
            elif auth == "Regional Ops Manager":
                rem_mgr -= 1
            break

    return chosen, "HEURISTIC"


def _solve_exceptions_cp_sat(
    exception_queue: list[dict[str, Any]],
    options_per_order: list[list[dict[str, Any]]],
    pools: dict[str, Any],
) -> tuple[list[dict[str, Any] | None], str]:
    model = cp_model.CpModel()
    vars_by_i: list[list[tuple[dict[str, Any] | None, cp_model.IntVar]]] = []
    pool_vars: dict[str, list[cp_model.IntVar]] = {a: [] for a in ACTION_CODES}
    res_c_vars: list[cp_model.IntVar] = []
    unres_c_vars: list[cp_model.IntVar] = []
    res_f_vars: list[cp_model.IntVar] = []
    unres_f_vars: list[cp_model.IntVar] = []
    air_kg_total_terms: list[tuple[cp_model.IntVar, int]] = []
    air_kg_res_terms: list[tuple[cp_model.IntVar, int]] = []
    budget_terms: list[tuple[cp_model.IntVar, int]] = []
    sup_vars: list[cp_model.IntVar] = []
    mgr_vars: list[cp_model.IntVar] = []
    obj_terms: list[Any] = []

    has_reserved_c_split = pools["reserved_slots"]["C"] > 0 and any(
        opt["option_id"] == "C_RESERVED" for opts in options_per_order for opt in opts
    )
    has_reserved_f_split = pools["reserved_slots"]["F"] > 0 and any(
        opt["option_id"] == "F_RESERVED" for opts in options_per_order for opt in opts
    )

    for i, order in enumerate(exception_queue):
        cw_tenths = math.ceil(float(order["chargeable_weight_kg"]) * 10.0)
        priority = str(order["customer_priority"])
        selling = float(order["selling_rate"])
        unful_pen = selling * UNFULFILLED_PENALTY_FACTOR[priority] + 50.0

        o_vars: list[tuple[dict[str, Any] | None, cp_model.IntVar]] = []
        for opt in options_per_order[i]:
            v = model.NewBoolVar(f"x_{i}_{opt['option_id']}")
            o_vars.append((opt, v))
            ac = opt["action_code"]
            pool_vars[ac].append(v)

            if opt["option_id"] == "C_RESERVED":
                res_c_vars.append(v)
            elif ac == "C":
                unres_c_vars.append(v)

            if opt["option_id"] == "F_RESERVED":
                res_f_vars.append(v)
                air_kg_res_terms.append((v, cw_tenths))
            elif ac == "F":
                unres_f_vars.append(v)

            if ac == "F":
                air_kg_total_terms.append((v, cw_tenths))

            budget_terms.append((v, math.ceil(float(opt["extra_cost_usd"]) * 100.0)))
            if opt["approval_authority"] == "Regional Ops Manager":
                mgr_vars.append(v)
            elif opt["approval_authority"] == "Shift Supervisor":
                sup_vars.append(v)

            obj_terms.append(v * round(float(opt["solver_obj_cost_usd"]) * 100.0))

        u_v = model.NewBoolVar(f"u_{i}")
        o_vars.append((None, u_v))
        obj_terms.append(u_v * round(unful_pen * 100.0))
        model.Add(sum(v for _, v in o_vars) == 1)
        vars_by_i.append(o_vars)

    for ac in ACTION_CODES:
        if pool_vars[ac]:
            model.Add(sum(pool_vars[ac]) <= int(pools["total_slots"][ac]))

    if has_reserved_c_split:
        if res_c_vars:
            model.Add(sum(res_c_vars) <= int(pools["reserved_slots"]["C"]))
        if unres_c_vars:
            model.Add(sum(unres_c_vars) <= int(pools["unreserved_slots"]["C"]))

    if has_reserved_f_split:
        if res_f_vars:
            model.Add(sum(res_f_vars) <= int(pools["reserved_slots"]["F"]))
        if unres_f_vars:
            model.Add(sum(unres_f_vars) <= int(pools["unreserved_slots"]["F"]))
        if air_kg_res_terms:
            model.Add(
                sum(v * w for v, w in air_kg_res_terms)
                <= math.floor(float(pools["reserved_air_kg_cap"]) * 10.0)
            )

    if air_kg_total_terms:
        model.Add(
            sum(v * w for v, w in air_kg_total_terms)
            <= math.floor(float(pools["total_air_kg_cap"]) * 10.0)
        )
    if budget_terms:
        model.Add(
            sum(v * c for v, c in budget_terms)
            <= math.floor(float(pools["daily_remediation_budget_usd"]) * 100.0)
        )
    if sup_vars:
        model.Add(sum(sup_vars) <= int(pools["max_supervisor_approvals"]))
    if mgr_vars:
        model.Add(sum(mgr_vars) <= int(pools["max_manager_approvals"]))

    model.Minimize(sum(obj_terms))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.relative_gap_limit = 0.005
    solver.parameters.max_deterministic_time = 0.25
    solver.parameters.random_seed = 2026
    status = solver.Solve(model)
    status_name = solver.StatusName(status)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT remediation solver returned unexpected status {status_name}")

    chosen: list[dict[str, Any] | None] = [None] * len(exception_queue)
    for i, o_vars in enumerate(vars_by_i):
        for opt, v in o_vars:
            if solver.Value(v):
                chosen[i] = opt
                break
    return chosen, status_name


def _solve_exceptions_highs(
    exception_queue: list[dict[str, Any]],
    options_per_order: list[list[dict[str, Any]]],
    pools: dict[str, Any],
) -> tuple[list[dict[str, Any] | None], str]:
    n_exc = len(exception_queue)
    rows_i: list[int] = []
    cols_j: list[int] = []
    vals: list[float] = []
    c_obj: list[float] = []
    var_map: list[tuple[int, dict[str, Any] | None]] = []

    has_reserved_c_split = pools["reserved_slots"]["C"] > 0 and any(
        opt["option_id"] == "C_RESERVED" for opts in options_per_order for opt in opts
    )
    has_reserved_f_split = pools["reserved_slots"]["F"] > 0 and any(
        opt["option_id"] == "F_RESERVED" for opts in options_per_order for opt in opts
    )

    # Constraint row offsets
    # 0..n_exc-1: one choice per order
    # n_exc..n_exc+5: A..F total slots
    # n_exc+6: total air kg
    # n_exc+7: budget
    # n_exc+8: sup
    # n_exc+9: mgr
    # optional reserved splits: +10 (C_res), +11 (C_unres), +12 (F_res), +13 (F_unres), +14 (F_kg_res)
    row_base = n_exc
    ac_idx = {a: idx for idx, a in enumerate(ACTION_CODES)}
    col = 0

    for i, order in enumerate(exception_queue):
        cw = float(order["chargeable_weight_kg"])
        priority = str(order["customer_priority"])
        selling = float(order["selling_rate"])
        unful_pen = selling * UNFULFILLED_PENALTY_FACTOR[priority] + 50.0

        for opt in options_per_order[i]:
            ac = opt["action_code"]
            c_obj.append(float(opt["solver_obj_cost_usd"]))
            rows_i.append(i)
            cols_j.append(col)
            vals.append(1.0)

            rows_i.append(row_base + ac_idx[ac])
            cols_j.append(col)
            vals.append(1.0)

            if ac == "F":
                rows_i.append(row_base + 6)
                cols_j.append(col)
                vals.append(cw)

            rows_i.append(row_base + 7)
            cols_j.append(col)
            vals.append(float(opt["extra_cost_usd"]))

            if opt["approval_authority"] == "Shift Supervisor":
                rows_i.append(row_base + 8)
                cols_j.append(col)
                vals.append(1.0)
            elif opt["approval_authority"] == "Regional Ops Manager":
                rows_i.append(row_base + 9)
                cols_j.append(col)
                vals.append(1.0)

            if has_reserved_c_split:
                if opt["option_id"] == "C_RESERVED":
                    rows_i.append(row_base + 10)
                    cols_j.append(col)
                    vals.append(1.0)
                elif ac == "C":
                    rows_i.append(row_base + 11)
                    cols_j.append(col)
                    vals.append(1.0)

            if has_reserved_f_split:
                if opt["option_id"] == "F_RESERVED":
                    rows_i.append(row_base + 12)
                    cols_j.append(col)
                    vals.append(1.0)
                    rows_i.append(row_base + 14)
                    cols_j.append(col)
                    vals.append(cw)
                elif ac == "F":
                    rows_i.append(row_base + 13)
                    cols_j.append(col)
                    vals.append(1.0)

            var_map.append((i, opt))
            col += 1

        # Unresolved option
        c_obj.append(unful_pen)
        rows_i.append(i)
        cols_j.append(col)
        vals.append(1.0)
        var_map.append((i, None))
        col += 1

    ub_extra = [
        float(pools["total_slots"][a]) for a in ACTION_CODES
    ] + [
        float(pools["total_air_kg_cap"]),
        float(pools["daily_remediation_budget_usd"]),
        float(pools["max_supervisor_approvals"]),
        float(pools["max_manager_approvals"]),
        float(pools["reserved_slots"]["C"]) if has_reserved_c_split else 1e9,
        float(pools["unreserved_slots"]["C"]) if has_reserved_c_split else 1e9,
        float(pools["reserved_slots"]["F"]) if has_reserved_f_split else 1e9,
        float(pools["unreserved_slots"]["F"]) if has_reserved_f_split else 1e9,
        float(pools["reserved_air_kg_cap"]) if has_reserved_f_split else 1e9,
    ]
    n_rows = row_base + len(ub_extra)
    lb = np.array([1.0] * n_exc + [0.0] * len(ub_extra), dtype=float)
    ub = np.array([1.0] * n_exc + ub_extra, dtype=float)
    mat = csc_matrix((vals, (rows_i, cols_j)), shape=(n_rows, col))
    res = milp(
        c=np.asarray(c_obj, dtype=float),
        integrality=np.ones(col, dtype=int),
        bounds=Bounds(0.0, 1.0),
        constraints=LinearConstraint(mat, lb, ub),
    )
    if not res.success:
        raise RuntimeError(f"HiGHS remediation MILP failed: {res.message}")

    chosen: list[dict[str, Any] | None] = [None] * n_exc
    for j, val in enumerate(res.x):
        if val > 0.5:
            i, opt = var_map[j]
            chosen[i] = opt
    return chosen, "OPTIMAL"


def solve_day_remediation(
    day: str,
    orders: list[dict[str, Any]] | None = None,
    *,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    policy_mode: Literal["optimal", "heuristic", "no_remediation"] = "optimal",
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
    reservation_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Solve daily freight forwarding exception remediation for day `d`.

    Partitions all orders on day `d` into `normal_allocation`, `remediation_actions`,
    and `unresolved_orders`, returning exact Fixed-Denominator Contracted Revenue &
    Unresolved Accounting metrics.
    """
    t0 = time.perf_counter()
    if orders is None:
        all_days = load_enriched_test_orders_by_day()
        if day not in all_days:
            raise ValueError(f"Day {day!r} is outside the 147 interior test days")
        base_orders = all_days[day]
    else:
        base_orders = [dict(o) for o in orders]

    scaled_orders = _apply_demand_multiplier(base_orders, demand_multiplier)

    ov = dict(capacity_overrides or {})
    slot_mult = float(ov.get("slot_multiplier", 1.0))
    cbm_mult = float(ov.get("cbm_multiplier", slot_mult))
    eff_primary_slots = dict(ov.get("primary_slot_caps", PRIMARY_SLOT_CAPS))
    eff_primary_cbm = dict(ov.get("primary_cbm_caps", PRIMARY_CBM_CAPS))
    if abs(slot_mult - 1.0) > 1e-9:
        eff_primary_slots = {
            m: max(1, math.floor(cap * slot_mult)) for m, cap in eff_primary_slots.items()
        }
    if abs(cbm_mult - 1.0) > 1e-9:
        eff_primary_cbm = {
            m: round(cap * cbm_mult, 2) for m, cap in eff_primary_cbm.items()
        }

    normal_allocation, exception_queue, primary_diag = allocate_primary_day(
        scaled_orders,
        primary_slot_caps=eff_primary_slots,
        primary_cbm_caps=eff_primary_cbm,
        sailing_cancelled=sailing_cancelled,
    )

    pools = _resolve_effective_pools(
        capacity_overrides=capacity_overrides,
        prebooked_buffers=prebooked_buffers,
        budget_override_usd=budget_override_usd,
        sailing_cancelled=sailing_cancelled,
    )

    disabled = frozenset(disabled_actions or ())
    if policy_mode == "no_remediation":
        disabled = frozenset(ACTION_CODES)

    allow_res_spot = pools["reserved_slots"]["C"] > 0
    allow_res_air = pools["reserved_slots"]["F"] > 0 and pools["reserved_air_kg_cap"] > 0.0

    options_per_order = [
        generate_action_options(
            exc,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled,
            sailing_cancelled=sailing_cancelled,
            allow_reserved_spot=allow_res_spot,
            allow_reserved_air=allow_res_air,
        )
        for exc in exception_queue
    ]

    remediation_actions: list[dict[str, Any]] = []
    unresolved_orders: list[dict[str, Any]] = []

    if not exception_queue:
        solver_status = "OPTIMAL"
    elif policy_mode == "no_remediation" or all(not opts for opts in options_per_order):
        solver_status = "NO_REMEDIATION" if policy_mode == "no_remediation" else "NO_FEASIBLE_ACTION"
        unresolved_orders = [_build_unresolved_record(exc) for exc in exception_queue]
    else:
        if policy_mode == "heuristic":
            chosen_opts, solver_status = _solve_exceptions_heuristic(
                exception_queue, options_per_order, pools
            )
        elif solver_backend == "highs":
            chosen_opts, solver_status = _solve_exceptions_highs(
                exception_queue, options_per_order, pools
            )
        else:
            chosen_opts, solver_status = _solve_exceptions_cp_sat(
                exception_queue, options_per_order, pools
            )

        for exc, opt in zip(exception_queue, chosen_opts, strict=True):
            if opt is None:
                unresolved_orders.append(_build_unresolved_record(exc))
            else:
                remediation_actions.append(_build_remediated_record(exc, opt))

    # Counts & diagnostics
    action_counts = Counter({a: 0 for a in ACTION_CODES})
    approval_counts = Counter(
        {"Ops Specialist (Auto)": 0, "Shift Supervisor": 0, "Regional Ops Manager": 0}
    )
    air_kg_used = 0.0
    for rec in remediation_actions:
        action_counts[rec["action_code"]] += 1
        approval_counts[rec["approval_authority"]] += 1
        if rec["action_code"] == "F":
            air_kg_used += float(rec["chargeable_weight_kg"])

    exc_reason_counts = Counter(o["exception_reason"] for o in exception_queue)

    # Fixed-Denominator Contracted Revenue & Unresolved Accounting Convention
    all_orders = normal_allocation + remediation_actions + unresolved_orders
    total_orders = len(all_orders)
    shipped_orders = normal_allocation + remediation_actions

    total_selling_revenue_usd = round(sum(float(o["selling_rate"]) for o in all_orders), 2)
    total_buying_cost_usd = round(sum(float(o["buying_rate"]) for o in shipped_orders), 2)
    total_remediation_cost_usd = round(
        sum(float(a["extra_cost_usd"]) for a in remediation_actions), 2
    )
    total_sla_penalty_usd = round(sum(float(o["sla_penalty_usd"]) for o in shipped_orders), 2)
    total_unresolved_penalty_usd = round(
        sum(float(u["unfulfilled_penalty_usd"]) for u in unresolved_orders), 2
    )
    reservation_cost_r = round(float(reservation_cost_usd), 2)
    total_cost_usd = round(
        total_buying_cost_usd
        + total_remediation_cost_usd
        + total_sla_penalty_usd
        + total_unresolved_penalty_usd
        + reservation_cost_r,
        2,
    )
    net_gross_profit_usd = round(total_selling_revenue_usd - total_cost_usd, 2)
    baseline_gross_profit_usd = round(
        sum(float(o["selling_rate"]) - float(o["buying_rate"]) for o in all_orders), 2
    )
    baseline_gross_margin_pct = (
        round(baseline_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_pct = (
        round(net_gross_profit_usd / total_selling_revenue_usd * 100.0, 2)
        if total_selling_revenue_usd > 0
        else 0.0
    )
    gross_margin_change_pct = round(gross_margin_pct - baseline_gross_margin_pct, 2)
    unfulfilled_order_ratio = (
        round(len(unresolved_orders) / total_orders, 6) if total_orders > 0 else 0.0
    )

    accounting = {
        "total_orders": total_orders,
        "normal_count": len(normal_allocation),
        "remediated_count": len(remediation_actions),
        "unresolved_count": len(unresolved_orders),
        "total_selling_revenue_usd": total_selling_revenue_usd,
        "total_buying_cost_usd": total_buying_cost_usd,
        "total_remediation_cost_usd": total_remediation_cost_usd,
        "total_sla_penalty_usd": total_sla_penalty_usd,
        "total_unresolved_penalty_usd": total_unresolved_penalty_usd,
        "reservation_cost_usd": reservation_cost_r,
        "total_cost_usd": total_cost_usd,
        "net_gross_profit_usd": net_gross_profit_usd,
        "baseline_gross_profit_usd": baseline_gross_profit_usd,
        "baseline_gross_margin_pct": baseline_gross_margin_pct,
        "gross_margin_pct": gross_margin_pct,
        "gross_margin_change_pct": gross_margin_change_pct,
        "unfulfilled_order_ratio": unfulfilled_order_ratio,
    }

    solver_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "day": day,
        "lane": LANE_NAME,
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        "policy_mode": policy_mode,
        "solver_backend": solver_backend,
        "solver_status": solver_status,
        "solver_ms": solver_ms,
        "total_orders": total_orders,
        "normal_allocation": normal_allocation,
        "remediation_actions": remediation_actions,
        "unresolved_orders": unresolved_orders,
        "action_counts": dict(action_counts),
        "approval_counts": dict(approval_counts),
        "exception_reason_counts": dict(exc_reason_counts),
        "carrier_capacity": {
            **primary_diag,
            "remediation_pools": pools,
            "air_kg_used": round(air_kg_used, 1),
            "budget_used_usd": total_remediation_cost_usd,
        },
        "accounting": accounting,
    }


def run_147_day_remediation(
    *,
    capacity_overrides: dict[str, Any] | None = None,
    rate_multipliers: dict[str, float] | None = None,
    disabled_actions: set[str] | frozenset[str] | tuple[str, ...] | None = None,
    prebooked_buffers: dict[str, float] | None = None,
    demand_multiplier: float = 1.0,
    sailing_cancelled: bool = False,
    budget_override_usd: float | None = None,
    policy_mode: Literal["optimal", "heuristic", "no_remediation"] = "optimal",
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
    reservation_cost_usd: float = 0.0,
    include_order_details: bool = False,
) -> dict[str, Any]:
    """Evaluate P1 remediation across all 147 interior test days with full accounting."""
    days = get_test_interior_days()
    orders_by_day = load_enriched_test_orders_by_day()

    daily_records: list[dict[str, Any]] = []
    agg_action_counts = Counter({a: 0 for a in ACTION_CODES})
    agg_approval_counts = Counter(
        {"Ops Specialist (Auto)": 0, "Shift Supervisor": 0, "Regional Ops Manager": 0}
    )
    agg_exception_reasons = Counter()

    daily_results_full: list[dict[str, Any]] = []
    for d in days:
        res = solve_day_remediation(
            d,
            orders_by_day[d],
            capacity_overrides=capacity_overrides,
            rate_multipliers=rate_multipliers,
            disabled_actions=disabled_actions,
            prebooked_buffers=prebooked_buffers,
            demand_multiplier=demand_multiplier,
            sailing_cancelled=sailing_cancelled,
            budget_override_usd=budget_override_usd,
            policy_mode=policy_mode,
            solver_backend=solver_backend,
            reservation_cost_usd=reservation_cost_usd,
        )
        agg_action_counts.update(res["action_counts"])
        agg_approval_counts.update(res["approval_counts"])
        agg_exception_reasons.update(res["exception_reason_counts"])

        rec: dict[str, Any] = {
            "day": d,
            "total_orders": res["total_orders"],
            "normal_count": len(res["normal_allocation"]),
            "remediated_count": len(res["remediation_actions"]),
            "unresolved_count": len(res["unresolved_orders"]),
            "action_counts": res["action_counts"],
            "approval_counts": res["approval_counts"],
            "exception_reason_counts": res["exception_reason_counts"],
            "solver_status": res["solver_status"],
            "solver_ms": res["solver_ms"],
            "accounting": res["accounting"],
            "normal_order_ids": [o["order_id"] for o in res["normal_allocation"]],
            "remediated_order_ids": [o["order_id"] for o in res["remediation_actions"]],
            "unresolved_order_ids": [o["order_id"] for o in res["unresolved_orders"]],
        }
        if include_order_details:
            rec["normal_allocation"] = res["normal_allocation"]
            rec["remediation_actions"] = res["remediation_actions"]
            rec["unresolved_orders"] = res["unresolved_orders"]
        daily_records.append(rec)
        daily_results_full.append(res)

    if len(daily_records) != 147:
        raise RuntimeError(f"Expected 147 evaluated days, got {len(daily_records)}")

    # Aggregate 147-day accounting
    total_orders = sum(r["accounting"]["total_orders"] for r in daily_records)
    total_normal = sum(r["accounting"]["normal_count"] for r in daily_records)
    total_remediated = sum(r["accounting"]["remediated_count"] for r in daily_records)
    total_unresolved = sum(r["accounting"]["unresolved_count"] for r in daily_records)

    total_selling_revenue = round(
        sum(r["accounting"]["total_selling_revenue_usd"] for r in daily_records), 2
    )
    total_buying_cost = round(
        sum(r["accounting"]["total_buying_cost_usd"] for r in daily_records), 2
    )
    total_remediation_cost = round(
        sum(r["accounting"]["total_remediation_cost_usd"] for r in daily_records), 2
    )
    total_sla_penalty = round(
        sum(r["accounting"]["total_sla_penalty_usd"] for r in daily_records), 2
    )
    total_unresolved_penalty = round(
        sum(r["accounting"]["total_unresolved_penalty_usd"] for r in daily_records), 2
    )
    total_reservation_cost = round(
        sum(r["accounting"]["reservation_cost_usd"] for r in daily_records), 2
    )
    total_cost = round(
        total_buying_cost
        + total_remediation_cost
        + total_sla_penalty
        + total_unresolved_penalty
        + total_reservation_cost,
        2,
    )
    net_gross_profit = round(total_selling_revenue - total_cost, 2)
    baseline_gross_profit = round(
        sum(r["accounting"]["baseline_gross_profit_usd"] for r in daily_records), 2
    )
    baseline_gross_margin_pct = (
        round(baseline_gross_profit / total_selling_revenue * 100.0, 2)
        if total_selling_revenue > 0
        else 0.0
    )
    gross_margin_pct = (
        round(net_gross_profit / total_selling_revenue * 100.0, 2)
        if total_selling_revenue > 0
        else 0.0
    )
    gross_margin_change_pct = round(gross_margin_pct - baseline_gross_margin_pct, 2)
    unfulfilled_ratio = round(total_unresolved / total_orders, 6) if total_orders > 0 else 0.0

    # Curated sample order-level records covering normal, every action A..F, and unresolved
    sample_order_records: dict[str, list[dict[str, Any]]] = {
        "normal_allocation": [],
        "remediation_actions_by_code": {a: [] for a in ACTION_CODES},
        "unresolved_orders": [],
    }
    for res in daily_results_full:
        if len(sample_order_records["normal_allocation"]) < 5 and res["normal_allocation"]:
            sample_order_records["normal_allocation"].append(res["normal_allocation"][0])
        for rec in res["remediation_actions"]:
            ac = rec["action_code"]
            if len(sample_order_records["remediation_actions_by_code"][ac]) < 5:
                sample_order_records["remediation_actions_by_code"][ac].append(rec)
        if len(sample_order_records["unresolved_orders"]) < 5 and res["unresolved_orders"]:
            sample_order_records["unresolved_orders"].append(res["unresolved_orders"][0])

    action_distribution = [
        {
            "code": a,
            "name": ACTION_METADATA[a]["name"],
            "label": ACTION_METADATA[a]["label"],
            "count": int(agg_action_counts[a]),
            "pct_of_remediated": round(
                agg_action_counts[a] / total_remediated * 100.0, 2
            )
            if total_remediated > 0
            else 0.0,
            "transit_delta_days": ACTION_METADATA[a]["transit_delta_days"],
            "pool_key": ACTION_METADATA[a]["pool_key"],
        }
        for a in ACTION_CODES
    ]

    return {
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        "lane": LANE_NAME,
        "currency": "USD",
        "days_evaluated": len(daily_records),
        "skipped_days": 0,
        "date_range": {"start": days[0], "end": days[-1]},
        "policy_mode": policy_mode,
        "solver_backend": solver_backend,
        "summary": {
            "total_orders": total_orders,
            "normal_count": total_normal,
            "remediated_count": total_remediated,
            "unresolved_count": total_unresolved,
            "fulfillment_rate_pct": round((1.0 - unfulfilled_ratio) * 100.0, 2),
            "unfulfilled_order_ratio": unfulfilled_ratio,
            "total_selling_revenue_usd": total_selling_revenue,
            "total_buying_cost_usd": total_buying_cost,
            "total_remediation_cost_usd": total_remediation_cost,
            "total_sla_penalty_usd": total_sla_penalty,
            "total_unresolved_penalty_usd": total_unresolved_penalty,
            "total_reservation_cost_usd": total_reservation_cost,
            "total_cost_usd": total_cost,
            "net_gross_profit_usd": net_gross_profit,
            "baseline_gross_profit_usd": baseline_gross_profit,
            "baseline_gross_margin_pct": baseline_gross_margin_pct,
            "gross_margin_pct": gross_margin_pct,
            "gross_margin_change_pct": gross_margin_change_pct,
            "mean_daily_total_cost_usd": round(total_cost / len(daily_records), 2),
            "median_solver_ms": round(
                float(np.median([r["solver_ms"] for r in daily_records])), 2
            ),
        },
        "action_distribution": action_distribution,
        "action_counts": dict(agg_action_counts),
        "approval_counts": dict(agg_approval_counts),
        "exception_reason_counts": dict(agg_exception_reasons),
        "sample_business_parameters": SAMPLE_BUSINESS_PARAMETERS,
        "sample_order_records": sample_order_records,
        "daily_records": daily_records,
    }
