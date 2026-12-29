"""V3.1 experiment provenance, with nullable gap for non-optimization policies."""

import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


def dataset_digest(paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        with path.open("rb") as source:
            digest.update(hashlib.file_digest(source, "sha256").digest())
    return digest.hexdigest()


def git_commit():
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True
    ).strip()


@dataclass(frozen=True)
class Experiment:
    experiment_id: str
    git_commit: str
    dataset_digest: str
    train_period: list[str]
    validation_period: list[str]
    test_period: list[str]
    random_seed: int
    solver_version: str
    solver_status: dict[str, int]
    runtime_ms: float
    objective_value: float
    optimality_gap: float | None
    business_assumptions: dict


def save_registry(path: Path, experiments: list[Experiment], evidence: dict):
    ids = {e.experiment_id for e in experiments}
    if len(ids) != len(experiments):
        raise ValueError("Duplicate experiment_id")
    payload = {**evidence, "experiments": [asdict(e) for e in experiments]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=False) + "\n"
    )
