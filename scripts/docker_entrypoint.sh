#!/usr/bin/env bash
set -euo pipefail

# Seed mounted named volumes on first boot from pre-baked image artifacts
# without re-running raw CSV preparation inside the runtime container.
mkdir -p /app/data/db /app/artifacts/chroma_db

if [ ! -f /app/data/db/chain_copilot.db ] && [ -f /app/seed/chain_copilot.db ]; then
  echo "[entrypoint] Seeding SQLite database into /app/data/db/chain_copilot.db"
  cp /app/seed/chain_copilot.db /app/data/db/chain_copilot.db
fi

if [ -z "$(ls -A /app/artifacts/chroma_db 2>/dev/null)" ] && [ -d /app/seed/chroma_db ]; then
  echo "[entrypoint] Seeding ChromaDB index into /app/artifacts/chroma_db"
  cp -a /app/seed/chroma_db/. /app/artifacts/chroma_db/
fi

exec uv run --no-sync uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --no-access-log
