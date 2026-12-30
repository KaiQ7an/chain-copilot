"""Public view of local reports. Never expose the path used by the loader."""

import json
import re
from functools import lru_cache

from src.config import ROOT_DIR

_PRIVATE = re.compile(
    r"(?:^|[\s=:'\"(])(?:/[^\s]|~[/\\]|[a-z]:[/\\])|\\\\|@|"
    r"token|password|passwd|credential|secret|api[_ -]?key|bearer\s|traceback|\bsk-[\w-]+",
    re.IGNORECASE,
)
_GENERATED = re.compile(r"[a-f0-9]{64}|\d{4}-\d{2}-\d{2}(?:T[0-9:.+Z-]+)?|ORD-\d+")


def public_metadata(value):
    if isinstance(value, dict):
        return {k: public_metadata(v) for k, v in value.items() if not _PRIVATE.search(k)}
    if isinstance(value, list):
        return [public_metadata(v) for v in value]
    if isinstance(value, str) and _PRIVATE.search(value):
        return "[redacted]"
    return value


@lru_cache(maxsize=8)
def _vocabulary(filename):
    """Use checked-in public reports as the schema and vocabulary for rebuilt reports."""
    words = {"frozen_docs_audit", "rebuilt_artifacts_dir", "load_source"}

    def collect(value):
        if isinstance(value, dict):
            words.update(value)
            for v in value.values():
                collect(v)
        elif isinstance(value, list):
            for v in value:
                collect(v)
        elif isinstance(value, str):
            words.add(value)

    path = ROOT_DIR / "docs/audit" / filename
    collect(json.loads(path.read_text(encoding="utf-8")))
    return {word for word in words if not _PRIVATE.search(word)}


def public_audit(filename, report):
    words = _vocabulary(filename)

    def allowed(word):
        return word in words or _GENERATED.fullmatch(word)

    def project(value):
        if isinstance(value, dict):
            return {k: project(v) for k, v in value.items() if allowed(k)}
        if isinstance(value, list):
            return [project(v) for v in value]
        if isinstance(value, str) and not allowed(value):
            return "[redacted]"
        return value

    return {**project(report), "resolved_path": filename}
