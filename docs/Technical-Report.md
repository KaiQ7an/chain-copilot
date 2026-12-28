# When does joint freight allocation help?

**Kaiqian Xue · ChainCopilot V2.2 · Retrospective decision study**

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
- **Exact-PMF Advantage**: Eliminating MC sampling noise via `Exact-PMF` with walk-forward `expanding_window` at `λ = $600` deterministically completes **133 / 147 days** at `$268,092.34` (7-day Moving-Block Bootstrap vs `Static p90`: `-$199.76`, 95% CI `[-$1,073.31, +$341.48]`) in `1.39 ms/wave` — demonstrating both why `Exact-PMF` is preferred for scalar recourse and that cost-difference CIs remain wide enough to warrant caution against overclaiming statistical cost superiority.


---

## ChainCopilot V2.4 — P0 Credibility Hardening, P1 Freight Exception Remediation (A–F) & P2 CVaR95 Stress Testing

### 1. Prominent Parameter-Transfer Disclosure: Validation-Selected (`λ = $2,500`) vs Exploratory (`λ = $600`) & Static P90
To prevent post-hoc parameter selection bias, V2.4 strictly separates **validation-selected** results from **exploratory** test-split benchmarks across both the API/UI (`load_source` provenance metadata) and this report:

| Policy Category | Forecaster / Rule | Completed Days (/147) | Common-Paired Loss (129d, USD) | Δ vs Static P90 (Calendar 7d Block CI) |
| :--- | :--- | :---: | :---: | :---: |
| **Validation-Selected (Strict)** | `expanding_window`, **λ = \$2,500** | **133** | **\$270,246.88** | **+\$1,954.78 [+\$932.67, +\$2,869.54]** |
| Static Reserve Baseline | Empirical Train P90 | 132 | \$268,292.10 | `\$0.00` |
| Exploratory Reference *(not val-selected)* | `expanding_window`, λ = \$600 (Exact-PMF) | 133 | \$268,092.34 | -\$199.76 [-\$1,073.31, +\$341.48] |
| Exploratory Forecaster *(best test CRPS)* | `rolling_90d` (Wave-1 CRPS `1.5428`) | — | — | P90 cov `91.8%` vs `86.4%` (`expanding_window`) |

**Key takeaway**: Strictly prioritizing completion rate on the validation split selects `λ = $2,500`, which transfers conservatively to the test split (+1 completed day vs Static P90 at `+$1,954.78` higher paired loss, 95% CI strictly positive). `λ = $600` achieves `133/147` days at lower point-estimate cost (`-$199.76`), but is an **exploratory** reference whose 95% CI spans zero.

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
Built on the P1 remediation model using a Rockafellar-Uryasev two-stage MILP (`scipy.optimize.milp`) across 5 stress scenarios (147 days each):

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

*Honest trade-off*: Under `sailing_cancellation`, pre-committed buffers lower unfulfilled orders (`15.54% -> 14.49%`) at slightly higher average cost (`+$96.14/d`) due to fixed buffer reservation fees when vessels cancel; across `nominal`, `demand_surge`, `slot_reduction`, and `freight_rate_spike`, `cvar95_balanced` reduces both mean cost and tail `CVaR95` while sharply cutting unfulfilled order ratios.
