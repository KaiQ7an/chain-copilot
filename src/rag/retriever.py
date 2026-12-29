"""Hybrid RAG Retriever with Raw-Score Abstention Gate (separate from RRF ranking).

Modes supported:
- `bm25_only`
- `vector_only`
- `hybrid_rrf`

Abstention Gate Design:
- RRF is used ONLY to merge and rank candidates.
- Abstention is decided strictly from raw retrieval scores using fixed a-priori thresholds
  (NEVER tuned on the 50-query ablation benchmark):
      abstained = (max_vector_sim < VECTOR_SIM_THRESHOLD) and (max_bm25 < BM25_SCORE_THRESHOLD)
- Offline English ONNX (`chromadb:all-MiniLM-L6-v2`) vs Online OpenAI multilingual
  (`openai:text-embedding-3-small`) mode is transparently exposed without glossary hacks.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any

import chromadb
import joblib
import numpy as np
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction, OpenAIEmbeddingFunction
from rank_bm25 import BM25Okapi
from sklearn.metrics.pairwise import cosine_similarity

from src.config import settings
from src.rag.index import LOCAL_COLLECTION, OPENAI_COLLECTION, build_index, has_valid_openai_key

logger = logging.getLogger(__name__)

TOKEN_PATTERN = re.compile(r"(?:SOP-\d+|CAR-[A-Z]+-\d+|§[\d.]+|[a-zA-Z0-9_]+)", re.IGNORECASE)

# Fixed a-priori raw-score abstention thresholds read from `src.config.settings`
# (NEVER tuned on eval/rag_eval_50.json).
VECTOR_SIM_THRESHOLD_ONLINE = float(settings.rag_vector_min_sim_online)
VECTOR_SIM_THRESHOLD_OFFLINE = float(settings.rag_vector_min_sim_offline)
BM25_SCORE_THRESHOLD = float(settings.rag_bm25_min_score)


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in TOKEN_PATTERN.findall(text)]


class HybridSOPRetriever:
    """Hybrid retriever supporting bm25_only, vector_only, hybrid_rrf + raw-score abstention gate."""

    def __init__(self, force_disable_vector: bool = False) -> None:
        chunks_path = settings.artifacts_path / "sop_chunks.json"
        if not chunks_path.exists():
            build_index()

        self.chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
        self.chunk_by_id: dict[str, dict[str, Any]] = {c["chunk_id"]: c for c in self.chunks}

        tokenized_corpus = [_tokenize(c["text"]) for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized_corpus)

        self.tfidf_bundle: dict[str, Any] | None = None
        tfidf_path = settings.artifacts_path / "local_tfidf.joblib"
        if tfidf_path.exists():
            self.tfidf_bundle = joblib.load(tfidf_path)

        meta_path = settings.artifacts_path / "rag_index_meta.json"
        self.meta: dict[str, Any] = (
            json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        )
        self.embedding_backend: str = self.meta.get(
            "embedding_backend", "sklearn:tfidf-cosine-fallback"
        )
        self.embedding_mode: str = (
            "online_openai_embedding"
            if self.embedding_backend.startswith("openai:") and has_valid_openai_key()
            else "offline_english_onnx"
        )
        self.collection = None
        self.vector_available = False

        if not force_disable_vector and settings.chroma_path.exists():
            try:
                client = chromadb.PersistentClient(path=str(settings.chroma_path))
                if self.embedding_mode == "online_openai_embedding":
                    ef = OpenAIEmbeddingFunction(
                        api_key=settings.openai_api_key,
                        api_base=settings.openai_base_url,
                        model_name=settings.openai_embedding_model,
                    )
                    self.collection = client.get_collection(
                        name=OPENAI_COLLECTION, embedding_function=ef
                    )
                else:
                    ef = DefaultEmbeddingFunction()
                    self.collection = client.get_collection(
                        name=LOCAL_COLLECTION, embedding_function=ef
                    )
                    self.embedding_backend = "chromadb:all-MiniLM-L6-v2"
                self.vector_available = True
            except Exception as exc:  # noqa: BLE001
                logger.warning("Vector store unavailable (%s); degrading to BM25/TF-IDF.", exc)
                self.collection = None
                self.vector_available = False

    @property
    def default_vector_threshold(self) -> float:
        if self.embedding_mode == "online_openai_embedding":
            return float(settings.rag_vector_min_sim_online)
        return float(settings.rag_vector_min_sim_offline)

    @property
    def default_bm25_threshold(self) -> float:
        return float(settings.rag_bm25_min_score)

    def _vector_search_with_scores(
        self, query: str, n_results: int
    ) -> tuple[list[tuple[str, float]], bool, str | None]:
        """Return ([(chunk_id, cosine_similarity)], used_dense_vector, embedding_error)."""
        n = min(n_results, len(self.chunks))
        emb_error: str | None = None
        if self.collection is not None:
            try:
                res = self.collection.query(
                    query_texts=[query],
                    n_results=n,
                    include=["distances"],
                )
                ids = res.get("ids", [[]])[0]
                dists = res.get("distances", [[]])[0]
                if ids:
                    # Chroma cosine space returns cosine distance = 1 - cosine_similarity
                    pairs = [
                        (cid, round(float(1.0 - dist), 4))
                        for cid, dist in zip(ids, dists, strict=True)
                    ]
                    return pairs, True, None
            except Exception as exc:  # noqa: BLE001
                emb_error = f"{type(exc).__name__}: {exc}"
                logger.warning(
                    "Dense vector query failed (%s); falling back to BM25/TF-IDF.", emb_error
                )

        if self.tfidf_bundle is not None:
            try:
                q_vec = self.tfidf_bundle["vectorizer"].transform([query])
                sims = cosine_similarity(q_vec, self.tfidf_bundle["matrix"]).ravel()
                top_indices = np.argsort(sims)[::-1][:n]
                pairs = [
                    (self.tfidf_bundle["chunk_ids"][int(i)], round(float(sims[int(i)]), 4))
                    for i in top_indices
                    if sims[int(i)] > 0
                ]
                return pairs, False, emb_error
            except Exception as exc:  # noqa: BLE001
                err = emb_error or f"{type(exc).__name__}: {exc}"
                return [], False, err

        return [], False, emb_error or "Vector index unavailable."

    def _bm25_search_with_scores(self, query: str, n_results: int) -> list[tuple[str, float]]:
        tokens = _tokenize(query)
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)
        top_indices = np.argsort(scores)[::-1][: min(n_results, len(self.chunks))]
        return [
            (self.chunks[int(i)]["chunk_id"], round(float(scores[int(i)]), 4))
            for i in top_indices
            if scores[int(i)] > 0
        ]

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        mode: str = "hybrid_rrf",
        rrf_k: int = 60,
        vector_threshold: float | None = None,
        bm25_threshold: float | None = None,
    ) -> dict[str, Any]:
        """Execute retrieval in `bm25_only`, `vector_only`, or `hybrid_rrf` mode with raw-score abstention gate."""
        if mode not in ("bm25_only", "vector_only", "hybrid_rrf"):
            raise ValueError(f"Unsupported retrieval mode: {mode}")

        vec_thresh = self.default_vector_threshold if vector_threshold is None else float(vector_threshold)
        bm25_thresh = self.default_bm25_threshold if bm25_threshold is None else float(bm25_threshold)
        pool = min(max(top_k * 3, 10), len(self.chunks))

        embedding_error: str | None = None
        if mode in ("vector_only", "hybrid_rrf"):
            vec_pairs, used_dense, embedding_error = self._vector_search_with_scores(query, pool)
        else:
            vec_pairs, used_dense = [], False

        bm25_pairs = (
            self._bm25_search_with_scores(query, pool)
            if mode in ("bm25_only", "hybrid_rrf") or (embedding_error and mode == "vector_only")
            else []
        )

        max_vec_sim = vec_pairs[0][1] if vec_pairs else 0.0
        max_bm25 = bm25_pairs[0][1] if bm25_pairs else 0.0

        # Raw-score abstention gate (STRICTLY decoupled from RRF ranking)
        if mode == "vector_only":
            abstained = max_vec_sim < vec_thresh if not embedding_error else True
        elif mode == "bm25_only" or embedding_error and not vec_pairs:
            abstained = max_bm25 < bm25_thresh
        else:
            abstained = (max_vec_sim < vec_thresh) and (max_bm25 < bm25_thresh)

        vec_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(vec_pairs)}
        vec_sims = {cid: sim for cid, sim in vec_pairs}
        bm25_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(bm25_pairs)}
        bm25_scores = {cid: sc for cid, sc in bm25_pairs}

        if mode == "vector_only":
            ordered_ids = [cid for cid, _ in vec_pairs[:top_k]]
        elif mode == "bm25_only":
            ordered_ids = [cid for cid, _ in bm25_pairs[:top_k]]
        else:
            all_ids = set(vec_ranks) | set(bm25_ranks)
            scored_ids = []
            for cid in all_ids:
                vr = vec_ranks.get(cid)
                br = bm25_ranks.get(cid)
                rrf = (1.0 / (rrf_k + vr) if vr else 0.0) + (1.0 / (rrf_k + br) if br else 0.0)
                scored_ids.append((cid, rrf))
            scored_ids.sort(key=lambda x: x[1], reverse=True)
            ordered_ids = [cid for cid, _ in scored_ids[:top_k]]

        results: list[dict[str, Any]] = []
        if not abstained:
            for cid in ordered_ids:
                vr = vec_ranks.get(cid)
                br = bm25_ranks.get(cid)
                rrf = (1.0 / (rrf_k + vr) if vr else 0.0) + (1.0 / (rrf_k + br) if br else 0.0)
                chunk = self.chunk_by_id[cid]
                results.append(
                    {
                        "chunk_id": chunk["chunk_id"],
                        "sop_id": chunk["sop_id"],
                        "sop_title": chunk["sop_title"],
                        "section": chunk["section"],
                        "section_title": chunk["section_title"],
                        "citation": chunk["citation"],
                        "source_file": chunk["source_file"],
                        "content": chunk["content"],
                        "rrf_score": round(float(rrf), 5),
                        "vector_similarity": vec_sims.get(cid),
                        "bm25_score": bm25_scores.get(cid),
                        "vector_rank": vr,
                        "bm25_rank": br,
                    }
                )

        return {
            "query": query,
            "mode": mode,
            "mode_effective": "bm25_only_fallback" if (embedding_error and mode == "hybrid_rrf") else mode,
            "embedding_mode": self.embedding_mode if used_dense else "degraded_lexical_only",
            "embedding_backend": self.embedding_backend if used_dense else "bm25+tfidf-fallback",
            "embedding_error": embedding_error,
            "abstained": abstained,
            "abstention_reason": (
                f"Raw scores below fixed settings abstention gate "
                f"(max_vector_sim={max_vec_sim:.3f} < {vec_thresh}, "
                f"max_bm25={max_bm25:.2f} < {bm25_thresh})."
                if abstained
                else None
            ),
            "raw_gate_signals": {
                "max_vector_sim": round(float(max_vec_sim), 4),
                "vector_threshold": vec_thresh,
                "max_bm25": round(float(max_bm25), 4),
                "bm25_threshold": bm25_thresh,
            },
            "results": results,
        }

    def search(self, query: str, top_k: int = 3, mode: str = "hybrid_rrf") -> list[dict[str, Any]]:
        """Convenience wrapper returning retrieved chunk list (empty list if abstained)."""
        return self.retrieve(query=query, top_k=top_k, mode=mode)["results"]


@lru_cache(maxsize=1)
def get_retriever() -> HybridSOPRetriever:
    return HybridSOPRetriever()
