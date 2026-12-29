"""Real Kaggle DataCo ingestion, order-level aggregation, label-conflict audit & temporal split.

Primary input:
    data/raw/DataCoSupplyChainDataset.csv

Pipeline guarantees:
1. Runs `assert_no_leakage(ALL_MODEL_FEATURES)` before any modeling artifact is created.
2. Checks `Late_delivery_risk` consistency across multi-line-item rows of the same `Order Id`:
   conflicting orders are explicitly dropped and counted (never silently taking the first row).
3. Aggregates line items to order level (`item_count`, total `Sales`, total `Order Item Quantity`,
   primary `Category Name` / `Department Name` by highest line-item sales).
4. Strictly sorts orders by `order_date` ascending and splits 70% train / 15% val (calibration) /
   15% test with zero `Order Id` overlap across splits and non-decreasing timestamps.
5. Verifies `SHIPPING_MODE_TO_SCHEDULED_DAYS` empirically from the training split mode.
6. Persists the 500 most recent test-set orders + shared carrier/tier capacity table to SQLite.
"""

from __future__ import annotations

import argparse
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import settings
from src.data.leakage_audit import (
    ALL_MODEL_FEATURES,
    DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS,
    DERIVED_ACTIONABLE_FEATURE,
    PRIMARY_ACTIONABLE_FEATURE,
    TARGET_COLUMN,
    assert_no_leakage,
    calibrate_scheduled_days_map,
)

RAW_DATACO_PATH = settings.data_path / "raw" / "DataCoSupplyChainDataset.csv"
PROCESSED_DIR = settings.processed_path
logger = logging.getLogger(__name__)

# Shared daily fleet tier capacities & incremental upgrade costs (USD) for Batch CP-SAT
SHIPPING_OPTIONS_CATALOG = [
    {
        "shipping_mode": "Standard Class",
        "tier_rank": 0,
        "base_upgrade_cost_usd": 0.0,
        "daily_capacity": 60,
        "carrier_label": "Standard Consolidated Freight",
    },
    {
        "shipping_mode": "Second Class",
        "tier_rank": 1,
        "base_upgrade_cost_usd": 14.0,
        "daily_capacity": 35,
        "carrier_label": "Priority Regional Express",
    },
    {
        "shipping_mode": "First Class",
        "tier_rank": 2,
        "base_upgrade_cost_usd": 28.0,
        "daily_capacity": 35,
        "carrier_label": "Direct Air Priority",
    },
    {
        "shipping_mode": "Same Day",
        "tier_rank": 3,
        "base_upgrade_cost_usd": 52.0,
        "daily_capacity": 8,
        "carrier_label": "Dedicated Next-Flight Air",
    },
]


def _generate_exact_schema_fallback(n_orders: int = 12_000, seed: int = 42) -> pd.DataFrame:
    """Fallback generator matching exact Kaggle DataCo CSV columns when raw CSV is absent.

    Includes multi-line-item orders (1–3 items per Order Id) and 4 intentionally conflicting-label
    orders to exercise the label-conflict filter end to end.
    """
    rng = np.random.default_rng(seed)

    markets = ["LATAM", "Europe", "Pacific Asia", "USCA", "Africa"]
    regions_by_market = {
        "LATAM": ["Central America", "South America", "Caribbean"],
        "Europe": ["Western Europe", "Northern Europe", "Southern Europe"],
        "Pacific Asia": ["Southeast Asia", "East Asia", "Oceania"],
        "USCA": ["West of USA", "East of USA", "Canada"],
        "Africa": ["West Africa", "North Africa"],
    }
    depts_and_cats = [
        ("Fan Shop", "Cleats"),
        ("Apparel", "Men's Footwear"),
        ("Golf", "Women's Apparel"),
        ("Footwear", "Cardio Equipment"),
        ("Technology", "Electronics"),
        ("Outdoors", "Camping & Hiking"),
        ("Health and Beauty", "Cold Chain Goods"),
    ]
    segments = ["Consumer", "Corporate", "Home Office"]
    payment_types = ["DEBIT", "TRANSFER", "PAYMENT", "CASH"]
    modes = ["Standard Class", "Second Class", "First Class", "Same Day"]
    mode_probs = [0.58, 0.20, 0.16, 0.06]

    start_dt = datetime(2024, 1, 1, 8, 0)
    rows: list[dict[str, Any]] = []

    for i in range(n_orders):
        oid = 50001 + i
        order_dt = start_dt + timedelta(hours=int(i * 1.15 + rng.integers(0, 6)))
        mode = str(rng.choice(modes, p=mode_probs))
        # Match real DataCo's deterministic 1-to-1 Shipping Mode -> scheduled days mapping
        sched = DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS[mode]

        market = str(rng.choice(markets, p=[0.28, 0.27, 0.24, 0.14, 0.07]))
        region = str(rng.choice(regions_by_market[market]))
        segment = str(rng.choice(segments, p=[0.52, 0.30, 0.18]))
        pay_type = str(rng.choice(payment_types, p=[0.38, 0.28, 0.22, 0.12]))
        lat = float(np.round(rng.uniform(-35.0, 55.0), 4))
        lon = float(np.round(rng.uniform(-120.0, 145.0), 4))

        # Non-linear delay probability strongly coupled to Shipping Mode (matches real DataCo dynamics)
        # Note: in real DataCo, First Class & Second Class have notably high late rates relative
        # to tight scheduled SLAs, while Standard Class has moderate-high late rate and Same Day low-mid.
        # Here we model realistic operational upgrade benefit (faster tier lowers delay risk) with
        # rich contextual interactions (market, payment type, peak Q4, order value).
        mode_logit = {
            "Standard Class": 0.95,
            "Second Class": 0.25,
            "First Class": -0.65,
            "Same Day": -1.55,
        }[mode]
        market_logit = {"LATAM": 0.45, "Africa": 0.55, "Europe": 0.15, "Pacific Asia": 0.25, "USCA": -0.25}[market]
        q4_peak = 0.65 if order_dt.month in (11, 12) else 0.0
        pay_logit = 0.35 if pay_type == "TRANSFER" else (-0.15 if pay_type == "DEBIT" else 0.0)

        n_items = int(rng.choice([1, 2, 3], p=[0.62, 0.28, 0.10]))
        total_sales_est = 0.0
        item_specs = []
        for _ in range(n_items):
            dept, cat = depts_and_cats[int(rng.integers(0, len(depts_and_cats)))]
            qty = int(rng.integers(1, 6))
            price = float(np.round(rng.uniform(35.0, 420.0), 2))
            disc = float(np.round(rng.uniform(0.0, 0.22), 3))
            sales = float(np.round(qty * price, 2))
            total_sales_est += sales
            item_specs.append((dept, cat, qty, price, disc, sales))

        high_val_peak = 0.85 if (total_sales_est > 800 and order_dt.month in (11, 12)) else 0.0
        weekend_std = 0.70 if (order_dt.weekday() >= 5 and mode == "Standard Class") else 0.0
        logit = (
            -0.35
            + mode_logit
            + market_logit
            + q4_peak
            + pay_logit
            + high_val_peak
            + weekend_std
            + 0.30 * (n_items >= 3)
            + float(rng.normal(0.0, 0.65))
        )
        prob = 1.0 / (1.0 + np.exp(-logit))
        late_label = int(rng.uniform() < prob)
        real_days = max(0, sched + (int(rng.integers(1, 4)) if late_label == 1 else int(rng.integers(-1, 1))))

        for item_idx, (dept, cat, qty, price, disc, sales) in enumerate(item_specs):
            # Inject 4 label-conflict orders in the first 20 multi-item orders to verify conflict dropper
            item_label = late_label
            if i in (5, 11, 17, 23) and item_idx == 1:
                item_label = 1 - late_label
            rows.append(
                {
                    "Order Id": oid,
                    "order date (DateOrders)": order_dt.strftime("%m/%d/%Y %H:%M"),
                    "shipping date (DateOrders)": (order_dt + timedelta(days=real_days)).strftime(
                        "%m/%d/%Y %H:%M"
                    ),
                    "Shipping Mode": mode,
                    "Days for shipment (scheduled)": sched,
                    "Days for shipping (real)": real_days,
                    "Delivery Status": "Late delivery" if item_label == 1 else "Shipping on time",
                    "Order Status": "COMPLETE",
                    "Order Region": region,
                    "Market": market,
                    "Category Name": cat,
                    "Department Name": dept,
                    "Customer Segment": segment,
                    "Type": pay_type,
                    "Order Item Quantity": qty,
                    "Sales": sales,
                    "Order Item Discount Rate": disc,
                    "Order Item Product Price": price,
                    "Benefit per order": round(sales * 0.12, 2),
                    "Order Profit Per Order": round(sales * 0.12, 2),
                    "Order Item Profit Ratio": 0.12,
                    "Latitude": lat,
                    "Longitude": lon,
                    TARGET_COLUMN: item_label,
                }
            )

    return pd.DataFrame(rows)


def aggregate_to_order_level(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Aggregate line-item DataCo rows to unique `Order Id` level with strict label-conflict drop."""
    df = raw_df.copy()
    raw_rows = len(df)
    raw_unique_orders = int(df["Order Id"].nunique())

    # 1. Explicitly audit label consistency per Order Id — never silently take the first row
    label_nunique = df.groupby("Order Id")[TARGET_COLUMN].nunique()
    conflicting_ids = label_nunique[label_nunique > 1].index
    dropped_conflicting_orders = len(conflicting_ids)
    if dropped_conflicting_orders > 0:
        df = df[~df["Order Id"].isin(conflicting_ids)].copy()

    # Assert zero remaining label conflicts
    assert (df.groupby("Order Id")[TARGET_COLUMN].nunique() == 1).all(), (
        "Label conflict remained after filtering!"
    )

    # Sort so highest-Sales line item is first per order (defines primary Category & Department)
    df = df.sort_values(["Order Id", "Sales"], ascending=[True, False])

    agg = (
        df.groupby("Order Id", sort=False)
        .agg(
            order_date_raw=("order date (DateOrders)", "first"),
            **{
                PRIMARY_ACTIONABLE_FEATURE: (PRIMARY_ACTIONABLE_FEATURE, "first"),
                DERIVED_ACTIONABLE_FEATURE: (DERIVED_ACTIONABLE_FEATURE, "first"),
                "Order Region": ("Order Region", "first"),
                "Market": ("Market", "first"),
                "Category Name": ("Category Name", "first"),
                "Department Name": ("Department Name", "first"),
                "Customer Segment": ("Customer Segment", "first"),
                "Type": ("Type", "first"),
                "Order Item Quantity": ("Order Item Quantity", "sum"),
                "Sales": ("Sales", "sum"),
                "Order Item Discount Rate": ("Order Item Discount Rate", "mean"),
                "Order Item Product Price": ("Order Item Product Price", "mean"),
                "Latitude": ("Latitude", "first"),
                "Longitude": ("Longitude", "first"),
                TARGET_COLUMN: (TARGET_COLUMN, "first"),
                "item_count": ("Sales", "size"),
            },
        )
        .reset_index()
    )

    agg["Sales"] = agg["Sales"].round(2)
    agg["Order Item Discount Rate"] = agg["Order Item Discount Rate"].round(4)
    agg["Order Item Product Price"] = agg["Order Item Product Price"].round(2)

    agg["order_date"] = pd.to_datetime(agg["order_date_raw"], format="mixed", errors="coerce")
    dropped_invalid_dates = int(agg["order_date"].isna().sum())
    if dropped_invalid_dates > 0:
        agg = agg.dropna(subset=["order_date"]).copy()

    agg["order_month"] = agg["order_date"].dt.month.astype(int)
    agg["order_dayofweek"] = agg["order_date"].dt.day_of_week.astype(int)
    agg["order_hour"] = agg["order_date"].dt.hour.astype(int)
    agg["order_id"] = agg["Order Id"].astype(int).map(lambda x: f"ORD-{x}")

    stats = {
        "raw_rows": raw_rows,
        "raw_unique_orders": raw_unique_orders,
        "dropped_conflicting_orders": dropped_conflicting_orders,
        "dropped_invalid_dates": dropped_invalid_dates,
        "clean_orders": len(agg),
    }
    return agg, stats


def temporal_order_split(
    orders_df: pd.DataFrame,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strictly sort by (order_date, Order Id) and split 70/15/15 with zero Order Id overlap."""
    ordered = orders_df.sort_values(["order_date", "Order Id"], ascending=[True, True]).reset_index(
        drop=True
    )
    n = len(ordered)
    i_train = int(n * train_frac)
    i_val = int(n * (train_frac + val_frac))

    train_df = ordered.iloc[:i_train].copy()
    val_df = ordered.iloc[i_train:i_val].copy()
    test_df = ordered.iloc[i_val:].copy()

    # Hard assertions: zero Order Id leakage + monotonic temporal ordering
    train_ids = set(train_df["Order Id"])
    val_ids = set(val_df["Order Id"])
    test_ids = set(test_df["Order Id"])
    assert train_ids.isdisjoint(val_ids), "Order Id overlap between train and val!"
    assert train_ids.isdisjoint(test_ids), "Order Id overlap between train and test!"
    assert val_ids.isdisjoint(test_ids), "Order Id overlap between val and test!"

    assert train_df["order_date"].max() <= val_df["order_date"].min(), (
        "Temporal ordering violated between train and val!"
    )
    assert val_df["order_date"].max() <= test_df["order_date"].min(), (
        "Temporal ordering violated between val and test!"
    )

    return train_df, val_df, test_df


def persist_sqlite_operational_db(test_df: pd.DataFrame, db_path: Path) -> None:
    """Persist the 500 most recent test-set orders and shared shipping options to SQLite."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    recent = test_df.tail(500).copy()
    recent["order_date"] = recent["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    keep_cols = ["order_id", "Order Id", "order_date", *ALL_MODEL_FEATURES, TARGET_COLUMN]
    recent = recent[keep_cols]

    conn = sqlite3.connect(db_path)
    try:
        recent.to_sql("orders", conn, if_exists="replace", index=False)
        pd.DataFrame(SHIPPING_OPTIONS_CATALOG).to_sql(
            "shipping_options", conn, if_exists="replace", index=False
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_order_id ON orders(order_id)")
        conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_market ON orders("Market")')
        conn.commit()
    finally:
        conn.close()


def prepare_dataco(csv_path: Path | None = None, allow_fallback: bool = True) -> dict[str, Any]:
    assert_no_leakage(ALL_MODEL_FEATURES)

    source_path = csv_path or RAW_DATACO_PATH
    if source_path.exists():
        logger.info("Loading real Kaggle DataCo CSV from %s ...", source_path)
        raw_df = pd.read_csv(source_path, encoding="latin-1")
        data_source = "kaggle_dataco_real_csv"
    elif allow_fallback:
        logger.warning(
            "Raw Kaggle CSV not found at %s. Generating exact-schema DataCo fallback dataset.",
            source_path,
        )
        raw_df = _generate_exact_schema_fallback()
        data_source = "synthetic_dataco_schema_fallback"
    else:
        raise FileNotFoundError(f"Real Kaggle DataCo CSV not found at {source_path}")

    orders_df, agg_stats = aggregate_to_order_level(raw_df)
    train_df, val_df, test_df = temporal_order_split(orders_df)

    # Empirically calibrate & verify Shipping Mode -> Days for shipment (scheduled) from train split
    schedule_audit = calibrate_scheduled_days_map(train_df)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    settings.artifacts_path.mkdir(parents=True, exist_ok=True)

    keep_cols = ["order_id", "Order Id", "order_date", *ALL_MODEL_FEATURES, TARGET_COLUMN]
    for split_name, split_df in (("train", train_df), ("val", val_df), ("test", test_df)):
        out = split_df[keep_cols].copy()
        out["order_date"] = out["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
        out.to_csv(PROCESSED_DIR / f"{split_name}.csv", index=False)

    (settings.artifacts_path / "shipping_mode_schedule_map.json").write_text(
        json.dumps(schedule_audit, indent=2), encoding="utf-8"
    )

    persist_sqlite_operational_db(test_df, settings.db_path)

    report = {
        "prepared_at": datetime.now(UTC).isoformat(),
        "data_source": data_source,
        "source_path": str(source_path),
        "leakage_audit_passed": True,
        "aggregation_stats": agg_stats,
        "splits": {
            "train": {
                "orders": len(train_df),
                "late_rate": round(float(train_df[TARGET_COLUMN].mean()), 4),
                "date_min": train_df["order_date"].min().isoformat(),
                "date_max": train_df["order_date"].max().isoformat(),
            },
            "val_calibration": {
                "orders": len(val_df),
                "late_rate": round(float(val_df[TARGET_COLUMN].mean()), 4),
                "date_min": val_df["order_date"].min().isoformat(),
                "date_max": val_df["order_date"].max().isoformat(),
            },
            "test": {
                "orders": len(test_df),
                "late_rate": round(float(test_df[TARGET_COLUMN].mean()), 4),
                "date_min": test_df["order_date"].min().isoformat(),
                "date_max": test_df["order_date"].max().isoformat(),
            },
        },
        "shipping_mode_schedule_audit": schedule_audit,
        "sqlite_operational_orders": min(500, len(test_df)),
    }
    (settings.artifacts_path / "data_prep_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )

    logger.info(
        "Prepared %s unique orders (dropped %d conflicting-label orders) -> train=%s, val=%s, test=%s",
        f"{agg_stats['clean_orders']:,}",
        agg_stats["dropped_conflicting_orders"],
        f"{len(train_df):,}",
        f"{len(val_df):,}",
        f"{len(test_df):,}",
    )
    logger.info(
        "Verified Shipping Mode -> Scheduled Days (train mode): %s", schedule_audit["mapping"]
    )
    return report


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Prepare DataCo V2.1 order-grouped temporal dataset.")
    parser.add_argument("--csv", type=Path, default=None, help="Path to DataCoSupplyChainDataset.csv")
    parser.add_argument(
        "--strict-real",
        action="store_true",
        help="Fail instead of falling back if raw Kaggle CSV is missing.",
    )
    args = parser.parse_args()
    prepare_dataco(csv_path=args.csv, allow_fallback=not args.strict_real)


if __name__ == "__main__":
    main()
