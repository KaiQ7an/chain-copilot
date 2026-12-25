"""FastAPI REST backend for ChainCopilot V2.2 (Hardened Engineering Edition).

Endpoints:
- GET  /api/health
- GET  /api/metrics
- GET  /api/orders
- GET  /api/orders/{order_id}/inspect
- POST /api/optimize/batch
- POST /api/copilot/chat
"""

from __future__ import annotations

import io
import json
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from src.agent.copilot import fetch_all_orders, run_copilot_chat
from src.config import settings
from src.data.leakage_audit import (
    ALL_MODEL_FEATURES,
    DERIVED_ACTIONABLE_FEATURE,
    PRIMARY_ACTIONABLE_FEATURE,
    SHIPPING_MODE_RANK,
    SHIPPING_MODE_TIERS,
    load_scheduled_days_map,
)
from src.ml.predict import ASSOCIATIONAL_CAVEAT, classify_risk_tier, get_order_by_id, get_predictor
from src.rag.index import has_valid_openai_key
from src.reasoning.optimizer import (
    compute_penalty_sensitivity,
    load_shipping_options,
    solve_batch_optimization,
)

app = FastAPI(
    title="ChainCopilot API",
    description=(
        "Supply-chain fulfillment delay risk prediction (calibrated XGBoost + Actionable/Contextual SHAP), "
        "multi-order CP-SAT batch optimization, Hybrid RAG with raw-score abstention gate, "
        "and deterministic-first Copilot."
    ),
    version="2.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class BatchOptimizeRequest(BaseModel):
    batch_size: int = Field(default=30, ge=1, le=100)
    total_budget: float = Field(default=250.0, ge=0.0, le=5000.0)
    penalty_multiplier: float = Field(default=0.15, ge=0.01, le=1.0)
    selection_strategy: Literal["top_risk", "mixed_tier_high_risk"] = "top_risk"
    capacity_overrides: dict[str, int] | None = None
    enable_operational_constraints: bool = True
    same_day_cutoff_hour: int = Field(default=14, ge=0, le=23)
    market_express_cap: int = Field(default=3, ge=0, le=100)
    custom_orders: list[dict[str, Any]] | None = None
    include_sensitivity: bool = True


class UploadOrdersRequest(BaseModel):
    filename: str = "uploaded_orders.csv"
    csv_text: str = Field(..., min_length=10, max_length=2_000_000)


class ChatHistoryItem(BaseModel):
    role: str
    content: str


class CopilotChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatHistoryItem] = Field(default_factory=list)
    order_id: str | None = None
    provider: str | None = Field(default=None, pattern="^(openai|offline)$")
    language: Literal["en", "zh-CN", "zh-TW", "ja", "es"] | None = None


def _read_json(path) -> dict[str, Any] | list[Any] | None:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


_SCORED_ORDERS_CACHE: dict[str, Any] = {"key": None, "rows": []}


def _load_scored_orders() -> list[dict[str, Any]]:
    if not settings.db_path.exists():
        raise HTTPException(
            status_code=503,
            detail="Operational database not initialized. Run `python -m src.data.prepare_dataco`.",
        )
    bundle_path = settings.artifacts_path / "xgb_calibrated_bundle.joblib"
    cache_key = (
        settings.db_path.stat().st_mtime_ns,
        bundle_path.stat().st_mtime_ns if bundle_path.exists() else 0,
    )
    if _SCORED_ORDERS_CACHE["key"] == cache_key and _SCORED_ORDERS_CACHE["rows"]:
        return list(_SCORED_ORDERS_CACHE["rows"])

    rows = fetch_all_orders()
    if not rows:
        raise HTTPException(
            status_code=503,
            detail="Operational database not initialized. Run `python -m src.data.prepare_dataco`.",
        )
    probs = get_predictor().predict_batch_calibrated(rows)
    for row, (raw_p, cal_p) in zip(rows, probs, strict=True):
        row["raw_late_prob"] = raw_p
        row["calibrated_late_prob"] = cal_p
        row["risk_level"] = classify_risk_tier(cal_p)
    rows.sort(key=lambda r: (r["calibrated_late_prob"], float(r["Sales"])), reverse=True)
    _SCORED_ORDERS_CACHE["key"] = cache_key
    _SCORED_ORDERS_CACHE["rows"] = rows
    return list(rows)


@app.get("/api/health")
def health() -> dict[str, Any]:
    rag_meta = _read_json(settings.artifacts_path / "rag_index_meta.json") or {}
    prep = _read_json(settings.artifacts_path / "data_prep_report.json") or {}
    key_present = has_valid_openai_key()
    llm_mode = settings.llm_provider if (settings.llm_provider == "openai" and key_present) else "offline"

    return {
        "status": "ok",
        "service": "ChainCopilot",
        "version": "2.2.0",
        "llm_provider_configured": settings.llm_provider,
        "llm_effective_mode": llm_mode,
        "openai_key_present": key_present,
        "llm_timeout_seconds": settings.llm_timeout_seconds,
        "embedding_backend": rag_meta.get("embedding_backend", "uninitialized") if isinstance(rag_meta, dict) else "uninitialized",
        "embedding_mode": rag_meta.get("embedding_mode", "uninitialized") if isinstance(rag_meta, dict) else "uninitialized",
        "rag_thresholds": {
            "vector_min_sim_online": settings.rag_vector_min_sim_online,
            "vector_min_sim_offline": settings.rag_vector_min_sim_offline,
            "bm25_min_score": settings.rag_bm25_min_score,
        },
        "data_source": prep.get("data_source", "unknown") if isinstance(prep, dict) else "unknown",
        "model_ready": (settings.artifacts_path / "xgb_calibrated_bundle.joblib").exists(),
        "db_ready": settings.db_path.exists(),
    }


@app.get("/api/metrics")
def get_metrics() -> dict[str, Any]:
    orders = _load_scored_orders()
    total = len(orders)
    high = [o for o in orders if o["risk_level"] == "High"]
    med = [o for o in orders if o["risk_level"] == "Medium"]
    low = [o for o in orders if o["risk_level"] == "Low"]

    model_metrics = _read_json(settings.artifacts_path / "model_metrics.json")
    data_prep = _read_json(settings.artifacts_path / "data_prep_report.json")
    rag_eval = _read_json(settings.artifacts_path / "rag_eval_report.json")
    sensitivity = _read_json(settings.artifacts_path / "optimizer_sensitivity.json")
    causal_ipw = _read_json(settings.artifacts_path / "causal_ipw_report.json")
    shipping_opts = load_shipping_options() if settings.db_path.exists() else []

    return {
        "kpis": {
            "operational_orders": total,
            "high_risk_count": len(high),
            "medium_risk_count": len(med),
            "low_risk_count": len(low),
            "observed_late_rate_pct": round(
                sum(int(o["Late_delivery_risk"]) for o in orders) / max(1, total) * 100, 1
            ),
            "avg_calibrated_risk_pct": round(
                sum(o["calibrated_late_prob"] for o in orders) / max(1, total) * 100, 1
            ),
            "revenue_at_risk_usd": round(sum(float(o["Sales"]) for o in high), 2),
        },
        "data_prep_report": data_prep,
        "model_metrics": model_metrics,
        "causal_ipw": causal_ipw,
        "optimizer_sensitivity": sensitivity,
        "rag_eval": rag_eval,
        "shipping_options": shipping_opts,
    }


@app.get("/api/orders")
def list_orders(
    risk_level: str | None = Query(default=None, pattern="^(High|Medium|Low)$"),
    market: str | None = None,
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    orders = _load_scored_orders()
    if risk_level:
        orders = [o for o in orders if o["risk_level"] == risk_level]
    if market:
        orders = [o for o in orders if o["Market"] == market]
    if search:
        q = search.strip().lower()
        orders = [
            o
            for o in orders
            if q in str(o["order_id"]).lower()
            or q in str(o["Order Region"]).lower()
            or q in str(o["Market"]).lower()
            or q in str(o["Category Name"]).lower()
            or q in str(o["Shipping Mode"]).lower()
        ]
    total = len(orders)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": orders[offset : offset + limit],
    }


def _inspect_order_record(order: dict[str, Any]) -> dict[str, Any]:
    predictor = get_predictor()
    prediction = predictor.predict_order_risk(order, top_contextual=6)
    cur_mode = str(order[PRIMARY_ACTIONABLE_FEATURE])
    cur_rank = SHIPPING_MODE_RANK.get(cur_mode, 0)
    allowed_tiers = [m for m in SHIPPING_MODE_TIERS if SHIPPING_MODE_RANK[m] >= cur_rank]

    counterfactuals = [
        predictor.rescore_associational_counterfactual(order, tier, allow_same_tier=True)
        for tier in allowed_tiers
    ]
    return {
        "order": order,
        "prediction": prediction,
        "allowed_upgrade_tiers": allowed_tiers,
        "associational_counterfactuals": counterfactuals,
        "confounding_caveat": ASSOCIATIONAL_CAVEAT,
    }


@app.get("/api/orders/{order_id}/inspect")
def inspect_order(order_id: str) -> dict[str, Any]:
    oid = order_id.strip().upper()
    order = get_order_by_id(oid)
    if not order:
        raise HTTPException(status_code=404, detail=f"Order '{oid}' not found.")
    return _inspect_order_record(order)


@app.post("/api/orders/inspect")
def inspect_custom_order(order: dict[str, Any]) -> dict[str, Any]:
    """Inspect a custom uploaded order record (Actionable/Contextual SHAP + counterfactuals)."""
    if PRIMARY_ACTIONABLE_FEATURE not in order:
        raise HTTPException(
            status_code=400,
            detail=f"Order payload must include '{PRIMARY_ACTIONABLE_FEATURE}'.",
        )
    return _inspect_order_record(order)


@app.get("/api/orders/template")
def download_orders_template() -> PlainTextResponse:
    """Return a ready-to-edit CSV template with 5 realistic sample orders."""
    sample_rows = _load_scored_orders()[:5]
    cols = ["order_id"] + ALL_MODEL_FEATURES
    df = pd.DataFrame([{c: r.get(c, "") for c in cols} for r in sample_rows])
    csv_body = df.to_csv(index=False)
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="chain_copilot_orders_template.csv"'},
    )


@app.post("/api/orders/upload")
def upload_and_score_orders(req: UploadOrdersRequest) -> dict[str, Any]:
    """Ingest a user-uploaded CSV batch, normalize order-time columns, and score with calibrated XGB."""
    try:
        df = pd.read_csv(io.StringIO(req.csv_text))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}") from exc

    if df.empty:
        raise HTTPException(status_code=400, detail="Uploaded CSV contains zero rows.")
    if len(df) > 500:
        df = df.head(500).copy()

    schedule_map = load_scheduled_days_map(settings.artifacts_path)
    warnings: list[str] = []

    if "order_id" not in df.columns:
        df["order_id"] = [f"UPL-{1001 + i}" for i in range(len(df))]
        warnings.append("Missing 'order_id' column; auto-generated UPL-* identifiers.")

    defaults: dict[str, Any] = {
        PRIMARY_ACTIONABLE_FEATURE: "Standard Class",
        "Order Region": "Southeast Asia",
        "Market": "Pacific Asia",
        "Category Name": "Cleats",
        "Department Name": "Fan Shop",
        "Customer Segment": "Corporate",
        "Type": "DEBIT",
        "Order Item Quantity": 2,
        "Sales": 450.0,
        "Order Item Discount Rate": 0.05,
        "Order Item Product Price": 225.0,
        "Latitude": 1.3521,
        "Longitude": 103.8198,
        "order_month": 6,
        "order_dayofweek": 2,
        "order_hour": 11,
        "Late_delivery_risk": 0,
    }
    for col, val in defaults.items():
        if col not in df.columns:
            df[col] = val
            if col != "Late_delivery_risk":
                warnings.append(f"Column '{col}' not in CSV; filled default '{val}'.")

    # Normalize unknown shipping modes safely
    df[PRIMARY_ACTIONABLE_FEATURE] = df[PRIMARY_ACTIONABLE_FEATURE].astype(str).apply(
        lambda m: m if m in SHIPPING_MODE_RANK else "Standard Class"
    )
    if DERIVED_ACTIONABLE_FEATURE not in df.columns:
        df[DERIVED_ACTIONABLE_FEATURE] = df[PRIMARY_ACTIONABLE_FEATURE].map(schedule_map).astype(int)

    rows = df.to_dict(orient="records")
    probs = get_predictor().predict_batch_calibrated(rows)
    for row, (raw_p, cal_p) in zip(rows, probs, strict=True):
        row["raw_late_prob"] = raw_p
        row["calibrated_late_prob"] = cal_p
        row["risk_level"] = classify_risk_tier(cal_p)

    rows.sort(key=lambda r: (r["calibrated_late_prob"], float(r["Sales"])), reverse=True)
    return {
        "filename": req.filename,
        "total": len(rows),
        "warnings": warnings,
        "items": rows,
    }


@app.post("/api/optimize/batch")
def optimize_batch(req: BatchOptimizeRequest) -> dict[str, Any]:
    custom_batch = req.custom_orders[: req.batch_size] if req.custom_orders else None
    result = solve_batch_optimization(
        batch_size=len(custom_batch) if custom_batch is not None else req.batch_size,
        total_budget=req.total_budget,
        penalty_multiplier=req.penalty_multiplier,
        capacity_overrides=req.capacity_overrides,
        orders=custom_batch,
        selection_strategy=req.selection_strategy,
        enable_operational_constraints=req.enable_operational_constraints,
        same_day_cutoff_hour=req.same_day_cutoff_hour,
        market_express_cap=req.market_express_cap,
    )
    if req.include_sensitivity and result["status"] != "INFEASIBLE":
        result["sensitivity"] = compute_penalty_sensitivity(
            batch_size=len(custom_batch) if custom_batch is not None else req.batch_size,
            total_budget=req.total_budget,
            multipliers=(0.05, 0.15, 0.30),
            selection_strategy=req.selection_strategy,
            capacity_overrides=req.capacity_overrides,
            orders=custom_batch,
            enable_operational_constraints=req.enable_operational_constraints,
            same_day_cutoff_hour=req.same_day_cutoff_hour,
            market_express_cap=req.market_express_cap,
        )
    return result


@app.post("/api/copilot/chat")
def copilot_chat(req: CopilotChatRequest) -> dict[str, Any]:
    history = [{"role": h.role, "content": h.content} for h in req.history]
    return run_copilot_chat(
        message=req.message,
        history=history,
        order_id=req.order_id.strip().upper() if req.order_id else None,
        provider_override=req.provider,
        language=req.language,
    )
