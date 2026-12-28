"""ChainCopilot V2.4 — Experiment Provenance, Data Digest & Artifact Loader."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from src.config import ROOT_DIR, settings

EXPERIMENT_VERSION = "v2.4"
SCHEMA_VERSION = "2.4.0"

_CHUNK_BYTES = 1024 * 1024  # 1 MiB
_SPLIT_FILES: tuple[str, ...] = ("train.csv", "val.csv", "test.csv")


def _sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def compute_data_digest(processed_dir: Path | None = None) -> dict[str, Any]:
    """Compute a deterministic SHA-256 digest over ordered processed split CSVs
    (`train.csv`, `val.csv`, `test.csv`) and `data_prep_report.json`
    (`data_source`, `aggregation_stats`, `splits`).

    Handles subsets of split files or absent `data_prep_report.json` gracefully.
    """
    pdir = Path(processed_dir) if processed_dir is not None else settings.processed_path
    files: list[dict[str, Any]] = []
    combined = hashlib.sha256()

    for name in _SPLIT_FILES:
        fpath = pdir / name
        if not fpath.is_file():
            continue
        file_hash, file_bytes = _sha256_file(fpath)
        files.append({"name": name, "sha256": file_hash, "bytes": file_bytes})
        combined.update(f"{name}:{file_hash}:{file_bytes}\n".encode())

    # Check processed_dir first for custom test directories, else fall back to artifacts_path
    # when inspecting the configured processed directory (or when processed_dir is None).
    prep_candidates: list[Path] = []
    if processed_dir is None:
        prep_candidates.append(settings.artifacts_path / "data_prep_report.json")
    else:
        prep_candidates.append(pdir / "data_prep_report.json")
        if pdir.resolve() == settings.processed_path.resolve():
            prep_candidates.append(settings.artifacts_path / "data_prep_report.json")

    prep_path = next((p for p in prep_candidates if p.is_file()), None)
    if prep_path is not None:
        raw_prep = json.loads(prep_path.read_text(encoding="utf-8"))
        canonical_obj = {
            k: raw_prep[k]
            for k in ("data_source", "aggregation_stats", "splits")
            if k in raw_prep
        }
        canonical_bytes = json.dumps(
            canonical_obj, sort_keys=True, separators=(",", ":")
        ).encode()
        prep_hash = hashlib.sha256(canonical_bytes).hexdigest()
        prep_bytes = len(canonical_bytes)
        files.append(
            {
                "name": "data_prep_report.json",
                "sha256": prep_hash,
                "bytes": prep_bytes,
            }
        )
        combined.update(
            f"data_prep_report.json:{prep_hash}:{prep_bytes}\n".encode()
        )

    if not files:
        combined.update(b"empty")

    digest = combined.hexdigest()
    return {
        "algorithm": "sha256",
        "digest": digest,
        "short_digest": digest[:12],
        "files": files,
    }


def infer_artifact_role(
    out_path: Path,
) -> Literal["frozen_docs_audit", "rebuilt_artifacts_dir"]:
    """Determine artifact role from output path (`docs/audit/` vs rebuilt artifacts dir)."""
    docs_audit_dir = (ROOT_DIR / "docs/audit").resolve()
    try:
        out_path.resolve().relative_to(docs_audit_dir)
        return "frozen_docs_audit"
    except ValueError:
        return "rebuilt_artifacts_dir"


def build_experiment_metadata(
    *,
    artifact_role: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"] = "rebuilt_artifacts_dir",
    processed_dir: Path | None = None,
) -> dict[str, Any]:
    """Return canonical V2.4 provenance metadata block."""
    if artifact_role not in ("frozen_docs_audit", "rebuilt_artifacts_dir"):
        raise ValueError(f"Invalid artifact_role: {artifact_role!r}")
    digest_details = compute_data_digest(processed_dir=processed_dir)
    return {
        "experiment_version": EXPERIMENT_VERSION,
        "version": SCHEMA_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "data_digest": digest_details["digest"],
        "data_digest_details": digest_details,
        "load_source": artifact_role,
    }


def load_audit_artifact(
    filename: str,
    source: Literal["auto", "frozen", "rebuilt"] = "auto",
) -> dict[str, Any]:
    """Load an audit JSON artifact with explicit `source` resolution and runtime provenance.

    Rules:
    - `source == "rebuilt"`: load from `settings.artifacts_path / filename` (or `.audit/artifacts`
      fallback when `ARTIFACTS_DIR` is the default `artifacts`); raise `FileNotFoundError` if missing.
    - `source == "frozen"`: load from `ROOT_DIR / "docs/audit" / filename`; raise `FileNotFoundError`
      if missing.
    - `source == "auto"`: if `settings.artifacts_path` is overridden (not default `artifacts`) and
      the rebuilt file exists, load it as `rebuilt_artifacts_dir`; otherwise load the frozen
      `docs/audit` artifact as `frozen_docs_audit`.
    - Injects runtime `load_source` and `resolved_path` into the returned dict without mutating
      files on disk.
    """
    if source not in ("auto", "frozen", "rebuilt"):
        raise ValueError(f"Invalid artifact source: {source!r}")

    rebuilt_path = settings.artifacts_path / filename
    default_audit_rebuilt_path = ROOT_DIR / ".audit" / "artifacts" / filename
    frozen_path = ROOT_DIR / "docs/audit" / filename
    is_default_artifacts_dir = (
        settings.artifacts_path.resolve() == (ROOT_DIR / "artifacts").resolve()
    )

    target: Path
    load_source: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"]

    if source == "rebuilt":
        if rebuilt_path.is_file():
            target = rebuilt_path
        elif is_default_artifacts_dir and default_audit_rebuilt_path.is_file():
            target = default_audit_rebuilt_path
        else:
            raise FileNotFoundError(
                f"Rebuilt audit artifact '{filename}' not found at {rebuilt_path}"
            )
        load_source = "rebuilt_artifacts_dir"
    elif source == "frozen":
        if not frozen_path.is_file():
            raise FileNotFoundError(
                f"Frozen audit artifact '{filename}' not found at {frozen_path}"
            )
        target = frozen_path
        load_source = "frozen_docs_audit"
    else:  # source == "auto"
        if not is_default_artifacts_dir and rebuilt_path.is_file():
            target = rebuilt_path
            load_source = "rebuilt_artifacts_dir"
        elif frozen_path.is_file():
            target = frozen_path
            load_source = "frozen_docs_audit"
        else:
            raise FileNotFoundError(
                f"Audit artifact '{filename}' not found at {frozen_path}"
            )

    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"Expected JSON object in {target}")
    result = dict(payload)
    result["load_source"] = load_source
    result["resolved_path"] = str(target)
    return result
