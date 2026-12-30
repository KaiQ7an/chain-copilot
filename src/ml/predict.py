"""Calibrated delay-risk inference, Actionable vs Contextual SHAP, and Associational Counterfactual scoring."""

from __future__ import annotations

import hashlib
import io
import sqlite3
from threading import Lock
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from src.config import settings
from src.data.leakage_audit import (
    ACTIONABLE_FEATURES,
    ALL_MODEL_FEATURES,
    DERIVED_ACTIONABLE_FEATURE,
    MODEL_CATEGORICAL_FEATURES,
    PRIMARY_ACTIONABLE_FEATURE,
    SHIPPING_MODE_TIERS,
    is_valid_upgrade,
    load_scheduled_days_map,
)
from src.ops.model_registry import RISK_MODEL, verified_bytes

ASSOCIATIONAL_CAVEAT = (
    "Associational counterfactual estimate: reflects historical late-delivery correlation "
    "with Shipping Mode and derived scheduled days in DataCo. Not a causal treatment effect — "
    "subject to selection/urgency confounding. The SLA changes too. Isotonic endpoints are not guarantees. SHAP explains raw model scores only."
)


def classify_risk_tier(probability: float) -> str:
    """Risk tiers aligned with SOP-01 §1.2."""
    if probability >= 0.70:
        return "High"
    if probability >= 0.40:
        return "Medium"
    return "Low"


def get_order_by_id(order_id: str) -> dict[str, Any] | None:
    if not settings.db_path.exists():
        return None
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


class CalibratedRiskPredictor:
    """Provides raw + isotonic-calibrated probabilities, grouped Actionable/Contextual SHAP,
    and upgrade-only associational counterfactual rescoring."""

    def __init__(self) -> None:
        snapshot = verified_bytes(settings.artifacts_path / RISK_MODEL)
        self.digest = hashlib.sha256(snapshot).hexdigest()
        bundle = joblib.load(io.BytesIO(snapshot))
        self.raw_pipeline = bundle["raw_pipeline"]
        self.calibrated_model = bundle["calibrated_model"]
        self.preprocessor = self.raw_pipeline.named_steps["preprocessor"]
        self.classifier = self.raw_pipeline.named_steps["classifier"]
        self.feature_names = list(self.preprocessor.get_feature_names_out())
        self.explainer = shap.TreeExplainer(self.classifier)
        self.schedule_map = load_scheduled_days_map(settings.artifacts_path)

    def _to_frame(self, rows: list[dict[str, Any]]) -> pd.DataFrame:
        for row in rows:
            mode=row.get(PRIMARY_ACTIONABLE_FEATURE)
            if mode not in self.schedule_map or row.get(DERIVED_ACTIONABLE_FEATURE)!=self.schedule_map[mode]:
                raise ValueError("Invalid mode or inconsistent scheduled days")
        return pd.DataFrame([{col: r.get(col) for col in ALL_MODEL_FEATURES} for r in rows])

    def predict_batch_calibrated(self, rows: list[dict[str, Any]]) -> list[tuple[float, float]]:
        """Return list of (raw_prob, calibrated_prob) for a batch of order dicts."""
        if not rows:
            return []
        df = self._to_frame(rows)
        raw_probs = self.raw_pipeline.predict_proba(df)[:, 1]
        cal_probs = self.calibrated_model.predict_proba(df)[:, 1]
        return [
            (round(float(r), 4), round(float(c), 4))
            for r, c in zip(raw_probs, cal_probs, strict=True)
        ]

    def predict_order_risk(self, order_record: dict[str, Any], top_contextual: int = 5) -> dict[str, Any]:
        df = self._to_frame([order_record])
        raw_prob = float(self.raw_pipeline.predict_proba(df)[0, 1])
        cal_prob = float(self.calibrated_model.predict_proba(df)[0, 1])
        risk_tier = classify_risk_tier(cal_prob)

        transformed = self.preprocessor.transform(df)
        raw_shap = self.explainer.shap_values(transformed)
        if isinstance(raw_shap, list):
            raw_shap = raw_shap[1]
        vec = np.asarray(raw_shap)[0]

        base_val = self.explainer.expected_value
        base_log_odds = float(np.asarray(base_val).ravel()[0]) if isinstance(base_val, (list, np.ndarray)) else float(base_val)

        grouped: dict[str, float] = {f: 0.0 for f in ALL_MODEL_FEATURES}
        for idx, name in enumerate(self.feature_names):
            if name.startswith("num__"):
                grouped[name.removeprefix("num__")] += float(vec[idx])
            elif name.startswith("cat__"):
                rem = name.removeprefix("cat__")
                matched = next(
                    (cf for cf in MODEL_CATEGORICAL_FEATURES if rem.startswith(f"{cf}_")),
                    None,
                )
                if matched:
                    grouped[matched] += float(vec[idx])

        # Group actionable lever (Shipping Mode + derived Days for shipment (scheduled))
        act_breakdown = []
        act_total = 0.0
        for feat in ACTIONABLE_FEATURES:
            val = grouped[feat]
            act_total += val
            act_breakdown.append(
                {
                    "feature": feat,
                    "value": order_record.get(feat),
                    "shap_value": round(val, 4),
                    "direction": "increases_risk" if val >= 0 else "reduces_risk",
                }
            )

        actionable_shap = {
            "group_label": "Shipping Mode + Derived Schedule (Actionable Lever)",
            "shipping_mode": order_record.get(PRIMARY_ACTIONABLE_FEATURE),
            "scheduled_days": order_record.get(DERIVED_ACTIONABLE_FEATURE),
            "combined_shap_value": round(act_total, 4),
            "direction": "increases_risk" if act_total >= 0 else "reduces_risk",
            "components": act_breakdown,
        }

        contextual_factors = []
        for feat in ALL_MODEL_FEATURES:
            if feat in ACTIONABLE_FEATURES:
                continue
            val = grouped[feat]
            raw_v = order_record.get(feat)
            contextual_factors.append(
                {
                    "feature": feat,
                    "value": round(raw_v, 3) if isinstance(raw_v, float) else raw_v,
                    "shap_value": round(val, 4),
                    "direction": "increases_risk" if val >= 0 else "reduces_risk",
                }
            )
        contextual_factors.sort(key=lambda x: abs(x["shap_value"]), reverse=True)

        return {
            "order_id": order_record.get("order_id"),
            "raw_late_prob": round(raw_prob, 4),
            "calibrated_late_prob": round(cal_prob, 4),
            "risk_level": risk_tier,
            "base_log_odds": round(base_log_odds, 4),
            "actionable_shap": actionable_shap,
            "contextual_shap": contextual_factors[:top_contextual],
            "escalation_required": risk_tier == "High",
            "sop_reference": "SOP-01 §1.2",
        }

    def rescore_associational_counterfactual(
        self,
        order_record: dict[str, Any],
        new_shipping_mode: str,
        allow_same_tier: bool = True,
    ) -> dict[str, Any]:
        """Associational counterfactual rescoring by changing Shipping Mode only.

        Strictly enforces:
        1. `Days for shipment (scheduled)` is deterministically derived from `new_shipping_mode`.
        2. Downgrades (e.g., First Class -> Standard Class) are prohibited.
        """
        current_mode = str(order_record.get(PRIMARY_ACTIONABLE_FEATURE, ""))
        if new_shipping_mode not in SHIPPING_MODE_TIERS:
            raise ValueError(
                f"Unknown Shipping Mode '{new_shipping_mode}'. Valid: {SHIPPING_MODE_TIERS}"
            )
        if not is_valid_upgrade(current_mode, new_shipping_mode):
            raise ValueError(
                f"Downgrade prohibited: cannot change '{current_mode}' -> '{new_shipping_mode}'."
            )
        if not allow_same_tier and new_shipping_mode == current_mode:
            raise ValueError(f"Target mode '{new_shipping_mode}' equals current mode.")

        derived_days = self.schedule_map[new_shipping_mode]
        cf_record = dict(order_record)
        cf_record[PRIMARY_ACTIONABLE_FEATURE] = new_shipping_mode
        cf_record[DERIVED_ACTIONABLE_FEATURE] = derived_days

        probs = self.predict_batch_calibrated([order_record, cf_record])
        base_raw, base_cal = probs[0]
        cf_raw, cf_cal = probs[1]

        return {
            "order_id": order_record.get("order_id"),
            "estimate_type": "associational_counterfactual",
            "confounding_caveat": ASSOCIATIONAL_CAVEAT,
            "baseline_shipping_mode": current_mode,
            "baseline_scheduled_days": order_record.get(DERIVED_ACTIONABLE_FEATURE),
            "counterfactual_shipping_mode": new_shipping_mode,
            "derived_scheduled_days": derived_days,
            "baseline_raw_prob": base_raw,
            "baseline_calibrated_prob": base_cal,
            "counterfactual_raw_prob": cf_raw,
            "counterfactual_calibrated_prob": cf_cal,
            "calibrated_prob_delta": round(cf_cal - base_cal, 4),
            "counterfactual_risk_level": classify_risk_tier(cf_cal),
        }


_lock = Lock()
_active: CalibratedRiskPredictor | None = None
_active_directory = None
_failed_digest: str | None = None


def model_state(digest: str | None) -> str:
    """Read-only probe. No deserialization on health or registry requests."""
    with _lock:
        if not digest or _failed_digest == digest:
            return "unavailable"
        if _active and _active.digest == digest and _active_directory == settings.artifacts_path:
            return "loaded"
        return "verified"


def model_ready() -> bool:
    try:
        snapshot = verified_bytes(settings.artifacts_path/RISK_MODEL)
        return model_state(hashlib.sha256(snapshot).hexdigest()) != "unavailable"
    except FileNotFoundError:
        return False


def get_predictor() -> CalibratedRiskPredictor:
    global _active, _active_directory, _failed_digest
    directory = settings.artifacts_path
    digest = hashlib.sha256(verified_bytes(directory / RISK_MODEL)).hexdigest()
    with _lock:
        if _active and _active.digest == digest and _active_directory == directory:
            return _active
        try:
            predictor = CalibratedRiskPredictor()
        except Exception as exc:
            _failed_digest = digest
            raise FileNotFoundError("Invalid model bundle") from exc
        _active, _active_directory, _failed_digest = predictor, directory, None
        return predictor


def _clear_predictor():
    global _active, _active_directory, _failed_digest
    with _lock:
        _active, _active_directory, _failed_digest = None, None, None


get_predictor.cache_clear = _clear_predictor
