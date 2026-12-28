"""Propensity-Score Weighted (IPW) & Doubly-Robust (AIPW) Confounding-Adjustment Audit.

Bridges the gap between "acknowledging selection confounding" and "quantitatively adjusting
for measured contextual confounders" on the real chronological DataCo splits:

1. Fits a multinomial propensity model e_m(X) = P(Shipping Mode = m | X_contextual) on the
   chronological training split (strictly excluding target/leaky columns and scheduled days).
2. Audits positivity / overlap on the held-out test split (clipping propensities to [0.02, 0.98]
   and reporting the exact clipping fraction).
3. Audits covariate balance via Standardized Mean Difference (SMD) before vs after IPW.
4. Compares four estimators for upgrade transitions on the held-out test split:
   - Naive unadjusted difference: E[Y | T=t1] - E[Y | T=t0]
   - Calibrated XGBoost S-Learner (associational counterfactual)
   - Stabilized Hajek IPW (inverse propensity weighting)
   - Doubly-Robust AIPW with bootstrap 95% confidence intervals

Honest caveat: IPW/AIPW adjusts only for *measured* contextual confounders under conditional
ignorability. Unmeasured confounders (e.g., unobserved customer urgency) still require
online randomized A/B experiments.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import settings
from src.data.leakage_audit import (
    CONTEXTUAL_CATEGORICAL_FEATURES,
    CONTEXTUAL_FEATURES,
    CONTEXTUAL_NUMERICAL_FEATURES,
    DERIVED_ACTIONABLE_FEATURE,
    PRIMARY_ACTIONABLE_FEATURE,
    SHIPPING_MODE_TIERS,
    TARGET_COLUMN,
    assert_no_leakage,
    load_scheduled_days_map,
)
from src.ml.predict import get_predictor

PROPENSITY_CLIP_LOW = 0.02
PROPENSITY_CLIP_HIGH = 0.98

UPGRADE_TRANSITIONS: list[tuple[str, str]] = [
    ("Standard Class", "Same Day"),
    ("Second Class", "Same Day"),
    ("First Class", "Same Day"),
    ("Standard Class", "First Class"),
]


def _build_propensity_pipeline() -> Pipeline:
    prep = ColumnTransformer(
        transformers=[
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=True),
                CONTEXTUAL_CATEGORICAL_FEATURES,
            ),
            ("num", StandardScaler(), CONTEXTUAL_NUMERICAL_FEATURES),
        ],
        sparse_threshold=1.0,
        remainder="drop",
    )
    return Pipeline(
        [
            ("prep", prep),
            ("clf", LogisticRegression(max_iter=500, C=1.0, random_state=42)),
        ]
    )


def _weighted_smd(
    x: np.ndarray, mask_1: np.ndarray, mask_0: np.ndarray, w_1: np.ndarray, w_0: np.ndarray
) -> float:
    """Compute absolute Standardized Mean Difference between treated (1) and control (0)."""
    x1, x0 = x[mask_1], x[mask_0]
    if len(x1) < 2 or len(x0) < 2:
        return 0.0
    w1 = w_1 / np.sum(w_1)
    w0 = w_0 / np.sum(w_0)
    m1 = float(np.sum(w1 * x1))
    m0 = float(np.sum(w0 * x0))
    v1 = float(np.sum(w1 * (x1 - m1) ** 2))
    v0 = float(np.sum(w0 * (x0 - m0) ** 2))
    pooled_sd = float(np.sqrt(0.5 * (v1 + v0)))
    if pooled_sd < 1e-9 and abs(m1 - m0) > 1e-9:
        raise ValueError("Complete separation in balance audit")
    if pooled_sd < 1e-9:
        return 0.0
    return round(abs(m1 - m0) / pooled_sd, 4)


def run_causal_ipw_audit(
    train_df: pd.DataFrame | None = None,
    test_df: pd.DataFrame | None = None,
    n_bootstrap: int = 200,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Fit propensity model on train split and compute IPW/AIPW vs associational ATE on test split."""
    tr = train_df if train_df is not None else pd.read_csv(settings.processed_path / "train.csv")
    te = test_df if test_df is not None else pd.read_csv(settings.processed_path / "test.csv")

    assert_no_leakage(CONTEXTUAL_FEATURES)

    prop_pipe = _build_propensity_pipeline()
    prop_pipe.fit(tr[CONTEXTUAL_FEATURES], tr[PRIMARY_ACTIONABLE_FEATURE])

    classes = list(prop_pipe.named_steps["clf"].classes_)
    raw_prop_matrix = prop_pipe.predict_proba(te[CONTEXTUAL_FEATURES])
    class_idx = {c: idx for idx, c in enumerate(classes)}

    if not np.isfinite(raw_prop_matrix).all() or not np.allclose(raw_prop_matrix.sum(axis=1), 1):
        raise ValueError("Invalid propensity scores")
    # Positivity / overlap diagnostics
    clipped_prop_matrix = np.clip(raw_prop_matrix, PROPENSITY_CLIP_LOW, PROPENSITY_CLIP_HIGH)
    clip_fraction = float(
        np.mean((raw_prop_matrix < PROPENSITY_CLIP_LOW) | (raw_prop_matrix > PROPENSITY_CLIP_HIGH))
    )

    overlap_stats: dict[str, dict[str, float]] = {}
    for mode in SHIPPING_MODE_TIERS:
        if mode in class_idx:
            col = raw_prop_matrix[:, class_idx[mode]]
            observed = te[PRIMARY_ACTIONABLE_FEATURE].to_numpy() == mode
            weights = 1 / clipped_prop_matrix[observed, class_idx[mode]]
            if not weights.size:
                continue
            overlap_stats[mode] = {
                "n": len(weights),
                "ess": round(float(weights.sum() ** 2 / (weights**2).sum()), 1),
                "observed_fraction": round(float(observed.mean()), 5),
                "predicted_fraction": round(float(col.mean()), 5),
                "max_weight": round(float(weights.max()), 3),
                "p99_weight": round(float(np.quantile(weights, 0.99)), 3),
                "observed_clipped": int(
                    (col[observed] != clipped_prop_matrix[observed, class_idx[mode]]).sum()
                ),
                "p05": round(float(np.quantile(col, 0.05)), 4),
                "p50": round(float(np.quantile(col, 0.50)), 4),
                "p95": round(float(np.quantile(col, 0.95)), 4),
            }

    # Precompute calibrated XGBoost S-learner outcome predictions mu_m(X) for every tier m
    predictor = get_predictor()
    schedule_map = load_scheduled_days_map(settings.artifacts_path)
    base_records = te.to_dict(orient="records")

    mu_by_mode: dict[str, np.ndarray] = {}
    for mode in SHIPPING_MODE_TIERS:
        cf_records = []
        for rec in base_records:
            mod = dict(rec)
            mod[PRIMARY_ACTIONABLE_FEATURE] = mode
            mod[DERIVED_ACTIONABLE_FEATURE] = schedule_map[mode]
            cf_records.append(mod)
        probs = predictor.predict_batch_calibrated(cf_records)
        mu_by_mode[mode] = np.array([cal_p for _, cal_p in probs], dtype=float)

    y = te[TARGET_COLUMN].to_numpy(dtype=float)
    t_col = te[PRIMARY_ACTIONABLE_FEATURE].astype(str).to_numpy()
    rng = np.random.default_rng(42)

    # Include test-only levels in diagnostics, never in model fitting.
    balance = pd.get_dummies(
        te[CONTEXTUAL_FEATURES], columns=CONTEXTUAL_CATEGORICAL_FEATURES, dtype=float
    )
    balance_cols = balance.columns
    transitions_report: list[dict[str, Any]] = []

    for t0, t1 in UPGRADE_TRANSITIONS:
        if t0 not in class_idx or t1 not in class_idx:
            continue
        m0 = t_col == t0
        m1 = t_col == t1
        if int(m0.sum()) < 10 or int(m1.sum()) < 10:
            continue

        e0 = clipped_prop_matrix[:, class_idx[t0]]
        e1 = clipped_prop_matrix[:, class_idx[t1]]
        mu0 = mu_by_mode[t0]
        mu1 = mu_by_mode[t1]

        # 1. Naive unadjusted difference
        naive_ate = float(y[m1].mean() - y[m0].mean())

        # 2. Calibrated XGBoost S-learner associational counterfactual ATE
        s_learner_ate = float(np.mean(mu1 - mu0))

        # 3. Stabilized Hajek IPW ATE
        w1_ipw = np.where(m1, 1.0 / e1, 0.0)
        w0_ipw = np.where(m0, 1.0 / e0, 0.0)
        ipw_y1 = float(np.sum(w1_ipw * y) / np.sum(w1_ipw))
        ipw_y0 = float(np.sum(w0_ipw * y) / np.sum(w0_ipw))
        ipw_ate = ipw_y1 - ipw_y0

        # 4. Doubly-Robust AIPW influence scores + bootstrap 95% CI
        psi1 = mu1 + np.where(m1, (y - mu1) / e1, 0.0)
        psi0 = mu0 + np.where(m0, (y - mu0) / e0, 0.0)
        aipw_diff = psi1 - psi0
        aipw_ate = float(np.mean(aipw_diff))

        n = len(aipw_diff)
        boot_idx = rng.integers(0, n, size=(n_bootstrap, n))
        boot_means = aipw_diff[boot_idx].mean(axis=1)
        ci_low, ci_high = (
            float(np.quantile(boot_means, 0.025)),
            float(np.quantile(boot_means, 0.975)),
        )

        # 5. Covariate balance (SMD before vs after IPW)
        smd_before = []
        smd_after = []
        for col in balance_cols:
            if col in balance.columns:
                vals = balance[col].to_numpy(dtype=float)
                smd_before.append(
                    _weighted_smd(vals, m1, m0, np.ones(int(m1.sum())), np.ones(int(m0.sum())))
                )
                smd_after.append(_weighted_smd(vals, m1, m0, (1.0 / e1)[m1], (1.0 / e0)[m0]))

        pair = raw_prop_matrix[:, class_idx[t1]] / (
            raw_prop_matrix[:, class_idx[t0]] + raw_prop_matrix[:, class_idx[t1]]
        )
        lower = max(pair[m0].min(), pair[m1].min())
        upper = min(pair[m0].max(), pair[m1].max())
        transitions_report.append(
            {
                "from_mode": t0,
                "pair_score_common_range": [float(lower), float(upper)],
                "outside_common_range_fraction_all": float(
                    ((pair < lower) | (pair > upper)).mean()
                ),
                "worst_covariate_after": balance_cols[np.argmax(smd_after)],
                "smd_before_after": dict(
                    zip(balance_cols, zip(smd_before, smd_after, strict=True), strict=True)
                ),
                "to_mode": t1,
                "n_control": int(m0.sum()),
                "n_treated": int(m1.sum()),
                "naive_unadjusted_ate": round(naive_ate, 4),
                "xgb_associational_ate": round(s_learner_ate, 4),
                "ipw_adjusted_ate": round(ipw_ate, 4),
                "aipw_doubly_robust_ate": round(aipw_ate, 4),
                "aipw_ci_95": [round(ci_low, 4), round(ci_high, 4)],
                "max_smd_before_ipw": round(max(smd_before), 4) if smd_before else 0.0,
                "max_smd_after_ipw": round(max(smd_after), 4) if smd_after else 0.0,
            }
        )

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "test_orders_evaluated": len(te),
        "propensity_model": "Multinomial LogisticRegression on CONTEXTUAL_FEATURES only",
        "propensity_clip_bounds": [PROPENSITY_CLIP_LOW, PROPENSITY_CLIP_HIGH],
        "propensity_clip_fraction": round(clip_fraction, 4),
        "propensity_overlap_quantiles": overlap_stats,
        "transitions": transitions_report,
        "bootstrap_replicates": n_bootstrap,
        "seed": 42,
        "methodology_caveat": "Observational contrasts only. Mode changes the SLA. Unobserved urgency, lane capacity, cancellation and drift can bias estimates. Order bootstrap holds models fixed and ignores time dependence. SHAP describes the raw model only.",
    }

    out = (
        output_path
        if output_path is not None
        else (settings.artifacts_path / "causal_ipw_report.json")
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_causal_ipw_audit()
    print(f"Propensity clip fraction: {rep['propensity_clip_fraction']:.4f}")
    for tr in rep["transitions"]:
        print(
            f"  {tr['from_mode']:14s} -> {tr['to_mode']:11s} | "
            f"Naive={tr['naive_unadjusted_ate']:+.4f} | "
            f"XGB-Assoc={tr['xgb_associational_ate']:+.4f} | "
            f"IPW={tr['ipw_adjusted_ate']:+.4f} | "
            f"AIPW={tr['aipw_doubly_robust_ate']:+.4f} {tr['aipw_ci_95']} | "
            f"maxSMD {tr['max_smd_before_ipw']:.3f} -> {tr['max_smd_after_ipw']:.3f}"
        )
