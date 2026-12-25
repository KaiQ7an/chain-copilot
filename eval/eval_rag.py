"""Segmented 50-Query Self-Authored Ablation Benchmark (BM25 vs Vector vs Hybrid RRF).

Design principles:
- Explicitly labeled as a `self-authored ablation benchmark` (not an external gold standard).
- Fixed a-priori raw-score abstention thresholds (`VECTOR_SIM_THRESHOLD`, `BM25_SCORE_THRESHOLD`)
  are NEVER tuned on this benchmark — results are reported honestly as-is.
- Subsets are reported strictly separately without misleading pooled averages:
    1. EN_paraphrased (20)
    2. ZH_crosslingual (15)
    3. Multi_SOP (5)
    4. Abstention (10)
- Explicitly records whether evaluation ran under `online_openai_embedding` or `offline_english_onnx`.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from src.config import settings
from src.rag.retriever import get_retriever


def _eval_subset(retriever, cases: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    latencies: list[float] = []
    n = len(cases)
    is_abstention_subset = all(c["should_abstain"] for c in cases)

    if is_abstention_subset:
        correct_abstentions = 0
        for tc in cases:
            t0 = time.perf_counter()
            res = retriever.retrieve(tc["query"], top_k=3, mode=mode)
            latencies.append((time.perf_counter() - t0) * 1000.0)
            if res["abstained"]:
                correct_abstentions += 1
        return {
            "cases": n,
            "abstention_rate": round(correct_abstentions / max(1, n), 4),
            "false_answer_rate": round(1.0 - correct_abstentions / max(1, n), 4),
            "p50_latency_ms": round(float(np.percentile(latencies, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
        }

    hit1 = 0
    hit3 = 0
    full_multi_hit3 = 0
    false_abstentions = 0
    rr_list: list[float] = []

    for tc in cases:
        t0 = time.perf_counter()
        res = retriever.retrieve(tc["query"], top_k=3, mode=mode)
        latencies.append((time.perf_counter() - t0) * 1000.0)

        if res["abstained"]:
            false_abstentions += 1
            rr_list.append(0.0)
            continue

        retrieved_chunks = [r["chunk_id"] for r in res["results"]]
        retrieved_sops = {r["sop_id"] for r in res["results"]}
        expected_chunks = set(tc["expected_chunk_ids"])
        expected_sops = set(tc["expected_sop_ids"])

        if retrieved_chunks and retrieved_chunks[0] in expected_chunks:
            hit1 += 1
        if any(cid in expected_chunks for cid in retrieved_chunks):
            hit3 += 1
        if expected_sops.issubset(retrieved_sops):
            full_multi_hit3 += 1

        rr = 0.0
        for rank, cid in enumerate(retrieved_chunks, start=1):
            if cid in expected_chunks:
                rr = 1.0 / rank
                break
        rr_list.append(rr)

    return {
        "cases": n,
        "recall_at_1": round(hit1 / max(1, n), 4),
        "recall_at_3": round(hit3 / max(1, n), 4),
        "all_expected_sops_in_top3": round(full_multi_hit3 / max(1, n), 4),
        "mrr": round(float(np.mean(rr_list)), 4),
        "false_abstention_rate": round(false_abstentions / max(1, n), 4),
        "p50_latency_ms": round(float(np.percentile(latencies, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
    }


def evaluate_rag(output_path: Path | None = None) -> dict[str, Any]:
    cases_path = Path(__file__).resolve().parent / "rag_eval_50.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    retriever = get_retriever()

    # Warmup embedding runtime before latency percentiles
    _ = retriever.retrieve("warmup delay escalation", top_k=1, mode="hybrid_rrf")

    subsets = ("EN_paraphrased", "ZH_crosslingual", "Multi_SOP", "Abstention")
    modes = ("bm25_only", "vector_only", "hybrid_rrf")

    results_by_mode: dict[str, dict[str, Any]] = {}
    for mode in modes:
        mode_map: dict[str, Any] = {}
        print(f"\n=== Mode: {mode} ({retriever.embedding_mode}) ===")
        for sub in subsets:
            sub_cases = [c for c in cases if c["subset"] == sub]
            metrics = _eval_subset(retriever, sub_cases, mode)
            mode_map[sub] = metrics
            if sub == "Abstention":
                print(
                    f"  {sub:16s} (n={metrics['cases']:2d}): "
                    f"Abstain={metrics['abstention_rate']:.2f} | "
                    f"FalseAns={metrics['false_answer_rate']:.2f} | P95={metrics['p95_latency_ms']}ms"
                )
            else:
                print(
                    f"  {sub:16s} (n={metrics['cases']:2d}): "
                    f"R@1={metrics['recall_at_1']:.2f} | R@3={metrics['recall_at_3']:.2f} | "
                    f"MRR={metrics['mrr']:.3f} | FalseAbstain={metrics['false_abstention_rate']:.2f} | "
                    f"P95={metrics['p95_latency_ms']}ms"
                )
        results_by_mode[mode] = mode_map

    report = {
        "evaluated_at": datetime.now(UTC).isoformat(),
        "benchmark_type": "self_authored_ablation_benchmark",
        "benchmark_note": (
            "Self-authored 50-query ablation benchmark (20 EN paraphrased, 15 ZH cross-lingual, "
            "5 Multi-SOP, 10 Abstention). Subsets are reported separately; offline English ONNX "
            "cross-lingual ZH metrics are shown honestly without glossary hacks or pooled averaging."
        ),
        "embedding_mode": retriever.embedding_mode,
        "embedding_backend": retriever.embedding_backend,
        "fixed_abstention_thresholds": {
            "source": "src.config.settings (a priori, never tuned on eval set)",
            "vector_sim_threshold": retriever.default_vector_threshold,
            "bm25_score_threshold": retriever.default_bm25_threshold,
        },
        "total_cases": len(cases),
        "modes": results_by_mode,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved segmented 50-query RAG ablation report -> {output_path}")
    else:
        settings.artifacts_path.mkdir(parents=True, exist_ok=True)
        out_path = settings.artifacts_path / "rag_eval_report.json"
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        mode_tag = "online" if retriever.embedding_mode == "online_openai_embedding" else "offline"
        mode_path = settings.artifacts_path / f"rag_eval_{mode_tag}.json"
        mode_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved segmented 50-query RAG ablation report -> {out_path} & {mode_path}")
    return report


if __name__ == "__main__":
    evaluate_rag()
