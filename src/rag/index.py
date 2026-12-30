"""Parse enterprise SOP markdown documents and build Hybrid RAG index.

Index layers:
1. Structured section chunks saved to `artifacts/sop_chunks.json` (used by BM25Okapi).
2. Dense vector collection in ChromaDB (cosine distance space):
   - Uses OpenAI `text-embedding-3-small` (`online_openai_embedding`) when a valid
     `OPENAI_API_KEY` is configured and `--force-local` is not passed.
   - Automatically degrades to ChromaDB local English ONNX embeddings
     (`all-MiniLM-L6-v2`, `offline_english_onnx`).
   - Also writes a scikit-learn TF-IDF cosine matrix (`artifacts/local_tfidf.joblib`)
     as a local vector fallback if ONNX model weights are unavailable.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from contextlib import suppress
from pathlib import Path
from typing import Any

import chromadb
import joblib
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction, OpenAIEmbeddingFunction
from sklearn.feature_extraction.text import TfidfVectorizer

from src.config import settings
from src.ops.model_registry import record_digest

logger = logging.getLogger(__name__)

OPENAI_COLLECTION = "chain_copilot_sops_openai_v1"
LOCAL_COLLECTION = "chain_copilot_sops_local_v1"


def has_valid_openai_key() -> bool:
    key = settings.openai_api_key.strip()
    return settings.llm_provider != "offline" and bool(key) and not key.startswith("sk-your-") and len(key) >= 20


def parse_sop_file(path: Path) -> list[dict[str, Any]]:
    """Split an SOP markdown file by `## §X.Y ...` sections with citation metadata."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    doc_title = path.stem
    sop_id = path.stem.split("_")[0]
    source = "ChainCopilot Freight Operations Manual (Public Example SOP)"
    version = "3.3.0"
    scope = "General freight & fulfillment operations"
    meta_patterns = {
        "source": re.compile(r"^-\s*\*\*Source\*\*\s*:\s*(.+)$", re.IGNORECASE),
        "version": re.compile(r"^-\s*\*\*Version\*\*\s*:\s*(.+)$", re.IGNORECASE),
        "scope": re.compile(r"^-\s*\*\*Scope\*\*\s*:\s*(.+)$", re.IGNORECASE),
    }

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# "):
            raw_title = stripped[2:].strip()
            m = re.match(r"^(SOP-\d+)\s*:\s*(.+)$", raw_title)
            if m:
                sop_id = m.group(1)
                doc_title = m.group(2).strip()
            else:
                doc_title = raw_title
        elif stripped.startswith("## "):
            break
        else:
            for key, pat in meta_patterns.items():
                mm = pat.match(stripped)
                if mm:
                    val = mm.group(1).strip()
                    if key == "source":
                        source = val
                    elif key == "version":
                        version = val
                    elif key == "scope":
                        scope = val

    section_pattern = re.compile(r"^##\s+(§[\d.]+)\s+(.+)$")
    chunks: list[dict[str, Any]] = []
    cur_section: str | None = None
    cur_section_title: str | None = None
    cur_lines: list[str] = []

    def flush() -> None:
        if cur_section and cur_section_title:
            body = "\n".join(cur_lines).strip()
            if not body:
                return
            sec_slug = cur_section.replace("§", "S")
            citation = f"[{sop_id} {cur_section}]"
            contextual_text = (
                f"{sop_id}: {doc_title}\n"
                f"Section {cur_section} {cur_section_title}\n"
                f"{body}"
            )
            chunks.append(
                {
                    "chunk_id": f"{sop_id}_{sec_slug}",
                    "sop_id": sop_id,
                    "sop_title": doc_title,
                    "section": cur_section,
                    "section_title": cur_section_title,
                    "citation": citation,
                    "source_file": path.name,
                    "source": source,
                    "version": version,
                    "scope": scope,
                    "content": body,
                    "text": contextual_text,
                }
            )

    for line in lines:
        m = section_pattern.match(line.strip())
        if m:
            flush()
            cur_section = m.group(1).strip()
            cur_section_title = m.group(2).strip()
            cur_lines = []
        elif cur_section is not None:
            cur_lines.append(line)
    flush()
    return chunks


def load_all_sop_chunks(sops_dir: Path | None = None) -> list[dict[str, Any]]:
    target = sops_dir or settings.sops_path
    files = sorted(target.glob("SOP-*.md"))
    if not files:
        raise FileNotFoundError(f"No SOP markdown files found in {target}")
    all_chunks: list[dict[str, Any]] = []
    for fp in files:
        all_chunks.extend(parse_sop_file(fp))
    return all_chunks


def _build_tfidf_fallback(chunks: list[dict[str, Any]]) -> None:
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
    matrix = vectorizer.fit_transform([c["text"] for c in chunks])
    joblib.dump(
        {
            "vectorizer": vectorizer,
            "matrix": matrix,
            "chunk_ids": [c["chunk_id"] for c in chunks],
        },
        settings.artifacts_path / "local_tfidf.joblib",
    )
    record_digest(settings.artifacts_path / "local_tfidf.joblib")


def build_index(force_local: bool = False) -> dict[str, Any]:
    chunks = load_all_sop_chunks()
    settings.artifacts_path.mkdir(parents=True, exist_ok=True)
    chunks_path = settings.artifacts_path / "sop_chunks.json"
    chunks_path.write_text(json.dumps(chunks, indent=2, ensure_ascii=False), encoding="utf-8")

    # Always prepare TF-IDF cosine matrix for offline resilience
    _build_tfidf_fallback(chunks)

    use_openai = has_valid_openai_key() and not force_local
    backend = "unknown"
    embedding_mode = "offline_english_onnx"
    collection_name = LOCAL_COLLECTION

    try:
        settings.chroma_path.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(settings.chroma_path))

        if use_openai:
            ef = OpenAIEmbeddingFunction(
                api_key=settings.openai_api_key,
                api_base=settings.openai_base_url,
                model_name=settings.openai_embedding_model,
            )
            collection_name = OPENAI_COLLECTION
            backend = f"openai:{settings.openai_embedding_model}"
            embedding_mode = "online_openai_embedding"
        else:
            ef = DefaultEmbeddingFunction()
            collection_name = LOCAL_COLLECTION
            backend = "chromadb:all-MiniLM-L6-v2"
            embedding_mode = "offline_english_onnx"

        with suppress(Exception):
            client.delete_collection(collection_name)

        collection = client.create_collection(
            name=collection_name,
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"},
        )
        collection.add(
            ids=[c["chunk_id"] for c in chunks],
            documents=[c["text"] for c in chunks],
            metadatas=[
                {
                    "sop_id": c["sop_id"],
                    "sop_title": c["sop_title"],
                    "section": c["section"],
                    "section_title": c["section_title"],
                    "citation": c["citation"],
                    "source_file": c["source_file"],
                    "source": c.get("source", ""),
                    "version": c.get("version", ""),
                    "scope": c.get("scope", ""),
                }
                for c in chunks
            ],
        )
    except Exception:  # noqa: BLE001
        logger.warning("Chroma vector indexing failed; using TF-IDF vector fallback.")
        backend = "sklearn:tfidf-cosine-fallback"
        embedding_mode = "offline_tfidf_fallback"
        collection_name = "local_tfidf"

    meta = {
        "chunks_count": len(chunks),
        "sops_count": len({c["sop_id"] for c in chunks}),
        "embedding_backend": backend,
        "embedding_mode": embedding_mode,
        "collection_name": collection_name,
    }
    (settings.artifacts_path / "rag_index_meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )
    logger.info(
        "Indexed %d sections across %d SOPs using backend=%s (mode=%s).",
        meta["chunks_count"],
        meta["sops_count"],
        backend,
        embedding_mode,
    )
    return meta


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Build ChainCopilot Hybrid RAG index over SOP corpus.")
    parser.add_argument(
        "--force-local",
        action="store_true",
        help="Force local offline English ONNX embeddings even if OPENAI_API_KEY is set.",
    )
    args = parser.parse_args()
    build_index(force_local=args.force_local)


if __name__ == "__main__":
    main()
