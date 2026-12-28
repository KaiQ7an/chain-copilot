# Local verification record

Baseline main at `c7b15b1`, README V2.2, FastAPI 2.2.0, package metadata 0.1.0, Python 3.11.18, Apple Silicon. The original tracked change to `artifacts/rag_eval_offline.json` was left in place. New builds and the separate reproduction used ignored paths under `.audit`.

| Check | Result and scope |
|---|---|
| Baseline `pytest -q` | 18 passed, 10 warnings. Initial run inherited the configured online embedding client. Chroma initialized it during retrieval tests. External requests and billing cannot be confirmed from the log. Subsequent tests force offline providers before collection. |
| Legacy replay | Exact equality on all original scenario fields before edits. [Snapshot](audit/legacy.json) includes contemporaneous decisions. [New replay](audit/replay.json) retains aggregate results. Identities among ties are solver dependent. |
| Strict rebuild | `bash scripts/rebuild-audit.sh` completed with an independent output directory. The later constant-hour diagnostic and worked example were run via `python -m eval.decision_audit`. The [daily ledger](audit/rolling.json) records all 588 scenarios. |
| Internal failures resolved | A direct comparison to a floating solver objective failed on 459812.99999999994 versus 459813 cents. The check now compares rounded integers. Sparse logistic preprocessing removed dense matrix warnings on this host. The final test run emitted no warnings. |
| `pytest -q` | 29 passed, 0 failed, 0 skipped in 3.10 s with real inputs. Includes the original tests and [review cases](../tests/test_decision_review.py) covering a small exhaustive oracle, historical options, mandatory transfers, cutoff, budget, sub-dollar inputs, failed greedy, unknown status, invalid uploads, label invariance and daily replay. |
| `ruff check src eval tests` and `git diff --check` | Passed. |
| `cd frontend && npm run build` | Passed TypeScript and Vite. JS chunk 870.06 kB before gzip, above Vite's 500 kB advisory threshold. |
| `node scripts/demo-check.cjs` | Passed with local Playwright and installed Chrome. Browser requests limited to loopback. Verified default USD 25.11 vs keep, 30 expandable rows, 61-order September 11 replay with USD 47.86 difference, September 26 infeasibility and return to zero gain. Separate API check with 17 Same Day slots restored feasibility. |
| Offline SOP | [Self-authored 50-query run](audit/rag_eval_report.json) completed with cached local ONNX. No new online benchmark was requested. |

The browser check requires Playwright resolvable by Node and Chrome installed. From the repository root, with both servers running, use `NODE_PATH=/path/to/node_modules node scripts/demo-check.cjs` for an external Playwright installation. Python and Node dependencies in the existing checkout were reused. Clean installation without network access, Docker, remote CI, other browsers, production carrier integration, paid-service validation and field outcomes were not tested.

To check the historical implementation separately, run `compute_penalty_sensitivity()` from `src.reasoning.optimizer` in an isolated checkout of the baseline with the same data and model. Compare only the scenarios array to [the original](../artifacts/optimizer_sensitivity.json). The [current audit](../eval/decision_audit.py) checks the archived fields before running the day study.

## Shift replay follow-up

Two runs of `python -m eval.dispatch` on independently rebuilt inputs matched across all [daily records](audit/dispatch.json) after removing timings. Final `pytest -q` passed 41 tests in 3.43 seconds. One initial test incorrectly assumed different zero-day and one-day rates in the morning. The test now checks the afternoon stratum with a later eligible cutoff where the rates differ. [Regression coverage](../tests/test_dispatch.py) includes prefix invariance, carry-forward, budget zero, invalid inputs, failed shifts and fixed promises.

Ruff and frontend build passed. Vite's chunk warning remains (875.06 kB before gzip). The Chrome test also checks that the October 24 replay stops on unreserved CP, completes with reserves and exposes the per-order SLA. No commercial rate sheet or customer data was tested. The combined rebuild script now ends with the separately verified dispatch command.


## Round 3: Probabilistic Demand, Monte Carlo & Two-Stage SAA Pareto Follow-up

Added `src/reasoning/stochastic.py`, `eval/stochastic.py`, `docs/audit/stochastic.json`, FastAPI endpoints `/api/stochastic/summary` and `/api/stochastic/{day}`, frontend panel `frontend/src/components/StochasticPanel.tsx`, and test suite `tests/test_stochastic.py`. No new packages or dependencies were installed.

| Check | Result and scope |
|---|---|
| `python -m eval.stochastic` | Completed 147 interior test days (9,766 orders, 129 common paired days) + 3-seed stability check in 15 s; wrote `docs/audit/stochastic.json`. Confirmed `saa_lambda_0` equals `wave_cp` to the exact cent (`$267,357.22`), and `SAA (λ=$50, $150, $300, $600)` strictly Pareto-dominate all static quantile reserves (`p75`–`p99`) and `Wave Greedy`. |
| `pytest -q` | **47 passed, 0 failed, 0 skipped, 0 warnings** in 3.96 s (all 41 existing tests + 6 new suites in `tests/test_stochastic.py` covering NegBin/Poisson PMF, CRPS/Pinball, Pareto dominance, strict training cutoff, MC seed reproducibility, prefix no-hindsight invariance, `λ=0` equivalence, budget=0, infeasible day `2017-09-26`, `2018-01-28` SAA recovery, and API 200/422 contracts). |
| `ruff check` | Passed (`All checks passed!`) on `src/reasoning/stochastic.py`, `eval/stochastic.py`, `tests/test_stochastic.py`, `src/api/main.py`. |
| `cd frontend && npm run build` | Passed TypeScript and Vite (`dist/assets/index-CXbgRPR1.js` 902.30 kB before gzip; advisory chunk-size warning noted). |
| Live Browser E2E (`http://127.0.0.1:5173/`) | Verified both `Shift planning` (`2017-10-24`) and `Probabilistic Demand & Two-Stage SAA Pareto` (`2018-01-28` replay, Pareto scatter chart, calibration metrics, PMF chart) with zero console/page errors. |


## V2.3 Stochastic Decision Validation Follow-up

Implemented `src/reasoning/validation.py`, `eval/validation.py`, `docs/audit/validation.json`, `/api/validation/summary`, `frontend/src/components/ValidationPanel.tsx`, and `tests/test_validation.py`, plus five engineering fixes (distinct CP-SAT `UNKNOWN`/`MODEL_INVALID` statuses, unified default `λ = $600.0`, `docs/audit/` overwrite guard + `rebuild-audit.sh` integration, dominated SAA points rendered on the Pareto scatter chart, and high-contrast tooltips). Zero new dependencies installed.

| Check | Result and scope |
|---|---|
| `python -m eval.validation --out docs/audit/validation.json` | Completed in 2 m 45 s: 7 walk-forward forecasters on val & test, KS/Mann-Whitney/PSI drift + 30-day rolling alerts, Exact-PMF analytical reference, 30-seed × 6-scenario (`S=16..512`) SAA convergence, 30-seed Pareto appearance frequencies, and 7-day moving-block bootstrap CIs. |
| `pytest -q` | **53 passed, 0 failed, 0 skipped, 0 warnings** in 3.86 s (47 prior tests + 6 new suites in `tests/test_validation.py` verifying `UNKNOWN`/`MODEL_INVALID` status handling, Exact-PMF vs explicit SAA equivalence, walk-forward zero-leakage causality across all 7 models, PSI/expected-shortage/block-bootstrap math, Exact-PMF prefix invariance, and API/default consistency). |
| `ruff check` | Passed (`All checks passed!`) across all new & modified Python modules. |
| `cd frontend && npm run build` | Passed TypeScript and Vite (`0 errors`, 1.22 s). |


## V2.4 P0 + P1 + P2 Full Verification Record

Completed V2.4 across P0 (`src/reasoning/provenance.py`, `src/reasoning/validation.py`, `eval/{validation,stochastic}.py`), P1 (`src/reasoning/remediation.py`, `eval/remediation.py`, `docs/audit/remediation.json`), P2 (`src/reasoning/cvar_stress.py`, `eval/cvar_stress.py`, `docs/audit/cvar_stress.json`), FastAPI (`/api/remediation/*`, `/api/cvar-stress/*`, `?source=auto|frozen|rebuilt`), React UI (`ValidationPanel.tsx`, `RemediationStressPanel.tsx`), and `docs/Technical-Report.md`. Zero new packages installed.

| Check | Result and scope |
|---|---|
| `pytest -q` | **68 passed, 0 failed, 0 skipped, 0 warnings** (including `test_validation.py`, `test_remediation.py`, `test_cvar_stress.py`, and all prior 47 tests). |
| `ruff check src/ eval/ tests/` | **All checks passed!** |
| `cd frontend && npm run build` | Passed TypeScript and Vite (`0 errors`). |
| Live Browser E2E (`http://127.0.0.1:5173/`) | Verified V2.4 provenance badges, validation-selected vs exploratory disclosure, Exact-PMF equivalence & Jaccard columns, P1 6-action bar chart, and P2 CVaR95 stress matrix + interactive custom stress simulation with zero console/network errors. |
