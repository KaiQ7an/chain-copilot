# ChainCopilot V2.2 | Freight decision review

A local decision-support study using public DataCo order histories and illustrative freight constraints. Compare a joint CP-SAT plan with greedy allocation, inspect the evidence behind an upgrade and flag a dispatch that cannot fit. This is an independent portfolio project. No DSV data, carrier connection, approved dispatch or realized savings are represented.

[Technical report](docs/Technical-Report.md) · [Experiment summary](docs/audit/summary.json) · [Daily ledger](docs/audit/rolling.json) · [Risk diagnostics](docs/audit/risk.json) · [Propensity audit](docs/audit/causal_ipw_report.json) · [Verification](docs/Verification.md)

## Main result

The [original top 30](docs/audit/legacy.json) and [replay](docs/audit/replay.json) tie at all three penalties. At the middle setting, both plans improve the modeled keep-all objective by USD 25.11, with six different decisions. At USD 250 per day the [public replay](docs/audit/summary.json) has 7 CP wins, 126 ties and 14 infeasible days. Total modeled loss differs by USD 124.16 on feasible days. CP spends more and has slightly higher mean predicted risk. Scores are highly sensitive to the order clock and changing service promises.

## Shift replay with a fixed deadline

Open **Shift planning** above the original batch optimizer. Choose 2017-10-24 and click **Replay shifts**. Compare Wave CP-SAT with Reserve CP-SAT. Expand each shift to see the original promise days, score, fee and training sample count. Try 2018-01-28 for a case where reserves still fail. The historical order table and original optimizer are separate. This experiment uses a shipping-duration proxy, not observed customer receipt.

[Study and limitations](docs/Technical-Report.md#follow-up-study--can-a-coordinator-protect-later-shifts) · [Daily evidence](docs/audit/dispatch.json) · [Policy schema and engine](src/reasoning/dispatch.py)

```mermaid
flowchart LR
    Train[Training orders with seven-day gap] --> Rates[Failure rates by original promise]
    Train --> Hold[Remaining demand quantiles]
    Arrivals[Current shift only] --> Options[Eligible quotes at shift close]
    Rates --> Options
    Hold --> Slots[Available capacity]
    Slots --> Solve[CP-SAT or greedy]
    Options --> Solve
    Solve --> Check[Reconcile fees and capacity]
    Check -->|Commit| Ledger[Remaining budget and slots]
    Ledger -->|Next shift| Slots
    Check -->|Failure| Review[Manual review]
```

With the isolated environment active, run `python -m eval.dispatch` to regenerate `$ARTIFACTS_DIR/dispatch.json`. The local demo uses [example values](docs/example-policy.json). For an authorized, aggregated scenario copy that JSON to `.audit/rates.json`, set source to `local_unverified`, and run `python -m eval.dispatch --policy .audit/rates.json`. Only include USD cent prices, order slots, cutoff hours on the recorded clock, market counts, budget cents and penalty basis points. Keep names, IDs, shipment details and credentials out. The CLI checks shape, units, ranges and increasing tier prices. It cannot verify quote validity or map real lanes to the four proxy tiers. Local runs write to a separate ignored dispatch_local.json and never update the public example. No external quote is required.

## Local demo

Use Python 3.11 and the committed uv and npm locks. From an existing prepared checkout, run the backend and frontend in separate terminals at the repository root. The environment file selects isolated artifacts and disables online providers, even when a developer has a local key.

```bash
source .venv/bin/activate
source scripts/audit-env.sh
uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --strictPort
```

Open [the local dashboard](http://127.0.0.1:5173). Verify [health](http://127.0.0.1:8000/api/health) reports offline mode. Stop each process with Ctrl+C.

1. Scroll to the batch optimizer. Keep the defaults and expand **Review all decisions and eligible quotes**. Follow one highlighted disagreement. Check the unseen-category and endpoint warnings.
2. Select **2017-09-11** to pool the full day. Compare ORD-67443 and ORD-67409 against the [worked example](docs/audit/example.json). The day selector overrides sample size. The order table above remains the operational sample.
3. Select **2017-09-26**. Existing Same Day bookings exceed the eight slots. Increase that capacity to 17 and solve again to explore the constraint. Restore the default before comparing to the published runs.
4. Confirm the carrier quote, space, local cutoff, original SLA and approval authority manually. CSV and Markdown exports are proposals. Only use authorized, non-sensitive inputs. The SOP library is illustrative and independent of scoring.

## Reproduce from scratch

Use an authorized local copy at `data/raw/DataCoSupplyChainDataset.csv`. Match the SHA-256 in [risk.json](docs/audit/risk.json). No data download or synthetic fallback occurs in the strict rebuild. A fresh environment needs dependencies and a local Chroma all-MiniLM-L6-v2 cache for fully offline vector retrieval. Chroma may fetch public weights on first use if absent. No service key is needed.

```bash
# Only when setting up a fresh checkout
uv sync --frozen --python 3.11
(cd frontend && npm ci)
source .venv/bin/activate
# Default output is .audit. For another run use a new path.
export AUDIT_ROOT="$PWD/.audit/run-$(date +%Y%m%d-%H%M%S)"
mkdir -p .audit
bash scripts/rebuild-audit.sh
source scripts/audit-env.sh
pytest -q
ruff check src eval tests
(cd frontend && npm run build)
```

Use the same AUDIT_ROOT in the backend shell to serve that run. The script refuses to replace an existing run. It rebuilds the SQLite sample, train-only schedule, models, sensitivity sweep, time-gap and hour ablations, IPW/AIPW, paired experiments, local index and retrieval evaluation. Inspect `$ARTIFACTS_DIR` for JSON. Re-run only the decision study with `python -m eval.decision_audit` inside a disposable audit run. This refreshes its generated reports. The frozen evidence in `docs/audit` and original `artifacts` stay separate. Model versions and seeds are fixed in [uv.lock](uv.lock), [training](src/ml/train.py) and [experiment code](eval/decision_audit.py). Wall times and tied identities may vary.

## Architecture

```mermaid
flowchart LR
  A[Public DataCo] --> B[Group by order and split by time]
  B --> C[Train XGBoost]
  C --> D[Validation isotonic calibration]
  B --> E[(SQLite operational sample)]
  B --> F[Held-out day replay]
  E --> G[FastAPI]
  F --> G
  D --> H[Mode and schedule rescoring]
  G --> H
  H --> I[Eligible options and cent losses]
  I --> J[CP-SAT]
  I --> K[Greedy]
  J --> L[Feasibility and objective checks]
  K --> L
  L --> M[React booking review]
  C --> N[Raw SHAP attribution]
  N --> M
  D --> O[Calibration and propensity diagnostics]
  O --> M
  P[Example SOPs] --> Q[Local BM25 and Chroma]
  Q --> R[Offline copilot]
  L --> R
  R --> M
```

## Existing engineering references

The original [model metrics](artifacts/model_metrics.json), [optimizer sensitivity](artifacts/optimizer_sensitivity.json) and [historical causal diagnostics](artifacts/causal_ipw_report.json) remain available. The expanded audit covers categorical balance as well as numeric inputs. The [offline retrieval check](docs/audit/rag_eval_report.json) uses [self-authored cases](eval/rag_eval_50.json). Chinese retrieval remains weak. The [historical online report](artifacts/rag_eval_online.json) is outside the local replay. Docker and [deployment notes](docs/aws-deployment.md) are separate from the offline workflow.
