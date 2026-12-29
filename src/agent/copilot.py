"""Deterministic-First ChainCopilot Pipeline.

Fixed bounded execution sequence:
  1. Order Lookup (SQLite) -> explicit `order_not_found` handling
  2. Calibrated ML + Separated Actionable vs Contextual SHAP (`CalibratedRiskPredictor`)
  3. Associational Counterfactual / Multi-Order Batch CP-SAT (`solve_batch_optimization`)
     -> explicit `cp_sat_infeasible` handling
  4. Hybrid RAG with Raw-Score Abstention Gate (`HybridSOPRetriever`)
     -> explicit `embedding_failure` degradation & `abstained` refusal handling
  5. Single-Provider Synthesis (`OpenAIProvider` 20s timeout -> `DeterministicOfflineProvider`)
     -> explicit `llm_timeout` / `no_api_key` degradation handling
"""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from src.agent.providers import LLMProvider, detect_language, is_chinese, synthesize_with_fallback
from src.config import settings
from src.ml.predict import CalibratedRiskPredictor, get_order_by_id, get_predictor
from src.rag.multilingual import assess_guardrails
from src.rag.retriever import DEFAULT_RETRIEVAL_TOP_K, HybridSOPRetriever, get_retriever
from src.reasoning.optimizer import load_batch_orders, solve_batch_optimization

ORDER_ID_EXTRACT_RE = re.compile(r"\b(ORD-\d+)\b", re.IGNORECASE)
BATCH_KEYWORDS_RE = re.compile(
    r"(batch|multi-order|shared capacity|portfolio|批量|共享运力|多订单|组合)", re.IGNORECASE
)
BUDGET_RE = re.compile(
    r"(?:\$\s*(-?\d+(?:\.\d+)?)|(-?\d+(?:\.\d+)?)\s*(?:usd|美元|刀)|"
    r"(?:budget|预算)\s*(?:of|is|cap|<=|为|不超过|上限)?\s*\$?\s*(-?\d+(?:\.\d+)?))",
    re.IGNORECASE,
)


def fetch_all_orders(db_path: Path | None = None) -> list[dict[str, Any]]:
    path = db_path or settings.db_path
    if not path.exists():
        return []
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM orders").fetchall()]
    finally:
        conn.close()


def _extract_budget(message: str, default_budget: float) -> float:
    m = BUDGET_RE.search(message)
    if not m:
        return default_budget
    raw = m.group(1) or m.group(2) or m.group(3)
    if raw is None:
        return default_budget
    return min(2000.0, float(raw))


def run_copilot_chat(
    message: str,
    history: list[dict[str, str]] | None = None,
    order_id: str | None = None,
    provider_override: str | None = None,
    predictor: CalibratedRiskPredictor | None = None,
    retriever: HybridSOPRetriever | None = None,
    openai_provider: LLMProvider | None = None,
    total_budget_override: float | None = None,
    capacity_overrides: dict[str, int] | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Run the deterministic supply-chain diagnosis -> CP-SAT -> RAG -> synthesis pipeline."""
    t_start = time.perf_counter()
    trace: list[dict[str, Any]] = []
    failure_modes: list[str] = []

    pred_engine = predictor or get_predictor()
    rag_engine = retriever or get_retriever()

    id_match = ORDER_ID_EXTRACT_RE.search(message)
    wants_batch = bool(BATCH_KEYWORDS_RE.search(message))

    # Pre-check safety & explicit missing-parameter guardrails BEFORE attaching dropdown order context
    # so an unrelated selected order in the UI cannot mask unauthorized or insufficient-info queries.
    pre_guardrail = assess_guardrails(message, has_order_context=bool(id_match or order_id))
    pre_refused = pre_guardrail.should_refuse

    wants_order_context = (
        bool(id_match)
        or (
            bool(order_id)
            and not pre_refused
            and any(
                kw in message.lower()
                for kw in (
                    "order", "delay", "risk", "reroute", "upgrade", "shap", "optimize", "diagnos",
                    "订单", "延误", "风险", "改派", "升级", "诊断", "优化", "方案", "怎么办",
                    "訂單", "延誤", "風險", "升級", "診斷", "最佳化", "怎麼辦",
                )
            )
        )
    )
    target_order_id = (
        id_match.group(1).upper()
        if id_match
        else (order_id.strip().upper() if (wants_order_context and order_id) else None)
    )

    order_record: dict[str, Any] | None = None
    order_error: str | None = None
    prediction_result: dict[str, Any] | None = None
    optimization_result: dict[str, Any] | None = None

    # Step 1: Order lookup (SQLite)
    if target_order_id:
        t0 = time.perf_counter()
        order_record = get_order_by_id(target_order_id)
        elapsed = round((time.perf_counter() - t0) * 1000, 2)
        if order_record is None:
            order_error = f"Order '{target_order_id}' was not found in the operational SQLite database."
            failure_modes.append("order_not_found")
            trace.append(
                {
                    "step": len(trace) + 1,
                    "stage": "order_lookup",
                    "status": "error",
                    "summary": order_error,
                    "latency_ms": elapsed,
                }
            )
        else:
            trace.append(
                {
                    "step": len(trace) + 1,
                    "stage": "order_lookup",
                    "status": "ok",
                    "summary": (
                        f"{order_record['order_id']} · {order_record['Order Region']} · "
                        f"{order_record['Shipping Mode']} · ${float(order_record['Sales']):,.2f}"
                    ),
                    "latency_ms": elapsed,
                }
            )

    # Step 2: Calibrated ML + Separated Actionable vs Contextual SHAP (skipped if pre-guardrail refused)
    if order_record is not None and not pre_refused:
        t0 = time.perf_counter()
        prediction_result = pred_engine.predict_order_risk(order_record)
        elapsed = round((time.perf_counter() - t0) * 1000, 2)
        act_val = prediction_result["actionable_shap"]["combined_shap_value"]
        trace.append(
            {
                "step": len(trace) + 1,
                "stage": "calibrated_ml_shap",
                "status": "ok",
                "summary": (
                    f"Calibrated {prediction_result['calibrated_late_prob']*100:.1f}% "
                    f"(raw {prediction_result['raw_late_prob']*100:.1f}%, {prediction_result['risk_level']} Risk) · "
                    f"Actionable SHAP {act_val:+.3f}, Contextual Top-{len(prediction_result['contextual_shap'])}"
                ),
                "latency_ms": elapsed,
            }
        )

    # Step 3: Batch / Focus-Order CP-SAT Optimization (skipped if pre-guardrail refused)
    if (order_record is not None or wants_batch) and not pre_refused:
        t0 = time.perf_counter()
        default_budget = 250.0 if wants_batch else 60.0
        budget = (
            float(total_budget_override)
            if total_budget_override is not None
            else _extract_budget(message, default_budget)
        )
        if wants_batch:
            batch_orders = load_batch_orders(batch_size=30)
            if order_record and all(o["order_id"] != order_record["order_id"] for o in batch_orders):
                batch_orders[0] = order_record
        else:
            batch_orders = [order_record] if order_record else []

        optimization_result = solve_batch_optimization(
            batch_size=len(batch_orders),
            total_budget=budget,
            capacity_overrides=capacity_overrides,
            orders=batch_orders,
        )
        elapsed = round((time.perf_counter() - t0) * 1000, 2)

        if optimization_result["cp_sat"] is None:
            failure_modes.append("cp_sat_"+optimization_result["status"].lower())
            trace.append(
                {
                    "step": len(trace) + 1,
                    "stage": "batch_cp_sat_optimizer",
                    "status": "warning",
                    "summary": optimization_result["status"]+" — " + "; ".join(optimization_result.get("conflict_diagnosis", [])),
                    "latency_ms": elapsed,
                }
            )
        else:
            gain = optimization_result["combinatorial_gain_vs_strong_greedy_usd"]
            trace.append(
                {
                    "step": len(trace) + 1,
                    "stage": "batch_cp_sat_optimizer",
                    "status": "ok",
                    "summary": (
                        f"{optimization_result['status']} (N={optimization_result['batch_size']}, budget=${budget:.0f}) · "
                        f"Scenario difference vs greedy (USD): {gain if gain is not None else 'N/A'}"
                    ),
                    "latency_ms": elapsed,
                }
            )

    # Step 4: V3.3 Multilingual Hybrid RAG + Lightweight Reranker & Safety/Abstention Gate
    t0 = time.perf_counter()
    rag_query = message
    if (
        order_record is not None
        and not wants_batch
        and not is_chinese(message)
        and any(kw in message.lower() for kw in ("reroute", "upgrade", "budget", "diagnos", "mitigat"))
    ):
        rag_query = f"{message} escalation rerouting budget authority compensation"
    rag_result = rag_engine.retrieve(
        query=rag_query,
        top_k=DEFAULT_RETRIEVAL_TOP_K,
        mode="variant_d_hybrid_reranker",
        has_order_context=(order_record is not None and not pre_refused),
    )
    elapsed = round((time.perf_counter() - t0) * 1000, 2)

    gate = rag_result["raw_gate_signals"]
    emb_err = rag_result.get("embedding_error")
    if emb_err:
        failure_modes.append("embedding_failure")
    if rag_result.get("abstention_type") == "unauthorized_or_false_premise":
        failure_modes.append("compliance_safety_refusal")

    if rag_result["abstained"]:
        rag_status = "abstained"
        rag_summary = (
            f"Abstained [{rag_result.get('abstention_type') or 'out_of_scope'}] "
            f"(rerank={gate.get('top_rerank_score', 0):.3f}, bm25={gate.get('max_bm25', 0):.2f}, "
            f"vec={gate.get('max_vector_sim', 0):.3f})"
        )
    elif emb_err:
        rag_status = "degraded"
        cites = ", ".join(h["citation"] for h in rag_result["results"])
        rag_summary = f"Degraded multilingual lexical rerank fallback ({cites})"
    else:
        rag_status = "ok"
        cites = ", ".join(h["citation"] for h in rag_result["results"])
        rag_summary = (
            f"Retrieved {len(rag_result['results'])}: {cites} "
            f"(rerank={gate.get('top_rerank_score', 0):.3f}, bm25={gate.get('max_bm25', 0):.2f}, "
            f"vec={gate.get('max_vector_sim', 0):.3f})"
        )

    trace.append(
        {
            "step": len(trace) + 1,
            "stage": "hybrid_rag_raw_gate",
            "status": rag_status,
            "summary": rag_summary,
            "latency_ms": elapsed,
        }
    )

    # Step 5: Synthesis (OpenAI 20s timeout -> Deterministic Offline Fallback with 7-element structured output)
    t0 = time.perf_counter()
    pipeline_context = {
        "order": order_record,
        "order_error": order_error,
        "prediction": prediction_result,
        "optimization": optimization_result,
        "rag_result": {
            "abstained": rag_result["abstained"],
            "abstention_type": rag_result.get("abstention_type"),
            "abstention_reason": rag_result["abstention_reason"],
            "safety_flags": rag_result.get("safety_flags", []),
            "supervisor_approval_required": rag_result.get("supervisor_approval_required", False),
            "governing_sops": rag_result.get("governing_sops", []),
            "embedding_mode": rag_result["embedding_mode"],
            "embedding_error": emb_err,
            "raw_gate_signals": gate,
            "results": rag_result["results"],
        },
    }
    synth = synthesize_with_fallback(
        user_message=message,
        pipeline_context=pipeline_context,
        history=history,
        provider_override=provider_override,
        openai_provider=openai_provider,
        language=language,
    )
    elapsed = round((time.perf_counter() - t0) * 1000, 2)
    if synth.error_type in (
        "llm_timeout",
        "llm_error",
        "llm_consistency_violation",
        "approval_policy_deterministic_gate",
    ):
        failure_modes.append(synth.error_type)

    trace.append(
        {
            "step": len(trace) + 1,
            "stage": "response_synthesis",
            "status": "degraded" if synth.degraded else "ok",
            "summary": (
                f"{synth.provider_used} ({synth.model_used})"
                + (f" — {synth.error_type}" if synth.error_type else "")
            ),
            "latency_ms": elapsed,
        }
    )

    degraded = bool(synth.degraded or emb_err)
    total_ms = round((time.perf_counter() - t_start) * 1000, 2)

    return {
        "answer": synth.text,
        "structured_answer": synth.structured_answer,
        "language": detect_language(message, language),
        "provider_used": synth.provider_used,
        "model_used": synth.model_used,
        "degraded": degraded,
        "fallback_reason": synth.fallback_reason,
        "failure_modes": sorted(set(failure_modes)),
        "abstained": bool(rag_result["abstained"]),
        "abstention_type": rag_result.get("abstention_type"),
        "abstention_reason": rag_result["abstention_reason"],
        "safety_flags": rag_result.get("safety_flags", []),
        "retrieval_mode": rag_result["mode"],
        "embedding_mode": rag_result["embedding_mode"],
        "embedding_error": emb_err,
        "raw_gate_signals": gate,
        "execution_trace": trace,
        "citations": rag_result["results"],
        "order": order_record,
        "prediction": prediction_result,
        "optimization": optimization_result,
        "total_latency_ms": total_ms,
    }
