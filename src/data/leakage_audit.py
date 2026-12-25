"""DataCo Smart Supply Chain leakage audit, feature taxonomy, and mode-to-schedule rules.

Explicitly enforces:
1. `TARGET_COLUMN = "Late_delivery_risk"` is strictly forbidden in model features.
2. Post-shipment / post-delivery leaky columns are blacklisted and asserted absent.
3. `Days for shipment (scheduled)` is deterministically derived from `Shipping Mode`
   (calibrated from the training split mode) so counterfactual scoring never constructs
   impossible (Shipping Mode, scheduled days) pairs.
4. Upgrade-only directionality: Standard Class -> Second Class -> First Class -> Same Day.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

TARGET_COLUMN = "Late_delivery_risk"

LEAKY_COLUMNS: frozenset[str] = frozenset(
    {
        "Days for shipping (real)",
        "Delivery Status",
        "Order Status",
        "shipping date (DateOrders)",
        "Benefit per order",
        "Order Profit Per Order",
        "Order Item Profit Ratio",
        TARGET_COLUMN,
    }
)

# Primary intervention lever + its deterministically derived schedule feature
PRIMARY_ACTIONABLE_FEATURE = "Shipping Mode"
DERIVED_ACTIONABLE_FEATURE = "Days for shipment (scheduled)"
ACTIONABLE_FEATURES: list[str] = [
    PRIMARY_ACTIONABLE_FEATURE,
    DERIVED_ACTIONABLE_FEATURE,
]

CONTEXTUAL_CATEGORICAL_FEATURES: list[str] = [
    "Order Region",
    "Market",
    "Category Name",
    "Department Name",
    "Customer Segment",
    "Type",
]

CONTEXTUAL_NUMERICAL_FEATURES: list[str] = [
    "Order Item Quantity",
    "Sales",
    "Order Item Discount Rate",
    "Order Item Product Price",
    "Latitude",
    "Longitude",
    "order_month",
    "order_dayofweek",
    "order_hour",
    "item_count",
]

CONTEXTUAL_FEATURES: list[str] = (
    CONTEXTUAL_CATEGORICAL_FEATURES + CONTEXTUAL_NUMERICAL_FEATURES
)

MODEL_CATEGORICAL_FEATURES: list[str] = [
    PRIMARY_ACTIONABLE_FEATURE,
    *CONTEXTUAL_CATEGORICAL_FEATURES,
]
MODEL_NUMERICAL_FEATURES: list[str] = [
    DERIVED_ACTIONABLE_FEATURE,
    *CONTEXTUAL_NUMERICAL_FEATURES,
]
ALL_MODEL_FEATURES: list[str] = MODEL_CATEGORICAL_FEATURES + MODEL_NUMERICAL_FEATURES

# Strict upgrade ordering (downgrades are prohibited in counterfactuals & optimization)
SHIPPING_MODE_TIERS: list[str] = [
    "Standard Class",
    "Second Class",
    "First Class",
    "Same Day",
]
SHIPPING_MODE_RANK: dict[str, int] = {m: idx for idx, m in enumerate(SHIPPING_MODE_TIERS)}

# Prior reference mapping — always verified against training split empirical mode
DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS: dict[str, int] = {
    "Same Day": 0,
    "First Class": 1,
    "Second Class": 2,
    "Standard Class": 4,
}


class DataLeakageError(ValueError):
    """Raised when a forbidden target or post-outcome column enters the feature set."""


def assert_no_leakage(feature_cols: list[str] | set[str]) -> None:
    """Fail fast if TARGET_COLUMN or any leaky post-outcome column appears in features."""
    present = set(feature_cols) & LEAKY_COLUMNS
    if present:
        raise DataLeakageError(
            f"Leakage audit failed! Forbidden column(s) found in feature list: {sorted(present)}"
        )


def is_valid_upgrade(current_mode: str, target_mode: str) -> bool:
    """Return True iff target_mode is the same tier or a strictly faster upgrade (no downgrade)."""
    if current_mode not in SHIPPING_MODE_RANK or target_mode not in SHIPPING_MODE_RANK:
        return False
    return SHIPPING_MODE_RANK[target_mode] >= SHIPPING_MODE_RANK[current_mode]


def calibrate_scheduled_days_map(train_df: pd.DataFrame) -> dict[str, Any]:
    """Derive empirical mode of `Days for shipment (scheduled)` per `Shipping Mode` on train split."""
    mapping: dict[str, int] = dict(DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS)
    distributions: dict[str, dict[str, int]] = {}
    mismatches: list[dict[str, Any]] = []

    for mode in SHIPPING_MODE_TIERS:
        subset = train_df.loc[
            train_df[PRIMARY_ACTIONABLE_FEATURE] == mode, DERIVED_ACTIONABLE_FEATURE
        ].dropna()
        if subset.empty:
            distributions[mode] = {}
            continue
        vc = subset.astype(int).value_counts().sort_index()
        distributions[mode] = {str(k): int(v) for k, v in vc.items()}
        empirical_mode = int(subset.astype(int).mode().iloc[0])
        prior = DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS[mode]
        if empirical_mode != prior:
            mismatches.append({"mode": mode, "prior": prior, "empirical_mode": empirical_mode})
        mapping[mode] = empirical_mode

    return {
        "mapping": mapping,
        "distributions": distributions,
        "mismatches_vs_prior": mismatches,
    }


def load_scheduled_days_map(artifacts_dir: Path) -> dict[str, int]:
    """Load train-verified `Shipping Mode -> Days for shipment (scheduled)` mapping."""
    path = artifacts_dir / "shipping_mode_schedule_map.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return {k: int(v) for k, v in data["mapping"].items()}
    return dict(DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS)
