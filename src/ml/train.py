"""Train & benchmark calibrated delay-risk models on order-grouped temporal DataCo splits.

Compares on the held-out temporal test split:
1. Logistic Regression (Baseline)
2. Random Forest
3. XGBoost (Raw)
4. XGBoost (Isotonic Calibrated on temporal validation split)

Outputs:
- `artifacts/xgb_calibrated_bundle.joblib`
- `artifacts/model_metrics.json` (ROC-AUC, PR-AUC, F1, Brier, ECE, 10-bin calibration curves)
"""

from __future__ import annotations

import json
import logging
import warnings
from datetime import UTC, datetime
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from src.config import settings
from src.data.leakage_audit import (
    ACTIONABLE_FEATURES,
    ALL_MODEL_FEATURES,
    CONTEXTUAL_FEATURES,
    MODEL_CATEGORICAL_FEATURES,
    MODEL_NUMERICAL_FEATURES,
    TARGET_COLUMN,
    assert_no_leakage,
)
from src.data.prepare_dataco import PROCESSED_DIR
from src.ops.model_registry import record_digest

try:
    from sklearn.frozen import FrozenEstimator
except ImportError:  # sklearn < 1.6
    FrozenEstimator = None  # type: ignore[assignment,misc]


def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), MODEL_NUMERICAL_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                MODEL_CATEGORICAL_FEATURES,
            ),
        ],
        remainder="drop",
    )


def compute_ece_and_curve(
    y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10
) -> tuple[float, list[dict[str, Any]]]:
    """Compute Expected Calibration Error (ECE) and 10-bin reliability diagram data."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    curve: list[dict[str, Any]] = []
    n = len(y_true)

    for i in range(n_bins):
        lo, hi = float(bins[i]), float(bins[i + 1])
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        mean_pred = float(y_prob[mask].mean())
        frac_pos = float(y_true[mask].mean())
        ece += (cnt / max(1, n)) * abs(frac_pos - mean_pred)
        curve.append(
            {
                "bin": f"{lo:.1f}-{hi:.1f}",
                "bin_center": round((lo + hi) / 2.0, 3),
                "mean_predicted": round(mean_pred, 4),
                "fraction_positive": round(frac_pos, 4),
                "count": cnt,
            }
        )
    return round(float(ece), 4), curve


def _evaluate_probs(name: str, y_test: np.ndarray, y_prob: np.ndarray) -> dict[str, Any]:
    y_pred = (y_prob >= 0.5).astype(int)
    cm = confusion_matrix(y_test, y_pred)
    ece, cal_curve = compute_ece_and_curve(y_test, y_prob, n_bins=10)
    return {
        "model": name,
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_test, y_prob)), 4),
        "f1": round(float(f1_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "brier_score": round(float(brier_score_loss(y_test, y_prob)), 4),
        "ece": ece,
        "calibration_curve": cal_curve,
        "confusion_matrix": {
            "tn": int(cm[0, 0]),
            "fp": int(cm[0, 1]),
            "fn": int(cm[1, 0]),
            "tp": int(cm[1, 1]),
        },
    }


def _sample_roc_curve(y_true: np.ndarray, y_prob: np.ndarray, points: int = 25) -> list[dict[str, float]]:
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    idxs = np.linspace(0, len(fpr) - 1, min(points, len(fpr)), dtype=int)
    return [{"fpr": round(float(fpr[i]), 4), "tpr": round(float(tpr[i]), 4)} for i in idxs]


def _fit_isotonic_calibrator(
    xgb_pipeline: Pipeline, X_val: pd.DataFrame, y_val: np.ndarray
) -> CalibratedClassifierCV:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if FrozenEstimator is not None:
            calibrator = CalibratedClassifierCV(
                estimator=FrozenEstimator(xgb_pipeline),
                method="isotonic",
            )
        else:
            calibrator = CalibratedClassifierCV(
                estimator=xgb_pipeline,
                method="isotonic",
                cv="prefit",
            )
        calibrator.fit(X_val, y_val)
    return calibrator


def _compute_global_shap(xgb_pipeline: Pipeline, X_sample: pd.DataFrame) -> list[dict[str, Any]]:
    preprocessor: ColumnTransformer = xgb_pipeline.named_steps["preprocessor"]
    clf: XGBClassifier = xgb_pipeline.named_steps["classifier"]
    transformed = preprocessor.transform(X_sample)
    feature_names = list(preprocessor.get_feature_names_out())

    explainer = shap.TreeExplainer(clf)
    raw_shap = explainer.shap_values(transformed)
    if isinstance(raw_shap, list):
        raw_shap = raw_shap[1]

    grouped: dict[str, np.ndarray] = {f: np.zeros(len(X_sample)) for f in ALL_MODEL_FEATURES}
    for idx, name in enumerate(feature_names):
        if name.startswith("num__"):
            raw_feat = name.removeprefix("num__")
            grouped[raw_feat] += raw_shap[:, idx]
        elif name.startswith("cat__"):
            remainder = name.removeprefix("cat__")
            matched = next(
                (cf for cf in MODEL_CATEGORICAL_FEATURES if remainder.startswith(f"{cf}_")),
                None,
            )
            if matched:
                grouped[matched] += raw_shap[:, idx]

    importance = [
        {
            "feature": feat,
            "group": "actionable" if feat in ACTIONABLE_FEATURES else "contextual",
            "mean_abs_shap": round(float(np.mean(np.abs(vals))), 4),
        }
        for feat, vals in grouped.items()
    ]
    importance.sort(key=lambda x: x["mean_abs_shap"], reverse=True)
    return importance[:10]


def train_and_evaluate() -> dict[str, Any]:
    assert_no_leakage(ALL_MODEL_FEATURES)

    for split in ("train", "val", "test"):
        p = PROCESSED_DIR / f"{split}.csv"
        if not p.exists():
            raise FileNotFoundError(
                f"Processed split {p} not found. Run `uv run python -m src.data.prepare_dataco` first."
            )

    train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
    val_df = pd.read_csv(PROCESSED_DIR / "val.csv")
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

    X_train, y_train = train_df[ALL_MODEL_FEATURES], train_df[TARGET_COLUMN].astype(int).to_numpy()
    X_val, y_val = val_df[ALL_MODEL_FEATURES], val_df[TARGET_COLUMN].astype(int).to_numpy()
    X_test, y_test = test_df[ALL_MODEL_FEATURES], test_df[TARGET_COLUMN].astype(int).to_numpy()

    candidates: list[tuple[str, Any]] = [
        ("Logistic Regression (Baseline)", LogisticRegression(max_iter=1000, random_state=42)),
        (
            "Random Forest",
            RandomForestClassifier(
                n_estimators=240,
                max_depth=14,
                min_samples_leaf=5,
                random_state=42,
                n_jobs=-1,
            ),
        ),
        (
            "XGBoost (Raw)",
            XGBClassifier(
                n_estimators=300,
                max_depth=4,
                learning_rate=0.045,
                min_child_weight=6,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_alpha=0.1,
                reg_lambda=2.0,
                eval_metric="logloss",
                random_state=42,
                n_jobs=-1,
            ),
        ),
    ]

    results: list[dict[str, Any]] = []
    roc_curves: dict[str, list[dict[str, float]]] = {}
    fitted: dict[str, Pipeline] = {}

    for name, est in candidates:
        prep=build_preprocessor()
        if isinstance(est,LogisticRegression):
            prep.set_params(sparse_threshold=1.0,cat__sparse_output=True)
        pipe = Pipeline([("preprocessor", prep), ("classifier", est)])
        pipe.fit(X_train, y_train)
        y_prob = pipe.predict_proba(X_test)[:, 1]
        metrics = _evaluate_probs(name, y_test, y_prob)
        results.append(metrics)
        roc_curves[name] = _sample_roc_curve(y_test, y_prob)
        fitted[name] = pipe
        logging.getLogger(__name__).info(
            "[%-30s] ROC-AUC=%.4f | F1=%.4f | Brier=%.4f | ECE=%.4f",
            name,
            metrics["roc_auc"],
            metrics["f1"],
            metrics["brier_score"],
            metrics["ece"],
        )

    xgb_raw_pipe = fitted["XGBoost (Raw)"]
    xgb_cal = _fit_isotonic_calibrator(xgb_raw_pipe, X_val, y_val)
    y_prob_cal = xgb_cal.predict_proba(X_test)[:, 1]
    cal_metrics = _evaluate_probs("XGBoost (Isotonic Calibrated)", y_test, y_prob_cal)
    results.append(cal_metrics)
    roc_curves["XGBoost (Isotonic Calibrated)"] = _sample_roc_curve(y_test, y_prob_cal)
    logging.getLogger(__name__).info(
        "[%-30s] ROC-AUC=%.4f | F1=%.4f | Brier=%.4f | ECE=%.4f",
        "XGBoost (Isotonic Calibrated)",
        cal_metrics["roc_auc"],
        cal_metrics["f1"],
        cal_metrics["brier_score"],
        cal_metrics["ece"],
    )

    settings.artifacts_path.mkdir(parents=True, exist_ok=True)
    bundle_path = settings.artifacts_path / "xgb_calibrated_bundle.joblib"
    joblib.dump(
        {
            "raw_pipeline": xgb_raw_pipe,
            "calibrated_model": xgb_cal,
            "all_features": ALL_MODEL_FEATURES,
            "actionable_features": ACTIONABLE_FEATURES,
            "contextual_features": CONTEXTUAL_FEATURES,
            "categorical_features": MODEL_CATEGORICAL_FEATURES,
            "trained_at": datetime.now(UTC).isoformat(),
        },
        bundle_path,
    )

    record_digest(bundle_path)
    sample_X = X_test.sample(n=min(400, len(X_test)), random_state=42)
    global_shap = _compute_global_shap(xgb_raw_pipe, sample_X)

    summary = {
        "trained_at": datetime.now(UTC).isoformat(),
        "split_protocol": "Order-Id grouped + strict temporal ascending 70/15/15 split",
        "calibration_note": (
            "Isotonic Calibration is fitted on the held-out temporal validation split (15%). "
            "Because isotonic regression is a monotonic transformation, it preserves probability "
            "ranking (ROC-AUC unchanged aside from step-function ties) and specifically improves "
            "probability calibration (Brier Score & ECE), assuming temporal adjacency between "
            "validation and test periods."
        ),
        "train_orders": len(train_df),
        "val_orders": len(val_df),
        "test_orders": len(test_df),
        "test_positive_rate": round(float(y_test.mean()), 4),
        "selected_model": "XGBoost (Isotonic Calibrated)",
        "models": results,
        "global_shap_importance": global_shap,
        "roc_curves": roc_curves,
    }

    metrics_path = settings.artifacts_path / "model_metrics.json"
    metrics_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logging.getLogger(__name__).info("Saved calibrated model bundle -> %s", bundle_path)
    logging.getLogger(__name__).info("Saved benchmark metrics -> %s", metrics_path)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    train_and_evaluate()
