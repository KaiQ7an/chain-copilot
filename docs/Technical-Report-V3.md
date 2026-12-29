# ChainCopilot: Predictive and Prescriptive Analytics for Freight Forwarding Decisions Under Uncertainty

**Kaiqian Xue**

*Applied Research Technical Report (V3.0.0 Final) · Retrospective Public-Data Decision Study & Systems Architecture*

*Baseline Reference: Commit `190483a` (on `05782e8` mainline) with Integrated V2.6–V3.0.0 Freight Domain, Tail-Risk, Forecasting, Engineering Hardening, and Six-Page UI Audits*

> **Epistemic & Scope Notice.** All quantitative experiments in this study are retrospective historical reanalyses of the public Kaggle DataCo Supply Chain Dataset (2015–2018) paired with explicitly labeled illustrative Tianjin–Europe sample freight rates, capacities, approval thresholds, and synthetic disruption parameters. No proprietary commercial records, live carrier rate cards, production deployments, or realized enterprise financial returns are claimed. Negative empirical findings are preserved in full alongside positive results.

---

## 1. Abstract

International ocean freight forwarding coordinators routinely manage shipment disruptions—including carrier rollovers, peak-season booking surges, container slot reductions, freight rate spikes, and pre-cutoff blank sailings—under tight daily budgets, tiered human approval rules, and severe demand uncertainty. This paper presents **ChainCopilot**, an end-to-end predictive, prescriptive, and human-in-the-loop decision-support framework integrating calibrated shipment delay classification, actionable TreeSHAP explainability, constraint-programming (CP-SAT) batch rerouting, two-stage stochastic and Conditional Value-at-Risk ($\text{CVaR}_{0.95}$) contingency capacity planning, and de-branded domain modules for read-only carrier slot monitoring and three-dimensional Less-than-Container-Load (LCL) consolidation.

A self-audit of the initial prototype uncovered test-set contamination in legacy $\text{CVaR}_{0.95}$ booking, where Stage-1 scenario generation read 64 test source days covering 4,272 orders (and ranked all 147 test days / 9,766 orders) prior to evaluation. Rebuilding the protocol under strict chronological isolation—trimming boundary dates and enforcing a seven-day label maturity gap exceeding the six-day maximum shipping lag—partitions the 65,752 cleaned unique DataCo orders into zero-overlap Train (796 days, 45,467 orders), Validation (172 days, 9,817 orders), and Test (147 days, 9,766 orders) cohorts. Across five disruption scenarios, controlled ablations yield both positive and cautionary negative findings: (i) a clean single-factor ablation (`A–G` plus `D+_cap`/`D+_half`) proves that **100.00%** of `E - D` cost savings (`-$100,896.23` nominal; `-$231,650.58` surge; `-$242,983.35` slot reduction) stems from paid standby capacity (`standby = 24`, `$192/day`) and **0.00%** from V2.5's 63-day mean forecast; (ii) strictly causal rolling forecasters (`seasonal_ewma`, `lag_ridge`, `lag_poisson`) reduce exception-count MAE (`6.479 → 5.548–6.145`) across DataCo's October 2017 shift but worsen surge and slot-reduction costs (`+$31.36` to `+$109.53/day`) due to asymmetric shortage costs; (iii) default bounds lock all $\alpha \in [0, 1]$ to the `standby = 24` corner (`$63.38/$523.97` marginal gain vs. `$8` fee), while enforcing strict HiGHS `mip_rel_gap = 0.0` eliminates `8/45` suboptimal solutions at `+1.45 ms` overhead; (iv) adding a training-only Bernoulli cancellation prior and relaxing upper bounds (`ub = 100`) turns `demand_surge` margin positive (`+0.51%` to `+1.00%` vs. `-0.23%`), yet primary standby structurally fails to beat the static heuristic in `sailing_cancellation` (`0/15` regimes); and (v) removing same-day batch lookahead degrades policy `E` by `+$2,365.73/day` (`-12.30 pp` fulfillment) under unpaced intraday arrivals. Core solvers run under 15 ms (`N = 100` CP-SAT `6.29 ms`; `S = 64` HiGHS `10.65 ms`), the V3.0.0 build reduces entry JavaScript by `93.0%` (`935.44 kB → 65.68 kB`), and an anonymous practitioner validation protocol is finalized pending field collection.

---

## 2. Introduction

Global containerized trade relies heavily on ocean freight forwarders who act as operational intermediaries between shippers, customs brokers, container freight stations (CFS), and ocean carriers. Unlike textbook deterministic network flow models, day-to-day export forwarding operations unfold under coupled operational and financial uncertainties. Primary ocean carriers frequently impose sudden space reductions or container rollovers 48–72 hours prior to container yard (CY) cut-off; seasonal booking surges can double intraday shipment volume; spot ocean freight rates and air-freight conversion surcharges spike nonlinearly during port congestion; and carriers announce blank sailings (vessel cancellations) that invalidate pre-allocated vessel slots and force rapid re-routing or manual container stripping.

Frontline export operators (OPs), customer service coordinators (CS), and shift supervisors face four intertwined decision bottlenecks:
1. **Fragmented Risk Visibility:** Delay risk is often assessed heuristically by lane or service tier without calibrated probabilities or transparent separation between *actionable levers* (such as upgrading service tier or shifting carriers before cut-off) and *immutable contextual drivers* (such as payment method, destination geography, or order arrival hour).
2. **Myopic Rule-Based Triage:** Under time pressure, coordinators commonly apply first-come-first-served triage rules or greedy single-order switches. When shared daily remediation budgets, carrier slot pools, and supervisor/manager approval quotas bind simultaneously, local myopic choices can exhaust scarce resources on low-exposure orders and leave high-value priority shipments unresolved.
3. **Opaque Contingency Capacity Contracting:** Forwarders must decide *ex ante* whether to pay fixed daily reservation fees for standby slots, alternate-carrier allocations, spot options, or air-freight block space before daily disruption realizations are observed. Naive forecasting or uncalibrated risk weights can either overpay for stranded buffers (particularly during blank sailings) or under-reserve during demand surges.
4. **Disconnected Physical, Commercial, and Governance Workflows:** Optimization outputs rarely respect real-world operational constraints—such as LCL 3D container geometry, rear-door loading apertures, Center-of-Gravity (CoG) safety limits, customs master/house manifest linkage gates, read-only carrier portal compliance, and mandatory human sign-off tiers.

Motivated by these operational realities while strictly excluding any proprietary enterprise data or corporate branding, this paper investigates the following research questions:
- **RQ1 (Predictive Calibration & Identification):** How well do calibrated tree-based delay models perform under strict temporal separation, what structural artifacts (such as clock cut-offs, label proxies, and category drift) limit counterfactual causal interpretation, and how do strictly causal rolling demand forecasters behave when coupled to downstream capacity booking?
- **RQ2 (Joint Optimization vs. Paid Buffers vs. Tail Risk):** Under strict out-of-sample isolation, how much economic value comes from joint combinatorial optimization (`CP-SAT`), how much comes from pre-booked paid contingency capacity (`D+`), and under what exact structural conditions does risk-averse $\text{CVaR}_{0.95}$ optimization separate from risk-neutral or mean-forecast booking?
- **RQ3 (Robustness, Solver Fidelity, and Online Execution):** Where do optimization conclusions reverse across budget, capacity, penalty, and tariff regimes; how do MIP solver tolerances and training-period blank-sailing priors alter Stage-1 decisions; and how severely does removing same-day batch lookahead degrade performance under sequential intraday arrivals?
- **RQ4 (Industry Workflow Integration):** How can predictive and prescriptive solvers be embedded into an auditable, low-latency, human-in-the-loop freight forwarding platform alongside read-only slot monitoring and 3D LCL consolidation without sacrificing scientific honesty?

The primary contributions of this work are fourfold:
1. **Leakage Discovery and Auditable Isolation Architecture:** We document a concrete 4,272-order test-set contamination bug in our earlier $\text{CVaR}_{0.95}$ prototype and establish a reproducible chronological isolation protocol (seven-day label maturity gap, SHA-256 content digests, test-file mutation invariance unit tests, and non-fallback API provenance).
2. **Mechanism-Level Prescriptive Diagnostics:** Rather than stopping at aggregate headline tables, we perform clean single-factor capacity-vs.-forecast ablations, exact LP/MILP shadow-price corner diagnostics, HiGHS strict-gap (`mip_rel_gap = 0.0`) audits, probability-weighted Bernoulli blank-sailing priors, six-dimensional sensitivity sweeps with sign-reversal brackets, and intraday online arrival simulations—reporting all negative findings transparently.
3. **Exact-PMF and Multi-Wave Stochastic Benchmarking:** We prove mathematical equivalence (bounded strictly by `0.50¢` integer rounding across `1,084` instances) between explicit Monte Carlo Sample Average Approximation (MC-SAA) and analytical Exact-PMF CP-SAT for scalar wave recourse, while clearly separating validation-selected parameter transfer (`λ = $2,500`) from exploratory test references (`λ = $600`).
4. **Production-Grade Modular System Design:** We deliver a fully tested FastAPI + React/Vite architecture with sub-15 ms core solver latencies, `93.0%` entry bundle reduction, de-branded **Carrier Capacity & Slot Radar** and **LCL 3D Consolidation Studio** modules, and a finalized anonymous practitioner validation protocol ready for empirical field administration.

---

## 3. Problem Formulation

### 3.1 Ten-Step International Export Freight Forwarding Workflow

ChainCopilot models export forwarding operations as a ten-step sequential workflow spanning commercial quotation, physical consolidation, predictive risk scoring, prescriptive disruption remediation, and mandatory human governance. Crucially, Step 5 (*Cargo Consolidation*) enforces the export LCL customs manifest gate: *Master Manifest Filing $\rightarrow$ Verify Receipt & Link House Manifests $\rightarrow$ Clear All House Bills $\rightarrow$ Terminal Gate-In Auto Arrival Report $\rightarrow$ Full-Container Release $\rightarrow$ Vessel Loading*. Any post-gate carrier switch or container stripping incurs operational friction and requires explicit human sign-off.

```mermaid
flowchart LR
    S1["1. Customer Inquiry (Copilot)"] --> S2["2. Quotation & Pricing (Radar, Copilot)"]
    S2 --> S3["3. Booking Confirmation (Copilot)"]
    S3 --> S4["4. Carrier Capacity Check (Radar)"]
    S4 --> S5["5. Cargo Consolidation & LCL Manifest Gate (LCL Studio)"]
    S5 --> S6["6. Delay Risk Prediction (XGBoost + SHAP)"]
    S6 --> S7["7. Exception Triage (Radar, LCL, Copilot)"]
    S7 --> S8["8. Prescriptive Optimization (CP-SAT + CVaR95)"]
    S8 --> S9["9. Tiered Human Approval (Auto / Supervisor / Manager)"]
    S9 --> S10["10. Post-Shipment Review & Drift Audit"]
```

### 3.2 Predictive Delay Classification, Calibration, and Actionable SHAP

Let each unique order $i \in \{1, \dots, N\}$ arriving at timestamp $t_i$ be represented by pre-dispatch features $\mathbf{x}_i = (\mathbf{x}_i^{\text{act}}, \mathbf{x}_i^{\text{ctx}})$, where $\mathbf{x}_i^{\text{act}}$ contains controllable service-tier levers (`Shipping Mode` and its deterministically coupled `Days for shipment (scheduled)`) and $\mathbf{x}_i^{\text{ctx}}$ contains 16 immutable contextual attributes (region, market, product category, department, customer segment, payment type, quantity, sales value, discount rate, unit price, coordinates, order month, day-of-week, order hour, and line-item count). The binary outcome $y_i \in \{0, 1\}$ denotes DataCo's late-delivery risk flag.

A gradient-boosted decision tree ensemble $f_\theta(\mathbf{x}_i)$ outputs raw log-odds scores, which are mapped to calibrated delay probabilities via non-parametric isotonic regression $g_{\text{iso}}$ fitted strictly on the held-out chronological validation split:
$$\hat{p}_i = g_{\text{iso}}\!\left(\sigma(f_\theta(\mathbf{x}_i))\right) \in [0, 1].$$
Because $g_{\text{iso}}$ is monotonic, it preserves ranking (ROC-AUC up to step-function ties) while reducing probability miscalibration measured by Brier score and 10-bin Expected Calibration Error (ECE). For interpretability, TreeSHAP decomposes raw model log-odds into additive attributions $\phi_j(\mathbf{x}_i)$ grouped explicitly into actionable ($\sum_{j \in \mathcal{A}} \phi_j$) versus contextual ($\sum_{j \in \mathcal{C}} \phi_j$) contributions so coordinators distinguish controllable tier effects from structural lane or clock risk.

### 3.3 Deterministic Multi-Order CP-SAT Allocation and Six-Action Exception Remediation

ChainCopilot implements two complementary deterministic combinatorial models solved in exact integer arithmetic via Google OR-Tools CP-SAT:

1. **Tier-Upgrade Batch Rerouting (`src/reasoning/optimizer.py`):** Given a cohort of orders $i \in \mathcal{I}$ and shipping tiers $m \in \mathcal{M} = \{\text{Standard}, \text{Second}, \text{First}, \text{Same Day}\}$ with unit fees $c_m \in \{0, 14, 28, 52\}$ USD and capacities $K_m \in \{60, 35, 35, 8\}$ slots, binary variable $x_{i,m} \in \{0,1\}$ selects whether order $i$ stays at its booked tier $m_0(i)$ or upgrades ($m \succeq m_0(i)$) subject to cut-off hour eligibility. Each assignment's exact integer-cent loss is:
$$\text{Loss}_{i,m}^{\text{cents}} = \text{round}\!\left(100 \cdot \left[\Delta c_{i,m} + \hat{p}_{i,m} \cdot \text{round}(\text{Sales}_i \cdot \rho, 2)\right]\right),$$
minimized subject to $\sum_m x_{i,m} = 1$, shared daily upgrade budget $\sum_{i,m} \Delta c_{i,m} x_{i,m} \le B$, tier capacities $\sum_i x_{i,m} \le K_m$, and per-market upgrade caps ($\le 3$ upgrades per market).

2. **Six-Action Freight Exception Remediation (`src/reasoning/remediation.py`):** On an illustrative Tianjin–Europe ocean export lane (`CNTSN -> NLRTM/DEHAM`), daily arriving orders first undergo primary vessel allocation (capacity in slots and cubic meters, CBM). Unallocated exception orders $i \in \mathcal{E}_d$ choose exactly one action $a \in \{A, B, C, D, E, F, U\}$:
   - **A (Wait Primary Standby):** Wait for primary carrier slot release (`$0` extra freight, deterministic SLA delay).
   - **B (Switch Alternate Carrier):** Rebook onto an alternate contract ocean carrier.
   - **C (Buy Spot Ocean Slots):** Purchase spot market capacity (reserved contract pool or unreserved market rate).
   - **D (Defer to Next Weekly Sailing):** Roll cargo to next sailing (higher deterministic SLA penalty, especially on cancelled days).
   - **E (Split Shipment / Express Partial):** Split urgent portion from base ocean lot.
   - **F (Sea-to-Air Conversion):** Expedite lightweight high-priority cargo via air freight (`$45` surcharge floor, buying-cost credit, air-slot and chargeable-weight `kg` limits).
   - **U (Unresolved):** Leave shipment unfulfilled, incurring full unresolved penalty.

   Daily recourse minimizes integer-cent extra remediation cost, deterministic SOP-03 SLA delay penalty, expected probabilistic breach exposure, and unresolved penalties subject to:
   - Action slot pools (unreserved base pools plus Stage-1 pre-booked buffers: $K_A = K_A^0 + x_{\text{standby}}$ unless sailing is cancelled, in which case Action A is voided; $K_B = K_B^0 + x_{\text{alt}}$; reserved/unreserved $C$ and $F$ pools);
   - Air-freight chargeable weight ceiling ($\sum_{i} w_i x_{i,F} \le W_{\text{air}}^0 + x_{\text{air\_kg}}$);
   - Daily cash remediation budget $\sum_{i,a \neq U} \text{extra}_{i,a} x_{i,a} \le B_{\text{day}}$ (default `$1,200/day`, excluding fixed Stage-1 reservation fees);
   - Tiered governance quotas: Supervisor approvals ($\$35 < \text{extra} \le \$150$, cap `8/day`) and Regional Operations Manager approvals ($\text{extra} > \$150$, cap `4/day`).

### 3.4 Two-Stage Stochastic Programming (Exact-PMF / MC-SAA) and Rockafellar–Uryasev $\text{CVaR}_{0.95}$ MILP

**Wave Dispatch with Uncertain Remaining-Day Demand (`stochastic.py`, `validation.py`):** Under irreversible three-shift dispatch (wave closes at hours `07:59`, `15:59`, `23:59`), let $D$ be the uncertain remaining-day `Same Day` demand modeled via a Negative Binomial count distribution (capturing empirical overdispersion) and $R_{\text{SD}}$ be the remaining `Same Day` slots carried forward. Sample Average Approximation (MC-SAA) with $S$ Monte Carlo draws $D_s$ solves:
$$\min_{x, u \ge 0} \; S \cdot \sum_{i,m} \text{Loss}_{i,m}^{\text{cents}}\, x_{i,m} + \sum_{s=1}^{S} \lambda_{\text{cents}}\, u_s, \qquad \text{s.t. } u_s \ge D_s - R_{\text{SD}},\; u_s \in \mathbb{Z}_{\ge 0},$$
where $\lambda$ is the per-slot shortage recourse penalty. Because Stage-2 recourse depends only on the scalar integer $R_{\text{SD}} \in \{0, \dots, K_{\text{SD}}\}$, we also formulate **Exact-PMF CP-SAT**, replacing Monte Carlo scenarios with exact analytical expected shortage $\mathbb{E}[\max(0, D - r)]$ tabulated at each integer $r$, eliminating sampling variance completely.

**Pre-Booked Contingency Capacity under $\text{CVaR}_{0.95}$ (`cvar_stress.py`, `tail_cvar.py`):** Let Stage-1 pre-booked contingency capacity vector be $\mathbf{x} = (x_{\text{standby}}, x_{\text{alt}}, x_{\text{spot}}, x_{\text{air\_slots}}, x_{\text{air\_kg}})$ with integer slot variables, continuous air-weight coupling $x_{\text{air\_kg}} \le 450\, x_{\text{air\_slots}}$, and linear daily reservation fee $\mathbf{c}_{\text{res}}^\top \mathbf{x}$ (`$8`, `$18`, `$32`, `$95` per slot/day and `$0.35/kg/day`). Given $S$ training-derived scenarios with probabilities $\pi_s$ ($\sum_{s=1}^S \pi_s = 1$; uniform $\pi_s = 1/64$ at $p_{\text{cancel}} = 0$, or two-branch probability-weighted mixture over $128$ scenarios with $(1-p_{\text{cancel}})/64$ and $p_{\text{cancel}}/64$ for $p_{\text{cancel}} > 0$), Rockafellar–Uryasev linearization minimizes the convex mean–$\text{CVaR}_\beta$ objective ($\beta = 0.95$, risk weight $\alpha \in \{0.00, 0.50, 0.85\}$):
$$\min_{\mathbf{x}, \mathbf{y}_s, \eta, z_s \ge 0} \; \mathbf{c}_{\text{res}}^\top \mathbf{x} + (1 - \alpha) \sum_{s=1}^{S} \pi_s \tilde{L}_s(\mathbf{x}, \mathbf{y}_s) + \alpha \left( \eta + \frac{1}{1 - \beta} \sum_{s=1}^{S} \pi_s z_s \right)$$
$$\text{s.t.} \quad z_s \ge L_s(\mathbf{x}, \mathbf{y}_s) - \eta, \quad z_s \ge 0, \quad \mathbf{y}_s \in \mathcal{Y}_s(\mathbf{x}) \quad \forall s = 1, \dots, S,$$
where $L_s(\mathbf{x}, \mathbf{y}_s)$ is total Stage-2 operating loss in scenario $s$ (two aggregate order-size classes: `small` and `large` across actions A–F and unresolved), and $\tilde{L}_s = L_s - \text{base\_buy}_s$ omits the decision-independent expected base-buying constant $(1 - \alpha)\sum_s \pi_s \text{base\_buy}_s$ (`$22,539.74` at $\alpha = 0$). By translation equivariance of CVaR, deterministic reservation fees $\mathbf{c}_{\text{res}}^\top \mathbf{x}$ add directly outside $\eta$; all policy comparisons in Section 7 strictly evaluate full accounting total cost rather than raw MILP objectives.

### 3.5 LCL Three-Dimensional Extreme-Point Container Consolidation

For physical LCL export consolidation (`src/reasoning/lcl_consolidation.py`), given a set of cargo pieces $k \in \{1, \dots, M\}$ with dimensions $(l_k, w_k, h_k)$, mass $m_k$, fragility, stacking mode (`stackable`, `non-stackable`, `floor-no-load`, `top-only`), maximum stack layers, and top-load limit $M_k^{\text{top}}$, and an ISO dry container $C \in \{\text{20GP}, \text{40GP}, \text{40HQ}\}$ with internal dimensions $(L_C, W_C, H_C)$, rear-door aperture $(W_C^{\text{door}}, H_C^{\text{door}})$, and payload limit $P_C$, placements $(x_k, y_k, z_k)$ must satisfy:
1. **Interior & Door-Aperture Clearance:** $0 \le x_k, x_k + l'_k \le L_C$; $0 \le y_k, y_k + w'_k \le W_C$; $0 \le z_k, z_k + h'_k \le H_C$; and rear-door passage $w'_k \le W_C^{\text{door}}$, $h'_k \le H_C^{\text{door}}$.
2. **Non-Overlapping 3D AABB Geometry:** Pairwise disjoint interior axis-aligned bounding boxes for all placed pieces.
3. **Gravity Support & Transitive Load Propagation:** Every elevated piece ($z_k > 0$) requires bottom contact area ratio $\ge 0.72$ supported by non-fragile (or lightweight $\le 25\text{ kg}$ carton above fragile) bases, and the transitive cumulative mass propagated downward through the support Directed Acyclic Graph (DAG) must not exceed $M_j^{\text{top}}$ for any supporting piece $j$.
4. **Weight Balance & CTU Safety:** Total mass $\sum m_k \le P_C$; 3D Center of Gravity $(\bar{x}, \bar{y}, \bar{z})$ is audited against $\pm 22\%$ longitudinal offset, $\pm 14\%$ lateral offset, and $52\%$ vertical height thresholds, with topological loading steps guaranteeing zero gravity violations and CTU Code Annex 7 §2.3.8 dunnage recommendations (prohibiting unrestrained air bags at container doors).
5. **LCL vs. FCL Economic Breakeven:** Chargeable revenue tons are computed as $\text{W/M} = \max(\text{min\_wm}, \sum \text{CBM}_k, \sum m_k / 1000)$, comparing synthetic LCL total cost against feasible 3D-verified FCL container options (`20GP`, `40GP`, `40HQ`).

---

## 4. Data and Methodology

### 4.1 Public DataCo Dataset Cleaning and Leakage Blacklisting

All predictive and prescriptive evaluations rely on the public Kaggle DataCo Supply Chain Dataset (`data/raw/DataCoSupplyChainDataset.csv`, SHA-256 `fa6d022ed437155e...`). The raw table contains **180,519 line items**, which aggregate cleanly by `Order Id` into **65,752 unique orders** (`0` dropped conflicting-label orders, `0` dropped invalid dates). Automated leakage auditing (`src/data/leakage_audit.py`) permanently blacklists eight post-outcome fields—including `Days for shipping (real)`, `Delivery Status`, `shipping date (DateOrders)`, realized profit/benefit columns, and the target label—leaving 18 strictly pre-dispatch features. Across all 65,752 orders, `Shipping Mode` maps deterministically with zero mismatches to `Days for shipment (scheduled)`: `Same Day` (`0` days, 2,478 orders), `First Class` (`1` day, 7,049 orders), `Second Class` (`2` days, 8,929 orders), and `Standard Class` (`4` days, 27,570 orders in training distribution).

For offline CI and reproducible latency benchmarking without requiring the raw Kaggle download, ChainCopilot also provides a deterministic exact-schema synthetic generator (`seed = 42`, 12,000 generated orders with 1 injected multi-item conflict dropped $\rightarrow$ 11,999 unique orders: 8,399 train / 1,800 val / 1,800 test). Every experimental table in Section 7 explicitly discloses whether it was executed on the real public DataCo splits (`kaggle_dataco_real_csv`) or the offline benchmark fixture (`synthetic_dataco_schema_fallback`).

### 4.2 Discovery and Remediation of Legacy Test-Set Leakage (4,272-Order Contamination)

Chronological sorting of the 65,752 unique orders yields an initial 70%/15%/15% partition of 46,026 Train (`2015-01-01` to `2017-03-16 19:22`), 9,863 Validation (`2017-03-16 19:43` to `2017-09-05 12:38`), and 9,863 Test (`2017-09-05 12:59` to `2018-01-31 23:38`) orders. Two subtle leakage mechanisms were uncovered during our V2.4–V2.5 self-audits:
1. **Boundary-Day & Label-Maturity Overlap:** In the original ML split, `206` training shipments and `205` validation shipments had actual shipping timestamps on or after the subsequent split boundary, and both Train/Validation (`2017-03-16`) and Validation/Test (`2017-09-05`) shared calendar boundary dates.
2. **Legacy $\text{CVaR}_{0.95}$ Test-Set Booking Contamination (`cvar_stress.py`):** Code-level tracing of commit `95a77d0` (`cvar_isolation_95a77d0.md`) revealed that the legacy Stage-1 booking pipeline (`src/reasoning/cvar_stress.py:279–450`) directly invoked `_load_enriched_panel_cached`, reading `test.csv` to rank daily exception counts, sample 64 optimization source days, identify heavy-tail days, and compute `small`/`large` volume, weight, buying-cost quantiles, and mean unresolved penalties before evaluating the very same 147-day test panel. Under the default `seed = 2026` and `S = 64`, the sampled optimization scenarios directly consumed **64 distinct test source days covering 4,272 test orders**, while panel-wide ranking and tail selection inspected **all 147 interior test days (9,766 test orders)**. Consequently, the legacy frozen audit (`docs/audit/cvar_stress.json`) is strictly reclassified as a *test-informed historical simulation* rather than out-of-sample validation.

### 4.3 Strict Temporal Isolation Protocol and Seven-Day Label Maturity Gap

To eliminate both calendar overlap and test-informed optimization, our isolated protocol (`src/reasoning/cvar_isolation.py`, `tail_cvar.py`, `forecast_ablation.py`) enforces three hard boundaries:
1. **Interior-Day Trimming:** Remove the first and last boundary dates of each split so no split shares a calendar day.
2. **Seven-Day Label Maturity Gap:** Truncate the training split at least 7 calendar days prior to the first validation day—exceeding the `6`-day maximum recorded shipping duration in DataCo—ensuring training delivery outcomes have matured before validation begins.
3. **Lock-Before-Test-Read Execution:** Fit delay rates, generate the 64-scenario optimization ensemble (`PCG64`, `seed = 2026`), solve all candidate Stage-1 MILPs over $\alpha \in \{0.00, 0.50, 0.85\}$, and apply the fixed lexicographic validation selector (*minimum validation nominal daily $\text{CVaR}_{0.95}$ $\rightarrow$ minimum validation nominal mean cost $\rightarrow$ smallest $\alpha$*) strictly on Train and Validation. Test data (`test.csv`) are read for the first time only *after* Stage-1 bookings and hyperparameters are permanently locked, with paired test shocks driven by an independent RNG stream (`PCG64`, `seed = 2028`; validation stress stream `seed = 2027` reserved).

| Cohort | Date Range (Inclusive) | Interior Days | Unique Orders | Order-ID SHA-256 (Prefix) | Pairwise Day / ID Overlap |
|---|---|---:|---:|---|---:|
| **Train (Pre-Gap)** | `2015-01-02` – `2017-03-07` | 796 | 45,467 | `5c260e1a9c5d274b...` | `0 / 0` |
| **Validation** | `2017-03-17` – `2017-09-04` | 172 | 9,817 | `7e5ab49804171227...` | `0 / 0` |
| **Test (Locked)** | `2017-09-06` – `2018-01-30` | 147 | 9,766 | `c6fceb5f1da46a39...` | `0 / 0` |

### 4.4 Deterministic Reproducibility, Anti-Leakage Gates, and Provenance Governance

```mermaid
flowchart LR
    subgraph P1["1. Partition & Leakage Gate"]
        RAW["DataCo CSV (180,519 rows -> 65,752 orders)"]
        BL["Blacklist 8 Post-Outcome Columns"]
        ISO["7-Day Maturity Gap + Trim Boundary Dates"]
        RAW --> BL --> ISO
    end
    subgraph P2["2. Lock-Before-Test Protocol"]
        TR["Train Only (796d / 45,467 orders, seed=2026)"]
        VA["Val Only (172d / 9,817 orders, Nominal Selector)"]
        LOCK["Lock Stage-1 Buffers & Alpha"]
        TE["First Read: Locked Test (147d / 9,766 orders, seed=2028)"]
        ISO --> TR --> VA --> LOCK --> TE
    end
    subgraph P3["3. Verification & Provenance"]
        MUT["Test-Mutation Invariance Unit Tests"]
        REP["Independent Replay (5,145 Policy-Days Exact Match)"]
        PROV["SHA-256 Digests + Frozen vs Rebuilt Non-Fallback (HTTP 503)"]
        TE --> MUT
        TE --> REP
        TE --> PROV
    end
```

Four automated verification layers enforce scientific integrity:
- **Test-Mutation Invariance Tests (`tests/test_cvar_isolation.py`, `test_forecast_ablation.py`):** Automated tests intercept any read of `test.csv` prior to lock, destructively overwrite `test.csv` (and perturb future target dates to `n_small = 999, n_large = 999`), and assert bit-for-bit equality of fitted delay rates, 64-scenario ensembles (`optimization_ensemble_sha256 = d7213de4ba269dc8...`), Stage-1 bookings, validation scores, and selected $\alpha$.
- **Independent Process Replay (`docs/audit/replay_ablation_95a77d0.json`):** Running the complete 7-policy × 5-scenario × 147-day ablation (`5,145` constraint-checked policy-days and `105` paired comparisons) in two separate processes produced `non_timing_exact_match = true` across every metric, solver status, booking, and paired difference outside four wall-clock timing fields.
- **Zero-Fallback API Provenance (`src/reasoning/provenance.py`):** Every V2.4+ artifact embeds SHA-256 data digests and distinguishes `frozen_docs_audit` from `rebuilt_artifacts_dir`. Live `/api/cvar-isolation/summary` strictly returns HTTP `503 Service Unavailable` when isolated evidence is missing and never silently falls back to legacy `cvar_stress.json` (verified in `release_qa_05782e8.md`, matching `210/210` UI cells within `0.004` displayed units).
- **Preservation of Frozen Baselines:** Legacy `docs/audit/cvar_stress.json` remains byte-identical across all commits (SHA-256 `f8974e8e67068afe...`) for transparent before-and-after auditing.

---

## 5. Predictive Analytics

### 5.1 Classifier Benchmarks and Post-Hoc Isotonic Calibration

On the full held-out chronological test cohort (`9,863` unique orders, observed late rate `55.05%`), we benchmarked four classifiers (`artifacts/model_metrics.json`, `docs/audit/risk.json`): Logistic Regression, Random Forest, Raw XGBoost, and Validation-Calibrated Isotonic XGBoost, alongside two diagnostic refits (7-day maturity gap and constant-order-hour ablation).

| Model / Protocol (Test $N = 9,863$) | ROC-AUC $\uparrow$ | PR-AUC $\uparrow$ | F1 $\uparrow$ | Precision | Recall | Accuracy | Brier Score $\downarrow$ | ECE (10-bin) $\downarrow$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression (Baseline) | 0.7493 | 0.8207 | 0.6738 | 0.8506 | 0.5578 | 0.7026 | 0.1945 | 0.0204 |
| Random Forest | 0.7701 | 0.8328 | 0.6967 | 0.8563 | 0.5873 | 0.7185 | 0.1847 | 0.0235 |
| XGBoost (Raw) | **0.7732** | **0.8372** | **0.6974** | 0.8443 | **0.5941** | 0.7162 | 0.1830 | 0.0228 |
| **XGBoost (Isotonic Calibrated)** | 0.7729 | 0.8191 | 0.6969 | **0.8553** | 0.5880 | **0.7184** | **0.1827** | **0.0161** |
| *Diagnostic: 7-Day Gap Refit & Recalibrated* | 0.7707 | — | — | — | — | — | 0.1829 | 0.0104 |
| *Diagnostic: Constant Order Hour Refit* | 0.7385 | — | — | — | — | — | 0.1959 | 0.0090 |

Isotonic calibration fitted exclusively on the validation split lowers ECE by `-29.4%` (`0.0228 → 0.0161`) and improves Brier score (`0.1830 → 0.1827`) while preserving ROC-AUC (`0.7732 → 0.7729`). Enforcing the 7-day maturity gap (`45,626` train / `9,456` val) confirms that aggregate discrimination is nearly unchanged (`0.7707` AUC, `0.1829` Brier, `0.0104` ECE).

### 5.2 Actionable vs. Contextual TreeSHAP and Structural Diagnostics

Global TreeSHAP importance (`artifacts/model_metrics.json`) demonstrates that actionable service-tier variables dominate raw log-odds: `Days for shipment (scheduled)` (`0.7127` mean $|\text{SHAP}|$) and `Shipping Mode` (`0.6763`) exceed the leading contextual features `Type` (`0.3964`), `order_hour` (`0.1490`), `Longitude` (`0.0805`), `Order Item Product Price` (`0.0594`), `Order Item Discount Rate` (`0.0492`), `Latitude` (`0.0485`), `Order Region` (`0.0306`), and `Sales` (`0.0256`).

However, granular diagnostics (`docs/audit/risk.json`) uncover four critical structural limitations that prevent naive deployment of raw classifier counterfactuals:
1. **Deterministic Clock-Rule Dominance:** Within `Same Day` (`N = 539`), **0 of 252** pre-noon orders were flagged late, whereas **271 of 287** from-noon orders were flagged late (`94.4%`). Holding `order_hour` constant during training, calibration, and scoring collapses within-tier `Same Day` ROC-AUC from **`0.9918` to `0.4885`** and reduces exact `1 → 0` probability flips under `First Class → Same Day` rescoring from **540 / 1,513** down to **0**.
2. **Weak Within-Tier Discrimination on Volume Tiers:** `Standard Class` (`N = 5,888`, 59.7% of test orders) attains an intra-tier ROC-AUC of only **`0.5339`** (`Brier 0.2354`), and `Second Class` (`N = 1,923`) attains **`0.5479`** (`Brier 0.1772`). Overall ROC-AUC (`0.7729`) is therefore heavily driven by between-tier base-rate separation (`First Class` `95.04%` late vs. `Standard Class` `38.08%`) and the noon cut-off clock rule.
3. **Imperfect Service-Failure Label Proxy:** Of `2,855` cancelled orders in DataCo, **`1,650`** exceeded scheduled shipping days yet carried a `late_delivery_risk = 0` label.
4. **Severe Category Drift:** **`8,479`** test orders belong to product categories unseen in training, including **30 of 30** orders in the highest-risk showcase cohort.

### 5.3 Observational Confounding Audit (IPW and Doubly Robust AIPW)

To evaluate whether observed risk differences across tiers reflect observable covariate confounding, we fitted a training-only multinomial logistic propensity score model strictly on contextual features (`docs/audit/causal_ipw_report.json`, clip bounds `[0.02, 0.98]`, `0.0%` clipping observed). For `Same Day`, effective sample size was `527.2 / 539` with maximum inverse weight `27.84`. For the key `First Class` (`n = 1,513`) $\rightarrow$ `Same Day` (`n = 539`) transition, `0.33%` of test contexts fell outside the common pair-score range `[0.1831, 0.4245]`, and maximum absolute Standardized Mean Difference (SMD) remained **`0.224`** after weighting (`0.2344` before). The resulting contrasts—naive unadjusted **`-44.76 pp`**, XGBoost associational **`-46.97 pp`**, normalized IPW **`-42.68 pp`**, and doubly robust AIPW **`-48.00 pp`** (200-draw order bootstrap 95% CI **`[-49.88, -46.24] pp`**, holding nuisance models fixed)—remain strictly **associational**: switching shipping modes in DataCo simultaneously alters the promised deadline, and unmeasured customer urgency, lane congestion, and capacity selection cannot be ruled out.

### 5.4 Strictly Causal Rolling Demand Forecasting and the Asymmetric Shortage-Cost Paradox

DataCo exhibits a stark structural regime shift beginning in October 2017 (`docs/audit/forecast_ablation_05782e8.md`): mean daily exception orders (`n_exc`) decline from `28.36` in September 2017 (`4.12` small / `24.24` large) to `25.69` across October 2017–January 2018 (`25.42` small / `0.27` large), while overall daily order count rises from `~57` to `~68.5/day`. To test whether real causal demand forecasting improves Stage-1 capacity booking (replacing the artificial V2.5 `±0.10` risk-score proxy), we evaluated three strictly causal rolling forecasters tuned solely on validation RMSE—`seasonal_ewma` ($\alpha = 0.05, \gamma = 0.0$, val RMSE `5.0488`), `lag_ridge` ($\alpha = 100.0$, val RMSE `4.9625`), and `lag_poisson` ($\alpha = 10.0$, val RMSE `4.9351`)—against V2.5's static 63-day training mean (`v25_mean63`), plus two distribution-propagating variants (`E_ewma_dist`, `E_ridge_dist`).

| Forecaster (147 Test Days, `n_exc`) | Actual Mean | Pred Mean | MAE $\downarrow$ | RMSE $\downarrow$ | Bias | WAPE % | 90% PI Cov % | Mean Daily `standby` | Nominal $\Delta$ vs `E_v25` ($/d) | Surge $\Delta$ vs `E_v25` ($/d) | Slot Red. $\Delta$ vs `E_v25` ($/d) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `v25_mean63` (Static) | 26.14 | 30.24 | 6.479 | 7.929 | +4.095 | 24.78 | 65.31 | 24.00 | `+$0.00` | `+$0.00` | `+$0.00` |
| `seasonal_ewma` (Point) | 26.14 | 26.88 | **5.548** | **7.130** | +0.737 | **21.22** | 83.67 | 20.82 | `-$10.52` | **`+$90.91`** | **`+$109.53`** |
| `lag_ridge` (Point) | 26.14 | 27.24 | 6.145 | 7.751 | +1.098 | 23.51 | 82.31 | 20.69 | **`-$16.20`** | **`+$64.56`** | **`+$39.10`** |
| `lag_poisson` (Point) | 26.14 | 26.73 | 5.762 | 7.297 | **+0.590** | 22.04 | **85.71** | 20.61 | `-$14.68` | **`+$66.82`** | **`+$31.36`** |
| `E_ewma_dist` (Residual Dist.) | 26.14 | *(dist)* | *(dist)* | *(dist)* | *(dist)* | *(dist)* | *(dist)* | 22.62 | `-$6.23` | `+$15.53` | `+$12.83` |
| `E_ridge_dist` (Residual Dist.) | 26.14 | *(dist)* | *(dist)* | *(dist)* | *(dist)* | *(dist)* | *(dist)* | 21.15 | `-$15.69` | `+$56.52` | `+$18.39` |

**The Asymmetric Newsvendor Shortage-Cost Paradox:** Although all three causal models slash bias (`+4.095 → +0.590 to +1.098`), cut class-level `n_small`/`n_large` MAE by `3–9×` (`n_small` `18.294 → 5.814–6.306`; `n_large` `22.432 → 2.392–4.290`), and restore 90% PI coverage from `60.66%` to `81.97%–86.07%` post-shift, **higher point-forecast accuracy hurts downstream stress resilience**. Tracking the post-October mean downward causes deterministic MILP booking to shave daily standby capacity from `24` down to `20.6–20.8` slots, saving only `~$25–$27/day` in reservation fees (`-$10.52` to `-$16.20/day` net in nominal, or `0.05%–0.08%`) while sacrificing `-0.15` to `-0.22 pp` fulfillment and incurring `+$31.36` to `+$109.53/day` extra loss during `demand_surge` and `slot_reduction` (with `E_ewma` adding `+$486.22` and `+$727.32` to $\text{CVaR}_{0.95}$). Propagating empirical forecast residuals into Stage-1 stochastic scenarios (`E_ewma_dist`, mean `standby = 22.62`) curbs surge degradation by `83%` (`+$90.91 → +$15.53/day`) and trims surge $\text{CVaR}_{0.95}$ (`-$89.96`), yet still fails to dominate fixed full-cap booking (`standby = 24`) across all five regimes. This confirms a classical newsvendor lesson: when unit under-booking penalty exceeds unit reservation fee by an order of magnitude (`$63.38+` vs. `$8.00`), optimizing MSE/MAE point forecasts is misaligned with asymmetric operational loss.

---

## 6. Prescriptive Analytics

### 6.1 Deterministic Joint Optimization (CP-SAT) vs. Greedy Ranking

Before introducing contingency capacity booking, we tested whether joint combinatorial optimization outperforms benefit-per-dollar greedy ranking (`docs/audit/summary.json`, `docs/audit/rolling.json`) across 147 interior test days (9,766 orders, 15% sales penalty rate):
- **Public DataCo Cohort:** Both solvers achieved feasible solutions on `133/147` days (`14` days infeasible because pre-existing `Same Day` demand exceeded the 8-slot cap). At a `$250/day` budget, CP-SAT strictly beat greedy on **`7 of 133` comparable days** (45 days with different assignments), lowering total 133-day modeled loss by **`$124.16`** (`$250,115.53` vs. `$250,239.69`; `$118.97` on `6/133` days at `$110/day`). Greedy ran `~90×` faster (`0.021 ms` vs. `1.885 ms` median). On `2017-09-11` (`docs/audit/example.json`), greedy chose a higher ratio move (`ORD-67409`: `$88.50` net reduction for `$24`), whereas CP-SAT allocated the binding European upgrade slot to `ORD-67443` (`$136.36` net reduction for `$38`), creating a `$47.86` single-day gain.
- **Synthetic Tight-Budget Stress Cohort:** Resampling sales from $\text{Lognormal}(\log 450, 0.8)$ across three markets amplified combinatorial coupling, raising CP-SAT wins to **`22/133` days** (`$526.91` savings at `$110/day`) and **`34/133` days** (`$654.41` savings at `$250/day`). Across all four comparisons, however, exposure-weighted CP-SAT yielded slightly higher mean predicted late rates (`+0.02` to `+0.14 pp`), demonstrating that service-level targets require explicit risk constraints.

### 6.2 Multi-Wave Irreversible Dispatch, Exact-PMF vs. MC-SAA, and Parameter-Transfer Disclosure

In realistic three-wave dispatch (`07:59`, `15:59`, `23:59`; `docs/audit/stochastic.json`, `docs/audit/validation.json`), remaining-day `Same Day` arrivals exhibit strong overdispersion (`var/mean = 3.86` after `07:59`; `4.90` after `15:59`) and moderate train-to-test distribution drift (`+31.4%` mean shift at `07:59`, `PSI = 0.1042`; `+50.4%` at `15:59`, `PSI = 0.1072`). Walk-forward adaptive Negative Binomial forecasters (`rolling_90d`: Wave-1 CRPS `1.5428`, P90 coverage `91.8%`; `ewma` 30d half-life: CRPS `1.5467`, P90 `91.8%`) restore nominal calibration compared with static training fits (`1.5563`, P90 `86.4%`).

Auditing **Exact-PMF CP-SAT** against explicit MC-SAA (`1,084` instances: `1,000` random + `24` exhaustive brute-force + `60` tie boundaries) verified `saa_vs_bruteforce_max_float_gap_cents = 0.0`, `exact_pmf_vs_bruteforce_int_max_gap_cents = 0.0`, and cent-rounding error strictly bounded by `0.50¢` (`mean_abs = 0.140¢`, `1/1,084 = 0.09%` tie flips). Across 30 seeds (`S = 16 → 512` at $\lambda = \$600$), upgraded-order Jaccard consistency rose from `0.8839` to `0.9866`, while Exact-PMF eliminated MC variance completely in `1.39 ms/wave`. Static quantile reserves (`p75/p85/p90/p99`) appeared on the online Pareto frontier in **`0/30` seeds** (`p95` in `1/30`).

**Mandatory Validation-Selected vs. Exploratory Disclosure:** Strict adherence to validation-only hyperparameter selection exposes real parameter-transfer risk (`docs/audit/validation.json`):

| Wave Policy Category (129 Common Paired Days / 147 Total) | Completed Days | Paired Loss (USD) | $\Delta$ vs. Static P90 (Calendar 7d Block 95% CI) |
|---|---:|---:|---|
| **Validation-Selected Exact-PMF (`expanding_window`, $\lambda = \$2,500$)** | **133 / 147** | **$270,246.88** | **`+$1,954.78 [+$878.25, +$2,857.24]`** |
| Static Reserve Baseline (Empirical Train P90 + CP-SAT) | 132 / 147 | $268,292.10 | `$0.00` |
| *Exploratory Reference (not val-selected; `expanding_window`, $\lambda = \$600$)* | 133 / 147 | $268,092.34 | `-$199.76 [-$1,155.99, +$342.33]` |
| Unreserved Wave CP-SAT ($\lambda = \$0$) | 129 / 147 | $267,357.22 | `-$934.88` *(val-selected vs Wave CP: `+$2,889.66 [+$1,149.34, +$4,779.22]`)* |
| Full-Day Oracle CP-SAT *(hindsight reference)* | 133 / 147 | $264,729.26 | `-$3,562.84` |

Because validation contained extreme tail days, maximizing validation completion selected a conservative $\lambda = \$2,500$, which transfers to test with `+1` completed day at strictly higher cost (`+$1,954.78`), whereas exploratory $\lambda = \$600$ achieves `133/147` days at `-$199.76` with a 95% calendar-preserving block bootstrap CI spanning zero.

### 6.3 Rockafellar–Uryasev $\text{CVaR}_{0.95}$ MILP Properties and Corner Plateau Diagnosis

In the isolated 64-scenario training audit (`docs/audit/cvar_isolation_95a77d0.md`), all three risk weights $\alpha \in \{0.00, 0.50, 0.85\}$—indeed every weight on the dense grid $\alpha \in [0.00, 1.00]$—booked the exact same corner vector $\mathbf{x}^* = (\text{standby} = 24, \text{alt} = 0, \text{spot} = 0, \text{air\_slots} = 0, \text{air\_kg} = 0.0)$ at `$192.00/day`. Our mechanism audit (`docs/audit/cvar_weight_diagnostic_95a77d0.md`) verified zero formula, unit, or solver implementation bugs (residual vs. full Rockafellar–Uryasev objective = `0.0` after restoring $(1-\alpha)\cdot \$22,539.7359$; closed-form vs. LP $\text{CVaR}_{0.95}$ diff $< 10^{-8}$) and identified **four structural causes** locking the corner plateau:

1. **Extreme Marginal Profitability at the Standby Cap (`ub_standby = 24`):** Increasing `standby` from `23 → 24` costs `$8.00/day` but reduces Stage-2 expected cost by **`$63.38/day`** (`7.92×` fee) and $\text{CVaR}_{0.95}$ by **`$523.97/day`** (`65.5×` fee), yielding net objective gains of `-$55.38` ($\alpha = 0$), `-$285.67` ($\alpha = 0.50$), and `-$446.88` ($\alpha = 0.85$). Because isolated training median exception volume (`30.5`, mean `31.47`) exceeds `base_wait(6) + ub_standby(24) = 30`, even risk-neutral $\alpha = 0$ saturates the upper bound. (By contrast, the legacy test-leaked ensemble had median `26.0` < `29`, artificially separating $\alpha = 0$ at `23` from $\alpha = 0.50/0.85$ at `24`.)
2. **Zero Shadow Price on Alternate Carrier (`alt`):** Across 63 nominal training scenarios, unreserved `base_alt = 8` already equals the daily supervisor approval cap (`8`); in the single surge tail scenario (`idx = 63`, `pool_multiplier = 0.5`, `base_alt = 4`), `cap_B` still has `3.77` slack slots because the `$1,200` budget and supervisor quota favor `yDl` over `yBl`. Thus `alt >= 1` yields $\Delta \mathbb{E}[L] = \Delta \text{CVaR}_{0.95} = \$0.00$ for `+$18/day`.
3. **Budget-Truncated Integer Gap on Spot (`spot`):** Under continuous LP relaxation, $\alpha = 0.50$ and $0.85$ *do* separate from $\alpha = 0.00$ (`spot = 0.0`), booking **`spot = 0.113574`** (bypassing the saturated supervisor cap via manager-approved `cCl_r = $337.17 > $150` in `idx = 63`, shadow price `dual(cap_Cr) = -$674.93`). However, the `$1,200` daily budget exhausts at `spot = 0.113574`, capping total $\text{CVaR}_{0.95}$ reduction at `-$23.95` ($\Delta \mathbb{E}[L] = -\$1.20$). The minimum integer purchase `spot = 1` costs `+$32.00/day`, forcing net objective changes positive (`+$30.80 / +$19.42 / +$11.46`) and collapsing `spot` back to `0`.
4. **Budget/Payload Block on Air & Absence of Cancellations in Training Scenarios:** In tail scenario `idx = 63`, a single air conversion surcharge (`$1,610.37`) exceeds the entire `$1,200` daily budget and single-order chargeable weight (`1,030.40 kg`) exceeds `450 kg/slot`, zeroing all air duals. Moreover, **`64/64`** baseline training scenarios had `cancelled = False`, blinding Stage-1 optimization to blank-sailing standby invalidation.

Controlled training-only counterfactuals (`cvar_weight_diagnostic_95a77d0.md`) confirm exact separation thresholds: raising `ub_standby: 24 → 100` separates `42` ($\alpha = 0, 0.50$) from `43` ($\alpha = 0.85$) at analytical threshold **$\alpha^* = 0.5766$**; raising `daily_budget` by just `$50` (`$1,200 → $1,250`) unlocks `spot = 1` for $\alpha = 0.85$ (`$1,300` unlocks it for $\alpha = 0.50$); raising `c_standby` to `$400` separates `(15, 23, 24)`; and marking just the single tail scenario `idx = 63` as `cancelled = True` immediately separates `(standby = 24, spot = 0 / 2 / 3)` across $\alpha \in \{0.00, 0.50, 0.85\}$.

### 6.4 HiGHS Strict MIP Relative Gap Tolerance (`mip_rel_gap = 0.0`) Remediation

During the `ub_standby = 100` counterfactual audit, we discovered a subtle numerical pitfall in `scipy.optimize.milp` (HiGHS): its default relative MIP gap of `1e-4` translates to a **`$2.8–$8.8`** optimality tolerance on `$28k–$88k` objectives—the exact same order of magnitude as the `$8/day` standby slot fee (`docs/audit/tail_cvar_05782e8.md`). Across the 7-point $\alpha$ sweep at `ub_standby = 100, budget = $1,200, p_cancel = 0.00`, default HiGHS terminated at suboptimal `standby = 43` instead of true optimal `42` at three risk weights (`α = 0.25`: `+$4.1525/day` error; `α = 0.50`: `+$0.9742/day`; `α = 0.57`: `+$0.0843/day`). Across the full 45-solve experimental grid (3 regimes × 5 $p_{\text{cancel}}$ × 3 $\alpha$), default `1e-4` produced **`8/45` suboptimal solutions** (`+$0.6284` to `+$2.0281/day` errors). Enforcing `options={"mip_rel_gap": 0.0}` matched `1e-9` across all 45 solves (`all_strict_1e9_match_strict_0 = True`), eliminating **`8/8`** suboptimalities while adding only **`+1.45 ms`** mean solve time (`16.90 ms` mean / `24.44 ms` max vs. `15.45 ms` / `23.40 ms` default).

### 6.5 Training-Period Tail Sailing Cancellation Prior: Structural Mechanism and Negative Result

To test whether exposing Stage-1 optimization to blank-sailing risk strictly on training data resolves `sailing_cancellation` underperformance (`docs/audit/tail_cvar_05782e8.md`), we modeled vessel cancellation as an independent Bernoulli prior $C \sim \text{Bernoulli}(p_{\text{cancel}})$ over $p_{\text{cancel}} \in \{0.00, 0.02, 0.05, 0.10, 0.15\}$. For $p_{\text{cancel}} > 0$, each of the 64 training source days expands into two branches—non-cancelled (weight $(1 - p_{\text{cancel}})/64$) and training-panel cancelled with 10-day Action D SLA delay (weight $p_{\text{cancel}}/64$)—yielding a 128-scenario probability-weighted $\text{CVaR}_{0.95}$ MILP solved with strict `mip_rel_gap = 0.0` across three capacity/budget regimes:
- **Regime 1 (Current Constraints: `ub = 24, budget = $1,200`):** At $p_{\text{cancel}} \in \{0.10, 0.15\}$, compound surge-plus-cancellation tail risk shifts $\alpha = 0.85$ to `(24, 0, 1)` (`$224/day`), differentiating from $\alpha = 0.00/0.50$ at `(24, 0, 0)`.
- **Regime 2A (`ub = 100, budget = $1,200`) & 2B (`ub = 100, budget = $1,300`):** Increasing $p_{\text{cancel}}$ to `0.10` and `0.15` induces risk-neutral $\alpha = 0.00$ to cut stranded standby bookings (`42 → 38 → 32` in 2A; `45 → 38 → 32` in 2B), while risk-averse $\alpha = 0.50/0.85$ retain high standby (`42/43` in 2A; `46/46` in 2B) to guard against the non-cancelled `2.2×` surge tail (`idx = 63`, `$167.8k` loss). Overall, **`12 of 15`** `(regime, p_cancel)` cells produced differentiated bookings across $\alpha$.

**Structural Negative Finding Preserved:** Despite genuine Stage-1 separation, **zero of 15** configurations beat the static heuristic on test `sailing_cancellation` mean cost or $\text{CVaR}_{0.95}$ (under either fixed $\alpha$ or validation-selected $\alpha$). Two mechanisms explain this structural boundary: (i) on pure blank-sailing days (every 3rd day, `pool_multiplier = 1.0`), pre-booked `standby` slots are completely voided while unreserved `base_alt = 8, base_spot = 6, base_next = 20` pools remain intact and already saturate the `$1,200/$1,300` daily budget and 8-approval supervisor cap, turning fixed reservation fees (`$192–$368/day`) into pure drag; and (ii) under the preset nominal-validation selector, all `15/15` regimes select $\alpha = 0.00$ because nominal validation contains no surge or cancellation shocks to reward high-$\alpha$ buffers.

### 6.6 Same-Day Batch Oracle vs. Intraday Online Arrival Mechanics

All V2.5 audits (`cvar_isolation`, `policy_ablation`, `sensitivity`) solve daily remediation in end-of-day batch mode (`oracle_batch`), seeing all orders arriving throughout the 24-hour day simultaneously. In real-time operations, coordinators process orders sequentially (`online_sequential`) or in intraday micro-waves (`online_wave_4h`, `online_wave_8h`) without knowing afternoon arrivals (`docs/audit/forecast_ablation_05782e8.md`). Without intraday budget pacing (e.g., dual shadow-price reservation or VIP budget fencing), early-morning orders greedily select high-unit-cost low-risk actions (B/C/E/F) that maximize single-order surplus, rapidly exhausting the `$1,200` daily budget. Afternoon and evening orders—including P1 VIP shipments—then arrive to an empty budget, stranding even pre-paid `standby = 24` slots and inverting the ranking of `E` versus unreserved `D`.

---

## 7. Experimental Results

To avoid conflating incompatible experimental scopes, every table below explicitly states its exact evaluation cohort, solver backend, and audit artifact source. All financial figures are modeled illustrative USD costs under fixed contracted selling revenue (`$3,103,176.99` across 147 nominal days / `9,766` orders, `$21,110.05/day`).

### 7.1 Isolated 147-Day × 5-Scenario Stress Validation and Three-Run Nominal Ledger Reconciliation

Table 7.1 reports the primary strictly isolated 147-day CP-SAT evaluation (`docs/audit/cvar_isolation_95a77d0.md`, runtime `33.27 s`, `fit_book_select = 2.46 s`, Stage-1 MILP times `[15.36, 11.00, 10.75] ms`). Validation selected $\alpha = 0.0$ (`$61,535.84` mean, `$82,607.77` $\text{CVaR}_{0.95}$ identical across $\alpha \in \{0.00, 0.50, 0.85\}$, tie-broken to smallest $\alpha$).

**Table 7.1 — Isolated 147-Day × 5-Scenario Stress Matrix (`cvar_isolation_95a77d0.md`, CP-SAT Backend)**

| Scenario | Policy | Mean Cost/d (USD) | $\text{CVaR}_{0.95}$/d (USD) | Fulfillment % | Unfulfilled % | Net Margin % | Gross Margin $\Delta$ (pp) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Nominal** | No Remediation | 22,450.10 | 83,512.19 | 60.65 | 39.35 | -6.35 | -26.69 |
| **Nominal** | Static Heuristic | 19,549.09 | 71,507.03 | 95.74 | 4.26 | 7.39 | -12.95 |
| **Nominal** | **Locked $\alpha = 0$ (= RN / .5 / .85)** | **19,279.31** | **67,741.43** | **98.20** | **1.80** | **8.67** | **-11.67** |
| **Demand Surge** *(1.56×/2.20×)* | No Remediation | 40,233.95 | 165,723.59 | 49.35 | 50.65 | -13.09 | -33.44 |
| **Demand Surge** | Static Heuristic | 36,373.09 | 150,412.58 | 76.60 | 23.40 | -2.24 | -22.59 |
| **Demand Surge** | **Locked $\alpha = 0$ (= RN / .5 / .85)** | **35,657.20** | **147,961.34** | **85.54** | **14.46** | **-0.23** | **-20.58** |
| **Slot Reduction** *(-50%)* | No Remediation | 24,463.43 | 91,338.02 | 43.07 | 56.93 | -15.89 | -36.23 |
| **Slot Reduction** | Static Heuristic | 21,894.99 | 79,735.72 | 73.19 | 26.81 | -3.72 | -24.06 |
| **Slot Reduction** | **Locked $\alpha = 0$ (= RN / .5 / .85)** | **20,591.27** | **74,674.32** | **95.44** | **4.56** | **2.46** | **-17.88** |
| **Freight Rate Spike** | No Remediation | 22,450.10 | 83,512.19 | 60.65 | 39.35 | -6.35 | -26.69 |
| **Freight Rate Spike** | Static Heuristic | 19,566.56 | 71,730.75 | 95.72 | 4.28 | 7.31 | -13.03 |
| **Freight Rate Spike** | **Locked $\alpha = 0$ (= RN / .5 / .85)** | **19,079.14** | **67,705.28** | **98.00** | **2.00** | **9.62** | **-10.72** |
| **Sailing Cancellation** | No Remediation | 23,699.06 | 88,527.36 | 47.27 | 52.73 | -12.26 | -32.60 |
| **Sailing Cancellation** | **Static Heuristic** | **20,834.57** | **77,834.01** | 83.71 | 16.29 | **1.30** | **-19.04** |
| **Sailing Cancellation** | Locked $\alpha = 0$ (= RN / .5 / .85) | 20,901.41 | 78,403.97 | **85.16** | **14.84** | 0.99 | -19.35 |

*Comparison with Legacy Test-Informed Simulation (`cvar_stress.json`):* Removing test-set leakage shifted `demand_surge` mean cost upward by `+$879.10/day` (`$34,778.10 → $35,657.20`) and $\text{CVaR}_{0.95}$ by `+$6,637.04/day` (`$141,324.30 → $147,961.34`), flipping modeled `demand_surge` net margin from positive (`+0.25%`) to negative (`-0.23%`)—demonstrating how test contamination can create illusory profitability.

**Table 7.2 — Exact Three-Run Nominal Horizon Ledger Reconciliation (147 Days, 9,766 Orders, 5,923 Primary Allocations, `$3,103,176.99` Fixed Revenue, `$28,224.00` Reservation Fees)**

Because three separate V2.5 audits evaluated the exact same nominal test orders, shock map, and `standby = 24` booking under slightly different daily recourse solver stopping rules, Table 7.2 reconciles their exact horizon ledgers (`docs/Technical-Report.md`):

| Audit Run & Solver Configuration | Buying (USD) | Remediation (USD) | SLA Penalty (USD) | Unresolved Penalty (USD) | Unresolved Orders | Horizon Total incl. Fees (USD) | Daily Mean (USD/d) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Isolated Selected** *(CP-SAT, `0.25s` wall-time, 0.5% gap)* | 2,395,330.30 | 166,807.86 | 110,692.36 | 133,003.42 | 176 | 2,834,057.94 | **19,279.31** |
| **Ablation G** *(CP-SAT, `0.25` det. work, seed 2026, 0.5% gap)* | 2,395,697.55 | 166,742.91 | 110,810.60 | 132,232.58 | 173 | 2,833,707.64 | **19,276.92** |
| **Sensitivity Locked** *(HiGHS MILP, float action coeffs)* | 2,395,935.05 | 167,227.59 | 110,455.06 | 131,964.42 | 169 | 2,833,806.12 | **19,277.59** |

The entire cross-run spread (`$350.30 / 147 = $2.3830/day` between Isolated and Ablation G; `$251.82 / 147 = $1.7131/day` between Isolated and Sensitivity; `$98.48 / 147 = $0.6699/day` between Sensitivity and Ablation G) reflects solver search/rounding differences on near-tied days (Ablation G reached `FEASIBLE` rather than `OPTIMAL` on `12` nominal, `7` surge, `9` slot-reduction, `35` rate-spike, and `9` cancellation days) and is never interpreted as a policy gain.

### 7.2 Clean Single-Factor Policy Ablation (`A–G` + `D+_cap` / `D+_half`)

Combining the seven-policy ablation (`policy_ablation_95a77d0.md`, runtime `112.29 s`) with the forecast-free capacity ladder (`forecast_ablation_05782e8.md`, exact V2.5 parity verified across all 5 scenarios) isolates every algorithmic component cleanly:
- **A:** No remediation, zero booking.
- **B:** Arrival-order business rule (`A→B→D→E→C→F` first feasible), zero booking *(distinct from legacy static heuristic)*.
- **C:** Global marginal-savings greedy ranking, zero booking.
- **D:** Daily CP-SAT optimization, zero booking.
- **`D+_half` / `D+_cap`:** Daily CP-SAT with fixed forecast-free standby buffers (`12` slots / `$96/day` and `24` slots / `$192/day`).
- **E / F / G:** Daily CP-SAT with HiGHS Stage-1 booking using 63-day mean forecast (`E`), 64-scenario risk-neutral SAA (`F`), and 64-scenario validation-selected $\text{CVaR}_{0.95}$ (`G`).

**Table 7.3 — Seven-Policy Nominal Ablation (`policy_ablation_95a77d0.md`) and Five-Scenario Attribution (`forecast_ablation_05782e8.md`)**

| Nominal Policy | 147-Day Total Cost (USD) | Daily Mean (USD/d) | Fulfillment % | Net Margin % | $\text{CVaR}_{0.95}$ (USD/d) | $\Delta$ vs. Previous Step (USD/d) |
|---|---:|---:|---:|---:|---:|---:|
| **A** (No Remediation) | 3,300,164.52 | 22,450.10 | 60.65 | -6.35 | 83,512.19 | — |
| **B** (Arrival-Order Rule) | 2,988,730.83 | 20,331.50 | 94.96 | 3.69 | 77,480.52 | `-2,118.60` (`B - A`) |
| **C** (Marginal Greedy) | 3,107,741.83 | 21,141.10 | 81.85 | -0.15 | 77,489.84 | **`+809.60`** (`C - B`, *negative*) |
| **D** (CP-SAT, Zero Booking) | 2,934,603.87 | 19,963.29 | 93.28 | 5.43 | 72,688.76 | `-1,177.81` (`D - C`) |
| **`D+_half`** (`standby = 12`, No Forecast) | 2,853,284.62 | 19,410.10 | 96.68 | 8.05 | 69,342.54 | `-553.19` (`D+_half - D`) |
| **`D+_cap`** (`standby = 24`, No Forecast) | **2,833,707.64** | **19,276.92** | **98.23** | **8.68** | **67,741.43** | `-133.18` (`D+_cap - D+_half`) |
| **E = F = G** (Mean / SAA / CVaR MILP) | **2,833,707.64** | **19,276.92** | **98.23** | **8.68** | **67,741.43** | **`$0.00`** (`E - D+_cap`, `F - E`, `G - F`) |

**Table 7.4 — Exact Attribution of `E - D` Cost Savings Across All Five Scenarios (`forecast_ablation_05782e8.md`)**

| Scenario | `E - D` Total $\Delta$ (USD) | Paid Capacity (`D+_cap - D`) | Forecast (`E - D+_cap`) | Paid Capacity Share % | Forecast Share % | Half-Cap (`D+_half - D`) Share % | `E - D` $\text{CVaR}_{0.95}$ $\Delta$ (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Nominal** | -100,896.23 | -100,896.23 | +0.00 | **100.00%** | **0.00%** | 80.60% | -4,947.33 |
| **Demand Surge** | -231,650.58 | -231,650.58 | +0.00 | **100.00%** | **0.00%** | 56.54% | -6,415.98 |
| **Slot Reduction** | -242,983.35 | -242,983.35 | +0.00 | **100.00%** | **0.00%** | 59.03% | -6,135.01 |
| **Freight Rate Spike** | -106,289.76 | -106,289.76 | +0.00 | **100.00%** | **0.00%** | 81.11% | -4,883.65 |
| **Sailing Cancellation** | -58,527.78 | -58,527.78 | +0.00 | **100.00%** | **0.00%** | 86.47% | -1,348.10 |

Two additional negative results emerge cleanly from Table 7.3–7.4: (1) marginal-savings greedy `C` incurs higher mean cost than simple arrival-order rule `B` in four of five scenarios (`+$809.60/d` nominal, `+$599.77/d` surge, `+$266.26/d` rate spike, `+$527.32/d` cancellation; only `-$62.88/d` better in `slot_reduction`), proving that added heuristic complexity does not guarantee improvement; and (2) `E`, `F`, and `G` produce identical daily outcomes across all five scenarios (`demand_surge` margin `-0.2836%`), providing zero evidence of incremental gain from the 64-scenario distribution or $\text{CVaR}_{0.95}$ selector at default bounds.

### 7.3 Six-Dimensional Parameter Sensitivity and Sign-Reversal Brackets

We conducted a one-factor sensitivity grid (`docs/audit/sensitivity_95a77d0.md`, HiGHS recourse backend, `299.158 s`, `170` unique evaluations across `18` factor-level settings × `5` scenarios × locked/reoptimized modes) over daily budget (`$600 / $1,200 / $1,800`), capacity scale (`0.5× / 1.0× / 1.5×`), deterministic SLA penalty scale (`0.5× / 1.0× / 1.5×`), additive delay-risk bias (`-0.10 / 0 / +0.10`), fixed $\alpha$ (`0.0 / 0.5 / 0.85`), and temporary spot/air procurement rate scale (`0.5× / 1.0× / 1.5×`). Only the `$600` budget altered Stage-1 reoptimization (`standby: 24 → 20`, `$160/day`), which saved `$1.02/day` nominally but *increased* `demand_surge` cost by `+$39.92/day` (`-1.34 pp` fulfillment) relative to keeping `standby = 24`.

**Table 7.5 — Observed Policy-vs.-Heuristic Sign-Reversal Brackets (`sensitivity_95a77d0.md`, HiGHS Backend; Negative $\Delta$ Favors Policy)**

| Factor & Perturbation | Scenario | Metric Reversed | Nominal-Param $\Delta$ vs. Heuristic | Perturbed $\Delta$ vs. Heuristic | Interpretation / Mechanism |
|---|---|---|---:|---:|---|
| **Budget** `$1,200 → $600` | `demand_surge` | Mean Cost / $\text{CVaR}_{0.95}$ | `-$717.84` / `-$2,181.39` | **`+$299.01` / `+$2,617.97`** *(reopt: `+$338.93` / `+$2,585.97`)* | Tight budget starves recourse (`72.40%` fulfillment, `-4.74%` margin); bracket `$600–$1,200`. |
| **Capacity** `1.0× → 1.5×` | `nominal` | Mean Cost | `-$271.50` | **`+$175.59`** *($\text{CVaR}_{0.95}$ stays `-$1,409.66`)* | Ample unreserved capacity lifts heuristic enough to reverse cost ranking (`9.94%` vs `10.78%` margin). |
| **Capacity** `1.0× → 0.5×` | `sailing_cancellation` | Mean Cost | `+$59.91` | **`-$656.42`** *($\text{CVaR}_{0.95}$ stays `+$159.26`)* | Severe base-pool scarcity makes optimization beat heuristic on mean cost even with cancellations. |
| **Budget** `$1,200 → $1,800` | `sailing_cancellation` | $\text{CVaR}_{0.95}$ | `+$530.17` | **`-$119.45`** *(mean cost stays `+$170.31`)* | Budget relief reverses cancellation tail-cost disadvantage. |
| **Risk-Score Bias** `0 → -0.10` | `sailing_cancellation` | Mean Cost / $\text{CVaR}_{0.95}$ | `+$59.91` / `+$530.17` | **`-$31.95` / `-$118.31`** | Scoring-surrogate sensitivity only (realized delay process unchanged). |
| **Temp. Procurement** `1.0× → 0.5×` & `1.5×` | `sailing_cancellation` | Mean Cost | `+$59.91` | **`-$221.82`** (`0.5×`) & **`-$15.58`** (`1.5×`) | Non-monotonicity from surrogate breach objective & `$45` air floor; precludes single linear threshold. |

No mean-cost or $\text{CVaR}_{0.95}$ sign reversals were observed on the SLA penalty (`0.5×–1.5×`) or risk-weight (`0.0–0.85`) grids. Additionally, nominal budget relief from `$1,200 → $1,800` raised nominal mean cost by `+$131.29/day` (`$19,277.59 → $19,408.88`) while lifting fulfillment `+0.72 pp` (`98.27% → 98.99%`) and cutting $\text{CVaR}_{0.95}$ (`-$374.04/day`), highlighting non-monotonicity between surrogate recourse objectives and reported accounting cost.

### 7.4 Tail Cancellation Prior and Relaxed Bounds: Positive Demand-Surge Margin and Trade-Offs

Table 7.6 summarizes the isolated 147-day outcomes of introducing the training-period cancellation prior ($p_{\text{cancel}}$) and relaxing capacity/budget bottlenecks with strict HiGHS `mip_rel_gap = 0.0` (`docs/audit/tail_cvar_05782e8.md`, `418.88 s`, `70` unique scenario evaluations).

**Table 7.6 — Regime Comparison: Turning Demand-Surge Margin Positive vs. Nominal & Cancellation Trade-Offs (`tail_cvar_05782e8.md`)**

| Regime & Unique Stage-1 Booking `(st, alt, sp)` | Daily Fee (USD) | Triggering `(p_cancel, α)` | Nominal Mean / Margin | Demand Surge Mean / Margin | Slot Red. Mean / Margin | Sailing Cancel Mean / vs. Heur. / $\text{CVaR}_{0.95}$ |
|---|---:|---|---:|---:|---:|---:|
| **R1** (`ub=24, $1,200`): `(24, 0, 0)` | $192 | All `p ≤ .05`; `p ≥ .10, α ≤ .5` | `$19,279.31` / `8.67%` | `$35,657.20` / **`-0.23%`** | `$20,591.27` / `2.46%` | `$20,901.41` / `+$66.84` / `$78,403.97` |
| **R1** (`ub=24, $1,200`): `(24, 0, 1)` | $224 | `p ∈ {.10, .15}, α = .85` | `$19,311.57` / `8.52%` | `$35,695.08` / `-0.34%` | `$20,611.66` / `2.36%` | `$20,931.26` / `+$96.69` / `$78,435.97` |
| **R2A** (`ub=100, $1,200`): `(42, 0, 0)` | $336 | `p ≤ .05, α ≤ .5`; `p ≥ .10, α = .5` | `$19,413.12` / `8.04%` | `$35,354.78` / **`+0.62%`** | `$20,582.43` / `2.50%` | `$21,036.93` / `+$202.36` / `$78,543.43` |
| **R2A** (`ub=100, $1,200`): `(43, 0, 0)` | $344 | All `p`, `α = .85` | `$19,421.12` / `8.00%` | `$35,352.74` / **`+0.63%`** | `$20,590.43` / `2.46%` | `$21,044.93` / `+$210.36` / `$78,551.43` |
| **R2A** (`ub=100, $1,200`): `(32, 0, 0)` | $256 | `p = .15, α = .00` *(val-selected)* | `$19,332.60` / `8.42%` | `$35,394.63` / **`+0.51%`** | **`$20,530.30`** / `2.75%` | `$20,956.17` / `+$121.60` / `$78,463.43` |
| **R2B** (`ub=100, $1,300`): `(46, 0, 0)` | $368 | All `p`, `α ∈ {.50, .85}` | `$19,489.57` / `7.68%` | **`$35,218.85`** / **`+1.00%`** | `$20,625.70` / `2.29%` | `$21,095.41` / `+$280.67` / `$78,591.27` |
| **R2B** (`ub=100, $1,300`): `(32, 0, 0)` | $256 | `p = .15, α = .00` *(val-selected)* | `$19,378.37` / `8.20%` | `$35,266.45` / **`+0.87%`** | **`$20,521.48`** / `2.79%` | `$20,984.14` / `+$169.40` / `$78,479.27` |

Relaxing the artificial `standby ≤ 24` cap turns `demand_surge` net gross margin positive for the first time (`+0.51%` to `+0.63%` in Regime 2A; `+0.87%` to `+1.00%` in Regime 2B, raising surge fulfillment from `85.54%` up to `90.51%`). Adding the $p_{\text{cancel}} = 0.15$ prior creates a balanced Pareto compromise under risk-neutral selection (`standby = 32`): relative to `(42, 0, 0)` in Regime 2A, it recovers `-$80.52/day` in nominal and `-$80.76/day` in `sailing_cancellation` while retaining positive `+0.51%` surge margin and lowering `slot_reduction` cost to `$20,530.30/day`. Conversely, adding `spot = 1` under Regime 1 (`α = 0.85`, `+$32/day`) strictly increases costs in all five scenarios (`+$32.26/day` nominal, `+$29.85/day` cancellation) for negligible (`+0.02–0.05 pp`) fulfillment gain.

### 7.5 Five-Fold Expanding-Window Walk-Forward Stability and Intraday Online Degradation

**Walk-Forward Stability (`forecast_ablation_05782e8.md`):** Partitioning the 147 test days into five chronological folds (`30 / 30 / 29 / 29 / 29` days) and strictly refitting delay rates and Stage-1 bookings before each fold (maintaining a 7-day label maturity cutoff: `2017-08-30` through `2017-12-26`) confirms minimal delay-rate drift (`max_abs_drift` `0.0035–0.0052` across folds). Both `wf_mean_book` and `wf_cvar_selected` remained locked at `standby = 24` ($\alpha = 0.00$) across all five folds, matching `wf_E_static_book_refit_rates` with `$0.00/day` difference in every scenario (`$19,276.78/day` nominal vs. `$19,276.92/day` static `E`). Meanwhile, `wf_ewma_point` dropped standby down to `19.4–20.9` in Folds 2–5, reproducing the same stress degradation (`$35,761.10/day` vs. `$35,681.68/day` in `demand_surge`).

**Intraday Online Arrival Degradation:** Table 7.7 quantifies the operational penalty of removing same-day batch lookahead (`oracle_batch`) across four arrival granularities (`online_wave_8h`, `online_wave_4h`, `online_sequential`), verified for strict zero-lookahead invariance (truncating orders after `11:00` leaves `00:00–11:00` decisions unchanged).

**Table 7.7 — Intraday Online Arrival Degradation vs. Same-Day Batch Oracle (`forecast_ablation_05782e8.md`, 147 Days)**

| Scenario | Base Policy | Arrival Mode | Daily Mean (USD/d) | $\Delta$ vs. Oracle (USD/d) | 147-Day $\Delta$ (USD) | $\Delta$ $\text{CVaR}_{0.95}$ (USD/d) | Fulfillment % ($\Delta$ pp) | Unresolved Orders (P1 VIP) |
|---|---|---|---:|---:|---:|---:|---:|---|
| **Nominal** | **D** | `oracle_batch` | 19,963.29 | — | — | — | 93.28% | 656 (125) |
| **Nominal** | **D** | `online_sequential` | 21,587.96 | **`+1,624.67`** | `+238,826.81` | `+7,808.45` | 84.48% (`-8.81 pp`) | 1,516 (314) |
| **Nominal** | **E** | `oracle_batch` | 19,276.92 | — | — | — | 98.23% | 173 (40) |
| **Nominal** | **E** | `online_wave_8h` | 21,352.73 | `+2,075.81` | `+305,143.45` | `+11,361.71` | 87.81% (`-10.41 pp`) | 1,190 (253) |
| **Nominal** | **E** | `online_wave_4h` | 21,489.94 | `+2,213.02` | `+325,314.24` | `+12,013.14` | 86.94% (`-11.28 pp`) | 1,275 (275) |
| **Nominal** | **E** | **`online_sequential`** | **21,642.66** | **`+2,365.73`** | **`+347,762.98`** | **`+12,947.78`** | **85.93% (`-12.30 pp`)** | **1,374 (284)** |
| **Demand Surge** | **E** | `online_sequential` | 39,191.60 | **`+3,514.99`** | `+516,703.07` | `+14,421.20` | 66.89% (`-18.62 pp`) | 5,473 (818) |
| **Slot Reduction** | **E** | `online_sequential` | 22,887.12 | **`+2,281.91`** | `+335,440.19` | `+11,954.54` | 84.62% (`-10.82 pp`) | 1,502 (319) |
| **Rate Spike** | **E** | `online_sequential` | 21,047.74 | **`+1,962.60`** | `+288,502.27` | `+12,452.89` | 90.72% (`-7.27 pp`) | 906 (239) |
| **Sailing Cancel** | **E** | `online_sequential` | 22,991.35 | **`+2,091.75`** | `+307,486.70` | `+7,633.55` | 72.73% (`-12.47 pp`) | 2,663 (423) |

Notably, even 8-hour micro-batching (`online_wave_8h`) still forfeits `+$2,075.81/day` (`-10.41 pp` fulfillment) on policy `E` nominally, and unpaced `online_sequential` renders pre-booked `E` (`$21,642.66/day` nominal; `$22,991.35/day` cancellation) *more expensive* than unreserved `D` (`$21,587.96/day`; `$22,887.10/day`) because budget exhaustion strands pre-paid standby slots.

### 7.6 System Engineering Latency Benchmarks, Hybrid RAG Evaluation, and Frontend Bundle Split

To assess production readiness, we benchmarked the full FastAPI serving stack and solver kernels (`eval/benchmark_v28.py`, `v28_benchmark_05782e8.json`, `v28_engineering_audit_05782e8.md`) in an isolated ephemeral workspace (`synthetic_dataco_schema_fallback`, 11,999 unique orders, `seed = 42`, Apple M4 Pro 12-core / 48 GB RAM, Python `3.11.18`, ASGI `TestClient`; bootstrap timings: data prep `232.93 ms`, 4-model training `772.82 ms`, Chroma ONNX RAG index `299.04 ms`).

**Table 7.8 — V2.8 Reproducible API & Prescriptive Solver Latency Benchmark (`v28_benchmark_05782e8.json`)**

| Target Endpoint / Solver Kernel | Scale / Workload | Iter | p50 (ms) | p95 (ms) | Max (ms) | Throughput (ops/s) |
|---|---|---:|---:|---:|---:|---:|
| `GET /api/health` | Stateless health + artifact metadata | 30 | **1.233** | 1.503 | 1.580 | 791.36 |
| `GET /api/orders?limit=50` | 500 cached scored orders, page 50 | 20 | **1.305** | 1.566 | 1.588 | 742.00 |
| `GET /api/cvar-isolation/summary?source=frozen` | 5×6 frozen matrix (147d) + finite check | 20 | **1.691** | 2.023 | 2.028 | 569.22 |
| `POST /api/optimize/batch` | $N = 30$, budget `$250`, 4 constraint families | 15 | **17.881** | 18.580 | 18.858 | 56.01 |
| `GET /api/orders/{id}/inspect` | 1 order: Calibrated XGBoost + TreeSHAP + CFs | 20 | **26.429** | 28.056 | 28.422 | 38.11 |
| `POST /api/copilot/chat` *(offline)* | Lookup + SHAP + CP-SAT + Hybrid RAG | 12 | **51.659** | 54.985 | 56.082 | 19.16 |
| `GET /api/cvar-stress/simulate?mode=legacy` | Stratified 22d + HiGHS `S = 64` + 3-policy CP-SAT | 5 | **130.119** | 132.146 | 132.316 | 7.66 |
| `GET /api/cvar-stress/simulate?mode=isolated` | Uncached `lock_policy()` + 22d + 3-policy CP-SAT | 3 | **1,160.396** | 1,162.047 | 1,162.230 | 0.87 |
| **Kernel: OR-Tools CP-SAT (`N = 30`)** | 4 tiers, 4 constraint families (`OPTIMAL`) | 15 | **7.515** *(2.082 solver)* | 8.511 | 8.602 | 132.60 |
| **Kernel: OR-Tools CP-SAT (`N = 100`)** | API max, 4 tiers, 4 constraints (`OPTIMAL`) | 10 | **12.923** *(6.288 solver)* | 13.429 | 13.458 | 76.92 |
| **Kernel: HiGHS $\text{CVaR}_{0.95}$ MILP (`S = 64, α = .50`)** | 6 Stage-1 + 960 Stage-2 vars | 15 | **10.711** *(10.650 solver)* | 10.940 | 11.045 | 93.73 |
| **Kernel: HiGHS $\text{CVaR}_{0.95}$ LP (`N = 147`)** | 148 LP vars (`abs_diff vs closed-form = 0.0`) | 30 | **0.720** *(0.004 closed)* | 0.877 | 0.906 | 1,342.17 |

Core serving and optimization kernels are fast (`< 27 ms` p50 for SHAP inspection, `6.29 ms` solver p50 for `N = 100` CP-SAT, `10.65 ms` for `S = 64` HiGHS MILP), while benchmarking pinpointed an `8.9×` latency hotspot on `simulate?mode=isolated` (`1,160.40 ms` vs. `130.12 ms`) caused by uncached `lock_policy()` recomputation on every request.

- **Grounded Hybrid RAG Evaluation (`docs/audit/rag_eval_report.json`):** On a self-authored 50-query SOP ablation (`6` SOP documents, `18` sections, fixed *a priori* raw-score abstention thresholds: vector similarity `0.28`, BM25 `4.5`, local ONNX `all-MiniLM-L6-v2`), `hybrid_rrf` achieved **`100%` Recall@3** (`95%` Recall@1, `0.975` MRR, `0.0%` false abstention, `36.59 ms` p50) on 20 English paraphrased queries and `80%` Recall@3 on 5 multi-SOP queries (`70%` abstention on 10 out-of-scope queries). Honestly reported limitation: under offline English-only ONNX embeddings, cross-lingual Chinese queries (`15` cases) achieved only **`13.33%` Recall@3** (`86.67%` false abstention), requiring multilingual embeddings in production.
- **Historical Frontend Code-Splitting & Verification (`docs/audit/frontend_bundle_split_05782e8.md`):** Refactoring static imports in React 19 / Vite v6.4.6 into `React.lazy` + `Suspense` boundaries and an acyclic 5-vendor `manualChunks` DAG (`0` circular dependencies) reduced the entry `index-*.js` chunk by **`-95.2%`** (`935.44 kB → 45.17 kB`, gzip `269.24 kB → 16.92 kB`), cut the largest single JS chunk by **`-67.4%`** (`305.04 kB` `vendor-recharts`), cut initial HTML preload by **`-69.5%`** (`285.25 kB`), deferred `131.01 kB` of Copilot/Markdown code until tab switch, cleared Vite's `>500 kB` warning without altering the default threshold, and passed embedded browser verification with **`0` console errors**.
- **Test & Code-Quality Audit (`v28_engineering_audit_05782e8.md`):** On the `05782e8` baseline prior to full-stack integration, combined backend test suites achieved **`136 passed, 29 skipped, 0 failed`** (`81` existing CI-fixture passes + `55` new V2.8 robustness checks; plus `10` Slot Radar and `10` LCL Consolidation tests in isolated branches), with `44.2%` stdlib `sys.settrace` lower-bound statement coverage across 25 `src/` modules (`94.0%` `optimizer.py`, `93.5%` `predict.py`, `91.1%` `causal_ipw.py`, `24.4%` `api/main.py` prior to V2.8 tests).

> **V3.0.0 Post-Hardening Integration Addendum (`v27_v28_fullstack_integration.md`, `v28_benchmark_after_hardening.json`, `ui_signoff_codex.md`):** Following the `05782e8` engineering audit above, the integrated V3.0.0 full-stack release landed all prioritized P0/P1 hardening items without altering any frozen audit artifact or solver result:
> 1. **Fingerprint-Keyed `lock_policy` Cache Speedup:** Adding `@lru_cache` keyed strictly by `(resolved_path, st_ino, st_mtime_ns, st_size)` of `train.csv`, `val.csv`, and `raw_path` plus `(n_scenarios, backend)`—explicitly excluding `test.csv` from the cache key—cut `GET /api/cvar-stress/simulate?mode=isolated` p50 latency from **`1,160.40 ms` → `108.54 ms`** (`-90.6%`, `10.7×` faster, `9.21 req/s`) on 22d synthetic parity, and reduced real DataCo 37-day `simulate_isolated_stress` from `3,196.4 ms` cold to **`595.2 ms`** warm (`-81.4%`, `5.4×` faster).
> 2. **Mounted Routers, OpenAPI 3.1 & P0/P1 Reliability:** Mounting Slot Radar (`/api/v1/freight/*`) and LCL Consolidation (`/api/v1/lcl/*`) expanded `/openapi.json` to **26 paths** grouped under **7 semantic tags** with typed response models, request examples, HTTP `503` guards on missing artifacts (`/api/remediation/{day}`, `/api/copilot/chat`), `X-Request-ID` middleware, structured Python `logging`, Nginx `client_max_body_size 10m` / `proxy_read_timeout 120s`, `.dockerignore`, and `uv run --no-sync` (`docker compose config --quiet` exit `0`).
> 3. **Full Regression & Six-Page Maritime Precision UI Verification:** Under the real public DataCo configuration, the integrated backend test suite reached **`200 passed, 0 skipped, 0 failed`** (`ruff` `0` errors). The six-page V3.0.0 UI (`Executive Overview`, `Shipment Operations`, `Risk Intelligence`, `Decision Optimizer`, `Simulation Lab`, `AI Copilot`) passed Round 7 sign-off (`APPROVED`) with a responsive **72/28 LCL canvas-inspector split** (`829.44 / 322.56 px` at `1440px`), `30/30` narrow-screen LCL interaction checks plus a `201`-width sweep (`320–1920px`, `0` console/HTTP errors), and a Vite production build of `2,223` modules with **`0` chunk warnings** and largest chunk `vendor-recharts` at **`305.05 kB`**. The final V3.0.0 entry weighs `65.68 kB` (`25.07 kB` gzip).

---

## 8. Industry Application

### 8.1 Layered Production System Architecture

ChainCopilot separates data ingestion, calibrated prediction, combinatorial/stochastic optimization, freight domain engines, and human-in-the-loop review into five decoupled layers (`docs/architecture/system_architecture.md`), packaged for local one-click execution via Docker Compose (`frontend` Nginx on `:5173 → :80` proxying `/api/*` to FastAPI/Uvicorn `backend` on `:8000`, with pre-baked SQLite/Chroma seeds copied into named volumes so SOP markdown updates are never shadowed).

```mermaid
flowchart TB
    subgraph L1["1. Data & SOP Feeds"]
        D_RAW["Public DataCo / Synthetic Fallback"] --> D_PREP["Leakage Audit + 70/15/15 Split + 7d Gap"]
        D_SOP["Enterprise SOP Corpus (6 SOPs, 18 Sections)"]
        D_PREP --> D_DB["SQLite Operational DB"]
    end
    subgraph L2["2. Predictive & Causal Audit"]
        ML["Calibrated XGBoost + Actionable TreeSHAP"]
        IPW["IPW / AIPW Confounding Audit"]
        FC["Causal Rolling Forecasters (EWMA / Ridge / Poisson)"]
        D_PREP --> ML
        D_PREP --> IPW
        D_PREP --> FC
    end
    subgraph L3["3. Prescriptive Solvers"]
        CPSAT["OR-Tools CP-SAT (Batch & 6-Action Remediation)"]
        SAA["Exact-PMF & MC-SAA Wave Dispatch"]
        CVAR["HiGHS Rockafellar-Uryasev CVaR95 MILP (gap=0.0)"]
        ML --> CPSAT
        FC --> CVAR
        D_PREP --> SAA
    end
    subgraph L4["4. Freight Domain & Grounded Copilot"]
        RADAR["Carrier Slot Radar (Read-Only, Synthetic Codes)"]
        LCL["LCL 3D Consolidation Studio (Extreme-Point + CTU)"]
        COP["Hybrid RAG (BM25 + Vector) + Offline Fallback Copilot"]
        D_SOP --> COP
        CPSAT --> COP
        CVAR --> COP
    end
    subgraph L5["5. Serving & Human Governance"]
        API["FastAPI OpenAPI 3.1 (26 Paths, 7 Tags, Non-Fallback 503)"]
        UI["React 19 + Vite 6-Page Maritime Precision SPA (5-Part Cards)"]
        RADAR --> API
        LCL --> API
        COP --> API
        API <--> UI
    end
```

### 8.2 Integration into the Ten-Step Workflow and Three Core Operational Scenarios

To bridge quantitative solver outputs and real freight desks, ChainCopilot standardizes exception handoffs into a **five-part decision packet** (`src/reasoning/carrier_slot_radar.py`): *(1) What Happened $\rightarrow$ (2) Quantified Options Table (4 alternatives) $\rightarrow$ (3) Why Recommended $\rightarrow$ (4) Risks & Preserved Negative Findings $\rightarrow$ (5) Mandatory Human Approvals Checklist* (all approvals flagged `cannot_auto_execute = True`):

1. **Scenario 1 — Ocean Export Capacity Shortage / Rollover (`CNTXG → DEHAM`, 72h Pre-Cutoff):** Primary carrier drops to `SOLD_OUT`. Compares switching to alternate contract carrier (`OCEAN-BETA`, `+$210/FEU`, `+1d` ETD) vs. spot (`OCEAN-GAMMA`, `+$670/FEU`) vs. deferring (`+7d`). Grounded in V2.5 `slot_reduction` (`-50%`), where remediation lifts fulfillment from `43.07%` (`-15.89%` margin) to `95.44%` (`+2.46%` margin, `$20,591.27/day`), while explicitly flagging non-binding slot release races and LCL customs manifest re-linking overhead.
2. **Scenario 2 — Peak-Season Intraday Demand Surge (`1.56×–2.20×`):** Compares pre-booked standby (`24` slots, `$192/day`) + daily CP-SAT (`$35,676.61/day`, `85.50%` fulfillment) against zero-booking CP-SAT (`$37,252.46/day`, `75.03%`) and rule triage. Explicitly discloses negative findings on the card: net gross margin remains negative (`-0.23%` isolation / `-0.28%` ablation) at `ub = 24`, `E = F = G` hit the same corner cap, and `D → E` is driven by paid buffer capacity rather than forecasting.
3. **Scenario 3 — Pre-Cutoff Blank Sailing & Selective Sea-to-Air Triage (48h Pre-Cutoff):** Combines alternate ocean (`B`), split shipment (`E`), and selective lightweight VIP sea-to-air (`F`). Explicitly discloses the negative V2.5/V2.6 blank-sailing result: pre-booked primary standby (`24` slots) fails structurally when vessels cancel (`$20,901.41` vs. `$20,834.57` static heuristic; $\text{CVaR}_{0.95}$ `$78,403.97` vs. `$77,834.01`), requiring human supervisor review and written customer surcharge consent before executing air conversion.

### 8.3 De-Branded Carrier Capacity and Slot Radar (`carrier-slot-radar-v1.0`)

Extracting operational patterns from manual carrier-portal monitoring workflows while stripping 100% of carrier brand names, credentials, session tokens, and live URLs (`v26_carrier_slot_radar_05782e8.md`, `10/10` unit/API tests passing, `0` brand leaks), the **Carrier Capacity & Slot Radar** (`src/reasoning/carrier_slot_radar.py`, `src/api/radar_routes.py`, `CarrierSlotRadarPanel.tsx`) operates over synthetic carriers (`OCEAN-ALPHA` through `OCEAN-DELTA`) with strict read-only safety contracts (`read_only_monitoring = True`, `auto_booking_enabled = False`):
- **Canonical Normalization:** $O(1)$ bilingual UN/LOCODE port resolution (`normalize_port`) and container equipment canonicalization (`40HC` / `40ft High Cube` $\rightarrow$ `40HQ`, `20GP`, `40GP`, `45HQ`).
- **State-Diff Alerting & Operational Hygiene:** Prunes stale `ETD < start_date`, distinguishes `SOLD_OUT`, `LOW_STOCK`, `AVAILABLE`, `UNKNOWN_AVAILABLE`, and `CANCELLED`, enforces 30-minute per-sailing cooldown with critical-escalation overrides (`SLOT_DEPLETED`, `SAILING_CANCELLED`, fresh `SLOT_RELEASED_SUFFICIENT`), mutes audio during `22:00–08:00` quiet hours while preserving console/webhook routing, applies progressive HTTP 429 backoff (`[3, 5, 7, 10]` min + 2 min global cooldown + auto-pause at 5 consecutive 429s), and aggregates 30-day UTC+8 slot-release window hit rates.
- **Multi-Factor Alternate Carrier Ranking:** Scores open sailings by capacity coverage (`35%`), freight rate vs. benchmark (`30%`), schedule reliability (`20%`), and transit fit (`15%`), attaching tiered approval tags (`Auto` / `Supervisor` / `Operations Manager`).

### 8.4 De-Branded LCL 3D Container Consolidation Studio

The **LCL Container Consolidation Studio** (`src/reasoning/lcl_consolidation.py`, `src/api/lcl_routes.py`, `LclConsolidationStudio.tsx`; `10/10` tests passing, `0` brand leaks; `v26_lcl_consolidation_05782e8.md`) implements deterministic 3D extreme-point bin packing (`space`, `safety`, and `efficiency` strategies) across ISO `20GP` (`589 × 235 × 239 cm`, door `234 × 228 cm`, `21,700 kg`, `33.081 CBM`), `40GP` (`1203 × 235 × 239 cm`, `26,600 kg`, `67.567 CBM`), and `40HQ` (`1203 × 235 × 269 cm`, door `234 × 258 cm`, `26,400 kg`, `76.048 CBM`) dry containers with synchronized SVG 3D isometric cutaway and 2D orthographic (Top, Side Elevation, Door Cross-Section) inspection.

**Table 8.1 — Synthetic LCL 3D Consolidation & LCL-vs.-FCL Economic Benchmarks (`v26_lcl_consolidation_05782e8.md`, Tagged `synthetic_demo_data` / `synthetic_demo_rates`)**

| Synthetic Preset (Lane, Container / Strategy) | Placed Pieces | Volume Util. | Weight Util. | Topological Steps (Violations) | Economic Recommendation (Synthetic Tariff) |
|---|---:|---:|---:|---:|---|
| `machinery_consolidation_20gp` (`CNSHA → DEHAM`, `20GP` / `safety`) | 59 / 59 | `19.429 / 33.081 CBM` (`58.7%`) | `5,664 kg` (`26.1%`) | 8 steps (`0`) | **`20GP` FCL** (`$1,850` vs. LCL `$2,480.45`, saves `$630.45`) |
| `multipallet_highcube_benchmark` (`CNNGB → NLRTM`, `40HQ` / `space`) | 74 / 74 | `35.681 / 76.048 CBM` (`46.9%`) | `6,481 kg` (`24.5%`) | Door check (`0`)* | **`40HQ` FCL** (`$3,350` vs. LCL `$4,317.00`, saves `$967.00`) |
| `heavy_nonstack_constraints` (`CNSHA → SGSIN`, `20GP` / `efficiency`) | 32 / 32 | `11.813 / 33.081 CBM` (`35.7%`) | `7,036 kg` (`32.4%`) | Support DAG (`0`) | **LCL** (`$1,619.81` vs. `20GP` FCL `$1,850.00`) |

*\*In `multipallet_highcube_benchmark`, `236 cm`-tall racks are cleanly rejected in `20GP`/`40GP` (`228 cm` rear door height) and accepted only in `40HQ` (`258 cm` rear door). Under default synthetic tariffs (`$95/W/M` + `$285` fixed + `$18/W/M` CFS vs. FCL `$1,850 / $3,100 / $3,350`), breakeven thresholds are `13.85 W/M` (`20GP`), `24.91 W/M` (`40GP`), and `27.12 W/M` (`40HQ`).*

### 8.5 Anonymous Freight Forwarding Practitioner Validation Framework

To validate whether ChainCopilot's workflows, approval bands (`≤ $35` Auto / `$35–$150` Supervisor / `> $150` Manager), and explicit risk disclosures match frontline ocean forwarding realities without exposing any employer or client data, we authored a structured bilingual 5–10 minute **Anonymous Ocean Freight Forwarding Practitioner Validation Guide** (covering five sections: rollover triage priority, mandatory supervisor/manager sign-off boundaries, carrier-switching and blank-sailing failure points, shipper surcharge acceptance conditions, and 1–5 Likert fit scoring of the 5-part decision card, recorded solely by anonymous role and trade-lane category).

> **Honest Field-Collection Status Disclosure.** As of this V3.0.0 release, **the anonymous practitioner validation questionnaire and aggregation log are finalized and ready for field administration, but zero practitioner interviews have been conducted or entered yet**. No empirical practitioner scores, quotes, calibrated threshold overrides, or qualitative field claims are reported or fabricated anywhere in this paper.

---

## 9. Limitations

A credible applied research study must clearly bound what its evidence can and cannot establish:

1. **Single Retrospective Public Dataset (No External Multi-Carrier Validation):** All predictive and prescriptive evaluations rely on the public DataCo dataset (2015–2018), whose 147-day test split has been inspected across iterative V2.3–V2.6 studies. Even under strict train-only fitting and lock-before-test-read isolation, this constitutes *retrospective historical reanalysis*, not fresh external validation across independent carriers, trade lanes, or post-2018 freight market regimes.
2. **Illustrative Synthetic Commercial Parameters:** All freight tariffs, standby/spot/air reservation fees, daily budgets (`$1,200`), approval limits (`8` supervisor / `4` manager), LCL/FCL rate cards, and disruption multipliers (`1.56×/2.20×` surge, `-50%` slot reduction, stride-3 cancellations) are illustrative synthetic sample parameters rather than live carrier contracts or audited enterprise P&L figures.
3. **Label-Proxy, Clock-Rule, and Causal Identification Boundaries:** DataCo's late-delivery target omits `1,650` late cancellations, exhibits severe product-category drift (`8,479` unseen-category test orders), and is dominated within `Same Day` by a deterministic noon clock rule (`AUC 0.9918 → 0.4885` at constant hour). Observational IPW/AIPW estimates cannot remove unmeasured urgency or capacity confounding, nor can they identify the causal effect of expediting a shipment against a *fixed* original customer deadline when tier upgrades change scheduled delivery days.
4. **Structural Failure of Primary Standby Under Blank Sailings:** Pre-booked primary-carrier standby capacity is voided on vessel-cancellation days, causing all 15 tested `(regime, p_cancel)` $\text{CVaR}_{0.95}$ configurations to underperform the static heuristic on `sailing_cancellation` mean cost and $\text{CVaR}_{0.95}$, while nominal validation selection systematically prefers $\alpha = 0.00$.
5. **Severe Intraday Online Arrival Bottleneck:** Removing same-day batch lookahead degrades performance sharply (`+$2,365.73/day`, `-12.30 pp` fulfillment for policy `E` nominally) due to unpaced early-day budget depletion and stranded pre-booked standby slots.
6. **Model-Fidelity and Solver-Certificate Gaps:** Stage-1 MILP uses two aggregate size classes (`small`/`large`) to approximate order-level Stage-2 CP-SAT recourse; under deterministic work limits (`max_deterministic_time = 0.25`), CP-SAT returned `FEASIBLE` rather than `OPTIMAL` on `12/7/9/35/9` days across the five scenarios for policy `G`. Likewise, LCL 3D packing uses a fast deterministic extreme-point heuristic over standard dry containers (`20GP`/`40GP`/`40HQ`) rather than a globally exact 3D MIP or special-equipment (`OT`/`OS`) solver.
7. **Remaining Engineering & Uncollected Field Validation Gaps:** While the V3.0.0 integration landed the P0/P1 backlog from `v28_engineering_audit_05782e8.md` (cutting `simulate?mode=isolated` p50 from `1,160.40 ms` to `108.54 ms`, adding HTTP `503` missing-artifact guards, structured `logging` + `X-Request-ID`, Nginx `10m`/`120s` hardening, `.dockerignore`, `uv run --no-sync`, 26 mounted OpenAPI paths, and `200` passing backend tests), concrete production gaps remain: offline English ONNX cross-lingual Chinese RAG retrieval stays at **`13.33%` Recall@3** (requiring multilingual embeddings in production), CI synthetic-fixture runs still skip 29 real-CSV-gated tests (`44.2%` baseline lower-bound trace coverage on `05782e8`), optional local reboot auto-start is not configured, and **zero practitioner interviews** have been collected to date.

---

## 10. Conclusion and Future Work

This paper presented **ChainCopilot**, an end-to-end predictive, prescriptive, and domain-integrated freight forwarding decision platform evaluated under strict chronological isolation and transparent negative-result reporting. Methodologically, our investigation demonstrates that rigorous self-auditing matters as much as algorithmic sophistication: detecting and fixing a 4,272-order test-set booking leak reversed an illusory positive `demand_surge` margin (`+0.25% → -0.23%`); clean single-factor ablations proved that **100.00%** of `E - D` cost savings came from paid standby capacity rather than mean forecasting; rolling causal demand forecasters revealed an asymmetric newsvendor paradox where lower point-forecast MAE worsened stress outcomes; LP/MILP shadow-price diagnostics uncovered both the corner plateau at `standby = 24` and `8/45` HiGHS default-gap suboptimalities eliminated by `mip_rel_gap = 0.0`; and intraday arrival simulation exposed a `+$2,365.73/day` unpaced budget-exhaustion failure hidden by batch evaluation. On the systems side, ChainCopilot combines sub-15 ms core CP-SAT and HiGHS kernels, a `93.0%` reduction in entry JavaScript, strict provenance governance, and de-branded read-only Slot Radar and 3D LCL Consolidation modules mapped to a 10-step export workflow.

Five concrete directions define our next research and engineering phase:
1. **Intraday Budget Pacing and VIP Priority Protection:** Formulate online dual-price / shadow-price budget pacing and reserved VIP budget tranches (via Lagrangian relaxation or approximate dynamic programming) to close the `+$2,365.73/day` and `+244` P1 VIP unresolved gap between sequential online arrival and batch oracle execution.
2. **Cross-Carrier Flexible Buffers and Multi-Regime Validation:** Replace single-carrier standby buffers (which fail on blank sailings) with multi-carrier transferable slot options and stress-aware validation selectors that hedge both surge and cancellation regimes without test-set leakage.
3. **Multi-Carrier External Empirical Validation:** Partner on anonymized, timestamped real-world freight logs recording original customer deadlines, live booking-time quotes, carrier confirmations, actual arrival receipts, and cancellation events to test external generalizability beyond DataCo.
4. **Anonymous Practitioner Field Survey Execution:** Administer the finalized 5–10 minute anonymous ocean freight practitioner validation questionnaire across diverse export lanes (`OP`, `CS`, `Pricing`, `Supervisor`, `Manager`), calibrate SOP approval bands empirically, and encode top recurring operational constraints (Letter of Credit latest shipment dates, Detention & Demurrage free-time clocks, dangerous goods segregation) directly into CP-SAT.
5. **Remaining Production Engineering Polish (P2):** With the P0/P1 V2.8 backlog landed in V3.0.0 (`lock_policy` fingerprint cache cutting isolated simulation p50 `-90.6%` to `108.54 ms`, HTTP `503` missing-artifact guards, structured `logging` + `X-Request-ID`, `.dockerignore` / Nginx `10m` & `120s` / `uv run --no-sync`, and 26 mounted OpenAPI paths across Slot Radar and LCL Consolidation), remaining P2 items include upgrading offline RAG to multilingual embeddings for Chinese SOP retrieval (`13.33%` current Recall@3), env-scoped CORS hardening, unified experiment provenance envelopes on legacy JSONs, and optional reboot-persistent local service scripts.

---

## 11. References

1. Rockafellar, R. T., & Uryasev, S. (2000). Optimization of conditional value-at-risk. *Journal of Risk*, 2(3), 21–41.
2. Rockafellar, R. T., & Uryasev, S. (2002). Conditional value-at-risk for general loss distributions. *Journal of Banking & Finance*, 26(7), 1443–1471.
3. Shapiro, A., Dentcheva, D., & Ruszczyński, A. (2021). *Lectures on Stochastic Programming: Modeling and Theory* (3rd ed.). Society for Industrial and Applied Mathematics (SIAM).
4. Birge, J. R., & Louveaux, F. (2011). *Introduction to Stochastic Programming* (2nd ed.). Springer.
5. Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. In *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 785–794).
6. Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. In *Advances in Neural Information Processing Systems (NeurIPS)*, 30, 4765–4774.
7. Lundberg, S. M., Erion, G., Chen, H., DeGrave, A., Prutkin, J. M., Nair, B., Katz, R., Himmelfarb, J., Bansal, N., & Lee, S.-I. (2020). From local explanations to global understanding with explainable AI for trees. *Nature Machine Intelligence*, 2(1), 56–67.
8. Zadrozny, B., & Elkan, C. (2002). Transforming classifier scores into accurate multiclass probability estimates. In *Proceedings of the 8th ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 694–699).
9. Huangfu, Q., & Hall, J. A. J. (2018). Parallelizing the dual revised simplex method. *Mathematical Programming Computation*, 10(1), 119–142. (HiGHS linear and mixed-integer optimization engine).
10. Perron, L., & Didier, F. (2024). CP-SAT Solver. *Google OR-Tools*. https://developers.google.com/optimization/cp/cp_solver
11. Crainic, T. G., Perboli, G., & Tadei, R. (2008). Extreme point-based heuristics for three-dimensional bin packing. *INFORMS Journal on Computing*, 20(3), 368–384.
12. International Maritime Organization (IMO), International Labour Organization (ILO), & United Nations Economic Commission for Europe (UNECE). (2014). *Code of Practice for Packing of Cargo Transport Units (CTU Code)*, Annex 7.
13. Constante, F., Silva, F., & Pereira, A. (2019). *DataCo Smart Supply Chain for Big Data Analysis* [Dataset]. Mendeley Data, Version 5. https://doi.org/10.17632/8gx2fvg2k6.5
14. Robins, J. M., Rotnitzky, A., & Zhao, L. P. (1994). Estimation of regression coefficients when some regressors are not always observed. *Journal of the American Statistical Association*, 89(427), 846–866.
15. Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
16. Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. In *Proceedings of the 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval* (pp. 758–759).
