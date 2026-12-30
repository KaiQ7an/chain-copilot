"""Artifact inventory. Logical releases identify producers, hashes identify bytes."""

import hashlib
import os
from pathlib import Path

from src.config import ROOT_DIR, settings

RISK_MODEL = "xgb_calibrated_bundle.joblib"
# A deployment pin takes precedence over the trusted local build manifest.
# A sidecar detects corruption, not hostile writes to the entire artifact directory.
PINS = {RISK_MODEL: "RISK_MODEL_SHA256", "local_tfidf.joblib": "TFIDF_MODEL_SHA256"}


def record_digest(path: Path) -> None:
    """Called by trusted producers only, never on the read path."""
    path.with_suffix(".joblib.sha256").write_text(
        hashlib.sha256(path.read_bytes()).hexdigest() + "\n"
    )


def matches_manifest(path: Path, digest: str) -> bool:
    expected = os.environ.get(PINS[path.name])
    if not expected:
        try:
            expected = path.with_suffix(".joblib.sha256").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            return False
    return digest == expected.lower()


def verified_bytes(path: Path) -> bytes:
    """Verify and return one immutable snapshot to avoid a second read before load."""
    try:
        data = path.read_bytes()
        if data and matches_manifest(path, hashlib.sha256(data).hexdigest()):
            return data
    except OSError:
        pass
    raise FileNotFoundError("Model integrity check failed")


def inventory(artifacts: Path | None = None, audit: Path | None = None) -> dict:
    artifacts = artifacts or settings.artifacts_path
    audit = audit or ROOT_DIR / "docs/audit"
    entries = [
        (artifacts, "xgb_calibrated_bundle.joblib", "3.0"),
        (artifacts, "local_tfidf.joblib", "3.0"),
        (artifacts, "model_metrics.json", "3.0"),
        (artifacts, "shipping_mode_schedule_map.json", "3.0"),
        (artifacts, "rag_index_meta.json", "3.0"),
        (artifacts, "sop_chunks.json", "3.0"),
        (audit, "cvar_isolation_95a77d0.json", "2.4"),
        (audit, "v31_temporal_audit.json", "3.1"),
        (audit, "v32_online_allocation_study.json", "3.2"),
        (audit, "v32_joint_ablation.json", "3.2"),
        (audit, "v33_multilingual_rag_eval.json", "3.3"),
    ]
    items = {}
    for directory, name, version in entries:
        path = directory / name
        digest = None
        exists = False
        try:
            exists = path.is_file()
            if exists and path.stat().st_size:
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            pass
        items[name] = {
            "version": version,
            "exists": exists,
            "sha256": digest,
            "degraded": digest is None or (name in PINS and not matches_manifest(path, digest)),
        }
    degraded = any(item["degraded"] for item in items.values())
    return {"status": "degraded" if degraded else "ok", "items": items}
