# When does joint freight allocation help?

**Freight stress results.** The UI opens the frozen [isolated DataCo replay](audit/cvar_isolation_95a77d0.md) covering 147 days and 9,766 nominal orders. Validation selected alpha 0. All three weights bought the same capacity. Cancellation cost more than the heuristic and surge margin stayed negative. The historical simulation remains available separately.

The default `/api/cvar-isolation/summary` reads the frozen isolated artifact. Its frozen, rebuilt and auto controls expose the source. Missing isolated data never silently load the older simulation. The legacy `/api/cvar-stress/summary` and the default mode of `/api/cvar-stress/simulate` retain historical compatibility. Explicit isolated custom runs book the requested alpha on training scenarios and sample every fourth test day (37 days) with the full shock map. These exploratory runs leave the 147-day matrix and selected alpha unchanged.

[Browser verification](audit/api_isolation_integration.md) matched all 210 displayed numbers (six policy rows × seven metrics × five scenarios) to the isolated API within 0.005 displayed units. This checks display fidelity only. Screenshots show the [isolated view](audit/cvar-isolated.png), [isolated custom run](audit/cvar-isolated-custom.png), [legacy warning](audit/cvar-legacy.png) and [legacy custom run](audit/cvar-legacy-custom.png).

**Kaiqian Xue · ChainCopilot V2.4 · Retrospective decision study**

A freight coordinator has a limited number of priority slots. Should the team rank upgrades by benefit per dollar or solve the whole allocation? On the public DataCo replay, joint optimization lowered modeled loss on **7 of 133 comparable days** at a daily USD 250 limit. The other 126 tied. Greedy was much faster. The evidence supports a review tool for constrained cases. It cannot establish customer outcomes or financial returns. [Paired results](audit/summary.json)

## Decision design

The [architecture](../README.md#architecture) separates prediction, optimization, manual review and SOP retrieval. This personal project draws on freight-forwarding workflows. All commercial inputs are illustrative. No DSV records, rates, deployment or realized savings are claimed.

Each order keeps its current tier or moves up. Its contribution in cents is `round(100 × (incremental fee + p × round(sales × penalty rate, 2)))`. The scorer returns four-decimal probabilities. The [catalog and daily ledger](audit/rolling.json) give tier prices of USD 0/14/28/52 in Standard/Second/First/Same Day order, with 60/35/35/8 slots. Keep costs zero and consumes capacity. Upgrades use the price difference, the shared budget and one of three upgrade slots per market. Eligibility uses recorded order hour at or before the target cutoff hour, including the whole hour. There is no time-zone conversion. One slot represents one order, independent of weight and volume.

[CP-SAT and greedy](../src/reasoning/optimizer.py) share the scored option matrix. Greedy ranks positive net reductions per fee, breaking ties by net reduction and input order. It can miss a mandatory loss-increasing move. A failed heuristic does not prove infeasibility. Only verified feasible greedy plans and proven CP optima enter paired gains. The replay independently recomputes spending, loss, capacity, cutoff and direction. Solver timing includes model construction and search, greedy timing includes ranking and selection. Both exclude shared prediction, validation and HTTP. The solver uses one worker, seed 42 and a five-second limit. Timings are single-run observations on Apple Silicon.

## Why the original three gains were zero

[Archived decisions](audit/legacy.json) · [Current replay with bounds and options](audit/replay.json) · [Original summary](../artifacts/optimizer_sensitivity.json)

| Penalty / sales | Keep loss | CP loss | Greedy loss | Spend each | CP vs greedy | Different choices |
|---|---:|---:|---:|---:|---:|---:|
| 5% | 323.70 | 323.70 | 323.70 | 0 | 0 | 0 |
| 15% | 971.10 | 945.99 | 945.99 | 72 | 0 | 6 |
| 30% | 1,942.50 | 1,820.25 | 1,820.25 | 72 | 0 | 6 |

All three solves were optimal. From the latest 500 test bookings the highest-risk 30 contained 28 First and two Same Day, all in Pacific Asia. Eight First orders missed cutoff. Six more had no modeled reduction. The remaining 14 had identical price differences of USD 24 and identical reductions within each scenario. At 5% the fee exceeds the penalty. At 15% or 30% the market limit of three binds before the six free Same Day slots or the USD 250 budget. Any three of those 14 attain the same objective. The identities can change with tie-breaking. No general equivalence follows. This cohort spans multiple dates and is treated as one hypothetical dispatch.

## Multi-batch results

[Daily records](audit/rolling.json) · [Summary](audit/summary.json) · [Experiment code](../eval/decision_audit.py)

We discarded the two boundary dates and pooled three eight-hour waves per day across 147 dates and 9,766 test orders. Both algorithms see the entire day in advance. This is a retrospective planning benchmark with hindsight, unsuitable for measuring live dispatch performance. The penalty stayed at 15%. Both budgets come from existing demo presets. Each row below has 133 paired days and 14 infeasible days. The public cases failed when existing Same Day demand exceeded eight slots with no higher tier. The synthetic stress set resamples within each date, draws sales from lognormal(log 450, 0.8) and independently assigns one of three markets with seed 42. These combinations may be unrealistic. Budgets reuse orders and must not be added together.

| Input / daily USD | CP wins | Days with different choices | Spend CP / greedy | Loss CP / greedy | Difference USD | Mean risk % CP / greedy | Median ms CP / greedy |
|---|---:|---:|---:|---:|---:|---:|---:|
| Public 110 | 6 | 45 | 6,976 / 6,892 | 250,362.74 / 250,481.71 | 118.97 | 51.51 / 51.49 | 1.892 / 0.021 |
| Public 250 | 7 | 45 | 7,118 / 7,020 | 250,115.53 / 250,239.69 | 124.16 | 51.49 / 51.47 | 1.885 / 0.021 |
| Synthetic 110 | 22 | 22 | 12,234 / 11,936 | 399,303.41 / 399,830.32 | 526.91 | 51.14 / 51.07 | 2.244 / 0.023 |
| Synthetic 250 | 34 | 34 | 23,196 / 22,458 | 383,501.00 / 384,155.41 | 654.41 | 49.11 / 48.97 | 2.333 / 0.023 |

The objective weights orders by financial exposure. The average predicted late rate is slightly higher under CP in all four comparisons. A service-level policy would need a separate risk constraint.

**Inspect [11 September 2017](audit/example.json).** With three European upgrade slots, greedy favors ORD-67409, yielding USD 88.50 of modeled net reduction for USD 24. CP uses that slot on ORD-67443, yielding USD 136.36 for USD 38. The first ratio is higher, the second absolute reduction is larger. The other assignments match. The modeled difference is USD 47.86. Both choices depend on extreme scores and require review.

## Prediction and identification

[Risk diagnostics and raw file digest](audit/risk.json) · [Training pipeline](../src/ml/train.py) · [Feature list](../src/data/leakage_audit.py)

The 180,519 rows aggregate to 65,752 unique orders. Order IDs are disjoint across chronological training, calibration and test sets of 46,026 / 9,863 / 9,863. We assume a finalized cart, sales, discount, payment type, segment, region, coordinates and recorded order time are available before dispatch. Historical snapshots cannot verify when each was entered. Status, actual shipping days, shipment date, profit and target are excluded. Shipping mode and its derived promise change together. The outcome is DataCo's late flag. Of 2,855 cancellations, 1,650 exceeded scheduled days but were labeled zero. The label is an imperfect proxy for service failure.

| Held-out test | ROC-AUC | Brier | ECE, ten equal bins |
|---|---:|---:|---:|
| Raw XGBoost | 0.7732 | 0.1830 | 0.0228 |
| Validation isotonic | 0.7729 | 0.1827 | 0.0161 |
| Seven-day gap, refit and recalibrated | 0.7707 | 0.1829 | 0.0104 |
| Constant order hour, refit and recalibrated | 0.7385 | 0.1959 | 0.0090 |

The original split leaves 206 training and 205 calibration shipments dated at or after the next boundary. A seven-day gap exceeds the six-day maximum recorded shipping lag, leaving 45,626 / 9,456 earlier orders. Actual label posting times are unavailable. The gap is a sensitivity check. The demo retains the historical model for comparison. Repeated inspection makes this test split exploratory.

**The strongest signal may be a clock rule.** Same Day recorded zero late flags among 252 pre-noon orders and 271 among 287 later orders. Holding hour constant during training, calibration and scoring reduced within-tier AUC from 0.9918 to 0.4885. First-to-Same-Day rescoring produced exact 1-to-0 changes in 540 of 1,513 cases, falling to zero with constant hour. Isotonic steps can produce endpoints. They do not ensure delivery. Standard Class AUC was only 0.5339. Training lacked the categories of 8,479 test orders including the entire top 30. Validate the time convention and category drift before transfer.

[Propensity, balance and uncertainty audit](audit/causal_ipw_report.json) uses training-only multinomial logistic regression on context, excluding mode and promise. For Same Day the effective sample was 527.2 of 539, maximum inverse weight 27.84, with no observed clipping at 0.02/0.98. For First versus Same Day, 0.33% of all test contexts fell outside the intersection of observed pair-score ranges. The maximum absolute standardized difference across numeric and one-hot variables remained 0.224 after weighting. Score overlap cannot establish joint support.

For Same Day minus First, observed, normalized IPW and AIPW contrasts were −44.76, −42.68 and −48.00 percentage points respectively. The AIPW interval was [−49.88, −46.24] from 200 order bootstrap draws holding nuisance models fixed. This omits temporal dependence, model uncertainty and unmeasured urgency, lane and capacity selection. Switching tiers changes the promised deadline. SHAP attributes raw model scores. None of these analyses identifies the causal effect of expediting a shipment against a fixed promise.

**Next validation.** Freeze the original customer deadline, record booking-time quotes and eligibility, measure arrival and cancellation separately, then evaluate on a later untouched period. Until then a coordinator must verify every proposed move.

## Follow-up study | Can a coordinator protect later shifts?

[Full daily results](audit/dispatch.json) · [Illustrative inputs](example-policy.json) · [Dispatch engine](../src/reasoning/dispatch.py) · [Evaluation](../eval/dispatch.py)

The first study let a planner see all bookings. The follow-up commits decisions at the ends of hours 07, 15 and 23 on the recorded clock. Each shift sees only arrived bookings and deducts fees, final-tier slots and regional upgrades from the next shift's allowance. A failed shift commits nothing and ends the replay. Each CP solve optimizes its current wave. It has no guarantee of daily optimality. The hindsight comparator knows all waves but retains the same wave-close cutoff rules. A Same Day cutoff of hour 14 therefore excludes upgrades decided at 15:59. Existing bookings can stay.

**Fixed promise.** For each option we retain the original scheduled days. The proxy failure event is recorded shipping duration beyond that deadline or a cancellation. DataCo cannot establish actual receipt. For each candidate tier and before/after-noon group we estimate (failures + 1) / (observations + 2) at that original deadline on the training split with a seven-day gap. This transparent rate table is separate from the earlier XGBoost late-flag estimator. The observed-booking Brier score was 0.1769 over 9,863 test orders. It cannot validate unobserved switches. The clock split and reserve experiment were chosen after exploratory analysis. The two studies change outcome, estimator and decision time together, so dollar differences across studies cannot isolate a treatment effect.

**Reserve policy.** Hold the training 90th percentile of remaining Same Day demand, computed over interior training dates with the higher empirical quantile. The requested holds are 5, 3 and 0 slots, capped at remaining space after current Same Day commitments. These are temporary limits on upgrades. The hold expires at each next review. The percentile is an illustrative policy choice.

| Policy | Days completed / 147 | Spend USD | Proxy loss USD | Mean risk | Median daily solver ms |
|---|---:|---:|---:|---:|---:|
| Wave CP-SAT | 129 | 5,652 | 267,357.22 | 56.62% | 1.729 |
| Wave greedy | 130 | 5,014 | 267,896.79 | 56.75% | 0.023 |
| Reserve CP-SAT | 132 | 5,504 | 268,292.10 | 56.72% | 1.647 |
| Reserve greedy | 132 | 4,982 | 268,678.19 | 56.81% | 0.022 |
| Full information CP-SAT | 133 | 5,208 | 264,729.26 | 56.60% | 1.495 |

Coverage includes all 9,766 orders on 147 interior dates. All other columns use the 129 dates completed by every policy, with an optimal hindsight solution. Failed days have no full-day loss and no imputed zero. The common sample favors easier days. Timing sums solver calls per day, excluding shared scoring. Reserve CP recovered three days at USD 934.88 additional modeled loss on the common sample. No price is assigned to a failed dispatch, so this is a trade-off without an overall winner.

On 24 October 2017, unreserved CP had three Same Day slots left for four late bookings. Greedy finished, and the reserve policy let CP finish too. On 28 January 2018 both reserve policies still failed while hindsight succeeded. The next study should log authorized, timestamped quotes, actual customer deadlines, carrier acceptance and receipt events, and record the cost of uncovered orders on an untouched period.


## Round 3: Probabilistic Demand Forecasting, Monte Carlo Simulation, Two-Stage SAA CP-SAT & Pareto Frontier

Building directly on the fixed-deadline irreversible 3-wave framework (`src/reasoning/dispatch.py`), Round 3 (`src/reasoning/stochastic.py`, `eval/stochastic.py`, full audit in `docs/audit/stochastic.json`) investigates whether **adaptive two-stage stochastic optimization** outperforms **static quantile slot reservation** under uncertain remaining-day `Same Day` demand.

### 1. Out-of-Sample Probabilistic Demand Calibration (147 Interior Test Days)
Remaining-day `Same Day` bookings after `07:59` and `15:59` are strongly overdispersed (`var / mean = 3.86` after `07:59`; `4.90` after `15:59`), justifying a discrete **Negative Binomial** count model (automatically reducing to Poisson if `var <= mean`) with Empirical Bayes weekday shrinkage (`prior = 14 days`) fitted strictly on the 797 interior training days prior to `val_min - 7 days` (`2017-03-09 19:43:00`):

| Wave Cutoff | Actual Mean / Var | Model | Mean CRPS ↓ | Mean NLL ↓ | Pinball (p90) ↓ | Coverage (p80 / p90 / p95) |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `07:59` (`end=7`) | `2.59 / 9.97` | Pooled NegBin | 1.5563 | 2.1607 | 0.7925 | 74.2% / 86.4% / 89.1% |
| `07:59` (`end=7`) | `2.59 / 9.97` | Weekday Shrinkage NegBin | **1.5546** | 2.1662 | 0.8190 | 74.2% / 85.0% / **91.8%** |
| `15:59` (`end=15`) | `1.41 / 6.90` | Pooled NegBin | **1.0881** | **1.6703** | 0.6762 | 82.3% / 86.4% / 91.2% |
| `15:59` (`end=15`) | `1.41 / 6.90` | Weekday Shrinkage NegBin | 1.0928 | 1.6734 | 0.6762 | 82.3% / 86.4% / 91.2% |

### 2. Two-Stage Stochastic Programming (SAA CP-SAT)
At each wave cutoff `end ∈ {7, 15}`, `S = 128` reproducible Monte Carlo future-demand scenarios `D_s` (and bootstrapped training-pool order attributes) are drawn via `PCG64` seeded deterministically by `(seed, day, end)`. CP-SAT jointly minimizes Stage-1 wave loss and Stage-2 expected shortage recourse in exact integer arithmetic:
$$\min \; S \cdot \sum_{i,m} \text{Loss}_{i,m}\, x_{i,m} \;+\; \sum_{s=1}^{S} \lambda_{\text{cents}} \cdot u_s, \qquad u_s \ge D_s - R_{\text{SD}},\quad u_s \in \mathbb{Z}_{\ge 0}$$
where $R_{\text{SD}}$ is the remaining `Same Day` slot count carried forward to later waves and $\lambda$ (`shortage_penalty_usd`) controls risk aversion.

### 3. Cost vs Completion Reliability Pareto Frontier (147 Days, 9,766 Orders; 129 Common Paired Days)

| Policy | Completed Days (/147) | Completion Rate | Common-Paired Loss (USD) | Δ vs Wave CP [95% Bootstrap CI] | Pareto Efficient (Online) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Wave CP-SAT (unreserved / SAA λ=$0) | 129 | 87.8% | **$267,357.22** | `$0.00` | **Yes** |
| Wave Greedy | 130 | 88.4% | $267,896.79 | `+$539.57 [+$289, +$823]` | No |
| Static p75 + CP-SAT | 130 | 88.4% | $267,577.72 | `+$220.50 [+$3, +$505]` | No |
| **SAA CP-SAT (λ=$50)** | **130** | **88.4%** | **$267,422.67** | `+$65.45 [+$31, +$107]` | **Yes** |
| **SAA CP-SAT (λ=$150)** | **131** | **89.1%** | **$267,617.92** | `+$260.70 [+$142, +$409]` | **Yes** |
| Static p90 + Greedy | 132 | 89.8% | $268,678.19 | `+$1,320.97 [+$573, +$2,279]` | No |
| Static p90 + CP-SAT | 132 | 89.8% | $268,292.10 | `+$934.88 [+$213, +$1,862]` | No |
| **SAA CP-SAT (λ=$300)** | **132** | **89.8%** | **$267,775.29** | `+$418.07 [+$215, +$662]` | **Yes** |
| Static p95 + CP-SAT | 133 | 90.5% | $269,767.83 | `+$2,410.61 [+$1,266, +$3,642]` | No |
| Static p99 + CP-SAT | 133 | 90.5% | $271,324.81 | `+$3,967.59 [+$2,520, +$5,526]` | No |
| **SAA CP-SAT (λ=$600)** | **133** | **90.5%** | **$268,163.72** | `+$806.50 [+$432, +$1,235]` | **Yes** |
| Full-Day Oracle CP-SAT *(hindsight)* | 133 | 90.5% | $264,729.26 | `-$2,627.96 [-$4,288, -$1,408]` | *(reference)* |

**Key findings & uncertainty**:
- **Every static quantile reserve (`p75`–`p99`) is strictly Pareto-dominated by Two-Stage SAA CP-SAT**: at `132/147` days, `SAA (λ=$300)` cuts the reservation cost overhead by more than half vs `Static p90 + CP-SAT` (`+$418.07` vs `+$934.88`, saving `$516.81`, paired 95% CI `[-$1,414.75, +$145.41]`). At `133/147` days (matching Full-Day Oracle completion, including solving `2018-01-28` where `Static p90` failed), `SAA (λ=$600)` saves `$1,604.11` vs `Static p95 + CP-SAT` and even costs `$128.38` less than `Static p90 + CP-SAT`.
- **Monte Carlo seed stability** (`S = 128`, seeds `42, 101, 202`): `λ=$150` yields `131–132` days (`σ = $3.17`); `λ=$600` yields `132–133` days (`σ = $51.18`); `λ=$2500` yields `133/133` days across all 3 seeds (`σ = $109.20`).
- **Scope caveat**: All results use the public DataCo dataset and illustrative policy parameters (`docs/example-policy.json`); they do not represent DSV production validation or actual customer receipt outcomes.


## ChainCopilot V2.3 — Stochastic Decision Validation (P0)

> **Research Question**: *How robust are stochastic freight allocation policies under demand distribution shifts, forecast uncertainty, and limited historical data?*
> **Full audit artifact**: `docs/audit/validation.json` (generated via `python -m eval.validation --out docs/audit/validation.json`).
> **Scope caveat**: The 147-day DataCo test split was previously inspected in Rounds 2–3; it is reported here as a strictly causal walk-forward historical evaluation, **not** an untouched final holdout, and uses illustrative policy rates rather than DSV field data.

### 1. Demand Distribution Drift & Rolling 30-Day Coverage Monitoring
Remaining-day `Same Day` arrivals shifted substantially between training (`n = 797` interior days) and test (`n = 147` interior days):
- **Wave 1 (`07:59`)**: Mean `1.97 → 2.58` (**+31.4%**), variance `1.97×`, `KS = 0.0874` (`p = 0.281`), **`PSI = 0.1042` (moderate drift)**; `30 / 118` rolling 30-day windows fell below `80%` P90 coverage (`< 90% - 10 pp` alert threshold).
- **Wave 2 (`15:59`)**: Mean `0.94 → 1.41` (**+50.4%**), variance `3.66×`, `KS = 0.0746` (`p = 0.469`), **`PSI = 0.1072` (moderate drift)**; `16 / 118` rolling 30-day windows triggered P90 coverage alerts.

### 2. Walk-Forward Causal Demand Forecasting (7 Models, Wave 1 `07:59`)
| Forecaster (strictly `< day_t`) | Test CRPS ↓ | Test NLL ↓ | Pinball (p90) ↓ | Coverage (P80 / P90 / P95) |
| :--- | :---: | :---: | :---: | :---: |
| `static_train_pooled` | 1.5563 | 2.1607 | 0.7925 | 74.2% / 86.4% / 89.1% |
| `static_train_weekday` | 1.5545 | 2.1662 | 0.8190 | 74.2% / 85.0% / 91.8% |
| `expanding_window` *(val-selected)* | 1.5504 | 2.1532 | 0.7925 | 76.9% / 86.4% / 93.2% |
| `rolling_30d` | 1.5771 | 2.1843 | 0.7707 | 80.3% / 92.5% / 94.6% |
| `rolling_60d` | 1.5587 | 2.1567 | 0.7646 | 80.3% / 91.8% / 95.2% |
| **`rolling_90d`** | **1.5428** | **2.1365** | **0.7333** | **79.6% / 91.8% / 94.6%** |
| `ewma` (half-life 30d) | 1.5467 | 2.1482 | 0.7599 | 80.3% / 91.8% / 94.6% |

Rolling (`60d`/`90d`) and EWMA forecasters restore nominal P80/P90/P95 calibration under demand drift, whereas strictly optimizing validation CRPS selected `expanding_window` (and maximizing validation completion selected `λ = $2,500`, illustrating conservative parameter transfer when validation contains extreme tail days).

### 3. Exact-PMF Benchmark & 30-Seed MC-SAA Convergence (`λ = $600`)
Because Stage 2 has a single scalar shortage recourse variable, **Exact-PMF CP-SAT** computes the analytical expected shortage $E[\max(0, D - r)]$ with zero Monte Carlo variance in `1.39 ms/wave`:

| Method / Scenarios | Completed Days [Min–Max] | Seeds Reaching 133d | Paired Loss ± σ (USD) | Wave-1 Agreement vs Exact-PMF | True-PMF Obj Gap (USD) | Explicit Wave ms |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Exact-PMF (static)** | **132** [exact] | — | **$268,170.69 ± $0.00** | **100.0%** | **$0.000** | **1.39 ms** |
| **Exact-PMF (adaptive)** | **133** [exact] | — | **$268,092.34 ± $0.00** | *(adaptive PMF)* | **$0.000** | **1.39 ms** |
| MC-SAA `S = 16` (30 seeds) | 132.00 [130–133] | 30.0% | $268,167.25 ± $149.97 | 81.9% | $5.720 | 1.31 ms |
| MC-SAA `S = 32` (30 seeds) | 132.37 [131–133] | 40.0% | $268,118.51 ± $147.58 | 87.4% | $2.573 | 1.41 ms |
| MC-SAA `S = 64` (30 seeds) | 132.53 [132–133] | 53.3% | $268,126.25 ± $134.15 | 92.7% | $0.885 | 1.88 ms |
| MC-SAA `S = 128` (30 seeds) | 132.40 [132–133] | 40.0% | $268,155.92 ± $104.91 | 95.3% | $0.349 | 2.55 ms |
| MC-SAA `S = 256` (30 seeds) | 132.43 [132–133] | 43.3% | $268,145.11 ± $74.36 | 96.6% | $0.169 | 3.60 ms |
| MC-SAA `S = 512` (30 seeds) | 132.47 [132–133] | 46.7% | $268,168.04 ± $44.30 | 97.3% | $0.095 | 6.32 ms |

- **30-Seed Pareto Stability (`S = 128`)**: `Wave Greedy`, `Static p75/p85/p90/p90+Greedy/p99` appear on the online Pareto frontier in **0 / 30 (0.0%)** seeds; `Static p95` appears in **1 / 30 (3.3%)** seeds. Conversely, `Wave CP-SAT` (**30/30**), `SAA λ=$50` (**30/30**), `SAA λ=$150` (**26/30**), `SAA λ=$300` (**15/30**), `SAA λ=$600` (**13/30**), and `SAA λ=$1200` (**17/30**) form the stochastic frontier.
- **Exact-PMF Advantage**: Eliminating MC sampling noise via `Exact-PMF` with walk-forward `expanding_window` at `λ = $600` deterministically completes **133 / 147 days** at `$268,092.34` (seven-natural-calendar-day moving-block bootstrap vs `Static p90`: `-$199.76`, 95% CI `[-$1,155.99, +$342.33]`) in `1.39 ms/wave` — demonstrating both why `Exact-PMF` is preferred for scalar recourse and that cost-difference CIs remain wide enough to warrant caution against overclaiming statistical cost superiority.


---

## ChainCopilot V2.4 — P0 Credibility Hardening, P1 Freight Exception Remediation (A–F) & P2 CVaR95 Stress Testing

### 1. Prominent Parameter-Transfer Disclosure: Validation-Selected (`λ = $2,500`) vs Exploratory (`λ = $600`) & Static P90
To prevent post-hoc parameter selection bias, V2.4 strictly separates **validation-selected** results from **exploratory** test-split benchmarks across both the API/UI (`load_source` provenance metadata) and this report:

| Policy Category | Forecaster / Rule | Completed Days (/147) | Common-Paired Loss (129d, USD) | Δ vs Static P90 (Calendar 7d Block CI) |
| :--- | :--- | :---: | :---: | :---: |
| **Validation-Selected (Strict)** | `expanding_window`, **λ = \$2,500** | **133** | **\$270,246.88** | **+\$1,954.78 [+\$878.25, +\$2,857.24]** |
| Static Reserve Baseline | Empirical Train P90 | 132 | \$268,292.10 | `\$0.00` |
| Exploratory Reference *(not val-selected)* | `expanding_window`, λ = \$600 (Exact-PMF) | 133 | \$268,092.34 | -\$199.76 [-\$1,155.99, +\$342.33] |
| Exploratory Forecaster *(best test CRPS)* | `rolling_90d` (Wave-1 CRPS `1.5428`) | — | — | P90 cov `91.8%` vs `86.4%` (`expanding_window`) |

**Key takeaway**: Strictly prioritizing completion rate on the validation split selects `λ = $2,500`, which transfers conservatively to the test split (+1 completed day vs Static P90 at `+$1,954.78` higher paired loss, 95% CI strictly positive). `λ = $600` achieves `133/147` days at lower point-estimate cost (`-$199.76`), but is an **exploratory** reference whose 95% CI spans zero.

All differences above are policy loss minus comparator loss in USD over the 129 common paired days; positive means higher modeled cost. The primary 95% intervals preserve seven natural calendar days across the 147-day span, including 18 excluded-date gaps. In frozen `validation.json`, see `validation_selected_results.test_performance.block_ci_vs_static_p90` and `exploratory_test_results.exact_pmf_600.block_ci_vs_static_p90`. The corresponding `block_bootstrap_sensitivity.contrasts` entries at `block_length_days = 7` retain the older `naive_index_slice` method, which slices consecutive retained observations after collapsing calendar gaps: selected Exact-PMF minus Static p90 is +$1,954.78 [+$932.67, +$2,869.54], and exploratory Exact-PMF minus Static p90 is -$199.76 [-$1,073.31, +$341.48]. These older intervals are sensitivity comparisons, not calendar-preserving intervals. Selected Exact-PMF minus Wave CP-SAT is +$2,889.66 [+$1,149.34, +$4,779.22] under the primary calendar method. None of these intervals measures realized savings.

### 2. P0 Experimental Credibility Hardening (`docs/audit/validation.json`, `src/reasoning/provenance.py`)
1. **1,084-Instance Exact-PMF vs Explicit SAA Equivalence Audit** (`1,000` fixed-seed random small instances + `24` exhaustive brute-force checks + `60` tie/near-tie boundary cases):
   - `saa_vs_bruteforce_max_float_gap_cents = 0.0`, `exact_pmf_vs_bruteforce_int_max_gap_cents = 0.0`.
   - Cent-rounding error is bounded strictly by the `0.50¢` theoretical limit (`mean_abs = 0.140¢`, `max_abs = 0.50¢`), causing only `1 / 1,084` (`0.09%`) tie flips.
2. **Order-Level Convergence Consistency** (`S = 16 → 512`, 30 seeds):
   - Upgraded-order-set Jaccard similarity rises from **`0.8839` (`S=16`)** to **`0.9866` (`S=512`)**; equal-objective different-plan rate drops from `1.41%` to `0.32%`.
3. **Common-Sample Audit & Calendar-Preserving Block Bootstrap**:
   - Audited `0` silently skipped common-date losses across all 30 seeds (`129 / 147` common paired days, `18` excluded dates explicitly listed).
   - Preserving natural calendar dates across `block_lengths = [3, 5, 7, 10, 14]` days confirms CI stability relative to naive gap-collapsed slicing.
4. **Artifact Provenance**: All V2.4 audit JSONs embed `experiment_version = "v2.4"`, `generated_at_utc`, SHA-256 `data_digest`, and runtime `load_source` (`frozen_docs_audit` vs `rebuilt_artifacts_dir`).

### 3. P1 Freight Forwarding Exception Remediation — All 6 Actions A–F (`docs/audit/remediation.json`)
Modeled on a **Tianjin → Europe** freight lane using clearly labeled **illustrative sample business parameters** (`is_sample_business_parameters: true`, `parameter_source: "illustrative_tianjin_europe_sample"` — **not** authorized DSV rates), incorporating Buying/Selling Rates, Gross Profit/Margin, CBM/Chargeable Weight, ETD/ETA, Carrier Capacity, Customer Priority, and Approval Authority across **all 147 interior test days (`0` skipped days, `9,766` orders)**:
- **Outcome Breakdown**: `5,923` normal allocations + `3,193` remediated orders + `650` unresolved orders (**93.34% fulfillment** vs **60.65%** without remediation, **+32.69 pp**).
- **6-Action Counts (A–F)**: `A (Wait Release): 820`, `B (Switch Carrier): 505`, `C (Buy Spot Slots): 461`, `D (Defer Next Sailing): 1,126`, `E (Split Shipment): 20`, `F (Sea-to-Air): 261`.
- **Financial & Governance Accounting**: Total Selling Revenue `\$3,103,176.99`, Total Buying Cost `\$2,188,896.00`, Remediation Cost `\$171,214.41`, SLA Penalty `\$93,450.46`, Unresolved Penalty `\$480,204.83`, Net Gross Profit **`\$169,411.29`** (**+\$366,398.82** gain vs `-\$196,987.53` no-remediation baseline; **+11.81 pp** gross margin improvement). Approvals: `Ops Specialist (Auto): 1,736`, `Shift Supervisor: 1,160`, `Regional Ops Manager: 297`.

### 4. P2 CVaR95 Risk Optimization & Extreme Stress Testing (`docs/audit/cvar_stress.json`)
The frozen numbers below are simulated costs and service proxies under illustrative parameters, not independent out-of-sample validation, observed carrier performance or DSV benefits. Buffer selection and stress replay do not establish independent generalization. Built on the P1 remediation model using a Rockafellar-Uryasev two-stage MILP (`scipy.optimize.milp`) across 5 stress scenarios (147 days each):

| Scenario | Policy | Mean Cost/d (USD) | CVaR95/d (USD) | Unfulfilled % | Gross Margin Δ |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Nominal** | `baseline_no_remediation` | \$22,450.10 | \$83,512.19 | 39.35% | -26.69 pp |
| **Nominal** | `static_heuristic_remediation` | \$19,549.09 | \$71,507.03 | 4.26% | -12.95 pp |
| **Nominal** | **`cvar95_balanced`** | **\$19,275.96** | **\$67,741.43** | **1.78%** | **-11.65 pp** |
| **Demand Surge** | `baseline_no_remediation` | \$39,313.02 | \$159,091.64 | 49.66% | -33.09 pp |
| **Demand Surge** | `static_heuristic_remediation` | \$35,492.63 | \$143,944.58 | 21.75% | -22.14 pp |
| **Demand Surge** | **`cvar95_balanced`** | **\$34,778.10** | **\$141,324.30** | **12.78%** | **-20.09 pp** |
| **Slot Reduction** | `static_heuristic_remediation` | \$21,894.99 | \$79,735.72 | 26.81% | -24.06 pp |
| **Slot Reduction** | **`cvar95_balanced`** | **\$20,606.30** | **\$74,966.75** | **4.54%** | **-17.95 pp** |
| **Rate Spike** | `static_heuristic_remediation` | \$19,566.56 | \$71,730.75 | 4.28% | -13.03 pp |
| **Rate Spike** | **`cvar95_balanced`** | **\$19,079.08** | **\$67,705.28** | **2.00%** | **-10.72 pp** |
| **Sailing Cancellation** | `static_heuristic_remediation` | \$20,765.54 | \$77,775.24 | 15.54% | -18.71 pp |
| **Sailing Cancellation** | `cvar95_balanced` | \$20,861.68 | \$78,236.23 | **14.49%** | -19.16 pp |

*Honest trade-off in the frozen simulation*: Under `sailing_cancellation`, pre-committed buffers lower unfulfilled orders (`15.54% -> 14.49%`) at slightly higher average cost (`+$96.14/d`) due to fixed buffer reservation fees when vessels cancel; across `nominal`, `demand_surge`, `slot_reduction`, and `freight_rate_spike`, `cvar95_balanced` reduces both mean cost and tail `CVaR95` while sharply cutting unfulfilled order ratios. These remain archived, test-informed simulation results. The isolated reanalysis below supersedes any generalization claim, without replacing the frozen artifact.

## Isolated retrospective reanalysis and sensitivity protocol (95a77d0)

The [isolated audit](audit/cvar_isolation_95a77d0.json) and the [legacy simulation](audit/cvar_stress.json) retain separate results. The seven-policy replay and the weight diagnostic below address different questions about the same booking decision.

The legacy booking ensemble read test orders and their class cost statistics before evaluating the same test panel. The new protocol uses only training orders for probabilities and the 64-scenario booking ensemble, then nominal validation daily CVaR95, mean cost and smaller alpha as the fixed lexicographic selector over alpha `(0, .5, .85)`. It never refits on train plus validation. Boundary dates are removed; training labels have a seven-day maturity gap. Retained train is 2015-01-02–2017-03-07 (796 days, 45,467 orders), validation 2017-03-17–2017-09-04 (172 days, 9,817 orders), and test 2017-09-06–2018-01-30 (147 days, 9,766 orders). Dates and both order identifiers are disjoint. PCG64 seeds are 2026 for optimization, 2027 for validation stress (reserved; nominal selection has no random stress), and 2028 for paired test shocks. Five scenarios retain nominal, demand surge, slot reduction, freight-rate spike and sailing cancellation definitions. Input hashes and common daily shocks are in the sensitivity JSON.

The prior isolated CP-SAT audit selected alpha 0: all three candidates booked 24 standby slots, no other buffer, for $192/day. Validation mean cost was $61,535.84/day and CVaR95 $82,607.77/day for each candidate. There was no incremental risk-weight benefit. Test nominal mean cost was $19,279.31/day, CVaR95 $67,741.43, fulfillment 98.1978%, and modeled margin 8.67%. Under cancellation, the selected policy cost $20,901.41/day versus heuristic $20,834.57; CVaR95 was $78,403.97 versus $77,834.01 and margin 0.99% versus 1.30%, despite better fulfillment. Under demand surge its modeled margin remained negative (-0.23%). These negative findings are preserved; they were not used to tune the new grid.

The sensitivity grid is a one-factor design specified in `src/reasoning/sensitivity.py`, not an empirical confidence interval. Budget is $600/$1,200/$1,800 per day, grounded in the existing $1,200 illustrative recourse budget and symmetric ±50% affordability stress. Capacity is 0.5/1/1.5 times primary slots and CBM and unreserved remediation pools; the low case matches the existing 50% capacity stress, and the high case is a symmetric relief case. Protected booked capacity and reservation upper bounds stay fixed. Delay compensation scales deterministic SOP03 SLA dollars by 0.5/1/1.5 in booking and replay; unresolved penalties and probabilistic breach exposure do not scale. Temporary procurement scales unreserved C spot and F air rates by 0.5/1/1.5, multiplying the existing scenario rate shocks; protected contract execution and reservation fees stay fixed. These two symmetric scales test dependence on illustrative tariffs, not observed market quantiles. Slot rounding follows the original allocation and pool code.

Risk weight uses the existing alpha 0/.5/.85 grid. Prediction error is represented only by a bounded additive bias of -0.10/0/+0.10 in train-estimated `base_delay_risk`. Ten percentage points is a deliberately material scoring perturbation, not an estimated DataCo forecast-error band. The code has no joint realized-error generator, lead-time residual model or forecast-error covariance model. The aggregate Stage-1 MILP ignores this risk field, so this factor can affect daily recourse and validation selection but cannot establish the value of more accurate forecasting. No claim of empirical calibration is made for these commercial stress levels.

“Locked” freezes the nominal validation-selected Stage-1 booking and reservation fee, while re-solving daily recourse under each setting. It does not freeze individual actions. “Reoptimized” rebuilds train-only bookings under the changed parameter and reruns the same validation selector before any test access; for the risk-weight factor, the three alphas are fixed candidate comparisons rather than test-selected policies. All 18 settings are booked before the first test read. Setting-specific heuristic and no-remediation comparators use the same orders, rates and shocks. Identical bookings and parameter settings reuse one evaluation. The offline sensitivity run uses daily HiGHS MILPs with solver tolerances. The archived isolation run used time-limited CP-SAT. Compare settings within each run.

Cost means executed buying + remediation + deterministic SLA + unresolved penalty + daily reservation fees. Daily mean and exact discrete Rockafellar–Uryasev CVaR95 use all 147 days, not per-order averages. Margin is fixed shocked contracted selling revenue minus that total, divided by the same revenue; illustrative freight margin is not observed merchandise profit or enterprise gross margin. Fulfillment is one minus unresolved-order ratio, not on-time delivery. The booking objective omits a decision-independent mean base-buying constant; objective values across alphas are not compared as total costs.

Limitations: historical public DataCo orders have already been examined, so this is retrospective reanalysis, not fresh external validation. One-factor sweeps do not cover interactions or establish a probability distribution over the stress grid. No bootstrap or statistical superiority claim is made. Exact sign changes on sampled levels provide grid brackets, not continuous break-even thresholds. Physical forecast error, jointly uncertain demand/cost, reservation-price elasticity, supplier dynamics and enterprise deployment effects are unsupported. No software was installed, no service or port was started, and no enterprise data were accessed.

### Measured sensitivity results

The [full sensitivity JSON](audit/sensitivity_95a77d0.json) contains 18 factor-level settings × five scenarios × four comparison modes, including every cost component and fixed-revenue denominator. The [English audit tables](audit/sensitivity_95a77d0.md) list all 180 locked/reoptimized rows and observed sign reversals. The complete offline run took 299.158 seconds and performed 170 unique evaluations after reusing identical parameter/booking cells. All 147 test days were included in every cell. Reoptimization selected alpha 0 in every non-risk-weight setting. Only the $600 budget changed the booking, from 24 standby slots ($192/day) to 20 ($160/day); other reoptimized bookings stayed at 24 standby slots. Fixed alpha .5 and .85 produced the same booking and test results as alpha 0, so this grid still provides no evidence of incremental CVaR-weight benefit.

The following table compares HiGHS recourse with the heuristic at nominal commercial parameters.

| Scenario | Mode | Mean cost USD/day | CVaR95 USD/day | Fulfillment % | Margin % |
|---|---|---:|---:|---:|---:|
| nominal | locked = reoptimized | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| nominal | heuristic | 19,549.09 | 71,507.03 | 95.7403 | 7.39 |
| demand_surge | locked = reoptimized | 35,655.25 | 148,231.19 | 85.7333 | -0.22 |
| demand_surge | heuristic | 36,373.09 | 150,412.58 | 76.5973 | -2.24 |
| slot_reduction | locked = reoptimized | 20,615.72 | 74,993.07 | 95.4229 | 2.34 |
| slot_reduction | heuristic | 21,894.99 | 79,735.72 | 73.1927 | -3.72 |
| freight_rate_spike | locked = reoptimized | 19,076.37 | 67,742.44 | 97.9418 | 9.63 |
| freight_rate_spike | heuristic | 19,566.56 | 71,730.75 | 95.7198 | 7.31 |
| sailing_cancellation | locked = reoptimized | 20,894.48 | 78,364.18 | 85.2550 | 1.02 |
| sailing_cancellation | heuristic | 20,834.57 | 77,834.01 | 83.7088 | 1.30 |

The following nominal-scenario table exposes each factor individually; every other scenario is in the full audit. Locked and reoptimized coincide except where both are shown.

| Factor / level | Mode | Mean cost USD/day | CVaR95 USD/day | Fulfillment % | Margin % |
|---|---|---:|---:|---:|---:|
| Budget $600 | locked | 19,648.26 | 72,585.37 | 93.1599 | 6.92 |
| Budget $600 | reoptimized | 19,647.24 | 72,553.37 | 92.6172 | 6.93 |
| Budget $1,200 | both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| Budget $1,800 | both | 19,408.88 | 67,449.78 | 98.9863 | 8.06 |
| Capacity 0.5× | both | 20,615.72 | 74,993.07 | 95.4229 | 2.34 |
| Capacity 1× | both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| Capacity 1.5× | both | 19,011.03 | 66,065.29 | 98.7712 | 9.94 |
| SLA penalty 0.5× | both | 18,866.88 | 66,194.13 | 98.4641 | 10.63 |
| SLA penalty 1× | both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| SLA penalty 1.5× | both | 19,686.05 | 69,431.80 | 97.6858 | 6.75 |
| Risk-score bias -0.10 | both | 19,176.20 | 67,348.20 | 98.6586 | 9.16 |
| Risk-score bias 0 | both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| Risk-score bias +0.10 | both | 19,288.06 | 67,956.94 | 97.9623 | 8.63 |
| Alpha 0 / .5 / .85 | all three, both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| Temporary procurement 0.5× | both | 18,888.25 | 67,787.64 | 98.5767 | 10.52 |
| Temporary procurement 1× | both | 19,277.59 | 67,823.82 | 98.2695 | 8.68 |
| Temporary procurement 1.5× | both | 19,139.19 | 67,742.44 | 98.0750 | 9.34 |

Budget relief improves fulfillment and tail cost, but not mean accounting cost monotonically: $1,800 versus $1,200 raises nominal mean cost by $131.29/day while improving fulfillment by 0.7168 percentage points. Rebooking at $600 saves just $1.02/day nominally and lowers fulfillment by 0.5427 points. Under demand surge, that rebooking instead raises mean cost by $39.92/day versus retaining the 24-slot booking, while lowering CVaR95 by $32/day and fulfillment by 1.3431 points. Re-solving is therefore not a guaranteed improvement on held-out outcomes.

Increasing modeled capacity from 1× to 1.5× reduces the locked policy's own cost, but benefits the heuristic enough to reverse the nominal mean-cost ranking. Higher SLA compensation raises both nominal cost metrics and reduces fulfillment on this grid; it does not reverse the cost/CVaR ranking versus the heuristic in any of the five scenarios. The risk-score bias changes recourse without changing bookings; the observed improvement at -0.10 is not evidence that understating actual delay risk is desirable. No realized delay process was changed or scored.

Temporary procurement cost is nonmonotone because the recourse solver minimizes extra cost plus deterministic SLA plus expected probabilistic breach exposure, while the reported accounting ledger excludes that expected breach surrogate. Higher rates can shift actions, service and the reported cost composition; the air surcharge also has a $45 floor and a buying-cost credit, and is not a simple linear scaling of all spending. For example, the 1.5× case lowers nominal reported mean cost by $138.40/day but reduces fulfillment by 0.1945 points. Such changes describe this surrogate decision model, not a causal claim that market price increases create savings.

### Conditions where the conclusion changes

All deltas below are policy minus the setting-specific heuristic; negative cost/CVaR deltas favor the policy. The full audit lists both locked and reoptimized rows. A bracket is established only by the sampled endpoints, with no assumption of monotonicity or a unique root.

- **Budget, demand surge:** decreasing $1,200 to $600 flips locked mean-cost delta from -$717.84 to +$299.01/day and CVaR95 delta from -$2,181.39 to +$2,617.97/day. Reoptimization does not rescue this: at $600 the deltas are +$338.93 and +$2,585.97; fulfillment is 72.3984% and margin -4.74%, versus heuristic 68.0966% and -3.78%. The sampled break-even bracket is $600–$1,200, separately for mean and CVaR.
- **Capacity, nominal:** increasing 1× to 1.5× flips mean-cost delta from -$271.50 to +$175.59/day; CVaR remains lower. At 1.5×, policy fulfillment is 98.7712% versus 98.5767%, but margin is 9.94% versus 10.78%. Cost ranking can reverse even when the policy's own cost falls. Under cancellation, reducing capacity from 1× to .5× reverses mean-cost delta from +$59.91 to -$656.42/day, but does not reverse CVaR.
- **Budget, cancellation:** raising $1,200 to $1,800 changes the CVaR delta from +$530.17 to -$119.45/day. Mean cost does not change sign. Thus the tail-cost disadvantage is not universal even within the same scenario.
- **Risk-score proxy, cancellation:** bias -0.10 versus 0 reverses mean delta +$59.91 to -$31.95/day and CVaR delta +$530.17 to -$118.31/day. This is a scoring-model sensitivity, not an accuracy threshold or calibrated error tolerance.
- **Temporary procurement, cancellation:** both sampled endpoints .5× and 1.5× reverse the mean-cost disadvantage (+$59.91/day at 1×) to -$221.82 and -$15.58/day respectively. CVaR stays worse at both endpoints. This nonmonotonic pattern precludes a single linear procurement break-even threshold.
- **Risk weight and SLA scale:** no mean-cost or CVaR sign reversals versus the heuristic are observed on their preset grids. Equal alpha outcomes result from equal bookings, not proof that risk aversion never matters.

These results support conditional use under constrained budgets and capacity, with explicit service/cost trade-offs. They do not establish a universally superior policy, a forecasting benefit, positive profitability under demand surge, or independent external validity.

Reproduction uses the already installed public-data environment, no network fetches and no listening ports:

```sh
PUBLIC_ROOT=/path/to/public-data-project
"$PUBLIC_ROOT/.venv/bin/python" -m eval.sensitivity --processed "$PUBLIC_ROOT/data/processed" --raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" --backend highs
PROCESSED_DIR="$PUBLIC_ROOT/data/processed" RAW_DATACO_CSV="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" "$PUBLIC_ROOT/.venv/bin/python" -m pytest -q tests/test_sensitivity.py tests/test_cvar_isolation.py tests/test_cvar_stress.py
"$PUBLIC_ROOT/.venv/bin/ruff" check src/reasoning/sensitivity.py eval/sensitivity.py tests/test_sensitivity.py src/reasoning/cvar_isolation.py eval/cvar_isolation.py tests/test_cvar_isolation.py src/reasoning/cvar_stress.py
git diff --check
git diff --exit-code 95a77d0 -- docs/audit/cvar_stress.json eval/cvar_stress.py
```

The CLI now allocates a private temporary directory and restores its process environment on exit; all final outputs use isolated `sensitivity_95a77d0` filenames. The measured initial run kept optimization in memory and wrote only that isolated JSON; the Markdown tables and explicit policy labels were rendered afterward without changing numerical outcomes. Tests cover parameter propagation/restoration, risk clipping, rate stacking in both stages, all 18 bookings preceding test access, inherited test-mutation isolation, common revenue denominators, zero skipped days and ledger reconciliation. Final targeted validation: **15 passed in 14.50 seconds**, no skipped tests; ruff and `git diff --check` passed. Published input paths are relative, with original data digests retained. The frozen legacy audit remains byte-identical to commit 95a77d0, SHA256 `f8974e8e67068afeab3352dfebc88c1fe5b5281cdf0abf33521f2af8ab6591f3`. Those targeted checks covered the sensitivity work only. The booking model uses two aggregate size classes while recourse uses individual orders; this approximation, one fixed 64-scenario ensemble, one set of seeds and the absence of calibrated forecast-error simulation limit the strength of the sensitivity conclusions.


## What changes when we add paid capacity?

The [seven-policy audit](audit/policy_ablation_95a77d0.md) compares the same daily batches and known shocks across all seven policies. A leaves exceptions unresolved. B processes arrivals in order using the first feasible action in A→B→D→E→C→F order. C ranks marginal savings globally. B and C differ from the earlier static heuristic. D uses CP-SAT without reservations. E buys capacity using a single forecast formed from the means of 63 nominal training samples, including exception counts and class attributes. F uses the 64-scenario distribution including one surge tail at alpha 0. G applies the validation selector to the same distribution. E–G book with HiGHS and use daily CP-SAT recourse.

| Policy, nominal | Mean USD/day | CVaR95 USD/day | Fulfillment % | Margin % |
|---|---:|---:|---:|---:|
| A | 22,450.10 | 83,512.19 | 60.6492 | -6.3479 |
| B | 20,331.50 | 77,480.52 | 94.9621 | 3.6880 |
| C | 21,141.10 | 77,489.84 | 81.8452 | -0.1471 |
| D | 19,963.29 | 72,688.76 | 93.2828 | 5.4323 |
| E | 19,276.92 | 67,741.43 | 98.2285 | 8.6837 |
| F | 19,276.92 | 67,741.43 | 98.2285 | 8.6837 |
| G | 19,276.92 | 67,741.43 | 98.2285 | 8.6837 |

Moving from D to E reduced nominal mean cost by $686.37/day and raised fulfillment by 4.9457 percentage points. E added paid capacity alongside the training mean forecast, so this contrast cannot isolate forecast quality. E, F and G each bought 24 standby slots at $192/day and no other buffer. Their daily outcomes and statuses matched across all five scenarios. Neither the scenario distribution nor the risk selector demonstrated incremental benefit over E. Surge margin for all three remained negative (-0.2836%). C cost more on average than B in four scenarios, with slot reduction the exception.

The [independent replay](audit/replay_ablation_95a77d0.json) matched every field except four timing fields across two runs, covering 5,145 policy-days and 105 paired comparisons per run. Daily decisions use the full same-day batch, including later arrivals. Online performance remains untested. G returned FEASIBLE on 12 nominal, 7 surge, 9 slot-reduction, 35 rate-spike and 9 cancellation days. These solutions lack an optimality certificate. The remaining statuses are OPTIMAL subject to the configured gap. Aggregate booking recourse approximates the detailed daily assignment.

### Reconciling the three nominal means

The raw and processed input hashes, split summaries including order-ID digests, and daily shock maps match across the three audits. Each has 147 days, 9,766 orders, 5,923 primary allocations, $3,103,176.99 contracted revenue and $28,224 in reservation fees. All use 24 standby slots and alpha 0. The table gives horizon dollars except for the daily mean.

| Run | Buying | Remediation | SLA | Unresolved penalty | Unresolved orders | Total incl. fees | Mean/day |
|---|---:|---:|---:|---:|---:|---:|---:|
| Isolated selected | 2,395,330.30 | 166,807.86 | 110,692.36 | 133,003.42 | 176 | 2,834,057.94 | 19,279.31 |
| Ablation G | 2,395,697.55 | 166,742.91 | 110,810.60 | 132,232.58 | 173 | 2,833,707.64 | 19,276.92 |
| Sensitivity locked | 2,395,935.05 | 167,227.59 | 110,455.06 | 131,964.42 | 169 | 2,833,806.12 | 19,277.59 |

To reproduce, sum [G's daily ledger](audit/policy_ablation_95a77d0.json) at `matrix.nominal.G.daily` and compare with `matrix.nominal.validation_selected` in the isolated JSON and `results[1].scenarios.nominal.locked` (medium budget) in the sensitivity JSON. Subtracting displayed means gives $2.39/day for isolation minus G and $1.72/day for isolation minus sensitivity. Subtracting horizon totals before rounding gives $350.30/147 = $2.3830/day and $251.82/147 = $1.7131/day. Sensitivity exceeds G by $98.48/147 = $0.6699/day.

Both CP-SAT runs use one worker, integer-cent objectives and a 0.5% relative gap. Isolation allows 0.25 wall-clock seconds per solve. G sets solver seed 2026 and a deterministic work limit of 0.25, measured in solver units. Sensitivity uses HiGHS with floating-point action coefficients. Solver search, rounding and stopping rules could change assignments. The ledger confirms different fulfillment counts and costs. The aggregate isolation and sensitivity artifacts lack paired daily solver traces, so the contribution of each setting remains unresolved. These cross-run gaps cannot establish a policy gain.

### Why the three risk weights buy the same capacity

The [training diagnostic](audit/cvar_weight_diagnostic_95a77d0.md) and [numerical results](audit/cvar_weight_diagnostic_95a77d0.json) share the isolated ensemble hash. None of the 64 training scenarios cancels a sailing, so the booking model never sees standby fail under cancellation. Moving from 23 to the cap of 24 standby slots costs $8/day and reduces modeled Stage-2 mean loss by $63.38/day and CVaR95 by $523.97/day before fees. Even the risk-neutral objective improves by $55.38/day.

At the $1,200 daily recourse budget, the continuous relaxation buys 0.113574 spot slots at alpha .5 and .85. The smallest integer purchase costs $32/day and reduces mean loss by only $1.20 and CVaR95 by $23.95. All three objectives worsen. Another alternate slot yields no loss reduction, and the tail air surcharge alone exceeds the daily budget.

Training-only counterfactuals distinguish the weights. At a $1,250 budget only alpha .85 buys one spot slot. Cancelling just the tail sailing produces 0, 2 and 3 spot bookings for alpha 0, .5 and .85 respectively. Raising the standby cap to 100 gives 42, 42 and 43 standby slots with a zero relative MIP gap. At alpha .5 the default HiGHS tolerance of 0.0001 accepts 43 instead of 42, a $0.9742 objective difference. At the original cap the three baseline bookings agree with the zero-gap check. These hypothetical changes diagnose the training model only. They establish no test benefit and leave the locked baseline unchanged.
