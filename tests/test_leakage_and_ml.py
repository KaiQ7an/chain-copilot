"""Tests for leakage audit, order-grouped chronological splits, calibrated ML & SHAP."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from src.config import settings
from src.data.leakage_audit import (
    ALL_MODEL_FEATURES,
    DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS,
    DERIVED_ACTIONABLE_FEATURE,
    LEAKY_COLUMNS,
    PRIMARY_ACTIONABLE_FEATURE,
    TARGET_COLUMN,
    DataLeakageError,
    assert_no_leakage,
    is_valid_upgrade,
)
from src.data.prepare_dataco import PROCESSED_DIR, _generate_exact_schema_fallback
from src.ml.predict import get_order_by_id, get_predictor


def test_leakage_audit_blocks_target_and_post_outcome_columns():
    # Clean feature whitelist must pass
    assert_no_leakage(ALL_MODEL_FEATURES)
    assert TARGET_COLUMN == "Late_delivery_risk"

    # Target and every blacklisted post-outcome column must fail fast
    for leaky_col in LEAKY_COLUMNS:
        with pytest.raises(DataLeakageError):
            assert_no_leakage([*ALL_MODEL_FEATURES, leaky_col])


def test_order_grouped_chronological_splits_zero_overlap():
    train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
    val_df = pd.read_csv(PROCESSED_DIR / "val.csv")
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

    train_ids = set(train_df["Order Id"])
    val_ids = set(val_df["Order Id"])
    test_ids = set(test_df["Order Id"])

    assert train_ids.isdisjoint(val_ids)
    assert train_ids.isdisjoint(test_ids)
    assert val_ids.isdisjoint(test_ids)

    # Strictly chronological ascending order
    assert pd.to_datetime(train_df["order_date"]).max() <= pd.to_datetime(val_df["order_date"]).min()
    assert pd.to_datetime(val_df["order_date"]).max() <= pd.to_datetime(test_df["order_date"]).min()

    # Every line-item conflict audit metric is recorded
    prep = json.loads((settings.artifacts_path / "data_prep_report.json").read_text(encoding="utf-8"))
    assert prep["leakage_audit_passed"] is True
    assert "dropped_conflicting_orders" in prep["aggregation_stats"]
    assert prep["aggregation_stats"]["dropped_conflicting_orders"] >= 0


def test_calibrated_model_metrics_and_monotonic_note():
    metrics_path = settings.artifacts_path / "model_metrics.json"
    assert metrics_path.exists()
    data = json.loads(metrics_path.read_text(encoding="utf-8"))

    models = {m["model"]: m for m in data["models"]}
    expected_models = {
        "Logistic Regression (Baseline)",
        "Random Forest",
        "XGBoost (Raw)",
        "XGBoost (Isotonic Calibrated)",
    }
    assert expected_models.issubset(models.keys())

    for m in models.values():
        assert 0.5 <= m["roc_auc"] <= 1.0
        assert 0.0 <= m["brier_score"] <= 1.0
        assert 0.0 <= m["ece"] <= 1.0
        assert len(m["calibration_curve"]) >= 5

    assert "monotonic" in data["calibration_note"].lower()


def test_actionable_vs_contextual_shap_and_counterfactual_derivation():
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")
    # Pick a Standard Class order from operational SQLite DB so upgrades exist
    std_candidates = test_df[test_df[PRIMARY_ACTIONABLE_FEATURE] == "Standard Class"]["order_id"].tolist()
    order = None
    for oid in reversed(std_candidates):
        order = get_order_by_id(oid)
        if order is not None:
            break
    assert order is not None

    predictor = get_predictor()
    pred = predictor.predict_order_risk(order, top_contextual=5)

    assert 0.0 <= pred["raw_late_prob"] <= 1.0
    assert 0.0 <= pred["calibrated_late_prob"] <= 1.0
    assert pred["actionable_shap"]["shipping_mode"] == "Standard Class"
    assert len(pred["actionable_shap"]["components"]) == 2
    assert len(pred["contextual_shap"]) == 5
    for f in pred["contextual_shap"]:
        assert f["feature"] not in (PRIMARY_ACTIONABLE_FEATURE, DERIVED_ACTIONABLE_FEATURE)

    # Upgrade derives scheduled days deterministically & marks associational estimate
    cf = predictor.rescore_associational_counterfactual(order, "First Class")
    assert cf["estimate_type"] == "associational_counterfactual"
    assert cf["derived_scheduled_days"] == predictor.schedule_map["First Class"]
    assert "confounding" in cf["confounding_caveat"].lower()

    # Downgrade MUST be rejected
    assert not is_valid_upgrade("First Class", "Standard Class")
    upgraded_order = dict(order)
    upgraded_order[PRIMARY_ACTIONABLE_FEATURE] = "First Class"
    upgraded_order[DERIVED_ACTIONABLE_FEATURE] = predictor.schedule_map["First Class"]
    with pytest.raises(ValueError, match="Downgrade prohibited"):
        predictor.rescore_associational_counterfactual(upgraded_order, "Standard Class")


def test_fallback_fixture_enforces_deterministic_mode_schedule_mapping():
    fallback_df = _generate_exact_schema_fallback(n_orders=200, seed=42)
    expected_days = fallback_df[PRIMARY_ACTIONABLE_FEATURE].map(
        DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS
    )
    assert (fallback_df[DERIVED_ACTIONABLE_FEATURE] == expected_days).all()

    # Predictor must still reject inconsistent (Shipping Mode, scheduled days) inputs
    predictor = get_predictor()
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")
    row = test_df.iloc[0].to_dict()
    row[PRIMARY_ACTIONABLE_FEATURE] = "Standard Class"
    row[DERIVED_ACTIONABLE_FEATURE] = DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS["Standard Class"] + 1
    with pytest.raises(ValueError, match="Invalid mode or inconsistent scheduled days"):
        predictor.predict_batch_calibrated([row])
