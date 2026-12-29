"""Tests for Hybrid RAG raw-score abstention gate, 50-query ablation, 4 failure modes & API."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.agent.copilot import run_copilot_chat
from src.api.main import app
from src.config import settings
from src.rag.retriever import HybridSOPRetriever, get_retriever

client = TestClient(app)


def test_raw_score_abstention_gate_uses_settings_thresholds():
    ret = get_retriever()
    assert ret.default_bm25_threshold == settings.rag_bm25_min_score
    assert ret.default_vector_threshold in (
        settings.rag_vector_min_sim_online,
        settings.rag_vector_min_sim_offline,
    )

    # Clear out-of-scope query must follow raw-score gate (not RRF)
    oos_bm25 = ret.retrieve(
        "What is the best sourdough bread recipe with rosemary and garlic?",
        mode="bm25_only",
    )
    assert oos_bm25["abstained"] is True
    assert oos_bm25["results"] == []
    assert oos_bm25["abstention_reason"] is not None

    oos_hybrid = ret.retrieve(
        "What is the best sourdough bread recipe with rosemary and garlic?",
        mode="hybrid_rrf",
    )
    sig = oos_hybrid["raw_gate_signals"]
    expected_abstain = (
        sig["max_vector_sim"] < sig["vector_threshold"]
        and sig["max_bm25"] < sig["bm25_threshold"]
    )
    assert oos_hybrid["abstained"] is expected_abstain

    # Clear in-scope English query must pass raw-score gate and cite SOP-02
    ins = ret.retrieve("What is the Tier 2 budget authority limit for Shift Supervisor approval?", mode="hybrid_rrf")
    assert ins["abstained"] is False
    assert any(h["chunk_id"] == "SOP-02_S2.2" for h in ins["results"])


def test_50_query_segmented_ablation_report_structure():
    eval_path = Path("eval/rag_eval_50.json")
    assert eval_path.exists()
    cases = json.loads(eval_path.read_text(encoding="utf-8"))
    assert len(cases) == 50

    report_path = settings.artifacts_path / "rag_eval_report.json"
    assert report_path.exists()
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["benchmark_type"] == "self_authored_ablation_benchmark"
    assert report["embedding_mode"] in ("online_openai_embedding", "offline_english_onnx")
    assert set(report["modes"].keys()) == {"bm25_only", "vector_only", "hybrid_rrf"}
    for mode_data in report["modes"].values():
        assert mode_data["EN_paraphrased"]["cases"] == 20
        assert mode_data["ZH_crosslingual"]["cases"] == 15
        assert mode_data["Multi_SOP"]["cases"] == 5
        assert mode_data["Abstention"]["cases"] == 10


def test_failure_mode_1_llm_timeout_degrades_cleanly():
    class TimeoutProvider:
        name = "openai"

        def synthesize(self, user_message, pipeline_context, history=None, language="en"):
            raise TimeoutError("Simulated 20s LLM timeout")

    res = run_copilot_chat(
        message="What is the Tier 2 budget authority limit?",
        provider_override="openai",
        openai_provider=TimeoutProvider(),
    )
    assert res["degraded"] is True
    assert res["provider_used"] == "offline_deterministic"
    assert "llm_timeout" in res["failure_modes"]
    assert res["fallback_reason"] is not None
    assert "[SOP-02" in res["answer"]


def test_failure_mode_2_embedding_failure_falls_back_to_lexical():
    class BrokenCollection:
        def query(self, **kwargs):
            raise RuntimeError("Simulated embedding API outage")

    ret = HybridSOPRetriever(force_disable_vector=True)
    ret.collection = BrokenCollection()

    out = ret.retrieve("Tier 2 budget authority limit Shift Supervisor", mode="hybrid_rrf")
    assert out["embedding_error"] is not None
    assert out["mode_effective"] == "bm25_only_fallback"
    assert out["abstained"] is False
    assert any(h["chunk_id"] == "SOP-02_S2.2" for h in out["results"])

    chat = run_copilot_chat(
        message="Tier 2 budget authority limit Shift Supervisor",
        provider_override="offline",
        retriever=ret,
    )
    assert "embedding_failure" in chat["failure_modes"]
    assert chat["degraded"] is True


def test_failure_mode_3_and_4_infeasible_cpsat_and_missing_order():
    # Missing order
    missing = run_copilot_chat(
        message="Diagnose ORD-9999999 under $50 budget",
        provider_override="offline",
    )
    assert "order_not_found" in missing["failure_modes"]
    assert missing["order"] is None

    # Infeasible batch CP-SAT
    infeas = run_copilot_chat(
        message="Run batch shared capacity optimization with $250 budget",
        provider_override="offline",
        capacity_overrides={
            "Standard Class": 0,
            "Second Class": 0,
            "First Class": 0,
            "Same Day": 0,
        },
    )
    assert "cp_sat_infeasible" in infeas["failure_modes"]
    assert infeas["optimization"]["status"] == "INFEASIBLE"


def test_all_six_fastapi_endpoints_work_offline():
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["version"] == "3.0.0"

    assert client.get("/health").json()["version"] == "3.0.0"
    assert client.get("/openapi.json").json()["info"]["version"] == "3.0.0"

    r_metrics = client.get("/api/metrics")
    assert r_metrics.status_code == 200
    m = r_metrics.json()
    assert m["kpis"]["operational_orders"] == 500
    assert m["model_metrics"] is not None
    assert m["rag_eval"] is not None

    r_orders = client.get("/api/orders?limit=5")
    assert r_orders.status_code == 200
    items = r_orders.json()["items"]
    assert len(items) == 5
    oid = items[0]["order_id"]

    r_inspect = client.get(f"/api/orders/{oid}/inspect")
    assert r_inspect.status_code == 200
    insp = r_inspect.json()
    assert "actionable_shap" in insp["prediction"]
    assert len(insp["associational_counterfactuals"]) >= 1

    r_404 = client.get("/api/orders/ORD-9999999/inspect")
    assert r_404.status_code == 404

    r_batch = client.post(
        "/api/optimize/batch",
        json={"batch_size": 20, "total_budget": 180, "penalty_multiplier": 0.15},
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["status"] == "OPTIMAL"

    r_chat = client.post(
        "/api/copilot/chat",
        json={"message": f"Diagnose {oid} under $60 budget", "provider": "offline"},
    )
    assert r_chat.status_code == 200
    chat = r_chat.json()
    assert chat["provider_used"] == "offline_deterministic"
    assert len(chat["execution_trace"]) >= 4


def test_csv_template_upload_and_custom_batch_optimization():
    tpl = client.get("/api/orders/template")
    assert tpl.status_code == 200
    assert "order_id" in tpl.text and "Shipping Mode" in tpl.text

    up = client.post(
        "/api/orders/upload",
        json={"filename": "demo_batch.csv", "csv_text": tpl.text},
    )
    assert up.status_code == 200
    body = up.json()
    assert body["total"] == 5
    assert all("calibrated_late_prob" in item for item in body["items"])

    opt = client.post(
        "/api/optimize/batch",
        json={
            "batch_size": 5,
            "total_budget": 150.0,
            "penalty_multiplier": 0.15,
            "custom_orders": body["items"],
            "include_sensitivity": True,
        },
    )
    assert opt.status_code == 200
    opt_data = opt.json()
    assert opt_data["status"] == "OPTIMAL"
    assert opt_data["batch_size"] == 5
    # Sensitivity table at 0.15x must exactly match CP-SAT savings for the uploaded CSV
    s15 = next(s for s in opt_data["sensitivity"]["scenarios"] if abs(s["penalty_multiplier"] - 0.15) < 1e-6)
    assert abs(s15["cp_sat_savings_usd"] - opt_data["cp_sat"]["expected_savings_usd"]) < 0.02

    # Custom uploaded order must also support inline SHAP & counterfactual inspection
    insp = client.post("/api/orders/inspect", json=body["items"][0])
    assert insp.status_code == 200
    assert "actionable_shap" in insp.json()["prediction"]
