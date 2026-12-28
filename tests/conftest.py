"""Never inherit a developer's live provider credentials during test collection."""

import os

os.environ.update(OPENAI_API_KEY="", LLM_PROVIDER="offline", ANONYMIZED_TELEMETRY="False")
