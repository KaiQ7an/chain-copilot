# Source from repository root. Keep all generated models, splits and SQLite isolated.
export LLM_PROVIDER=offline OPENAI_API_KEY= ANONYMIZED_TELEMETRY=False
export AUDIT_ROOT="${AUDIT_ROOT:-$PWD/.audit}"
export PROCESSED_DIR="$AUDIT_ROOT/processed" ARTIFACTS_DIR="$AUDIT_ROOT/artifacts"
export SQLITE_DB_PATH="$AUDIT_ROOT/demo.db" CHROMA_DIR="$AUDIT_ROOT/chroma"
