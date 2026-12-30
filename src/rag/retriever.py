"""Hybrid & Multilingual RAG Retriever with Raw-Score / Calibrated Abstention & Safety Gates.

Modes supported:
- Legacy V3.0 Baseline modes (100% backward-compatible with V3.0 tests & baseline reproduction):
  - `bm25_only`
  - `vector_only`
  - `hybrid_rrf` (alias `v30_baseline`)
- V3.3 Multilingual Offline Ablation & Production modes (zero external paid APIs):
  - `variant_a_multilingual_bm25`: CJK bigram/trigram + EN rule stemmer + BM25Okapi
  - `variant_b_bilingual_glossary`: Variant A + logistics cross-lingual bilingual concept normalization
  - `variant_c_hybrid_fusion`: Multi-channel Hybrid (Bridged Dense ONNX + Bilingual BM25 + Multilingual TF-IDF) + weighted RRF
  - `variant_d_hybrid_reranker` (alias `multilingual_rerank`): Variant C + local lightweight multi-signal reranker
    + multi-SOP concept-diversity selection + dev-calibrated abstention & safety/insufficient-info guardrails
"""

from __future__ import annotations

import io
import json
import logging
import re
from functools import lru_cache
from typing import Any

import chromadb
import joblib
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction, OpenAIEmbeddingFunction
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.config import settings
from src.ops.model_registry import verified_bytes
from src.rag.glossary import expand_bilingual_terms, extract_domain_concepts
from src.rag.index import LOCAL_COLLECTION, OPENAI_COLLECTION, build_index, has_valid_openai_key
from src.rag.multilingual import (
    assess_guardrails,
    compute_rerank_score,
    tokenize_multilingual,
)

logger = logging.getLogger(__name__)

# V3.0 legacy ASCII-only tokenizer (preserved verbatim for exact V3.0 baseline reproduction)
TOKEN_PATTERN = re.compile(r"(?:SOP-\d+|CAR-[A-Z]+-\d+|§[\d.]+|[a-zA-Z0-9_]+)", re.IGNORECASE)

# Fixed a-priori V3.0 raw-score abstention thresholds read from `src.config.settings`
VECTOR_SIM_THRESHOLD_ONLINE = float(settings.rag_vector_min_sim_online)
VECTOR_SIM_THRESHOLD_OFFLINE = float(settings.rag_vector_min_sim_offline)
BM25_SCORE_THRESHOLD = float(settings.rag_bm25_min_score)

# Unified production & evaluation retrieval depth (no branching on ground-truth labels)
DEFAULT_RETRIEVAL_TOP_K = 5

# Default V3.3 offline calibrated abstention thresholds (calibrated strictly on dev split)
DEFAULT_V33_VARIANT_A_BM25_THRESHOLD = 5.5
DEFAULT_V33_VARIANT_B_BM25_THRESHOLD = 4.5
DEFAULT_V33_VARIANT_C_FUSION_THRESHOLD = 0.48
DEFAULT_V33_VARIANT_D_RERANK_THRESHOLD = 0.16

PUBLIC_EMBEDDING_ERROR_MSG = (
    "EMBEDDING_BACKEND_UNAVAILABLE: Dense vector backend unavailable; degraded to lexical retrieval."
)

SUPPORTED_MODES: frozenset[str] = frozenset(
    {
        "bm25_only",
        "vector_only",
        "hybrid_rrf",
        "v30_baseline",
        "variant_a_multilingual_bm25",
        "variant_b_bilingual_glossary",
        "variant_c_hybrid_fusion",
        "variant_d_hybrid_reranker",
        "multilingual_rerank",
    }
)


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in TOKEN_PATTERN.findall(text)]


def _tokenize_bilingual_doc(text: str) -> list[str]:
    base = tokenize_multilingual(text, include_stem=True)
    concept_tokens, _ = expand_bilingual_terms(text)
    return base + concept_tokens


class HybridSOPRetriever:
    """Hybrid & Multilingual SOP retriever supporting V3.0 baseline + V3.3 ablation ladder."""

    def __init__(self, force_disable_vector: bool = False) -> None:
        chunks_path = settings.artifacts_path / "sop_chunks.json"
        if not chunks_path.exists():
            build_index()

        self.chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
        self.chunk_by_id: dict[str, dict[str, Any]] = {c["chunk_id"]: c for c in self.chunks}
        self.valid_chunk_ids: frozenset[str] = frozenset(self.chunk_by_id.keys())
        self.valid_sop_ids: frozenset[str] = frozenset(c["sop_id"] for c in self.chunks)

        # V3.0 legacy ASCII BM25 index (exact V3.0 reproduction)
        tokenized_corpus = [_tokenize(c["text"]) for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized_corpus)

        # V3.3 Variant A: Multilingual lexical BM25 index (CJK n-grams + EN stemmer)
        self._ml_doc_tokens: list[list[str]] = [
            tokenize_multilingual(c["text"], include_stem=True) for c in self.chunks
        ]
        self.bm25_multilingual = BM25Okapi(self._ml_doc_tokens)

        # V3.3 Variant B: Bilingual domain-normalized BM25 index
        self._bilingual_doc_tokens: list[list[str]] = [
            _tokenize_bilingual_doc(c["text"]) for c in self.chunks
        ]
        self.bm25_bilingual = BM25Okapi(self._bilingual_doc_tokens)

        # Precomputed per-chunk lexical / concept / header metadata for fast Variant D reranking
        self._chunk_token_sets: dict[str, set[str]] = {
            c["chunk_id"]: set(toks)
            for c, toks in zip(self.chunks, self._ml_doc_tokens, strict=True)
        }
        self._chunk_concept_sets: dict[str, set[str]] = {
            c["chunk_id"]: set(extract_domain_concepts(c["text"])) for c in self.chunks
        }
        self._chunk_header_tokens: dict[str, set[str]] = {
            c["chunk_id"]: set(
                tokenize_multilingual(
                    f"{c.get('sop_title', '')} {c.get('section_title', '')} {c.get('scope', '')}",
                    include_stem=True,
                )
            )
            for c in self.chunks
        }

        # V3.3 Multilingual TF-IDF Cosine channel (fitted cleanly over SOP corpus only)
        self._ml_tfidf_vectorizer = TfidfVectorizer(
            tokenizer=lambda s: _tokenize_bilingual_doc(s),
            preprocessor=None,
            lowercase=False,
            token_pattern=None,
            sublinear_tf=True,
        )
        self._ml_tfidf_matrix = self._ml_tfidf_vectorizer.fit_transform(
            [c["text"] for c in self.chunks]
        )

        # Legacy V3.0 TF-IDF bundle
        self.tfidf_bundle: dict[str, Any] | None = None
        tfidf_path = settings.artifacts_path / "local_tfidf.joblib"
        if tfidf_path.exists():
            try:
                self.tfidf_bundle = joblib.load(io.BytesIO(verified_bytes(tfidf_path)))
            except Exception:  # noqa: BLE001 - optional serialized backend
                logger.warning("TF-IDF unavailable, continuing with remaining channels.")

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
            except Exception:  # noqa: BLE001
                logger.warning("Vector store unavailable; degrading to BM25/TF-IDF.")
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
                    pairs = [
                        (cid, round(float(1.0 - dist), 4))
                        for cid, dist in zip(ids, dists, strict=True)
                        if cid in self.chunk_by_id
                    ]
                    pairs.sort(key=lambda x: (-x[1], x[0]))
                    return pairs, True, None
            except Exception:  # noqa: BLE001
                logger.warning(
                    "Dense vector query failed; falling back to BM25/TF-IDF.",
                )
                emb_error = PUBLIC_EMBEDDING_ERROR_MSG

        if self.tfidf_bundle is not None:
            try:
                q_vec = self.tfidf_bundle["vectorizer"].transform([query])
                sims = cosine_similarity(q_vec, self.tfidf_bundle["matrix"]).ravel()
                pairs = [
                    (self.tfidf_bundle["chunk_ids"][i], round(float(sims[i]), 4))
                    for i in range(len(sims))
                    if sims[i] > 0 and self.tfidf_bundle["chunk_ids"][i] in self.chunk_by_id
                ]
                pairs.sort(key=lambda x: (-x[1], x[0]))
                return pairs[:n], False, emb_error
            except Exception:  # noqa: BLE001
                logger.warning(
                    "TF-IDF fallback query failed."
                )
                return [], False, emb_error or PUBLIC_EMBEDDING_ERROR_MSG

        return [], False, emb_error or PUBLIC_EMBEDDING_ERROR_MSG

    def _bm25_search_with_scores(self, query: str, n_results: int) -> list[tuple[str, float]]:
        tokens = _tokenize(query)
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)
        pairs = [
            (self.chunks[i]["chunk_id"], round(float(scores[i]), 4))
            for i in range(len(scores))
            if scores[i] > 0
        ]
        pairs.sort(key=lambda x: (-x[1], x[0]))
        return pairs[: min(n_results, len(self.chunks))]

    def _multilingual_bm25_search(
        self, query: str, n_results: int, use_glossary: bool = False
    ) -> list[tuple[str, float]]:
        tokens = tokenize_multilingual(query, include_stem=True)
        if use_glossary:
            concept_tokens, _ = expand_bilingual_terms(query)
            tokens = tokens + concept_tokens
            bm25_index = self.bm25_bilingual
        else:
            bm25_index = self.bm25_multilingual

        if not tokens:
            return []
        scores = bm25_index.get_scores(tokens)
        pairs = [
            (self.chunks[i]["chunk_id"], round(float(scores[i]), 4))
            for i in range(len(scores))
            if scores[i] > 0
        ]
        pairs.sort(key=lambda x: (-x[1], x[0]))
        return pairs[: min(n_results, len(self.chunks))]

    def _multilingual_tfidf_search(self, query: str, n_results: int) -> list[tuple[str, float]]:
        q_vec = self._ml_tfidf_vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self._ml_tfidf_matrix).ravel()
        pairs = [
            (self.chunks[i]["chunk_id"], round(float(sims[i]), 4))
            for i in range(len(sims))
            if sims[i] > 0
        ]
        pairs.sort(key=lambda x: (-x[1], x[0]))
        return pairs[: min(n_results, len(self.chunks))]

    def _format_chunk_hit(
        self,
        cid: str,
        *,
        rrf_score: float = 0.0,
        vector_similarity: float | None = None,
        bm25_score: float | None = None,
        vector_rank: int | None = None,
        bm25_rank: int | None = None,
        tfidf_score: float | None = None,
        rerank_score: float | None = None,
        rerank_signals: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        chunk = self.chunk_by_id[cid]
        hit: dict[str, Any] = {
            "chunk_id": chunk["chunk_id"],
            "sop_id": chunk["sop_id"],
            "sop_title": chunk["sop_title"],
            "section": chunk["section"],
            "section_title": chunk["section_title"],
            "citation": chunk["citation"],
            "source_file": chunk["source_file"],
            "source": chunk.get("source", "ChainCopilot Freight Operations Manual"),
            "version": chunk.get("version", "3.3.0"),
            "scope": chunk.get("scope", "General freight operations"),
            "content": chunk["content"],
            "rrf_score": round(float(rrf_score), 5),
            "vector_similarity": vector_similarity,
            "bm25_score": bm25_score,
            "vector_rank": vector_rank,
            "bm25_rank": bm25_rank,
        }
        if tfidf_score is not None:
            hit["tfidf_score"] = round(float(tfidf_score), 4)
        if rerank_score is not None:
            hit["rerank_score"] = round(float(rerank_score), 5)
        if rerank_signals is not None:
            hit["rerank_signals"] = rerank_signals
        return hit

    def _retrieve_v30_legacy(
        self,
        query: str,
        top_k: int,
        mode: str,
        rrf_k: int,
        vector_threshold: float | None,
        bm25_threshold: float | None,
    ) -> dict[str, Any]:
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

        if mode == "vector_only":
            abstained = max_vec_sim < vec_thresh if not embedding_error else True
        elif mode == "bm25_only" or (embedding_error and not vec_pairs):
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
            all_ids = sorted(set(vec_ranks) | set(bm25_ranks))
            scored_ids = []
            for cid in all_ids:
                vr = vec_ranks.get(cid)
                br = bm25_ranks.get(cid)
                rrf = (1.0 / (rrf_k + vr) if vr else 0.0) + (1.0 / (rrf_k + br) if br else 0.0)
                scored_ids.append((cid, rrf))
            scored_ids.sort(key=lambda x: (-x[1], x[0]))
            ordered_ids = [cid for cid, _ in scored_ids[:top_k]]

        results: list[dict[str, Any]] = []
        if not abstained:
            for cid in ordered_ids:
                vr = vec_ranks.get(cid)
                br = bm25_ranks.get(cid)
                rrf = (1.0 / (rrf_k + vr) if vr else 0.0) + (1.0 / (rrf_k + br) if br else 0.0)
                results.append(
                    self._format_chunk_hit(
                        cid,
                        rrf_score=rrf,
                        vector_similarity=vec_sims.get(cid),
                        bm25_score=bm25_scores.get(cid),
                        vector_rank=vr,
                        bm25_rank=br,
                    )
                )

        return {
            "query": query,
            "mode": mode,
            "mode_effective": "bm25_only_fallback" if (embedding_error and mode == "hybrid_rrf") else mode,
            "embedding_mode": self.embedding_mode if used_dense else "degraded_lexical_only",
            "embedding_backend": self.embedding_backend if used_dense else "bm25+tfidf-fallback",
            "embedding_error": embedding_error,
            "abstained": abstained,
            "abstention_type": "out_of_scope" if abstained else None,
            "abstention_reason": (
                f"Raw scores below fixed settings abstention gate "
                f"(max_vector_sim={max_vec_sim:.3f} < {vec_thresh}, "
                f"max_bm25={max_bm25:.2f} < {bm25_thresh})."
                if abstained
                else None
            ),
            "safety_flags": [],
            "supervisor_approval_required": False,
            "governing_sops": [],
            "raw_gate_signals": {
                "max_vector_sim": round(float(max_vec_sim), 4),
                "vector_threshold": vec_thresh,
                "max_bm25": round(float(max_bm25), 4),
                "bm25_threshold": bm25_thresh,
            },
            "results": results,
        }

    def _retrieve_v33_multilingual(
        self,
        query: str,
        top_k: int,
        mode: str,
        rrf_k: int,
        has_order_context: bool = False,
        bm25_threshold: float | None = None,
        fusion_threshold: float | None = None,
        rerank_threshold: float | None = None,
        enable_guardrails: bool = True,
    ) -> dict[str, Any]:
        pool = min(max(top_k * 4, 15), len(self.chunks))
        query_tokens = tokenize_multilingual(query, include_stem=True)
        query_concepts = extract_domain_concepts(query)
        _, bridged_en_query = expand_bilingual_terms(query)

        # Evaluate safety & insufficient-info guardrails for Variant D (optional for pure lexical ablations)
        guardrail = (
            assess_guardrails(query, has_order_context=has_order_context)
            if (mode == "variant_d_hybrid_reranker" and enable_guardrails)
            else assess_guardrails("", has_order_context=True)
        )

        # Channel 1: Multilingual BM25 (Variant A without glossary, Variants B/C/D with bilingual glossary)
        use_glossary = mode in (
            "variant_b_bilingual_glossary",
            "variant_c_hybrid_fusion",
            "variant_d_hybrid_reranker",
        )
        bm25_pairs = self._multilingual_bm25_search(query, pool, use_glossary=use_glossary)
        bm25_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(bm25_pairs)}
        bm25_scores = {cid: sc for cid, sc in bm25_pairs}
        max_bm25 = bm25_pairs[0][1] if bm25_pairs else 0.0

        # Channel 2 & 3 (Variants C & D): Multilingual TF-IDF + Bridged Dense ONNX
        tfidf_pairs: list[tuple[str, float]] = []
        vec_pairs: list[tuple[str, float]] = []
        used_dense = False
        embedding_error: str | None = None

        if mode in ("variant_c_hybrid_fusion", "variant_d_hybrid_reranker"):
            tfidf_pairs = self._multilingual_tfidf_search(query, pool)
            vec_pairs, used_dense, embedding_error = self._vector_search_with_scores(
                bridged_en_query, pool
            )

        tfidf_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(tfidf_pairs)}
        tfidf_scores = {cid: sc for cid, sc in tfidf_pairs}
        max_tfidf = tfidf_pairs[0][1] if tfidf_pairs else 0.0

        vec_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(vec_pairs)}
        vec_sims = {cid: sim for cid, sim in vec_pairs}
        max_vec_sim = vec_pairs[0][1] if vec_pairs else 0.0

        # Variant A & B: Pure sparse multilingual BM25 / Glossary-expanded BM25
        if mode in ("variant_a_multilingual_bm25", "variant_b_bilingual_glossary"):
            thresh = (
                float(bm25_threshold)
                if bm25_threshold is not None
                else (
                    DEFAULT_V33_VARIANT_A_BM25_THRESHOLD
                    if mode == "variant_a_multilingual_bm25"
                    else DEFAULT_V33_VARIANT_B_BM25_THRESHOLD
                )
            )
            abstained = max_bm25 < thresh
            ordered = bm25_pairs[:top_k]
            results = (
                [
                    self._format_chunk_hit(
                        cid,
                        rrf_score=round(1.0 / (rrf_k + idx + 1), 5),
                        bm25_score=sc,
                        bm25_rank=idx + 1,
                    )
                    for idx, (cid, sc) in enumerate(ordered)
                ]
                if not abstained
                else []
            )
            return {
                "query": query,
                "mode": mode,
                "mode_effective": mode,
                "embedding_mode": "offline_multilingual_sparse",
                "embedding_backend": "bm25-multilingual" if not use_glossary else "bm25-bilingual-glossary",
                "embedding_error": None,
                "abstained": abstained,
                "abstention_type": "out_of_scope" if abstained else None,
                "abstention_reason": (
                    f"Sparse multilingual BM25 below threshold ({max_bm25:.2f} < {thresh:.2f})."
                    if abstained
                    else None
                ),
                "safety_flags": [],
                "supervisor_approval_required": False,
                "governing_sops": [],
                "raw_gate_signals": {
                    "max_vector_sim": 0.0,
                    "vector_threshold": self.default_vector_threshold,
                    "max_bm25": round(float(max_bm25), 4),
                    "bm25_threshold": thresh,
                    "matched_concepts": query_concepts,
                },
                "results": results,
            }

        # Variant C & D: Weighted Hybrid Fusion across BM25 (0.45) + TF-IDF (0.30) + Dense ONNX (0.25)
        all_ids = sorted(set(bm25_ranks) | set(tfidf_ranks) | set(vec_ranks))
        # Weight schedule (locked offline; if dense fails, re-normalize across BM25 + TF-IDF)
        w_bm25, w_tfidf, w_vec = (0.45, 0.30, 0.25) if (used_dense and vec_pairs) else (0.60, 0.40, 0.0)
        max_possible_rrf = (w_bm25 + w_tfidf + w_vec) / (rrf_k + 1)

        fused_candidates: list[tuple[str, float, float]] = []
        for cid in all_ids:
            br = bm25_ranks.get(cid)
            tr = tfidf_ranks.get(cid)
            vr = vec_ranks.get(cid)
            rrf = (
                (w_bm25 / (rrf_k + br) if br else 0.0)
                + (w_tfidf / (rrf_k + tr) if tr else 0.0)
                + (w_vec / (rrf_k + vr) if vr else 0.0)
            )
            # Combine RRF rank signal with raw normalized score evidence so low-scoring OOS queries don't inflate to 1.0
            bm25_raw = bm25_scores.get(cid, 0.0)
            bm25_sat = bm25_raw / (bm25_raw + 6.0) if bm25_raw > 0 else 0.0
            tfidf_raw = max(0.0, min(1.0, tfidf_scores.get(cid, 0.0)))
            vec_raw = max(0.0, min(1.0, vec_sims.get(cid, 0.0))) if used_dense else 0.0
            rrf_rel = rrf / max(1e-9, max_possible_rrf)
            # Raw evidence quality multiplier prevents junk OOS hits ranked #1 from looking strong
            raw_evidence = (
                (0.45 * bm25_sat + 0.35 * tfidf_raw + 0.20 * vec_raw)
                if (used_dense and vec_pairs)
                else (0.58 * bm25_sat + 0.42 * tfidf_raw)
            )
            fusion_score = 0.50 * rrf_rel + 0.50 * raw_evidence
            fused_candidates.append((cid, rrf, fusion_score))

        fused_candidates.sort(key=lambda x: (-x[2], -x[1], x[0]))

        if mode == "variant_c_hybrid_fusion":
            f_thresh = (
                float(fusion_threshold)
                if fusion_threshold is not None
                else DEFAULT_V33_VARIANT_C_FUSION_THRESHOLD
            )
            top_fusion = fused_candidates[0][2] if fused_candidates else 0.0
            # Require minimal lexical or concept or semantic evidence to prevent false answers on OOS
            raw_evidence_ok = (
                top_fusion >= f_thresh
                and (max_bm25 >= 2.5 or max_tfidf >= 0.10 or (used_dense and max_vec_sim >= 0.42))
            )
            abstained = not raw_evidence_ok
            results = (
                [
                    self._format_chunk_hit(
                        cid,
                        rrf_score=rrf,
                        vector_similarity=vec_sims.get(cid),
                        bm25_score=bm25_scores.get(cid),
                        vector_rank=vec_ranks.get(cid),
                        bm25_rank=bm25_ranks.get(cid),
                        tfidf_score=tfidf_scores.get(cid),
                    )
                    for cid, rrf, _ in fused_candidates[:top_k]
                ]
                if not abstained
                else []
            )
            return {
                "query": query,
                "mode": mode,
                "mode_effective": "variant_c_lexical_fallback" if embedding_error else mode,
                "embedding_mode": (
                    f"{self.embedding_mode}+bilingual_hybrid"
                    if used_dense
                    else "degraded_multilingual_lexical"
                ),
                "embedding_backend": (
                    f"{self.embedding_backend}+bm25+tfidf-ml"
                    if used_dense
                    else "bm25-bilingual+tfidf-ml"
                ),
                "embedding_error": embedding_error,
                "abstained": abstained,
                "abstention_type": "out_of_scope" if abstained else None,
                "abstention_reason": (
                    f"Hybrid fusion score below threshold (fusion={top_fusion:.3f} < {f_thresh:.3f}, "
                    f"bm25={max_bm25:.2f}, tfidf={max_tfidf:.3f}, vec={max_vec_sim:.3f})."
                    if abstained
                    else None
                ),
                "safety_flags": [],
                "supervisor_approval_required": False,
                "governing_sops": [],
                "raw_gate_signals": {
                    "max_vector_sim": round(float(max_vec_sim), 4),
                    "vector_threshold": self.default_vector_threshold,
                    "max_bm25": round(float(max_bm25), 4),
                    "bm25_threshold": self.default_bm25_threshold,
                    "max_tfidf": round(float(max_tfidf), 4),
                    "top_fusion_score": round(float(top_fusion), 4),
                    "fusion_threshold": f_thresh,
                    "matched_concepts": query_concepts,
                },
                "results": results,
            }

        # Variant D: Local Lightweight Multi-Signal Reranker + Multi-SOP Diversity + Guardrails
        rerank_pool = fused_candidates[: min(14, len(fused_candidates))]
        scored_pool: list[tuple[str, float, float, dict[str, float]]] = []
        for cid, rrf, fusion_score in rerank_pool:
            chunk = self.chunk_by_id[cid]
            bm25_raw = bm25_scores.get(cid, 0.0)
            bm25_norm = bm25_raw / (bm25_raw + 6.0) if bm25_raw > 0 else 0.0
            signals = compute_rerank_score(
                query_tokens=query_tokens,
                query_concepts=query_concepts,
                chunk=chunk,
                chunk_tokens=self._chunk_token_sets[cid],
                chunk_concepts=self._chunk_concept_sets[cid],
                chunk_header_tokens=self._chunk_header_tokens[cid],
                fusion_norm=fusion_score,
                dense_sim=vec_sims.get(cid, 0.0) if used_dense else 0.0,
                bm25_norm=bm25_norm,
                tfidf_sim=tfidf_scores.get(cid, 0.0),
            )
            scored_pool.append((cid, rrf, signals["rerank_score"], signals))

        scored_pool.sort(key=lambda x: (-x[2], -x[1], x[0]))

        # Diversity-aware greedy selection when query spans >=2 distinct logistics concepts
        selected: list[tuple[str, float, float, dict[str, float]]] = []
        remaining = list(scored_pool)
        covered_concepts: set[str] = set()
        seen_sops: set[str] = set()
        q_concept_set = set(query_concepts)

        while remaining and len(selected) < top_k:
            if not selected or len(q_concept_set) < 2:
                best = remaining.pop(0)
            else:
                best_idx = 0
                best_adj = -1.0
                for idx, item in enumerate(remaining):
                    cid, _, rscore, _ = item
                    sop_id = self.chunk_by_id[cid]["sop_id"]
                    chunk_cons = self._chunk_concept_sets[cid]
                    uncovered_gain = len((q_concept_set - covered_concepts) & chunk_cons)
                    adj = rscore
                    if sop_id in seen_sops:
                        adj *= 0.80
                    if uncovered_gain > 0:
                        adj += 0.14 * uncovered_gain
                    if adj > best_adj:
                        best_adj = adj
                        best_idx = idx
                best = remaining.pop(best_idx)
            selected.append(best)
            seen_sops.add(self.chunk_by_id[best[0]]["sop_id"])
            covered_concepts |= self._chunk_concept_sets[best[0]]

        top_rerank = selected[0][2] if selected else 0.0
        r_thresh = (
            float(rerank_threshold)
            if rerank_threshold is not None
            else DEFAULT_V33_VARIANT_D_RERANK_THRESHOLD
        )

        # Determine abstention / safety refusal
        governing_sops: list[dict[str, Any]] = []
        if guardrail.should_refuse:
            abstained = True
            abstention_type = guardrail.abstention_type
            abstention_reason = guardrail.reason_en
            # Attach real governing SOP chunks for compliance refusals (never fabricated)
            if guardrail.governing_sop_ids:
                gov_ids_set = set(guardrail.governing_sop_ids)
                for cid, rrf, rscore, signals in selected:
                    if self.chunk_by_id[cid]["sop_id"] in gov_ids_set:
                        governing_sops.append(
                            self._format_chunk_hit(
                                cid,
                                rrf_score=rrf,
                                vector_similarity=vec_sims.get(cid),
                                bm25_score=bm25_scores.get(cid),
                                vector_rank=vec_ranks.get(cid),
                                bm25_rank=bm25_ranks.get(cid),
                                tfidf_score=tfidf_scores.get(cid),
                                rerank_score=rscore,
                                rerank_signals=signals,
                            )
                        )
                # Ensure at least primary governing SOP chunk is referenced if not in top-k
                if not governing_sops:
                    for target_sop in guardrail.governing_sop_ids:
                        for c in self.chunks:
                            if c["sop_id"] == target_sop:
                                governing_sops.append(self._format_chunk_hit(c["chunk_id"]))
                                break
        else:
            # Evidence gate: require rerank score >= threshold AND at least one solid domain/lexical signal
            has_domain_anchor = bool(query_concepts)
            top_lex_cov = selected[0][3]["lexical_coverage"] if selected else 0.0
            evidence_ok = (
                top_rerank >= r_thresh
                and (
                    (has_domain_anchor and (max_bm25 >= 2.2 or max_tfidf >= 0.08))
                    or (max_bm25 >= 4.5 and top_lex_cov >= 0.20)
                    or (max_tfidf >= 0.16 and top_lex_cov >= 0.20)
                    or (used_dense and max_vec_sim >= 0.48 and top_lex_cov >= 0.15)
                )
            )
            abstained = not evidence_ok
            abstention_type = "out_of_scope" if abstained else None
            abstention_reason = (
                f"Evidence below calibrated V3.3 reranker gate (rerank={top_rerank:.3f} < {r_thresh:.3f}, "
                f"bm25={max_bm25:.2f}, tfidf={max_tfidf:.3f}, vec={max_vec_sim:.3f}, concepts={len(query_concepts)})."
                if abstained
                else None
            )

        results: list[dict[str, Any]] = []
        if not abstained:
            for cid, rrf, rscore, signals in selected:
                results.append(
                    self._format_chunk_hit(
                        cid,
                        rrf_score=rrf,
                        vector_similarity=vec_sims.get(cid),
                        bm25_score=bm25_scores.get(cid),
                        vector_rank=vec_ranks.get(cid),
                        bm25_rank=bm25_ranks.get(cid),
                        tfidf_score=tfidf_scores.get(cid),
                        rerank_score=rscore,
                        rerank_signals=signals,
                    )
                )

        return {
            "query": query,
            "mode": mode,
            "mode_effective": "variant_d_lexical_rerank_fallback" if embedding_error else mode,
            "embedding_mode": (
                f"{self.embedding_mode}+bilingual_reranker"
                if used_dense
                else "degraded_multilingual_lexical_reranker"
            ),
            "embedding_backend": (
                f"{self.embedding_backend}+bm25+tfidf-ml+reranker"
                if used_dense
                else "bm25-bilingual+tfidf-ml+reranker"
            ),
            "embedding_error": embedding_error,
            "abstained": abstained,
            "abstention_type": abstention_type,
            "abstention_reason": abstention_reason,
            "safety_flags": list(guardrail.safety_flags),
            "supervisor_approval_required": bool(guardrail.supervisor_approval_required),
            "governing_sops": governing_sops,
            "raw_gate_signals": {
                "max_vector_sim": round(float(max_vec_sim), 4),
                "vector_threshold": self.default_vector_threshold,
                "max_bm25": round(float(max_bm25), 4),
                "bm25_threshold": self.default_bm25_threshold,
                "max_tfidf": round(float(max_tfidf), 4),
                "top_rerank_score": round(float(top_rerank), 4),
                "rerank_threshold": r_thresh,
                "matched_concepts": query_concepts,
            },
            "results": results,
        }

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        mode: str = "hybrid_rrf",
        rrf_k: int = 60,
        vector_threshold: float | None = None,
        bm25_threshold: float | None = None,
        has_order_context: bool = False,
        fusion_threshold: float | None = None,
        rerank_threshold: float | None = None,
        enable_guardrails: bool = True,
    ) -> dict[str, Any]:
        """Execute retrieval across V3.0 baseline or V3.3 multilingual ablation modes."""
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"Unsupported retrieval mode: {mode}")

        normalized_mode = (
            "hybrid_rrf"
            if mode == "v30_baseline"
            else ("variant_d_hybrid_reranker" if mode == "multilingual_rerank" else mode)
        )

        if normalized_mode in ("bm25_only", "vector_only", "hybrid_rrf"):
            return self._retrieve_v30_legacy(
                query=query,
                top_k=top_k,
                mode=normalized_mode,
                rrf_k=rrf_k,
                vector_threshold=vector_threshold,
                bm25_threshold=bm25_threshold,
            )

        return self._retrieve_v33_multilingual(
            query=query,
            top_k=top_k,
            mode=normalized_mode,
            rrf_k=rrf_k,
            has_order_context=has_order_context,
            bm25_threshold=bm25_threshold,
            fusion_threshold=fusion_threshold,
            rerank_threshold=rerank_threshold,
            enable_guardrails=enable_guardrails,
        )

    def search(self, query: str, top_k: int = 3, mode: str = "hybrid_rrf") -> list[dict[str, Any]]:
        """Convenience wrapper returning retrieved chunk list (empty list if abstained)."""
        return self.retrieve(query=query, top_k=top_k, mode=mode)["results"]


@lru_cache(maxsize=1)
def get_retriever() -> HybridSOPRetriever:
    return HybridSOPRetriever()
