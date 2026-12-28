#!/bin/bash
set -eu
source scripts/audit-env.sh
mkdir "$AUDIT_ROOT" || { echo 'Choose a new AUDIT_ROOT to preserve previous runs'; exit 1; }
python -m src.data.prepare_dataco --strict-real
python -m src.ml.train
python -m eval.decision_audit
python -m src.rag.index --force-local
python -m eval.eval_rag
python -m eval.dispatch
python -m eval.stochastic
python -m eval.validation
python -m eval.remediation
python -m eval.cvar_stress
