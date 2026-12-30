# Adaptive Freight Decision Intelligence Under Uncertainty: From Predictive Analytics to Online Stochastic Optimization

**Kaiqian Xue**

*Applied Research Technical Report (V3.7 Final Assembly · V3.1–V3.6 Full-Stack Empirical Edition)*

*Baseline Reference: `main` (`0a49f10`) with Independently Blind-Reviewed (`APPROVED`) V3.1 Temporal Consistency, V3.2 Online Stochastic Capacity Allocation, V3.3 Multilingual Logistics RAG & Deterministic Approval Gating, V3.4 Minimal Light-First Control Tower UI, V3.5 Five-Algorithm 3D Bin Packing, and V3.6 Engineering Reliability Audits*

> **Epistemic & Scope Notice (`historical_reanalysis`).** All freight delay, demand-forecasting, contingency-booking, and intraday online allocation experiments in this study are retrospective **historical reanalyses** of the public Kaggle DataCo Supply Chain Dataset (2015–2018; 147 locked test days, 9,766 orders) paired with explicitly labeled illustrative Tianjin–Europe (`CNTSN -> NLRTM/DEHAM`) sample tariffs, capacities, approval thresholds, and synthetic disruption parameters. Three-dimensional container packing benchmarks use self-generated Bischoff–Ratcliff-style synthetic planning instances and are not certified by commercial stowage software. This is an independent academic research and portfolio system: **no proprietary employer records, live carrier credentials, automated booking execution, or realized enterprise financial savings are claimed**. Negative empirical findings, solver optimality gaps, known-set evaluation boundaries, static-only container verification (Colima daemon unavailable), and uncollected field interviews (**`0` practitioner interviews collected to date**) are preserved in full alongside positive results.

---

## 1. Abstract

International freight forwarding coordinators resolve recurring operational disruptions—including primary carrier rollovers, intraday demand surges, container slot reductions, spot rate spikes, and pre-cutoff blank sailings—under tight daily budgets, physical three-dimensional container constraints, multilingual standard operating procedures (SOPs), and tiered human authorization gates. This report presents **ChainCopilot**, an end-to-end predictive, prescriptive, online-stochastic, and human-in-the-loop decision intelligence platform investigating how sequential resource allocation, calibrated risk modeling, grounded retrieval, physical bin packing, and tamper-evident systems engineering interact under uncertainty.

Methodological self-audits and independent blind reviews drove six major research and engineering iterations across the platform:
1. **Temporal Consistency & Causal Surge Generation (V3.1):** Building on our earlier remediation of a **4,272-order** test-set contamination leak in legacy $\text{CVaR}_{0.95}$ booking (partitioning 65,752 unique DataCo orders into zero-overlap Train `796d / 45,467`, Validation `172d / 9,817`, and Test `147d / 9,766` splits with a 7-day label maturity gap), we uncovered full-day prefix leakage in the legacy demand-surge generator affecting **8,307 of 9,619** (`86.36%`) non-empty intraday prefixes. Replacing it with a deterministic streaming quota generator reduced prefix mismatches from **`8,307 → 0`** across all `9,619` cuts and passed `17,600` prefix replays across five disruption shocks and seven temporal invariance checks.
2. **Online Stochastic Capacity Allocation & Dual-Oracle Attribution (V3.2):** Removing same-day batch lookahead degrades unpaced sequential execution (`Myopic Online`: `$21,642.66/day`, `85.93%` fulfillment) via morning budget exhaustion (`44.9%` early depletion). Against the exact **same-objective Offline Accounting Oracle** (`$18,711.46/day`, HiGHS `mip_rel_gap = 0.0`, `147/147` OPTIMAL, zero days undercut), five validation-locked causal online controllers—Dynamic Budget Pacing, Nested Protection (EMSR-b), Online Dual Bid-Price Control, Receding-Horizon MPC, and Hybrid Dual + Protection—recover **`74.33%–77.21%`** of the achievable accounting cost gap (`-$2,178.80` to `-$2,263.28/day`, `-10.07%` to `-10.46%` vs. Myopic; 7-day circular block bootstrap 95% CIs strictly below `-$881.44/day`; `0.0%–4.8%` early depletion; `0.014–0.027 ms` analytical or `3.340 ms` MPC median latency). We strictly separate this primary metric from the **`92.10%–95.67%`** cross-objective ratio against the risk-adjusted CP-SAT reference (`$19,276.92/day`, `135 OPTIMAL / 12 FEASIBLE`), which optimizes risk-weighted $J$ rather than realized cash cost $C$. Three-way sequential attribution on V3.1 causal scenarios decomposes nominal savings into threshold pacing (**`+$2,169.91/day`**), causal LP shadow pricing (**`+$338.55/day`**), and rolling intraday CDF forecasting (**`+$93.37/day`**, turning flat/negative at `-$0.27/day` under surges and `-$64.93/day` under combined shocks).
3. **Multilingual Logistics RAG & Deterministic Approval Gating (V3.3):** Expanding the offline corpus to `16` bilingual SOPs (`49` sections) with CJK character n-gram + English stemmed BM25, a bilingual logistics glossary (`26` concepts, `256` EN / `257` ZH terms), hybrid RRF, lightweight reranking, and deterministic safety/authorization gates lifted Chinese Recall@3 from **`13.33%`** (V3.0 frozen English ONNX baseline) to **`96.9%`** on the 156-query held-out test split (`100.0%` on the V3.0 50-query benchmark), while achieving `96.9%` EN R@3, `100.0%` Mixed R@3, `96.2%` Multi-Doc R@5 (`92.3%` Full@5), `100.0%` correct abstention, `0.0%` ZH false abstention, `100.0%` `(sop_id, chunk_id)` pair validity (`655/655`), and—after removing all test-set exemptions—an honest approval **`F1 = 93.8%`** (`TP = 38, FP = 5, TN = 113, FN = 0`).
4. **3D Single-Bin Maximum-Volume Packing with Nine Physical Constraints (V3.5):** Benchmarking five solvers (`FFD`, `BFD`, `EP`, `GA`, and OR-Tools `CP-SAT`) across 11 synthetic scenarios and nine physical constraints (`rotation`, `fragile`, `weight`, `support`, `cog`, `door`, `lifo`, `clearance`, `access`) yielded zero violations across all `48` feasible plans (`48/48` independently witness-verified in CP-SAT). Independent blind review uncovered and closed a critical offset 3-layer transitive load-propagation defect (reducing a counterexample's optimal volume from an invalid `176 mm³` to the physically valid `160 mm³`) via contact-DAG source deduplication. Across the four common solved scenarios, mean volume utilization reached `51.17%` (GA) vs. `48.78%` (CP-SAT), reflecting CP-SAT's 1-second budget limit on 25-item instances (`3 OPTIMAL / 1 FEASIBLE / 5 TIME_LIMIT` across 9 runs).
5. **Minimal Light-First Control Tower UI & Engineering Reliability (V3.4 & V3.6):** A five-locale (`en`, `zh-CN`, `zh-TW`, `ja`, `es`) light-first Control Tower (`Light / Dark / System`) passed `64` viewport overflow checks (`0 px`), WCAG contrast audits (`7.23:1` / `6.87:1`), sticky Copilot approval visibility, and `8/8` desktop sign-off captures (`9/10`). Backend reliability hardening delivered **`37/37`** offline API endpoint benchmarks at HTTP `200` (`0` Python socket calls), **`31`** pinned OpenAPI response-schema digests, SHA-256 `.joblib.sha256` / environment-pinned model verification (`RISK_MODEL_SHA256`, `TFIDF_MODEL_SHA256`), PSI/moment/missingness/out-of-range drift monitoring (`PSI = 0.0` ok vs. `10.3616` critical), and structured JSON logging—while transparently disclosing that Colima was inactive locally so Docker verification was static-only and **`0`** practitioner field interviews have been collected to date.

---

## 2. Introduction

Global containerized freight forwarding operates at the intersection of stochastic demand, lumpy physical capacity, non-negotiable vessel cut-off clocks, and strict commercial compliance. Export operations coordinators (OPs), customer service teams (CS), and branch supervisors do not merely predict whether a shipment will be delayed; they make **irreversible sequential decisions under uncertainty** across coupled operational, financial, and physical layers:

1. **Calibrated Triage Without Causal Illusion:** Operators need delay probabilities that are numerically calibrated for expected-loss decisions, paired with explanations that distinguish *actionable levers* (service-tier upgrades, carrier re-routing) from *immutable context* (order clock, geography, payment type)—without mistaking observational associations or deterministic noon clock rules for causal intervention effects.
2. **Pre-Event Contingency Contracting vs. Intraday Online Rationing:** Forwarders must decide both *ex ante* whether to buy standby/spot buffers before disruptions occur and *intraday* how to ration scarce daily budgets (`$1,200/day`), carrier slots, air-weight limits, and human approval quotas as exception orders arrive hour by hour. Batch end-of-day optimization is operationally infeasible when morning cut-offs close before afternoon orders arrive, yet naive greedy allocation burns daily budgets by noon and strands high-priority VIP shipments.
3. **Grounded Multilingual SOP Execution Under Hard Authorization Boundaries:** Frontline desks operate across English, Simplified/Traditional Chinese, Japanese, and Spanish documentation covering bills of lading, dangerous goods (IMDG), air chargeable weight, demurrage/detention, and cost-escalation thresholds. Free-form generative assistants risk hallucinating citations, misparsing formatted currencies (`$1,250`), or contradicting mandatory supervisor sign-off rules.
4. **Physical Feasibility & Engineering Trustworthiness:** Operational recommendations fail on the warehouse floor if LCL container stowage violates three-dimensional support, transitive stacking load limits, Center-of-Gravity (CoG) balance, door apertures, or Last-In-First-Out (LIFO) extraction order—or if production APIs silently load corrupted models, leak filesystem paths, or fail to detect covariate drift.

### 2.1 Research Questions (RQ1–RQ4)

This study addresses four tightly linked research questions across the ChainCopilot V3.1–V3.6 stack:

- **RQ1 (Predictive Calibration, Causal Identification, and Temporal Integrity):** How reliable are calibrated tabular delay models and causal rolling demand forecasters under strict chronological isolation (`7`-day label maturity gap) and zero-leakage streaming arrival processes, and why do lower point-forecast errors fail to improve asymmetric capacity-booking costs?
- **RQ2 (Offline Contingency Capacity vs. Online Stochastic Allocation):** Under strictly causal historical reanalysis, how much value comes from joint combinatorial optimization (`CP-SAT`), pre-booked paid standby capacity (`D+_cap`), risk-averse $\text{CVaR}_{0.95}$ hedging, and real-time intraday allocation policies (`Pacing`, `EMSR-b`, `Dual Bid-Price`, `Receding-Horizon MPC`, `Hybrid`)—and what portion of online gains is attributable to threshold pacing, causal LP shadow pricing, and rolling intraday forecasting?
- **RQ3 (Multilingual Grounded Reasoning and 3D Physical Constraints):** Can a 100% offline deterministic multilingual RAG pipeline overcome cross-lingual retrieval collapse (`13.33%` baseline) while enforcing zero-false-negative authorization boundaries without test-set special-casing—and how do heuristic, metaheuristic, and exact CP-SAT 3D bin-packing solvers trade off volume utilization, runtime, and nine physical constraints?
- **RQ4 (Human-in-the-Loop Control Tower Governance and Systems Reliability):** How can predictive, prescriptive, RAG, and physical-packing engines be unified into an auditable, light-first, five-locale Control Tower backed by SHA-256 artifact integrity, PSI drift detection, structured non-leaking error handling, and an anonymous practitioner validation protocol?

### 2.2 Conceptual Unification: Sequential Decision-Making Under Uncertainty (GridPulse Parallel)

Across my broader applied-AI research agenda, ChainCopilot shares a common mathematical backbone with **GridPulse** (a motorsport race-strategy decision project): *allocating scarce, non-replenishable resources sequentially against uncertain future arrivals while guarding against tail-risk disruptions*. Where GridPulse evaluates tyre-set allocation, pit-window timing, lap-pace degradation, and safety-car Monte Carlo shocks lap by lap, ChainCopilot evaluates remediation budgets, vessel slot pools, calibrated delay risk, and carrier-disruption shocks order by order. All empirical measurements in this report belong strictly to ChainCopilot; the cross-domain mapping anchors the theoretical generality of the online stochastic optimization methods developed here.

---

## 3. Related Work

ChainCopilot synthesizes six established literatures in operations research, applied machine learning, and reliable AI systems:

1. **Predictive Risk Calibration, Explainability, and Observational Confounding:** Gradient-boosted trees (Chen & Guestrin, 2016) remain strong baselines on tabular supply-chain records, yet raw tree scores are frequently miscalibrated for cost-sensitive decision rules; post-hoc isotonic calibration (Zadrozny & Elkan, 2002) improves probability reliability without distorting rank order. TreeSHAP (Lundberg & Lee, 2017; Lundberg et al., 2020) enables exact local feature attribution, while Inverse Probability Weighting (IPW) and doubly robust Augmented IPW (Robins, Rotnitzky & Zhao, 1994) formalize covariate adjustment—though neither removes unmeasured confounding or structural target-definition shifts.
2. **Two-Stage Stochastic Programming and Conditional Value-at-Risk ($\text{CVaR}$):** Classical two-stage recourse models and Sample Average Approximation (Birge & Louveaux, 2011; Shapiro, Dentcheva & Ruszczyński, 2021) balance ex-ante capacity reservations against ex-post recourse penalties. Rockafellar & Uryasev (2000, 2002) showed that $\text{CVaR}_\beta$ admits an exact linear-programming reformulation, enabling tractable MILP contingency planning in HiGHS (Huangfu & Hall, 2018) alongside integer constraint programming in OR-Tools CP-SAT (Perron & Didier, 2024). In newsvendor and capacity-reservation settings, asymmetric shortage-versus-overage costs regularly cause MSE/MAE-optimal point forecasts to underperform decision-aligned policies.
3. **Revenue Management and Online Stochastic Resource Allocation:** Sequential allocation under budget and capacity constraints builds directly on airline seat-inventory control—specifically Littlewood's rule and Belobaba's (1989) Expected Marginal Seat Revenue heuristic (EMSR-b; Talluri & van Ryzin, 2004)—as well as online linear programming with dual shadow prices (Agrawal, Wang & Ye, 2014), dual mirror descent for multi-regime online allocation (Balseiro, Lu & Mirrokni, 2023), and receding-horizon stochastic Model Predictive Control (MPC). Crucially, empirical evaluation must separate *same-objective* accounting oracles from *cross-objective* risk references to avoid denominator inflation.
4. **Hybrid and Cross-Lingual Retrieval-Augmented Generation (RAG):** Probabilistic lexical retrieval (BM25; Robertson & Zaragoza, 2009) and Reciprocal Rank Fusion (Cormack, Clarke & Buettcher, 2009) provide strong, low-latency retrieval baselines. However, English-only dense embeddings severely degrade on CJK queries, motivating character n-gram sparse indexing, domain glossaries, deterministic abstention gates, and post-generation consistency verification in high-stakes operational domains.
5. **Three-Dimensional Container Loading and Physical Constraints:** Practical container loading extends geometric bin packing (Bischoff & Ratcliff, 1995; Martello, Pisinger & Vigo, 2000) with real-world cargo transport unit (CTU) safety constraints (IMO/ILO/UNECE CTU Code, 2014): orientation restrictions, fragility, transitive vertical load transfer, minimum bottom support, 3D Center-of-Gravity tolerances, rear-door clearance, multi-stop LIFO sequencing, and straight-line extraction access. Extreme-point constructive heuristics (Crainic, Perboli & Tadei, 2008), genetic metaheuristics, and exact CP-SAT models occupy distinct points on the optimality-versus-latency frontier.
6. **ML Engineering Reliability and Data Drift Monitoring:** Production decision services require cryptographic artifact verification (SHA-256 digests), fault-isolated degradation (`503` vs. `422`), non-leaking structured audit logs, OpenAPI contract pinning, and distribution-shift detection via Population Stability Index (PSI) and moment/missingness checks to guard against silent model decay.

---

## 4. Problem Formulation

### 4.1 Ten-Step Export Forwarding Workflow and LCL Manifest Gate

ChainCopilot maps algorithmic modules onto a ten-step international export forwarding workflow. Step 5 enforces the export LCL customs manifest gate (*Master Manifest Filing $\rightarrow$ Verify Receipt & Link House Manifests $\rightarrow$ Clear All House Bills $\rightarrow$ Terminal Gate-In Auto Arrival Report $\rightarrow$ Full-Container Release $\rightarrow$ Vessel Loading*), after which carrier switches or container stripping incur high operational friction and mandatory human authorization.

```mermaid
flowchart LR
    S1["1. Customer Inquiry (Copilot)"] --> S2["2. Quotation & Pricing (Radar, Copilot)"]
    S2 --> S3["3. Booking Confirmation (Copilot)"]
    S3 --> S4["4. Carrier Capacity Check (Radar)"]
    S4 --> S5["5. Consolidation & LCL Gate (3D Packing)"]
    S5 --> S6["6. Delay Risk Prediction (XGBoost + SHAP)"]
    S6 --> S7["7. Exception Triage (Radar, LCL, Copilot)"]
    S7 --> S8["8. Online & CVaR Optimization (Pacing/MPC/CP-SAT)"]
    S8 --> S9["9. Tiered Human Approval (Auto/Sup/Mgr)"]
    S9 --> S10["10. Drift & Reliability Audit (PSI + SHA-256)"]
```

### 4.2 Calibrated Delay Prediction and Actionable TreeSHAP

Each unique order $i \in \{1, \dots, N\}$ arriving at timestamp $t_i$ carries strictly pre-dispatch features $\mathbf{x}_i = (\mathbf{x}_i^{\text{act}}, \mathbf{x}_i^{\text{ctx}})$, separating controllable service-tier levers (`Shipping Mode`, coupled `Days for shipment (scheduled)`) from 16 immutable contextual attributes. A gradient-boosted ensemble $f_\theta(\mathbf{x}_i)$ maps to calibrated delay probabilities via validation-only isotonic regression:
$$\hat{p}_i = g_{\text{iso}}\!\left(\sigma(f_\theta(\mathbf{x}_i))\right) \in [0, 1].$$
TreeSHAP decomposes raw log-odds additively into actionable ($\sum_{j \in \mathcal{A}} \phi_j$) and contextual ($\sum_{j \in \mathcal{C}} \phi_j$) attributions, flagged strictly as associational rather than causal intervention estimates.

### 4.3 Multi-Order CP-SAT Batch Rerouting and Six-Action Exception Remediation

1. **Tier-Upgrade Batch Rerouting (`src/reasoning/optimizer.py`):** Assigns orders $i \in \mathcal{I}$ to eligible shipping tiers $m \in \{\text{Standard}, \text{Second}, \text{First}, \text{Same Day}\}$ (unit fees `{$0, $14, $28, $52}`, capacities `{60, 35, 35, 8}`), minimizing exact integer-cent loss $\text{round}(100 \cdot [\Delta c_{i,m} + \hat{p}_{i,m}\cdot \text{round}(\text{Sales}_i \cdot \rho, 2)])$ subject to shared budget, tier capacities, cut-off hours, and per-market upgrade caps ($\le 3$).
2. **Six-Action Exception Remediation (`src/reasoning/remediation.py`):** On the illustrative Tianjin–Europe lane (`CNTSN -> NLRTM/DEHAM`), unallocated exception orders $i \in \mathcal{E}_d$ choose one discrete action $a \in \{A, B, C, D, E, F, \varnothing\}$:
   - **A:** Primary carrier standby (`$0` extra freight, deterministic SLA delay; voided on blank sailings);
   - **B:** Alternate contract ocean carrier;
   - **C:** Spot ocean slot (reserved or unreserved market rate);
   - **D:** Next weekly sailing deferral;
   - **E:** Split shipment (urgent partial express);
   - **F:** Sea-to-air conversion (`$45` surcharge floor, buying-cost credit, air-slot & chargeable-weight `kg` caps);
   - **$\varnothing$ (U):** Unresolved fallback incurring priority-scaled contractual penalty $\gamma_{p_i} R_i$ (`γ ∈ {1.50, 1.35, 1.25}` for P1 VIP / P2 Corporate / P3 Standard).

### 4.4 Two-Stage Stochastic Programming: Exact-PMF / MC-SAA and Rockafellar–Uryasev $\text{CVaR}_{0.95}$

- **Multi-Wave Dispatch (`stochastic.py`, `validation.py`):** Under irreversible three-shift waves (`07:59`, `15:59`, `23:59`), remaining-day `Same Day` arrivals follow an overdispersed Negative Binomial count process $D$. Replacing Monte Carlo Sample Average Approximation (MC-SAA) with **Exact-PMF CP-SAT** tabulates analytical expected shortage $\mathbb{E}[\max(0, D - r)]$ for every scalar integer remaining slot $r \in \{0, \dots, K_{\text{SD}}\}$, eliminating sampling variance completely.
- **Stage-1 Contingency Booking under $\text{CVaR}_{0.95}$ (`cvar_stress.py`, `tail_cvar.py`):** Stage-1 decision vector $\mathbf{x} = (x_{\text{standby}}, x_{\text{alt}}, x_{\text{spot}}, x_{\text{air\_slots}}, x_{\text{air\_kg}})$ incurs daily fees `($8, $18, $32, $95, $0.35/kg)` with $x_{\text{air\_kg}} \le 450\, x_{\text{air\_slots}}$. Over $S$ training scenarios with weights $\pi_s$ (uniform `1/64` at $p_{\text{cancel}} = 0$, or 128-scenario Bernoulli mixture $(1-p_{\text{cancel}})/64$ and $p_{\text{cancel}}/64$), Rockafellar–Uryasev linearization minimizes:
$$\min_{\mathbf{x}, \mathbf{y}_s, \eta, z_s \ge 0} \; \mathbf{c}_{\text{res}}^\top \mathbf{x} + (1 - \alpha)\sum_{s=1}^{S}\pi_s \tilde{L}_s(\mathbf{x}, \mathbf{y}_s) + \alpha\!\left(\eta + \frac{1}{1-\beta}\sum_{s=1}^{S}\pi_s z_s\right), \quad z_s \ge L_s(\mathbf{x}, \mathbf{y}_s) - \eta,$$
with $\beta = 0.95$ and $\alpha \in \{0.00, 0.50, 0.85\}$, solved in HiGHS at strict `mip_rel_gap = 0.0`.

### 4.5 V3.2 Online Stochastic Knapsack with Discrete Recourse and Dual-Oracle Separation

On operating day $d$, exceptions $i = 1, \dots, N_d$ arrive chronologically by $(h_i, \text{order\_id}_i)$ and must be committed irrevocably without seeing future orders $> i$. Each action $a \in \mathcal{A}(i)$ consumes a $K = 10$-dimensional resource vector $\mathbf{r}_{i,a} = (b_{i,a}, \mathbf{e}_a, w_i\mathbb{1}_{a=F}, \mathbb{1}_{\text{sup}}, \mathbb{1}_{\text{mgr}})^\top$ bounded by day-start endowment $\mathbf{b}_0 = (\$1{,}200, 30, 8, 6, 20, 4, 4, 3{,}500\text{ kg}, 8, 4)^\top$ under nominal Strategy E (`standby = 24`, `$192/day`). Each order-action pair carries **risk-adjusted recourse objective** $c_{i,a}^{\text{obj}} = b_{i,a} + s_{i,a} + r_{i,a} E_i$ (unresolved $u_i^{\text{obj}} = \gamma_{p_i} R_i + 50$) and **realized accounting cost** $C_{\text{acct}}(\mathbf{x}) = \sum_{\text{Normal}} B_i^{\text{buy}} + \sum_{\text{Rem}}(B_i^{\text{buy}} + b_{i,a_i} + s_{i,a_i}) + \sum_{\text{Unres}}\text{round}(\gamma_{p_i}R_i, 2) + C_{\text{res}}$.

A critical formulation boundary—enforced after V3.2 blind audit—separates two offline benchmarks over the identical feasible set $\mathcal{X}(\mathbf{b}_0)$:
1. **Same-Objective Offline Accounting Oracle (`offline_accounting_oracle`, HiGHS `mip_rel_gap = 0.0`):** Minimizes $C_{\text{acct}}(\mathbf{x})$ directly. Every feasible online policy $\pi$ satisfies $C_{\text{acct}}(\pi) \ge C^*_{\text{acct}}$ on `147/147` days across all regimes. **Same-Objective Accounting Recovery** is defined strictly against this denominator:
$$\text{Recovery}_{\text{acct}}(\pi) = \frac{C_{\text{myopic}} - C_{\text{acct}}(\pi)}{C_{\text{myopic}} - C^*_{\text{acct}}}.$$
2. **Cross-Objective Risk Reference (`offline_clairvoyant` / `offline_clairvoyant_exact`):** Minimizes risk-weighted $J(\mathbf{x}) = \sum_i (\sum_a c_{i,a}^{\text{obj}} x_{i,a} + u_i^{\text{obj}} x_{i,\varnothing})$. Because $J$ spends cash to buy down expected residual delay risk $r_{i,a} E_i$, `dynamic_budget_pacing` actually achieves lower realized cash cost than CP-SAT on **`88/147`** test days. Dividing accounting savings by $(C_{\text{myopic}} - C_{\text{CP-SAT}})$ yields a **cross-objective reference ratio** (`92.10%–95.67%`) that must never be conflated with true accounting recovery (`74.33%–77.21%`).

### 4.6 V3.3 Grounded Multilingual RAG and Deterministic Approval Gating

Given a multilingual freight query $q$ (supporting `en`, `zh-CN`, `zh-TW`, `ja`, `es`) and optional order context $o$, the Copilot pipeline (`src/rag/`, `src/agent/`) maps $(q, o)$ to a strict **7-element structured decision card** (`issue_summary`, `order_context`, `sop_citations`, `recommended_actions`, `applicability_conditions`, `risks_and_limitations`, `supervisor_approval_required` + `approval_reason`). Positive-authorization and missing-parameter guardrails run *before* any LLM call: unauthorized requests (e.g., releasing cargo without an original B/L or telex release, misdeclaring lithium batteries/DG as ordinary freight, committing binding live quotes) and incomplete computational requests (e.g., air chargeable weight missing gross weight or valid positive 3D dimensions) trigger deterministic abstention and escalation (`0` external model calls). Any non-offline LLM output is post-verified against retrieved `(sop_id, chunk_id)` pairs and trusted authorization state, falling back to deterministic templates upon contradiction.

### 4.7 V3.5 Single-Bin 3D Maximum-Volume Packing with Nine Physical Constraints

Given an axis-aligned integer-millimeter container $(L, W, H)$ with payload limit $M_{\max}$, rear door $(W_{\text{door}}, H_{\text{door}})$ at $-X$ (centered horizontally, flush with floor $z = 0$), clearance $g \ge 0$, minimum support ratio $75\%$, and full-axis normalized Center-of-Gravity tolerances $(35\%, 35\%, 40\%)$, and $n$ cargo items $i$ with dimensions $(l_i, w_i, h_i)$, integer mass $m_i$ (kg), `upright_only`, `fragile`, `max_top_load_kg`, and delivery `stop_index`, the optimization maximizes packed volume $\sum_{i} l_i w_i h_i y_i$ subject to **nine physical constraints**:
1. **`rotation`:** 2 upright-preserving orientations or 6 axis-aligned permutations (deduplicated);
2. **`fragile`:** Zero positive-area XY projection of any item positioned above a fragile item;
3. **`weight`:** Total packed mass $\le M_{\max}$, plus conservative **contact-DAG transitive load propagation**—every supporting item counts the full weight of every reachable upper item *exactly once* (preventing both missed offset-stack loads and diamond-path double counting);
4. **`support`:** Floor-resting ($z = 0$) or union-area bottom contact $\ge 75\%$ of base area;
5. **`cog`:** Mass-weighted center deviation $100 \cdot |\bar{c}_d - D_d / 2| / D_d$ within `(35%, 35%, 40%)` (exact integer doubled-moment inequality);
6. **`door`:** Oriented cross-section plus required door/side/top clearance passes through the centered $-X$ rear door;
7. **`lifo`:** Straight-line $-X$ extraction by stop order (`0` mandatory pre-removals/rehandles for strict LIFO);
8. **`clearance`:** Pairwise non-overlap plus minimum clearance $g$ along walls, door frame, and $-X$ swept extraction corridor (direct support contacts and floor exempted);
9. **`access`:** Acyclic directed extraction-precedence graph (front occlusion + direct upper support) preventing geometric interlocks/deadlocks.

---

## 5. Data & Methodology

### 5.1 Public DataCo Cleaning, Legacy Leakage Discovery, and Chronological Isolation

Raw Kaggle DataCo (`180,519` line items, SHA-256 `fa6d022ed437155e...`) aggregates cleanly by `Order Id` into **`65,752` unique orders** (`0` conflicting labels, `0` invalid dates). Eight post-outcome fields are permanently blacklisted (`src/data/leakage_audit.py`), leaving 18 strictly pre-dispatch features. For offline CI without the raw CSV, a deterministic exact-schema synthetic generator (`seed = 42`, `11,999` unique orders: `8,399 / 1,800 / 1,800`) executes the identical pipeline.

Our V2.5 self-audit uncovered a **4,272-order test-set contamination leak** in legacy Stage-1 $\text{CVaR}_{0.95}$ booking (`cvar_stress.py`), which sampled 64 optimization source days directly from `test.csv` (and ranked all `147` test days / `9,766` orders). Enforcing interior-day trimming and a **7-day label maturity gap** (exceeding DataCo's `6`-day max shipping duration) produces three strictly zero-overlap cohorts:

| Cohort (`historical_reanalysis`) | Inclusive Date Range | Interior Days | Unique Orders | Pairwise Day / ID Overlap |
|---|---|---:|---:|---:|
| **Train (Pre-Gap)** | `2015-01-02` – `2017-03-07` | 796 | 45,467 | `0 / 0` |
| **Validation** | `2017-03-17` – `2017-09-04` | 172 | 9,817 | `0 / 0` |
| **Test (Locked)** | `2017-09-06` – `2018-01-30` | 147 | 9,766 | `0 / 0` |

Separate predictive classification (`docs/audit/risk.json`) uses the full chronological 70/15/15 partition (`46,026 / 9,863 / 9,863`), supplemented by a 7-day-gap refit diagnostic (`45,626 / 9,456` train/val). All legacy frozen JSON artifacts (`docs/audit/cvar_stress.json`, `rag_eval_report.json`, etc.) remain byte-identical for longitudinal provenance.

### 5.2 V3.1 Causal Surge Prefix Remediation (`8,307 → 0`), Experiment Registry, and Arrival Models

During V3.1 temporal auditing (`docs/audit/v31_causal_surge_fix.md`, `docs/audit/v31_temporal_audit.json`), we discovered a second, subtler causal leak inside legacy demand-surge replay: for a day of total length $n$ needing $r$ extra copies, legacy code duplicated indices $\lfloor j n / r \rfloor$ ($j = 0, \dots, r - 1$), reading the **full-day length $n$** before duplicating morning orders. Under a `1.56×` multiplier, orders arriving at hours `(08, 09, 10)` duplicated `08` and `09`, whereas appending a `15:00` order retroactively changed the morning duplicate from `09` to `10`! Across all **`9,619`** non-empty proper intraday prefixes in the 147-day DataCo test set, the legacy generator exhibited **`8,307` (`86.36%`) prefix mismatches**.

Replacing both legacy entrypoints with a unified causal streaming quota (`remediation._apply_demand_multiplier`):
$$Q(0) = 0, \qquad Q(i) = \max\!\left(1,\, \text{round}(i \cdot m)\right), \qquad \Delta_i = Q(i) - Q(i - 1),$$
reads *only* the current order, multiplier $m$, and arrival index $i$, reducing prefix mismatches from **`8,307 → 0`** across all `9,619` cuts while preserving identical 147-day volume (`16,528` orders under PCG64 seed `2028`: `117` days at `1.56×`, `30` days at `2.20×`; realized `16,528 / 9,766 = 1.6924×` vs. `~1.65×` nominal expectation).

```mermaid
flowchart LR
    subgraph V31["V3.1 Causal Streaming & Registry"]
        PRE["9,619 Intraday Prefixes: 8,307 -> 0 Mismatches"]
        CHK["5 Shocks x 7 Temporal Checks (17,600 Replays)"]
        REG["13-Field Experiment Registry (SHA-256 + Mode Tags)"]
        PRE --> CHK --> REG
    end
    subgraph V32["V3.2 Online Allocation & Dual Oracles"]
        TUN["Val-Only Tuning (172d, 100 Candidates, 0 Test Reads)"]
        ORA["Exact Accounting Oracle (gap=0.0) vs Risk Ref"]
        INF["7-Day Circular Block Bootstrap (B=10,000, CRN)"]
        REG --> TUN --> ORA --> INF
    end
```

Verification under `eval.temporal_audit` passed **7 temporal invariance checks × 5 disruption shocks** (`nominal`, `demand_surge`, `slot_reduction`, `freight_rate_spike`, `sailing_cancellation`) across `3,520` hourly cutoffs per shock (**`17,600`** raw-prefix replays): deleting afternoon orders, scaling afternoon sales `10×`, flipping afternoon VIP priorities, corrupting `test.csv` during training/validation, same-seed determinism, hourly arrival boundary matching, and zero resource/approval conservation violations. All experiments register 13 standardized provenance fields (`experiment_id`, `git_commit`, `dataset_digest`, split periods, `random_seed`, `solver_version`, `solver_status`, `runtime_ms`, `objective_value`, `optimality_gap`, and `business_assumptions` tagging `historical_reanalysis` and `simulated_assumption`). Separately, a 1,000-day synthetic arrival experiment compared Non-Homogeneous Poisson Processes (NHPP) against overdispersed Negative Binomial (NB) arrivals across five business profiles (baseline `3` orders/hr; ordinary $r = 2$, bulk-client $r = 0.5$).

### 5.3 V3.2 Statistical Inference, V3.3 RAG Split, V3.5 Packing Suite, and V3.6 Audit Protocol

- **V3.2 Time-Block Inference:** Because the 147-day DataCo test cohort exhibits weekly seasonality and an October 2017 structural cargo shift, primary inference uses **7-day circular block bootstrap 95% confidence intervals** (`21` blocks × `7` days, `B = 10,000`, seed `2026032`) under Common Random Numbers (CRN). Wilcoxon signed-rank $p$-values are reported strictly as descriptive supplements, separated by comparator (`Myopic` vs. `8h wave`). All `100` online controller hyperparameter candidates (`18 / 24 / 36 / 6 / 16`) were tuned exclusively on the 172-day validation split (`308.39 s`) prior to reading `test.csv`.
- **V3.3 Multilingual RAG Evaluation Protocol:** Corpus comprises `16` bilingual logistics SOPs (`49` structured sections with `source`, `version`, `scope` metadata). The 260-query benchmark splits into `dev = 104` (threshold calibration only) and `held-out test = 156` across six categories (`en_professional` `20/32`, `zh_professional` `20/32`, `mixed_bilingual` `20/32`, `multi_doc_reasoning` `18/26`, `insufficient_info` `13/17`, `unauthorized_false_premise` `13/17`), evaluated at unified `top_k = 5` matching live APIs with deterministic tie-breaking. Local ONNX `all-MiniLM-L6-v2` is available offline; `multilingual-e5` and `BGE-M3` weights are **not** cached locally (`torch`/`sentence-transformers` absent) and are honestly omitted. Because safety rules were refined across blind-review rounds, the 156-query split is transparently labeled a **known-set regression benchmark** rather than a freshly sealed blind test.
- **V3.5 3D Bin-Packing Benchmark Protocol:** Executed via `python eval/v35_bin_packing_benchmark.py` (seed `35`, OR-Tools `9.15.6755` single-threaded, integer `mm` and `kg`) over 11 Bischoff–Ratcliff-style synthetic scenarios (`weak-8/10/12/25/45/70`, `homogeneous`, `strong`, `strict`, `stops-2`, `stops-3`; base container `3000 × 1800 × 1800 mm`, `3,600 kg`, door `1800 × 1800 mm`; `strict` tightens payload to `1,850 kg`, top load `900 → 100 kg`, and marks even-ID items fragile). CP-SAT receives `3 s` on small cases (`8/10/12`), `1 s` on `25`-item probes, and is skipped on `45/70`-item cases; heuristics receive `1 s` (GA: initial + up to `5` generations × `8` individuals). Means use unrounded ratios; timeouts are never scored as `0%` utilization.
- **V3.6 Engineering Reliability Protocol:** Executed via `python -m eval.v36_reliability_benchmark` on single-process FastAPI `TestClient` against `kaggle_dataco_real_csv` (`1` warmup + `20` serial iterations per operation across `37` endpoints/variants), intercepting Python `socket.connect`, `connect_ex`, `getaddrinfo`, and `sendto` (`0` calls) with OpenAI keys disabled, plus fault injections (`missing_model`, `damaged_model`, `corrupt_sqlite`, `7` invalid-input `422` probes, mocked CP-SAT timeout) and static Docker/Compose syntax validation.

---

## 6. Predictive Models

### 6.1 Classifier Benchmarks and Post-Hoc Isotonic Calibration

On the full chronological test split (`N = 9,863` unique orders, `55.05%` late rate; `artifacts/model_metrics.json`, `docs/audit/risk.json`), validation-fitted isotonic calibration lowers 10-bin Expected Calibration Error (ECE) by **`-29.4%`** (`0.0228 → 0.0161`) and improves Brier score (`0.1830 → 0.1827`) while preserving ROC-AUC (`0.7732 → 0.7729`). Refitting with the 7-day maturity gap confirms stability (`0.7707` AUC, `0.1829` Brier, `0.0104` ECE):

| Model / Diagnostic (`N = 9,863`) | ROC-AUC $\uparrow$ | PR-AUC $\uparrow$ | F1 $\uparrow$ | Precision | Recall | Accuracy | Brier $\downarrow$ | ECE (10-bin) $\downarrow$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | 0.7493 | 0.8207 | 0.6738 | 0.8506 | 0.5578 | 0.7026 | 0.1945 | 0.0204 |
| Random Forest | 0.7701 | 0.8328 | 0.6967 | 0.8563 | 0.5873 | 0.7185 | 0.1847 | 0.0235 |
| XGBoost (Raw) | **0.7732** | **0.8372** | **0.6974** | 0.8443 | **0.5941** | 0.7162 | 0.1830 | 0.0228 |
| **XGBoost (Isotonic Calibrated)** | 0.7729 | 0.8191 | 0.6969 | **0.8553** | 0.5880 | **0.7184** | **0.1827** | **0.0161** |
| *7-Day Gap Refit & Recalibrated* | 0.7707 | — | — | — | — | — | 0.1829 | 0.0104 |
| *Constant `order_hour` Refit* | 0.7385 | — | — | — | — | — | 0.1959 | 0.0090 |

### 6.2 Actionable vs. Contextual TreeSHAP, Structural Artifacts, and IPW/AIPW Audit

Global TreeSHAP importance (`artifacts/model_metrics.json`) is led by actionable service-tier features (`Days for shipment (scheduled)` `0.7127`, `Shipping Mode` `0.6763`) ahead of contextual drivers (`Type` `0.3964`, `order_hour` `0.1490`, `Longitude` `0.0805`, `Order Item Product Price` `0.0594`). However, four structural diagnostics (`docs/audit/risk.json`, `docs/audit/causal_ipw_report.json`) strictly bound causal interpretation:
1. **Noon Clock-Rule Dominance:** Within `Same Day` (`N = 539`), **`0 / 252`** pre-noon orders are late versus **`271 / 287`** (`94.4%`) from noon onward. Holding `order_hour` constant collapses within-tier `Same Day` AUC from **`0.9918 → 0.4885`** and cuts `First Class → Same Day` `1 → 0` flips from **`540 / 1,513 → 0`**.
2. **Weak Intra-Tier Discrimination on Volume Tiers:** `Standard Class` (`N = 5,888`) attains only **`0.5339`** AUC (`Brier 0.2354`) and `Second Class` (`N = 1,923`) **`0.5479`** (`Brier 0.1772`).
3. **Label Omissions & Category Drift:** **`1,650 / 2,855`** cancelled orders exceeded scheduled days yet carried label `0`; **`8,479`** test orders (`30/30` in top-risk showcase) belong to categories unseen in training.
4. **Observational Confounding (IPW / AIPW):** For `First Class` (`1,513`) $\rightarrow$ `Same Day` (`539`; ESS `527.2`, max weight `27.84`), post-IPW max absolute SMD remains **`0.224`** (`0.2344` before). Contrasts—naive **`-44.76 pp`**, XGBoost **`-46.97 pp`**, normalized IPW **`-42.68 pp`**, and doubly robust AIPW **`-48.00 pp`** (fixed-nuisance 95% CI `[-49.88, -46.24] pp`)—remain strictly **associational** because upgrading tiers alters the scheduled deadline and cannot exclude unmeasured urgency.

### 6.3 Strictly Causal Rolling Demand Forecasting and the Newsvendor Paradox

Across DataCo's sharp October 2017 structural break (mean `n_exc` `28.36 → 25.69`, `small/large` mix flipping from `4.12 / 24.24` in Sep 2017 to `25.42 / 0.27` in Oct 2017–Jan 2018; `docs/audit/forecast_ablation_05782e8.md`), three strictly causal rolling forecasters tuned solely on validation RMSE (`seasonal_ewma`, `lag_ridge`, `lag_poisson`) substantially beat V2.5's static 63-day mean on statistical accuracy—slashing `n_exc` MAE (`6.479 → 5.548–6.145`), cutting bias (`+4.095 → +0.590–+1.098`), and restoring 90% PI coverage (`65.31% → 82.31%–85.71%`). Yet because they track the lower post-October mean and shave daily standby from `24` down to `20.6–20.8` slots, they **worsen downstream stress costs** (`+$64.56` to `+$90.91/day` in `demand_surge`; `+$31.36` to `+$109.53/day` in `slot_reduction`) while saving only `-$10.52` to `-$16.20/day` nominally. Propagating empirical residuals (`E_ewma_dist`, mean `standby = 22.62`) cuts surge degradation by `83%` (`+$90.91 → +$15.53/day`) but still fails to dominate fixed `standby = 24`. This confirms the **asymmetric newsvendor shortage-cost paradox**: when marginal under-booking loss (`$63.38+`) dwarfs the `$8.00` reservation fee, symmetric MAE minimization is misaligned with operational cost.

### 6.4 V3.6 Covariate Drift Monitoring (`src/ops/drift_monitor.py`)

To detect regime breaks like DataCo's October 2017 shift online, V3.6 adds a deterministic drift engine (`POST /api/v1/ops/drift-check`) evaluating five metrics per feature against reference deciles with $(f + 10^{-6}) / (1 + K \cdot 10^{-6})$ smoothing and exact integer cross-multiplication for missingness-delta thresholds (closing a floating-point boundary defect caught in blind review):
- **PSI** $\sum (q - p)\ln(q / p)$: empirical thresholds `[0.10 warning, 0.25 critical]`;
- **Standardized Mean Shift** (`[0.5, 1.0]`) and **Std Shift** (`[0.25, 0.50]`);
- **Missingness Delta** (`[0.05, 0.20]`) and **Out-of-Range Rate** (`[0.05, 0.20]`).
Thresholds are documented as engineering heuristics rather than formal hypothesis tests; non-finite values are rejected at the HTTP layer (`422`), and empty inputs raise explicit `ValueError`.

---

## 7. Prescriptive Models

### 7.1 Deterministic CP-SAT, Exact-PMF Wave Dispatch, and Rockafellar–Uryasev $\text{CVaR}_{0.95}$ Diagnostics

- **CP-SAT vs. Greedy (`summary.json`, `rolling.json`):** Across 133 feasible DataCo test days (`14` infeasible when booked `Same Day` demand exceeded `8` slots), CP-SAT outperformed benefit-per-dollar greedy on `7/133` days (`$124.16` savings at `$250/day`, including `$47.86` on `2017-09-11` by prioritizing `ORD-67443` over `ORD-67409`), expanding to `34/133` days (`$654.41`) under synthetic tight-budget stress.
- **Exact-PMF vs. MC-SAA Wave Dispatch (`stochastic.json`, `validation.json`):** Across `1,084` instances (`1,000` random + `24` exhaustive + `60` tie boundaries), Exact-PMF matched brute-force and MC-SAA within `0.50¢` (`mean_abs = 0.140¢`, `0.09%` tie flips) in `1.39 ms/wave` with zero sampling variance (`0/30` seeds placed Static P90 on the Pareto frontier). However, **validation-selected transfer** (`λ = $2,500`) completed `133/147` days at `+$1,954.78` (`95% CI [+$878.25, +$2,857.24]`) above Static P90 (`132/147`), whereas exploratory `λ = $600` (`-$199.76`, CI `[-$1,155.99, +$342.33]`) was not validation-selected—illustrating genuine parameter-transfer risk.
- **$\text{CVaR}_{0.95}$ Corner Plateau & HiGHS `mip_rel_gap = 0.0` (`cvar_weight_diagnostic_95a77d0.md`, `tail_cvar_05782e8.md`):** At default `ub_standby = 24`, all $\alpha \in [0, 1]$ hit the identical corner `(24, 0, 0, 0, 0.0)` (`$192/day`) because slot `23 → 24` saves `$63.38/day` mean (`7.92×` `$8` fee) and `$523.97/day` $\text{CVaR}_{0.95}$ (`65.5×`), `base_alt = 8` already saturates the supervisor cap, continuous LP relaxation `spot = 0.113574` (`0.098500` post-V3.1) is truncated by budget before integer `spot = 1` (`$32/day`), air surcharges (`$1,610.37`) exceed the `$1,200` budget, and `64/64` baseline training scenarios had `cancelled = False`. Furthermore, HiGHS default `mip_rel_gap = 1e-4` allowed `$2.8–$8.8` premature stops—producing **`8/45` suboptimal solutions** on the relaxed-bound grid (`ub = 100`, up to `+$4.1525/day` error)—all eliminated by enforcing `mip_rel_gap = 0.0` at `+1.45 ms` overhead (`16.90 ms` vs. `15.45 ms`). Introducing a training-only Bernoulli cancellation prior ($p_{\text{cancel}} \in [0, 0.15]$) separated Stage-1 decisions across $\alpha$ in **`12/15`** regimes, yet **`0/15`** beat the static heuristic in `sailing_cancellation` because blank sailings void primary standby while reservation fees remain due.

### 7.2 V3.2 Five Causal Online Capacity-Allocation Controllers

To overcome the `+$2,365.73/day` unpaced intraday degradation exposed in V3.0 (`forecast_ablation_05782e8.md`), V3.2 implements five strictly causal controllers (`src/optimization/online_allocation.py`) estimating Laplace-smoothed hourly arrivals $\mu_h$ and intraday CDF $F(h)$ exclusively from trailing $W = 30$ completed past days $< d$:
1. **P1 — Dynamic Budget Pacing (`dynamic_budget_pacing`):** Caps per-order spend for $F(h) < 0.88$ via $\min(B_{\text{rem}}, \kappa B_{\text{rem}}/\hat{N}_{\text{rem}}, \max(0, B_0 \min(1, \gamma F(h)+\delta) - B_{\text{spent}}))$ with approval pacing and survival fallback. Validation-locked: $(\gamma, \delta, \kappa, \kappa_{\text{fb}}) = (1.05, 0.08, 1.25, 3.00)$.
2. **P2 — Nested Protection (`nested_protection_emsrb`):** Adapts Belobaba (1989) EMSR-b across priority classes and an upgrade tier using Littlewood fractiles $q_j = \text{clip}(1 - r_{j+1}/\bar{r}_j, 0.05, 0.99)$ and VIP relaxation $\theta_{\text{vip}} = 0.75$. Locked: $(z_{\text{slot}}, z_{\text{upg}}, \theta_{\text{vip}}, \beta_{\text{buf}}) = (0.85, 1.00, 0.75, 1.15)$.
3. **P3 — Online Dual Bid-Price Control (`online_dual_bid_price`):** Initializes $10$-dimensional shadow prices $\boldsymbol{\lambda}_t$ from trailing 30-day LP relaxations, picks $\arg\min_a \{c_{i,a}^{\text{obj}} + \boldsymbol{\lambda}_t^\top \mathbf{r}_{i,a}\}$, and updates via entropic Dual Mirror Descent (Balseiro, Lu & Mirrokni, 2023) with consumption-drift feedback and endgame relaxation. Locked: prior scale `1.15`, approval damping `0.75`, $(\eta, \beta_{\text{drift}}) = (0.30, 0.50)$.
4. **P4 — Receding-Horizon Stochastic MPC (`rolling_horizon_mpc`):** Evaluates each feasible discrete action $a$ plus exact continuous future-recourse LP across $S = 3$ quantile scenarios ($q \in \{0.20, 0.50, 0.80\}$, locked demand scale `0.90`) over historical $(\text{priority} \times \text{size})$ prototypes, committing only $a_t$.
5. **P5 — Hybrid Dual + Protection (`hybrid_dual_protection`):** Layers soft EMSR-b VIP/Corporate barriers onto Dual control. Locked: prior scale `1.00`, approval damping `0.50`, $(\eta, \beta_{\text{drift}}) = (0.20, 0.35)$, $z = 1.00$.

### 7.3 V3.5 Five 3D Bin-Packing Solvers and Blind-Review Transitive Load Fix

V3.5 (`src/optimization/bin_packing_3d.py`) benchmarks five solvers sharing an identical nine-constraint validator:
- **FFD / BFD (First/Best-Fit Decreasing):** Sort by volume descending over face-corner candidates; FFD picks first feasible, BFD minimizes local bounding-box volume then wall clearance.
- **EP (Extreme Point):** Extends FFD with six-direction extreme-point projections (Crainic et al., 2008).
- **GA (Genetic Algorithm):** Permutes item/orientation genomes decoded via EP (first chromosome seeded with EP; up to initial + 5 generations × 8 individuals within 1 s).
- **CP-SAT (Exact Integer Constraint Programming):** Encodes all nine physical constraints natively over integer millimeter coordinates in OR-Tools `9.15.6755`.

**Critical Blind-Review Discovery (Offset 3-Layer Transitive Load Propagation):** Initial blind review (`docs/audit/v35_codex_blind_review.md`) caught a subtle **P0 physics bug** shared by both the validator and CP-SAT: computing top load via direct pairwise XY projection intersection missed indirect weight transferred through an offset middle box! In a deterministic 3-item counterexample—container `(8, 4, 8)`, bottom `C` `(6, 4, 4)` max top load `10 kg` at `(0,0,0)`, middle `B` `(8, 4, 2)` mass `10 kg` at `(0,0,4)`, top fragile `A` `(2, 4, 2)` mass `2 kg` at `(6,0,6)`—`A` and `C` touched only at boundary `x = 6` (zero XY overlap), causing both solvers to certify `176 mm³` as `OPTIMAL` with `0` violations despite `C` actually bearing `10 + 2 = 12 kg` (`+20%` overload). Rebuilding both validator and CP-SAT around **direct contact-DAG reachability with per-source boolean deduplication** (preventing double-counting on diamond split-merge paths, verified at `15 kg → 192 mm³` feasible vs. `14 kg` rejected) fixed the counterexample cleanly to **`160 mm³` `OPTIMAL`** (`C + B`), while also closing swept $-X$ extraction clearance, door-frame clearance, strict integer/finite input validation, and union-area support diagnostics (`56/56` tests passing, `APPROVED`).

---

## 8. Experimental Results

All numerical claims below are traced verbatim to their respective V3.0–V3.6 audit artifacts. Financial figures are modeled USD under fixed 147-day contracted selling revenue (`$3,103,176.99` nominal, `$21,110.05/day`).

### 8.1 Offline Isolated $\text{CVaR}_{0.95}$, Clean `A–G` Attribution, Sensitivity, and Tail Priors (V3.0 Foundation)

Removing the 4,272-order legacy test leak shifted `demand_surge` mean cost upward by `+$879.10/day` (`$34,778.10 → $35,657.20`) and flipped modeled surge net margin from positive (`+0.25%`) to negative (`-0.23%`). Across the isolated 147-day × 5-scenario matrix (`docs/audit/cvar_isolation_95a77d0.md`, `policy_ablation_95a77d0.md`, `forecast_ablation_05782e8.md`):
- **Clean Single-Factor Attribution (`D → D+_cap → E/F/G`):** Inserting forecast-free `D+_cap` (`standby = 24`, `$192/day`) reproduced `E = F = G` (`$19,276.92/day` nominal, `98.23%` fulfillment, `8.68%` margin, `$67,741.43/day` $\text{CVaR}_{0.95}$) with **`$0.00`** difference across all five scenarios—proving **100.00%** of `E - D` savings (`-$100,896.23` nominal, `-$231,650.58` surge, `-$242,983.35` slot reduction, `-$106,289.76` rate spike, `-$58,527.78` cancellation) comes from paid capacity and **0.00%** from V2.5's 63-day mean forecast. Marginal greedy `C` (`$21,141.10/day`) was worse than arrival-order rule `B` (`$20,331.50/day`) in `4/5` scenarios (`+$809.60/day` nominal).
- **Blank-Sailing & Sensitivity Boundaries (`sensitivity_95a77d0.md`, `tail_cvar_05782e8.md`):** Locked `α = 0` (`$20,901.41/day`, $\text{CVaR}_{0.95}$ `$78,403.97`) lost to the static heuristic (`$20,834.57`, `$77,834.01`) in `sailing_cancellation`; halving daily budget `$1,200 → $600` reversed `demand_surge` advantage into a loss (`-$717.84 → +$299.01/day` mean; `-$2,181.39 → +$2,617.97/day` $\text{CVaR}_{0.95}$). Relaxing `ub_standby: 24 → 100` turned `demand_surge` margin positive (`+0.51%` to `+1.00%` at `standby = 32–46`) at a quiet-day price (`+$133.81/day` nominal for `standby = 42` vs. `24`).

### 8.2 V3.1 Causal Demand-Surge Replay (`8,307 → 0` Prefix Fix) and NHPP vs. NB Arrivals

Replaying Strategy D (`no booking`, 147 test days, `16,528` total surge orders under PCG64 seed `2028`: `117d` at `1.56×`, `30d` at `2.20×`; `docs/audit/v31_causal_surge_fix.md`) quantifies the exact economic shift of fixing the `8,307` prefix leaks:

| Strategy D Demand-Surge Mode (`16,528` Orders) | Total Cost Legacy → Causal (USD $\Delta$) | Unfulfilled Legacy → Causal | Fulfillment Legacy → Causal ($\Delta$ pp) | Daily $\text{CVaR}_{0.95}$ Legacy → Causal ($\Delta$) |
|---|---:|---:|---:|---:|
| Full-Day Batch (`oracle_batch`) | 5,476,112.16 → 5,481,208.77 (`+5,096.61`) | 4,127 → 4,142 | 75.03% → 74.94% (`-0.09`) | 154,485.97 → 152,552.64 (`-1,933.34`) |
| Online Sequential | 5,770,766.91 → 5,787,731.07 (`+16,964.16`) | 5,835 → 5,859 | 64.70% → 64.55% (`-0.15`) | 162,569.65 → 160,947.94 (`-1,621.71`) |
| Online 4h Wave | 5,722,717.53 → 5,740,534.59 (`+17,817.06`) | 5,584 → 5,640 | 66.21% → 65.88% (`-0.34`) | 161,391.21 → 159,694.41 (`-1,696.80`) |
| Online 8h Wave | 5,661,808.99 → 5,675,056.19 (`+13,247.20`) | 5,343 → 5,365 | 67.67% → 67.54% (`-0.13`) | 157,987.51 → 156,413.89 (`-1,573.62`) |

In the companion 1,000-day arrival simulation (`seed = 2028`), Negative Binomial (NB) arrivals matched NHPP daily means (`86.84–113.67` vs. `87.09–114.66` orders/day) while generating substantially heavier variance and hourly peaks: normal workday variance `90.96` vs. `272.68` (busiest-hour P95 `11` vs. `20`), month-end surge `116.17` vs. `524.24` (P95 `17` vs. `34`), and bulk-client waves `103.02` vs. `2,289.41` (P95 `40` vs. `106.05`).

### 8.3 V3.2 Online Stochastic Capacity Allocation (147-Day Out-of-Sample Benchmark)

Table 8.1 presents the primary 147-day out-of-sample benchmark (`docs/audit/v32_online_allocation_study.md`, `docs/audit/v32_codex_blind_review_and_joint_ablation.md`, nominal `$1,200/day` budget, `standby = 24`, exact V2.6 baseline parity verified):

**Table 8.1 — 147-Day Online Capacity Allocation Main Benchmark (Same-Objective vs. Cross-Objective Strictly Separated)**

| Policy | Mean Cost ($/d) | vs. Myopic ($/d, %) | **Same-Obj Acct Rec. %** | Cross-Obj CP-SAT Ref. % | Risk $J$ Gap % | Emp. Ratio (C / $J$) | Fulfill % | P1 VIP % | Early Depl. % | Latency p50 / p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | **18,711.46** | +2,931.20 (+13.54%) | **100.00%** | 123.90% | 69.46% | 1.0000 / 1.1006 | 99.65 | 99.82 | 0.0 | — (batch) |
| `offline_clairvoyant` (CP-SAT) | 19,276.92 | +2,365.74 (+10.93%) | 80.71% | 100.00% | 99.83% | 1.0302 / 1.0006 | 98.23 | 96.35 | 0.0 | — (batch) |
| `offline_clairvoyant_exact` | 19,277.59 | +2,365.07 (+10.93%) | 80.69% | 99.97% | 100.00% | 1.0303 / 1.0000 | 98.27 | 96.44 | 0.0 | — (batch) |
| `online_wave_8h` | 21,352.73 | +289.93 (+1.34%) | 9.89% | 12.26% | 15.02% | 1.1412 / 1.2798 | 87.81 | 76.89 | 0.0 | — (batch) |
| `online_wave_4h` | 21,489.94 | +152.72 (+0.71%) | 5.21% | 6.46% | 8.15% | 1.1485 / 1.3024 | 86.94 | 74.89 | 0.0 | — (batch) |
| `myopic_online` | 21,642.66 | +0.00 (+0.00%) | 0.00% | 0.00% | 0.00% | 1.1567 / 1.3293 | 85.93 | 74.06 | 44.9 | 0.011 / 0.015 |
| **`dynamic_budget_pacing`** | **19,379.38** | **+2,263.28 (+10.46%)** | **77.21%** | 95.67% | 74.12% | **1.0357** / 1.0852 | **98.08** | **94.61** | **0.0** | **0.014 / 0.025** |
| **`nested_protection_emsrb`** | 19,399.36 | +2,243.30 (+10.37%) | **76.53%** | 94.82% | 78.10% | 1.0368 / 1.0721 | 97.50 | 93.97 | 0.7 | 0.018 / 0.028 |
| **`online_dual_bid_price`** | 19,463.86 | +2,178.80 (+10.07%) | **74.33%** | 92.10% | 84.65% | 1.0402 / 1.0505 | 95.63 | 89.04 | 4.1 | 0.018 / 0.027 |
| **`rolling_horizon_mpc`** | 19,421.30 | +2,221.36 (+10.26%) | **75.78%** | 93.90% | **85.95%** | 1.0379 / **1.0463** | 96.59 | 92.51 | **0.0** | 3.340 / 4.762 |
| **`hybrid_dual_protection`** | 19,436.54 | +2,206.12 (+10.19%) | **75.26%** | 93.25% | 84.16% | 1.0388 / 1.0522 | 95.55 | 89.86 | 4.8 | 0.027 / 0.036 |

- **Paired Block-Bootstrap Inference:** All five challengers strongly outperform both Myopic (7-day block 95% CIs from `[-$3,759.32, -$1,013.86]` for Pacing to `[-$3,725.26, -$881.44]` for Dual; descriptive Wilcoxon $p \le 1.820 \times 10^{-21}$) and 8h wave batching (`-$1,888.87` to `-$1,973.35/day`, all 7-day block 95% CIs strictly below `-$737.07/day`; descriptive Wilcoxon $p \le 1.192 \times 10^{-20}$). Among challengers, cash-cost differences vs. Dual have 7-day block CIs crossing zero (`[-$222.51, +$75.13]` for Pacing $-$ Dual), whereas on risk objective $J$, MPC (`$10,010.12/day`, `85.95%` gap closure) and Dual (`$10,051.13/day`, `84.65%`) clearly beat Pacing (`+$331.81/day`, 95% CI `[+$132.76, +$586.55]`) and EMSR-b (`+$206.45/day`, `[+$70.66, +$383.37]`).
- **Solver Gap Disclosure:** `offline_clairvoyant` (CP-SAT) terminated `135 OPTIMAL / 12 FEASIBLE`; HiGHS default risk oracle (`mip_rel_gap = 1e-4`) had **`11` non-zero gap days** (max `9.835e-05`), verified by strict `mip_rel_gap = 0.0` re-solve to shift objective by `<= 1.128e-09 USD`; `offline_accounting_oracle` achieved **`147/147` OPTIMAL** (`0` non-zero gap days).
- **Three-Way Sequential Attribution (`docs/audit/v32_joint_ablation.json`, V3.1 Causal Generator):** Decomposing `myopic → flat_pacing → dynamic_budget_pacing → priced_pacing` across six scenarios isolates each mechanism's incremental daily savings (7-day block 95% CI):

| V3.1 Causal Scenario | ① Threshold & Uniform Pacing ($/d) | ② Rolling Intraday CDF Forecast ($/d) | ③ Causal LP Shadow Price ($/d) | `cash_oracle` / `myopic` / `priced_pacing` ($/d) |
|---|---:|---:|---:|---|
| **`nominal`** | **`+$2,169.91`** `[992.14, 3,586.49]` | **`+$93.37`** `[11.20, 196.45]` | **`+$338.55`** `[175.91, 548.48]` | `$18,711.46` / `$21,642.66` / **`$19,040.82` (`88.8%`)** |
| **`demand_surge`** | **`+$3,242.59`** `[1,909.40, 4,845.29]` | `-$0.27` `[-31.65, 34.82]` | **`+$52.05`** `[14.87, 93.91]` | `$34,377.26` / `$39,297.94` / **`$36,003.57` (`67.0%`)** |
| **`slot_reduction`** | **`+$2,052.12`** `[740.03, 3,607.83]` | **`+$39.49`** `[14.30, 65.78]` | **`+$200.44`** `[115.92, 302.89]` | `$19,916.56` / `$22,887.12` / **`$20,595.08` (`77.2%`)** |
| **`freight_rate_spike`** | **`+$1,693.67`** `[579.37, 3,037.58]` | **`+$103.24`** `[25.19, 201.18]` | **`+$239.46`** `[85.72, 436.97]` | `$18,711.46` / `$21,047.74` / **`$19,011.37` (`87.2%`)** |
| **`sailing_cancellation`** | **`+$1,731.70`** `[876.46, 2,784.45]` | `+$12.58` `[-47.54, 74.61]` | **`+$220.34`** `[100.82, 377.05]` | `$20,212.12` / `$22,991.35` / **`$21,026.73` (`70.7%`)** |
| **`combined`** | **`+$1,056.12`** `[301.61, 2,000.58]` | `-$64.93` `[-174.13, 2.31]` | **`+$23.91`** `[0.91, 55.15]` | `$39,369.41` / `$42,745.91` / `$41,730.83` (`30.1%`; MPC **`$41,155.72`, `47.1%`**) |

- **Stratification & 10-Regime Phase Transition:** Threshold pacing captures `~95.9%` of Pacing's nominal savings, LP shadow pricing adds positive savings in all six scenarios (lifting nominal `priced_pacing` to `88.8%` recovery), and rolling CDF forecasting turns negative under combined shocks (`-$64.93/day`) where MPC (`$41,155.72/day`, `47.1%`) outperforms Pacing by `$599.01/day`. Across the 10-regime scarcity sweep, three zones emerge: (i) budget starvation (`0.50×`, `0.70×`, `tight_0.7B_0.75S`) favors EMSR-b (`80.1%–86.4%` recovery); (ii) moderate scarcity and single-dimension shocks (`0.85×`, `1.00×`, `slot_reduction_0.50x`, V3.1 `demand_surge_1.65x`) favor Pacing (`65.9%–83.4%`) on cash and MPC on $J$; and (iii) abundant budgets (`1.20×`, `2.00×`, `no_standby`) expose rigid heuristic over-throttling (EMSR-b drops to `31.0%` at `2.00×`), where LP-informed Dual/Hybrid lead (`52.7%–73.6%`). Causal rolling 30-day priors cut full-horizon risk $J$ by `-$301.53` (Dual), `-$332.35` (Hybrid), and `-$148.97/day` (MPC) relative to frozen priors across the October 2017 regime shift.

### 8.4 V3.3 Multilingual Logistics RAG & Deterministic Approval Gating

Table 8.2 reports the held-out test (`N = 156`, unified `top_k = 5`; `docs/audit/v33_multilingual_rag_report.md`, `docs/audit/v33_codex_blind_review.md`) ablation alongside the V3.0 frozen baseline (`13.33%` ZH R@3 on `docs/audit/rag_eval_report.json`):

**Table 8.2 — V3.3 Offline Multilingual RAG Ablation (Held-Out Test `N = 156`, Unified `top_k = 5`)**

| Variant | EN R@3 | ZH R@3 | Mixed R@3 | Multi-Doc R@5 (Full@5) | Full SOP Cite Cov | Correct Abstain | ZH False Abstain | Approval F1 (TP/FP/FN) | Ret p50 / p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline (V3.0 ASCII BM25 + EN ONNX) | 100.0% | 31.2% | 96.9% | 76.9% (53.8%) | 73.8% | 11.8% | 12.5% | 87.4% (38/11/0) | 36.48 / 39.18 |
| Variant A (CJK N-gram + EN Stem BM25) | 100.0% | 100.0% | 100.0% | 96.2% (92.3%) | 98.4% | 17.6% | 0.0% | 93.8% (38/5/0) | 0.38 / 0.56 |
| Variant B (+ Bilingual Glossary) | 100.0% | 100.0% | 100.0% | 92.3% (84.6%) | 96.7% | 14.7% | 0.0% | 93.8% (38/5/0) | 0.62 / 0.96 |
| Variant C (+ Multi-Channel Hybrid RRF) | 100.0% | 96.9% | 100.0% | 92.3% (84.6%) | 96.7% | 8.8% | 0.0% | 92.7% (38/6/0) | 37.52 / 38.27 |
| **Variant D (+ Reranker + Guardrails)** | **96.9%** | **96.9%** | **100.0%** | **96.2% (92.3%)** | **98.4%** | **100.0%** | **0.0%** | **93.8% (38/5/0)** | 39.49 / 40.60 |

Key verification outcomes:
- **Cross-Lingual Recovery:** On the V3.0 frozen 50-query benchmark, Variant D lifts `ZH_crosslingual` Recall@3 from **`13.33%`** (6-SOP V3.0 frozen) / `46.7%` (16-SOP baseline) to **`100.0%`** (`0.0%` ZH false abstention); on the harder 156-query held-out test set, Variant D reaches **`96.9%`** ZH R@3 (`0.0%` ZH false abstention) and **`100.0%`** exact `(sop_id, chunk_id)` pair validity across `655` citations (per-citation SOP/chunk precision honestly reported at `50.8% / 24.6%` under `top_k = 5`). Direct API E2E parity holds identically with `order_id = None` and `order_id = ORD-76705` (`34/34` abstentions, `24/26` multi-doc full SOP hits).
- **Honest Zero-Special-Casing Approval & Structural Hardening:** After removing all `$38` / `CAR-REG-04` exemptions caught in blind review, approval evaluation on all `156` held-out queries reports **`TP = 38, FP = 5, TN = 113, FN = 0`** (`Precision = 88.4%`, `Recall = 100.0%`, **`F1 = 93.8%`**; FP IDs: `EN-023`, `ZH-044`, `MIX-035`, `MIX-048`, `INS-018`; retrieval/abstention misses: `4/156`—`EN-043`, `ZH-043`, `MD-021`, `MD-030`). Six blind-review hardening rounds eliminated five structural root causes—formatted currency parsing (`$1,250`, `$44.50`), split-verb/possessive/DG-omission/binding-quote intent gating, post-LLM authorization contradiction blocking, full signed/unit 3D dimension parsing (180/180 negative/zero/positive unit tests + `90/90` per API route), and `zh-TW` `内` (`U+5185`) character leaks—earning `APPROVED` (`22/22` V3.3 tests passing).

### 8.5 V3.5 Five-Algorithm 3D Bin-Packing Study (Nine Physical Constraints)

From `docs/audit/v35_bin_packing_study.md` and `docs/audit/v35_bin_packing_study.json` (blind-review `APPROVED` in `docs/audit/v35_codex_blind_review.md`), Table 8.3 summarizes the 4-scenario common comparison (`weak-8`, `weak-10`, `weak-12`, `strict`) and key stress scenarios across `53` benchmark rows (`48` feasible plans, `5` CP-SAT timeouts, **`0` violations across all nine constraints**):

**Table 8.3 — V3.5 3D Bin-Packing Five-Algorithm Comparison & Constraint Sensitivity (Seed `35`, OR-Tools `9.15.6755`)**

| Algorithm | Common 4-Case Mean Time (ms) | Common Util. % | Common Load Rate % | `weak-25` Util. % (ms) | `strong` (25) Util. % | `strict` (25) Util. % ($\Delta$ pp vs `weak-25`) | `stops-2` / `stops-3` $\Delta$ pp | `weak-70` Util. % (ms) | Violations (9 Rules) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **FFD** | **7.99** | 49.27 | 81.00 | 69.01 (2.99) | 79.37 | 35.56 (`-33.46`) | `+0.00` / `-12.45` | 71.11 (6.42) | **0** |
| **BFD** | 11.47 | 47.97 | 78.92 | 63.61 (18.76) | 70.37 | 35.56 (`-28.06`) | `+12.81` / `+5.74` | 71.11 (21.36) | **0** |
| **EP** | 8.14 | 49.27 | 81.00 | 69.01 (3.37) | 78.06 | 35.56 (`-33.46`) | `+0.00` / `-12.45` | 71.11 (6.77) | **0** |
| **GA** | 297.23 | **51.17** | **83.00** | **73.71** (275.18) | **80.99** | **43.14** (`-30.57`) | `-4.70` / `-3.94` | **74.25** (976.95) | **0** |
| **CP-SAT** | 656.54 | 48.78 | 81.00 | `TIME_LIMIT` (1,000.97) | `TIME_LIMIT` | 33.59 (gap `56.59%`) | `TIME_LIMIT` / `TIME_LIMIT` | *(not run)* | **0** |

Honest algorithmic findings:
- **Exact vs. Heuristic Frontier:** CP-SAT certified `OPTIMAL` on all three small cases (`weak-8`: `42.55%` in `425.04 ms`; `weak-10`: `54.40%` in `320.83 ms`; `weak-12`: `64.59%` in `878.92 ms`, where BFD trailed optimal by `8.06%`), returned a feasible solution (`33.59%`, `56.59%` bound gap) on `strict` in `1,001.37 ms`, and hit **`TIME_LIMIT` on `5/5` remaining 25-item probes** (`weak-25`, `homogeneous`, `strong`, `stops-2`, `stops-3`). GA beat CP-SAT's 4-case mean (`51.17%` vs. `48.78%`) solely because of `strict` (`43.14%` vs. `33.59%`, `8` vs. `6` items under `1 s`), yet tied EP on `6/11` scenarios—meaning extra search does not always pay off.
- **Constraint Impact & Witness Audit:** Strict payload (`1,850 kg`), top-load (`100 kg`), and fragility reduced utilization by **`-28.06` to `-33.46` percentage points** across heuristics. Every one of the `48` returned plans was independently re-verified for union support, rational CoG, contact-DAG deduplicated load, and sequential extraction, and confirmed feasible (`48/48`) by fixing placements inside CP-SAT.

### 8.6 V3.6 Engineering Reliability, Latency, Fault Matrix, and Drift Verification

From `docs/audit/v36_engineering_reliability_audit.json`, `docs/audit/v36_engineering_reliability_audit.md`, and `docs/audit/v36_codex_blind_review.md` (`APPROVED`):
- **Offline Latency & Contract Coverage:** All **`37`** endpoint/locale/simulation invocations returned HTTP **`200`** in offline `TestClient` mode (`0` Python socket calls across `connect`, `connect_ex`, `getaddrinfo`, `sendto`; `31` OpenAPI operations pinned by recursive schema SHA-256). Representative medians (`p50 / p95 ms`): `GET /api/health` (`1.248 / 1.327`), `GET /api/orders` (`1.207 / 1.268`), `POST /api/v1/ops/drift-check` (`1.022 / 1.557`), `GET /api/v1/ops/reliability` (`2.629 / 3.052`), `POST /api/v1/lcl/plan` (`3.718 / 4.131`), `POST /api/optimize/batch` (`16.510 / 18.059`), `GET /api/orders/{id}/inspect` (`17.493 / 18.097`), `GET /api/v1/online-decision/study` (`23.107 / 23.985`), `POST /api/v1/copilot/chat` across all 5 locales (`43.103–46.311 / 43.538–46.910`), `POST /api/v1/online-decision/replay` (`101.998 / 107.776`), and live 37-day `GET /api/cvar-stress/simulate?mode=isolated` (`997.132 / 1036.495`).
- **Fault-Injection & Drift Self-Check:** Missing model, damaged model (including mtime-preserving corruption), and corrupt SQLite all return safe HTTP **`503`** on scoring/data routes while `/api/health` stays `200` with `model_ready = false` (distinguishing `verified`, `loaded`, and `unavailable` without invoking `joblib.load` on unverified bytes). All `7` invalid-input probes (`malformed`, `budget`, `NaN`, `Inf`, `policy`, `index`, `oversize`) return **`422`** with unknown keys redacted; mocked CP-SAT timeout cleanly preserves `UNKNOWN + feasible greedy / TIME_LIMIT + empty allocations`. Drift self-check confirms stable sample **`ok`** (`PSI = 0.0`, `0` alerts) vs. shifted sample **`critical`** (`PSI = 10.3616`, mean shift `4.2258`, std shift `-1.0`, missing delta `+50%`, out-of-range `100%`, all 5 alerts triggered).
- **Regression & Docker Static Boundary:** No-CSV CI workflow reproduction passed Ruff plus **`346 passed, 34 skipped, 0 failed`** (`1,260` warnings), V3.6 targeted **`43/43`** passing, and V3.5 targeted **`56/56`** passing. **Honest Docker Disclosure:** Colima's default socket was `missing` (`docker info` `failed`); `docker compose config -q`, entrypoint `bash -n`, and build-input checks `passed`, while `image_build` and `container_probe` were **`not run`** (and Compose `/api/health` checks HTTP liveness only, not scoring readiness).

---

## 9. System Architecture

### 9.1 Full-Stack V3.1–V3.6 Architecture

ChainCopilot decouples data governance, predictive risk/drift analytics, offline/online prescriptive solvers, physical packing & grounded multilingual RAG, and an auditable Control Tower frontend behind a single ASGI verification boundary:

```mermaid
flowchart TB
    subgraph L1["1. Data, SOP & Integrity Layer"]
        RAW["Public DataCo CSV / CI Synthetic Fallback"] --> PREP["Leakage Blacklist + 7d Gap + V3.1 Causal Stream"]
        SOP["16 Bilingual SOPs (49 Sections) + Glossary"]
        SHA["SHA-256 Registry (.joblib.sha256 / Env Pin)"]
        PREP --> DB["SQLite Operational Store"]
    end
    subgraph L2["2. Predictive & Drift Monitoring Layer"]
        ML["Isotonic XGBoost + Actionable TreeSHAP + IPW/AIPW"]
        DRIFT["V3.6 Drift Monitor (PSI / Moments / Missing / Range)"]
        PREP --> ML
        ML --> SHA
        PREP --> DRIFT
    end
    subgraph L3["3. Prescriptive & Physical Solvers"]
        ONLINE["V3.2 Online Controllers (Pacing / EMSR-b / Dual / MPC / Hybrid)"]
        CVAR["HiGHS CVaR95 (gap=0.0) + CP-SAT + Exact-PMF"]
        PACK["V3.5 3D Bin Packing (FFD/BFD/EP/GA/CP-SAT, 9 Rules)"]
        ML --> CVAR
        CVAR --> ONLINE
    end
    subgraph L4["4. Multilingual Copilot & Freight Domain"]
        RAG["V3.3 Hybrid RAG (CJK N-gram + RRF + Reranker + Gates)"]
        RADAR["Read-Only Carrier Slot Radar + LCL 3D Studio"]
        SOP --> RAG
        SHA --> RAG
    end
    subgraph L5["5. Reliable API & Light-First Control Tower UI"]
        ASGI["ASGI Request-ID + JSON Logs (512 Ring) + Redaction"]
        API["FastAPI OpenAPI 3.1 (31 Contracts, 503/422 Guards)"]
        UI["React 19 + Vite Light-First Control Tower (5 Locales, 6 Pages)"]
        ONLINE --> API
        PACK --> API
        RAG --> API
        RADAR --> API
        DRIFT --> API
        ASGI --> API
        API <--> UI
    end
```

### 9.2 V3.4 Minimal Light-First Control Tower UI

Upgrading V3.0's dark Maritime Precision workbench, V3.4 (`docs/audit/v34_ui_codex_closeout.md`, `docs/audit/v34_ui_codex_blind_review.md`, **`APPROVED`**) delivers a minimal light-first Control Tower (`Light / Dark / System` theme switcher; `16px` root / `20/14/12px` type scale; `8/16/24px` grid; `en`, `zh-CN`, `zh-TW`, `ja`, `es` complete UI localization) across six primary pages plus dedicated LCL 3D and Online Decision Lab views:
- **Decision Honesty & Visibility:** Separates global `/api/metrics` from uploaded CSV queues (`174 × $12 = $2,088` estimated demand vs. `$250` cap = `$1,838` estimated overage, eliminating fabricated progress bars); pins latest Copilot cards to top with a sticky, keyboard-focusable `role="alert"` approval banner (remaining visible at `y = 290–360px` after scrolling `350px` on a `1,058px` `$60` supervisor-approval response).
- **Accessibility & Responsive Sign-Off:** Verified sRGB contrast `#4B5563` on `#F9FAFB` (`7.23:1`) and `#F3F4F6` (`6.87:1`); `64` production-bundle viewport measurements across `1440×900` (all 5 locales × 8 views) and `1366×768`, `390×844`, `320×768` (EN × 8 views) with **`0px` horizontal overflow**, **`0` console errors/warnings**, `50/50` unclipped strategy-selector checks across 5 locales × 5 widths, `19` live API endpoints exercised, and `8/8` desktop screenshots (`v34-light-01-overview.png` through `v34-light-06-copilot.png`) scored **`9/10`** in independent blind review. Production Vite build: `tsc --noEmit` `0` errors, `node --test` `4/4`, entry `113.68 kB` (`45.04 kB` gzip), largest chunk `vendor-recharts` `315.88 kB` (`75.84 kB` gzip), `0` chunk warnings.

### 9.3 V3.6 Tamper-Evident Integrity, Non-Leaking Logging, and Migration Safety

Model training (`src/ml/train.py`) and TF-IDF indexing (`src/rag/index.py`) emit paired `.joblib.sha256` sidecars; environment-pinned `RISK_MODEL_SHA256` and `TFIDF_MODEL_SHA256` take precedence over local sidecars (preventing silent trust of modified local files, while noting that local sidecars alone cannot defend against an adversary who modifies both model and sidecar simultaneously). Raw Uvicorn (`--no-access-log`) and Nginx access logs are disabled; application INFO logs emit route templates and server-generated request IDs into JSON logs + a 512-entry in-memory ring buffer, preserving emitted status codes with `RESPONSE_INTERRUPTED` on mid-stream faults, and `src/ops/public_reports.py` recursively projects audit reports to logical filenames only.

---

## 10. Industry Validation

### 10.1 Operational Integration: Three Scenarios, Read-Only Slot Radar, and LCL 3D Studio

ChainCopilot packages solver outputs for frontline coordinators into a standardized **five-part decision packet** (`What Happened → 4-Option Quantified Comparison → Why Recommended → Risks & Preserved Negative Findings → Mandatory Human Approvals Checklist`, with `cannot_auto_execute = True`) across three one-click operational scenarios:
1. **Capacity Shortage / Rollover (`CNTXG → DEHAM`, 72h Pre-Cutoff):** Compares alternate contract carrier (`OCEAN-BETA`), spot (`OCEAN-GAMMA`), and deferral against V2.5 `slot_reduction` (`-50%`, lifting fulfillment `43.07% → 95.44%`, margin `-15.89% → +2.46%`) while flagging LCL customs manifest re-linking overhead.
2. **Peak-Season Intraday Demand Surge (`1.56×–2.20×`):** Links `Online Decision Lab` intraday budget pacing (`$19,379.38` nominal / `$36,055.61` surge vs. `$39,297.94` Myopic) directly to explicit negative-margin disclosures (`-0.23%` at `ub = 24`).
3. **Pre-Cutoff Blank Sailing & Selective Sea-to-Air Triage (48h Pre-Cutoff):** Explicitly discloses that primary standby fails structurally on cancelled vessels (`$20,901.41` vs. `$20,834.57` heuristic), enforcing mandatory manager sign-off and written shipper consent before sea-to-air conversion.

Supporting domain modules—**Carrier Slot Radar** (read-only over synthetic `OCEAN-ALPHA`–`OCEAN-DELTA`, 30m cooldown, `22:00–08:00` quiet hours, `[3, 5, 7, 10]`m 429 backoff, `0` brand leaks) and **LCL 3D Consolidation Studio** (`72/28` desktop split, ISO `20GP`/`40GP`/`40HQ` extreme-point packing, CoG target, CTU Code Annex 7 §2.3.8 dunnage, synthetic LCL-vs.-FCL breakevens `13.85 / 24.91 / 27.12 W/M`)—translate optimization into concrete desk actions.

### 10.2 Anonymous Practitioner Validation Protocol & Four Structured Simulation Tasks

To empirically validate workflow realism, approval bands (`≤ $35` Auto / `$35–$150` Supervisor / `> $150` Manager), and negative-finding trustworthiness without exposing any employer, customer, or rate-card data, we finalized a bilingual 5–10 minute **Anonymous Ocean Freight Forwarding Practitioner Validation Guide** (`docs/industry/`, recording role and trade-lane category only) paired with **four structured hands-on simulation walkthrough tasks**:
1. **Task 1 (Rollover Triage & Slot Radar):** Review a 72h pre-cutoff `SOLD_OUT` alert, evaluate alternate carrier rankings, and audit the 5-part decision card's human approval checklist.
2. **Task 2 (Intraday Surge Pacing in Online Decision Lab):** Compare `Myopic Online` morning budget exhaustion against `Dynamic Budget Pacing` and `Receding-Horizon MPC` across nominal and surge timelines, rating whether shadow-price hurdle rates match desk escalation logic.
3. **Task 3 (LCL 3D Consolidation & LCL-vs.-FCL Breakeven):** Inspect a 3D multi-pallet stowage plan (`72/28` blueprint + CoG + rear-door clearance + top-load constraints) and verify when consolidating into `20GP`/`40HQ` FCL beats LCL.
4. **Task 4 (Multilingual Copilot & Red-Line Approval Gating):** Query the Copilot in English or Chinese on a `$60` carrier reroute and an unauthorized release-without-original-B/L request, confirming sticky Supervisor Approval visibility and mandatory abstention.

> **Honest Field-Collection Disclosure (`0` Interviews Collected).** As of this V3.7 release, the anonymous bilingual practitioner questionnaire (`docs/industry/`) and the four structured simulation walkthrough tasks are **finalized and ready for offline administration, but `0` practitioner interviews and `0` hands-on evaluation sessions have been collected to date**. No empirical practitioner scores, quotes, calibrated threshold overrides, or qualitative field findings are fabricated or implied anywhere in this report.

---

## 11. Limitations

1. **Retrospective Single-Dataset Scope (`historical_reanalysis`):** All predictive, forecasting, $\text{CVaR}_{0.95}$, and online allocation experiments evaluate the same public 2015–2018 DataCo panel (`147` serially correlated test days) paired with illustrative synthetic Tianjin–Europe tariffs, budgets, and disruption multipliers. Even with strict lock-before-test-read isolation and 7-day block bootstrap CIs, repeated historical evaluation cannot replace external multi-carrier prospective trials.
2. **Predictive Identification & Clock-Rule Boundaries:** DataCo's target flag omits `1,650 / 2,855` late cancellations, exhibits `8,479` unseen-category test orders, has weak intra-tier AUC on `Standard Class` (`0.5339`), and is dominated inside `Same Day` by a noon clock rule (`AUC 0.9918 → 0.4885` at constant hour). Observational IPW/AIPW estimates cannot eliminate unmeasured urgency or decouple tier upgrades from deadline changes.
3. **Prescriptive & Online Control Failure Modes:** Pre-booked primary standby structurally loses to the static heuristic on `sailing_cancellation` (`0/15` tail-prior configs win); rolling intraday CDF forecasting turns flat/negative under causal surges (`-$0.27/day`) and combined shocks (`-$64.93/day`); `online_dual_bid_price` degrades during unforecasted pressure spikes (`66.59%` accounting recovery on 37 pressure days, `55.32%` under V3.1 surge); pacing/EMSR-b over-throttle when budgets are abundant (`31.0%–44.6%` at `budget_2.00x`); and `offline_clairvoyant` (CP-SAT) terminates `FEASIBLE` on `12/147` nominal days.
4. **Offline Deterministic RAG Boundaries:** Because `multilingual-e5` and `BGE-M3` weights are not installed locally, Variant D relies on deterministic CJK n-grams, a curated bilingual glossary, and lexical/structural guardrails rather than neural NLI or multilingual dense encoders. The 156-query test split is a **known-set regression benchmark** sharing 18 topics with `dev`; novel slang or unseen adversarial circumlocutions may still evade deterministic patterns, and `citation_pair_validity = 100.0%` verifies index pairing rather than human claim-level entailment.
5. **3D Bin-Packing Planning Boundaries:** V3.5 models integer axis-aligned static geometry with straight-line $-X$ extraction and conservative contact-DAG weight propagation; it omits vehicle dynamics, cargo lashing/friction, forklift turning radii, and real load-safety certification. Under a 1-second budget, CP-SAT times out on `5/6` 25-item instances (`strict` returns `FEASIBLE` with `56.59%` bound gap) and is not run at 45/70 items.
6. **Engineering Verification & Uncollected Field Validation Gaps:** V3.6 offline network verification intercepted Python socket calls inside `TestClient` only (not OS-level sandboxing or native library tracing); CP-SAT timeouts were mocked rather than wall-clock timed; **Colima's Docker socket was unavailable locally**, so Docker image builds, container runtime probes, and live container logs were **`not run`** (and Compose `/api/health` verifies HTTP liveness only, not model/SQLite scoring readiness); local `.joblib.sha256` sidecars require read-only distribution or independent env pins to resist joint tampering; and **`0` practitioner interviews** have been collected offline to date.

---

## 12. Conclusion

This report assembled and fact-checked the complete **ChainCopilot V3.1–V3.6** research and engineering arc—tracing how predictive analytics, two-stage stochastic optimization, online sequential control, grounded multilingual RAG, constrained 3D bin packing, and tamper-evident systems engineering reinforce one another when subjected to adversarial self-audits and independent blind review.

Across six empirical iterations, four durable lessons stand out:
1. **Causal Rigor Reveals True Value Drivers:** Fixing a `4,272`-order legacy booking leak and an `8,307 / 9,619` surge-prefix leak, separating paid capacity (`100.00%`) from mean forecasting (`0.00%`), and strictly isolating same-objective accounting recovery (**`74.33%–77.21%`**) from cross-objective CP-SAT ratios (`92.10%–95.67%`) prevented inflated claims and pinpointed why threshold pacing (`+$2,169.91/day`) and causal LP shadow pricing (`+$338.55/day`) drive real online gains while point-forecast refinement fails under asymmetric shortage costs.
2. **Deterministic Guardrails and Physical Witnesses Catch Silent Failures:** Removing test-set special-casing exposed honest approval performance (`F1 = 93.8%`, `FP = 5`, `FN = 0`) while lifting offline Chinese RAG Recall@3 from `13.33% → 96.9%`; independent blind review of 3D packing uncovered and closed an offset 3-layer transitive load defect (`176 → 160 mm³`) via contact-DAG deduplication (`48/48` witness-verified plans, `0` violations).
3. **Production Trust Requires Verifiable Engineering & Transparent Boundaries:** Pairing a WCAG-verified, five-locale light-first Control Tower (`64` overflow checks `0px`, `8/8` views `9/10`) with SHA-256 artifact digests, `37/37` offline `200` API benchmarks, `31` OpenAPI schema digests, PSI drift detection, and explicit disclosure of unrun Docker builds and `0` field interviews demonstrates applied AI discipline grounded in evidence rather than hype.

### Future Work

1. **Adaptive Regime-Switching Online Control:** Combine sub-millisecond `priced_pacing` (`88.8%` nominal recovery) with automatic escalation to `rolling_horizon_mpc` (`$41,155.72/day` in combined shocks) when live PSI drift or intraday arrival velocity breaches historical P90 thresholds.
2. **Transferable Multi-Carrier Buffers & Prospective External Trials:** Replace single-carrier standby (structurally vulnerable to blank sailings) with transferable multi-carrier slot options, and validate on anonymized prospective carrier logs recording original customer deadlines and booking-time quotes.
3. **Offline Multilingual Neural Encoders & Sealed Blind Adversarial Suites:** Benchmark locally hosted `BGE-M3` / `multilingual-e5` embeddings and lightweight neural NLI safety verifiers on newly sealed, out-of-distribution paraphrase suites.
4. **Hybrid 3D Packing & Live Container Runtime Verification:** Warm-start CP-SAT from GA/EP feasible solutions to close 25-item bound gaps, incorporate dynamic axle-load limits, and execute full Docker image build and container readiness probes in an active container-runtime CI runner.
5. **Offline Practitioner Field Study Execution:** Administer the finalized anonymous questionnaire (`docs/industry/`) and four simulation walkthrough tasks across export OP/CS/Supervisor/Manager roles to empirically calibrate approval tiers and operational CP-SAT constraints.

### References

1. Agrawal, S., Wang, Z., & Ye, Y. (2014). A dynamic near-optimal algorithm for online linear programming. *Operations Research*, 62(4), 876–890.
2. Balseiro, S. R., Lu, H., & Mirrokni, V. (2023). The best of many worlds: Dual mirror descent for online allocation problems. *Operations Research*, 71(1), 101–119.
3. Belobaba, P. P. (1989). Application of a probabilistic decision model to airline seat inventory control. *Operations Research*, 37(2), 183–197.
4. Birge, J. R., & Louveaux, F. (2011). *Introduction to Stochastic Programming* (2nd ed.). Springer.
5. Bischoff, E. E., & Ratcliff, M. S. W. (1995). Issues in the development of approaches to container loading. *Omega*, 23(4), 377–390.
6. Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. In *Proceedings of the 22nd ACM SIGKDD* (pp. 785–794).
7. Constante, F., Silva, F., & Pereira, A. (2019). *DataCo Smart Supply Chain for Big Data Analysis* [Dataset]. Mendeley Data, Version 5. https://doi.org/10.17632/8gx2fvg2k6.5
8. Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. In *Proceedings of the 32nd ACM SIGIR* (pp. 758–759).
9. Crainic, T. G., Perboli, G., & Tadei, R. (2008). Extreme point-based heuristics for three-dimensional bin packing. *INFORMS Journal on Computing*, 20(3), 368–384.
10. Huangfu, Q., & Hall, J. A. J. (2018). Parallelizing the dual revised simplex method. *Mathematical Programming Computation*, 10(1), 119–142. (HiGHS).
11. IMO, ILO, & UNECE. (2014). *Code of Practice for Packing of Cargo Transport Units (CTU Code)*, Annex 7.
12. Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. In *Advances in Neural Information Processing Systems (NeurIPS)*, 30, 4765–4774.
13. Lundberg, S. M., Erion, G., Chen, H., et al. (2020). From local explanations to global understanding with explainable AI for trees. *Nature Machine Intelligence*, 2(1), 56–67.
14. Martello, S., Pisinger, D., & Vigo, D. (2000). The three-dimensional bin packing problem. *Operations Research*, 48(2), 256–267.
15. Perron, L., & Didier, F. (2024). CP-SAT Solver. *Google OR-Tools*. https://developers.google.com/optimization/cp/cp_solver
16. Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
17. Robins, J. M., Rotnitzky, A., & Zhao, L. P. (1994). Estimation of regression coefficients when some regressors are not always observed. *Journal of the American Statistical Association*, 89(427), 846–866.
18. Rockafellar, R. T., & Uryasev, S. (2000). Optimization of conditional value-at-risk. *Journal of Risk*, 2(3), 21–41.
19. Rockafellar, R. T., & Uryasev, S. (2002). Conditional value-at-risk for general loss distributions. *Journal of Banking & Finance*, 26(7), 1443–1471.
20. Shapiro, A., Dentcheva, D., & Ruszczyński, A. (2021). *Lectures on Stochastic Programming: Modeling and Theory* (3rd ed.). SIAM.
21. Talluri, K. T., & van Ryzin, G. J. (2004). *The Theory and Practice of Revenue Management*. Springer.
22. Zadrozny, B., & Elkan, C. (2002). Transforming classifier scores into accurate multiclass probability estimates. In *Proceedings of the 8th ACM SIGKDD* (pp. 694–699).
