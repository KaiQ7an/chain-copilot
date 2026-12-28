# ChainCopilot V2.4 | Freight decision review

The freight stress panel now defaults to the separate [isolated historical CVaR reanalysis](docs/audit/cvar_isolation_95a77d0.md), served by `/api/cvar-isolation/summary?source=frozen`. Train-only booking, validation selection and locked test evaluation preserve the original audit protocol. All three alpha candidates booked the same capacity; no extra risk-weight benefit was found. The locked policy loses to the heuristic on cancellation costs and remains loss-making under demand surge. Follow-up audits on the same `95a77d0` baseline add a [seven-policy ablation A–G](docs/audit/policy_ablation_95a77d0.md) (with [deterministic replay](docs/audit/replay_ablation_95a77d0.json)), a [risk-weight plateau diagnostic](docs/audit/cvar_weight_diagnostic_95a77d0.md), and a [six-factor sensitivity audit](docs/audit/sensitivity_95a77d0.md); see the [V2.5.0 release notes](docs/releases/v2.5.0.md) and [`05782e8` release QA record](docs/audit/release_qa_05782e8.md). This is public DataCo historical reanalysis with sample costs, not new external validation or enterprise profit evidence.

The panel explicitly switches between isolated results and historical test-informed simulation. `/api/cvar-stress/summary` and the default `/api/cvar-stress/simulate` remain backward compatible and return `audit_mode=legacy_simulation`. Custom requests with `mode=isolated` book from train and evaluate a fixed 37-day exploratory slice; they do not replace the frozen 147-day result or validation-selected alpha. The UI exposes frozen/rebuilt/auto source and resolved provenance, reports missing sources and request errors, and never substitutes historical simulation for a failed isolated request. See [integration verification and limitations](docs/audit/api_isolation_integration.md).

A local decision-support study asking how a freight coordinator can protect capacity for later shifts, choose exception remedies and inspect tail-cost exposure before approving a proposal. It uses public DataCo order histories with illustrative freight constraints, prices and Tianjin–Europe LCL parameters. This is an independent portfolio project. No DSV data, carrier connection, approved dispatch or realized savings are represented.

The key V2.4 result is a tradeoff, not a savings claim: the validation-selected expanding-window forecast and $2,500 shortage penalty complete 133/147 replay days, but Exact-PMF costs $1,954.78 more than Static p90 on the 129 common comparison days. Its 128-scenario SAA counterpart appears on the Pareto frontier in 0/30 seeds. The previously inspected test period is a historical walk-forward evaluation, not an untouched final holdout. See the frozen [validation audit](docs/audit/validation.json), especially `validation_selected_results` and `exploratory_test_results`.

## V2.4 decision workflow and evidence

```mermaid
flowchart TD
  A[Public DataCo order history] --> B[Chronological train and validation splits]
  B --> C[Select forecast and shortage penalty on validation]
  C --> D[Current shift arrivals and remaining capacity]
  D --> E[Exact-PMF or sampled SAA CP-SAT]
  E --> F{Feasible allocation?}
  F -->|Yes| G[Check costs, original promises and capacity ledger]
  F -->|No| H[Compare six illustrative remediation actions]
  H --> I[Inspect approval limits and CVaR95 stress scenarios]
  I --> J[Human review of rates, capacity and authority]
  G --> J
  J --> K[Proposal only: reconcile before operational use]
```

| Evidence | What it establishes | Boundary |
| --- | --- | --- |
| [Validation](docs/audit/validation.json) | Validation selection, Exact-PMF equivalence and 30-seed convergence | The $600 penalty and rolling-90-day forecast are exploratory, not validation-selected |
| [Stochastic replay](docs/audit/stochastic.json) | 147 test days, 129 common paired days, explicit infeasibility and demand calibration | Monetary objectives use [illustrative policy rates](docs/example-policy.json) |
| [Remediation](docs/audit/remediation.json) | Actions A–F, capacity pools, extra costs and approval routing | CBM, weights, buying/selling rates and approval thresholds are simulated business parameters |
| [CVaR95 stress (legacy)](docs/audit/cvar_stress.json) | Archived 64-scenario buffer simulation across five stress regimes over 147 replay days | Historical test-informed simulation (test orders informed booking); retained for compatibility, not isolated validation |
| [Isolated CVaR95](docs/audit/cvar_isolation_95a77d0.md) | Train-only booking, nominal validation selection (α=0, 24 standby) and locked 147-day test evaluation | Identical bookings across α ∈ {0, 0.5, 0.85}; loses to heuristic under cancellation and stays loss-making under surge |
| [Policy ablation A–G](docs/audit/policy_ablation_95a77d0.md) | Seven booking/recourse policies across five scenarios (5,145 policy-days) + [deterministic replay](docs/audit/replay_ablation_95a77d0.json) | E/F/G produce identical daily outcomes; D→E bundles mean forecast with paid capacity; same-day batch hindsight |
| [Risk-weight diagnostic](docs/audit/cvar_weight_diagnostic_95a77d0.md) | Explains the `(24, 0, 0, 0, 0)` corner plateau via duals, LP relaxation and four training counterfactuals | Confirms risk weights are active; counterfactuals diagnose the training model only and do not alter locked bookings |
| [Six-factor sensitivity](docs/audit/sensitivity_95a77d0.md) | 18 factor-level settings × five scenarios (locked vs reoptimized) with observed sign-reversal brackets | One-factor grid on illustrative tariffs; risk-score bias is a scoring proxy, not calibrated forecast error |

Exact-PMF at the exploratory $600 penalty is $199.76 below Static p90 on common days, but its 95% seven-calendar-day block-bootstrap interval spans zero (-$1,155.99 to +$342.33); it does not establish a reliable cost advantage. The audits record experiment version, schema version, data digest and load source. Keep frozen `docs/audit` evidence separate from rebuilt artifacts; product version 2.4.0 does not rename historical experiments or independent schemas.

[Technical report](docs/Technical-Report.md) · [V2.5.0 release notes](docs/releases/v2.5.0.md) · [Release QA](docs/audit/release_qa_05782e8.md) · [Experiment summary](docs/audit/summary.json) · [Daily ledger](docs/audit/rolling.json) · [Risk diagnostics](docs/audit/risk.json) · [Propensity audit](docs/audit/causal_ipw_report.json) · [Verification](docs/Verification.md)

For both documents, Δ means policy loss minus comparator loss in USD on 129 common days: positive means more modeled cost. The primary method preserves seven natural calendar days within the 147-day span and its 18 excluded-date gaps. Validation-selected Exact-PMF minus Static p90 is +$1,954.78 (95% CI +$878.25 to +$2,857.24); versus Wave CP-SAT it is +$2,889.66 (+$1,149.34 to +$4,779.22). The older gap-collapsed seven-observation `naive_index_slice` intervals are +$932.67 to +$2,869.54 for selected Exact-PMF minus Static p90 and -$1,073.31 to +$341.48 for exploratory $600 Exact-PMF minus Static p90. These remain sensitivity comparisons in `block_bootstrap_sensitivity.contrasts`, not the primary calendar intervals. The frozen CVaR numbers are simulated stress-replay results; they establish neither independent out-of-sample validation nor actual DSV benefits.

## Earlier batch study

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

For V2.4/V2.5, open the stochastic validation and remediation/stress panels and check each artifact's load source. To inspect the committed evidence without a rebuild, request `/api/validation/summary?source=frozen`, `/api/stochastic/summary?source=frozen`, `/api/remediation/summary?source=frozen`, `/api/cvar-isolation/summary?source=frozen` (default isolated view) and `/api/cvar-stress/summary?source=frozen` (archived legacy simulation); these are study results, not live booking recommendations.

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

The rebuild also runs `python -m eval.stochastic`, `python -m eval.validation`, `python -m eval.remediation` and `python -m eval.cvar_stress`. With the same isolated environment and prepared data active, these commands can regenerate the four V2.4 audits individually in `$ARTIFACTS_DIR`. Validation defaults to 30 seeds; stress optimization defaults to 64 scenarios and seed 2026. Compare data digests and parameters before comparing numbers, and retain the distinction between validation-selected and exploratory outputs.

## Limits of the decision study

DataCo lacks actual customer receipt dates: shipping-duration overruns and cancellations are proxies for service failure. Historical mode associations and SHAP explanations do not identify causal benefits from a shipping upgrade. The four service tiers are proxies, not verified ocean lanes. Remediation volumes, weights, transit effects, prices and approval rules are illustrative; CVaR results depend on the scenario distribution and assumed protection of pre-booked capacity. Infeasible days and excluded common-day comparisons must remain visible. A coordinator must verify quotes, cutoffs, space, original SLA and approval authority before any operational action. No audit demonstrates actual DSV savings, production readiness or realized remediation performance.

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
