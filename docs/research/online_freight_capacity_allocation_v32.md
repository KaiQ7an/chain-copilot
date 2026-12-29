# Online Freight Capacity Allocation Under Uncertain Demand and Limited Recourse

**Abstract.** Real-time freight exception remediation requires allocating scarce daily budgets, standby slots, alternate carriers, air-weight caps, and approval quotas sequentially. In this strict causal `historical_reanalysis` of the public DataCo panel (147 test days, 9,766 orders) on the V3.1 deterministic streaming causal generator, Myopic Online incurs $21,642.66/day (85.93% fulfillment) versus $18,711.46/day (99.65% fulfillment) for the exact same-objective Offline Accounting Oracle (`mip_rel_gap = 0.0`, zero days undercut) and $19,276.92/day (98.23%) for the cross-objective CP-SAT risk-adjusted reference; 4-hour ($21,489.94/day) and 8-hour ($21,352.73/day) batching recover at most 9.89% of the same-objective accounting gap. We formalize a finite-horizon stochastic online knapsack with discrete recourse and benchmark five validation-locked causal controllers—Dynamic Budget Pacing, Littlewood–EMSR-b Nested Protection, Online Dual Bid-Price Control, Receding-Horizon Stochastic MPC, and Hybrid Dual + Nested Protection—under zero lookahead. Out of sample, all five save $2,178.80–$2,263.28/day (-10.07% to -10.46% vs. Myopic; 7-day circular block bootstrap 95% CIs strictly below -$881.44/day; descriptive Wilcoxon $p \le 1.820 \times 10^{-21}$ vs. Myopic and $p \le 1.192 \times 10^{-20}$ vs. 8h batching), achieving **74.33%–77.21% same-objective accounting recovery** (92.10%–95.67% relative to the cross-objective CP-SAT risk reference) and 74.12%–85.95% risk-objective gap closure, while cutting early budget depletion from 44.9% to 0.0%–4.8% at 0.014–0.027 ms median latency (analytical) or 3.340 ms (MPC). Three-way sequential attribution on V3.1 causal scenarios decomposes nominal gains into threshold pacing (+$2,169.91/day), causal LP shadow pricing (+$338.55/day), and rolling intraday CDF forecasting (+$93.37/day; neutral to negative under surges and combined shocks). We transparently disclose solver optimality gaps (CP-SAT 135 OPTIMAL / 12 FEASIBLE; HiGHS default 11 non-zero gap days, max $9.835 \times 10^{-5}$, strict zero-gap diff $\le 1.128 \times 10^{-9}$ USD), a 6-scenario joint replay, a 10-regime scarcity sweep, and honest negative findings.

---

## 1. Introduction and Operational Motivation

International ocean-air Less-than-Container-Load (LCL) forwarding desks resolve daily shipment exceptions caused by primary slot shortages, cubic-meter (CBM) cap overruns, cut-off misses, and elevated delay risk by choosing discrete remediation actions—standby release, alternate carrier, spot slots, next-sailing deferral, split shipment, or sea-to-air conversion—or leaving orders unresolved under contractual penalties.

Offline optimization pools full-day exceptions into a global integer program, yet live booking cut-offs preclude holding morning exceptions until midnight. On the 147-day DataCo test horizon (CNTSN $\to$ NLRTM/DEHAM illustrative sample lane; Strategy E: 24 standby slots at $192.00/day, $1,200.00/day budget), baseline audits quantify the *price of online sequentiality*: the exact **Offline Accounting Oracle** achieves $18,711.46/day (99.65% fulfillment, 99.82% VIP), the cross-objective **CP-SAT Risk Reference** achieves $19,276.92/day (98.23%, 96.35% VIP), **8h/4h wave batching** incur $21,352.73/day and $21,489.94/day (only 9.89% and 5.21% same-objective accounting recovery), and **Myopic Online** incurs $21,642.66/day (85.93%, 74.06% VIP).

The driver is *morning budget burn*: single-order upgrades (Actions B, C, E) consume 8×–14× more daily budget than Action A, causing Myopic Online to exhaust the $1,200.00 budget before 70% intraday progress on 44.9% of test days (100.0% in September 2017) and strand afternoon shipments. We benchmark five strictly causal online controllers and a three-way sequential ablation to recover this gap with zero batch-holding delay.

---

## 2. Problem Formulation and Dual-Oracle Benchmark Design

On operating day $d$, an unknown sequence of exception orders $i = 1, \dots, N_d$ arrives chronologically by $(h_i, \text{order\_id}_i)$ after causal primary ocean allocation ($h_i \in \{0,\dots,23\}$). Each order $i$ carries customer priority $p_i \in \{\text{P1\_VIP}, \text{P2\_CORPORATE}, \text{P3\_STANDARD}\}$, contracted selling revenue $R_i$, buying rate $B_i^{\text{buy}}$, chargeable weight $w_i$ (kg), and baseline delay risk $\pi_i$.

Each arriving exception admits discrete remediation options $\mathcal{A}(i) \subseteq \{A, B, C, D, E, F\}$ plus unresolved fallback $\varnothing$. Action $a \in \mathcal{A}(i)$ incurs remediation spend $b_{i,a} \ge 0$, deterministic SLA transit-delay penalty $s_{i,a} \ge 0$, and residual delay risk $r_{i,a} \in [0, 1]$, yielding the **risk-adjusted recourse objective**:
$$
c_{i,a}^{\text{obj}} = b_{i,a} + s_{i,a} + r_{i,a} E_i, \qquad E_i = \beta_{p_i} R_i + 0.25 \cdot \text{Sales}_i,
$$
with priority exposure multipliers $\beta_{p_i} \in \{1.15, 0.90, 0.65\}$. Leaving order $i$ unresolved ($a = \varnothing$) consumes zero shared resources and incurs $u_i^{\text{obj}} = \gamma_{p_i} R_i + 50.0$, with $\gamma_{p_i} \in \{1.50, 1.35, 1.25\}$.

Each action consumes a $K = 10$-dimensional resource vector $\mathbf{r}_{i,a} = (b_{i,a},\, \mathbf{e}_a,\, w_i \mathbb{1}_{a=F},\, \mathbb{1}_{\text{sup}},\, \mathbb{1}_{\text{mgr}})^\top$ bounded by the day-start endowment $\mathbf{b}_0 = (B_0, S_A, \dots, S_F, W_{\text{air}}, M_{\text{sup}}, M_{\text{mgr}})^\top$. Under nominal Strategy E, $B_0 = \$1{,}200$, $S_A = 6 + 24 = 30$, $(S_B, S_C, S_D, S_E, S_F) = (8, 6, 20, 4, 4)$, $W_{\text{air}} = 3{,}500$ kg, $M_{\text{sup}} = 8$ Shift Supervisor approvals ($35 < b_{i,a} \le 150$), and $M_{\text{mgr}} = 4$ Regional Ops Manager approvals ($b_{i,a} > 150$ or $a = F$).

### 2.1 Same-Objective Accounting Oracle vs. Cross-Objective Risk Reference

A critical methodological distinction—verified during independent blind audit—separates two offline benchmarks over the identical feasible set $\mathcal{X}(\mathbf{b}_0) = \{\mathbf{x} \in \{0,1\}^{\sum |\mathcal{A}(i)|+1} : \sum_a x_{i,a} + x_{i,\varnothing} = 1,\; \sum_{i,a} \mathbf{r}_{i,a} x_{i,a} \le \mathbf{b}_0\}$:

1. **Same-Objective Offline Accounting Oracle (`offline_accounting_oracle`, HiGHS `mip_rel_gap = 0.0`):** Directly minimizes realized deterministic accounting cost $C_{\text{acct}}(\mathbf{x}) = \sum_{\text{Normal}} B_i^{\text{buy}} + \sum_{\text{Rem}} (B_i^{\text{buy}} + b_{i,a_i} + s_{i,a_i}) + \sum_{\text{Unres}} \text{round}(\gamma_{p_i} R_i, 2) + C_{\text{res}}$. Because it optimizes the exact same objective as reported P&L, every feasible policy $\pi$ satisfies $C_{\text{acct}}(\pi) \ge C^*_{\text{acct}}(\mathbf{b}_0)$ on 147/147 days. Its denominator $(C_{\text{myopic}} - C^*_{\text{acct}})$ defines **Same-Objective Accounting Recovery** (our primary accounting recovery metric).
2. **Cross-Objective Risk-Adjusted Reference (`offline_clairvoyant` / `offline_clairvoyant_exact`):** Minimizes risk-adjusted recourse objective $J(\mathbf{x}) = \sum_i (\sum_a c_{i,a}^{\text{obj}} x_{i,a} + u_i^{\text{obj}} x_{i,\varnothing})$. On $J(\mathbf{x})$, every online policy strictly satisfies $J(\pi) \ge J^*_{\text{exact}}(\mathbf{b}_0)$ on 147/147 days. However, because $J$ penalizes expected residual delay exposure $r_{i,a} E_i$ omitted from $C_{\text{acct}}$, the CP-SAT risk reference ($19,276.92/day) is *not* an accounting lower bound—indeed, `dynamic_budget_pacing` undercuts CP-SAT's cash cost on 88/147 days. Dividing accounting savings by $(C_{\text{myopic}} - C_{\text{CP-SAT}})$ yields a cross-objective ratio (92.10%–95.67%), which we report strictly separately and never label as accounting recovery. Furthermore, we report out-of-sample *empirical cost/objective ratios* rather than claiming worst-case theoretical competitive ratios.

### 2.2 Strict Causal Online Protocol and V3.1 Streaming Generator

At arrival step $t$ (hour $h_i$) on day $d$, every online policy commits irrevocably to $a_i$ using *only*: (i) historical statistics, LP dual priors, and prototypes estimated from completed past days $< d$ (trailing $W = 30$ completed days); (ii) known day-start endowments $\mathbf{b}_0$; and (iii) arrived orders $\le t$ and remaining pools $\mathbf{b}_{\text{rem}}$. All demand-surge and six-scenario stress replays run on the **V3.1 deterministic streaming causal generator** (`src/reasoning/arrival_process.py`), eliminating legacy full-day surge prefix leakage (0 mismatches across 9,619 prefixes vs. 8,307 mismatches in the retired generator).

---

## 3. Progressive Online Control Policies

All five controllers live in `src/optimization/online_allocation.py`. From trailing past days $< d$, we estimate Laplace-smoothed hourly arrival counts $\mu_h$ and CDF $F(h) = \sum_{u \le h} \mu_u / \sum_{u=0}^{23} \mu_u$, giving expected remaining exceptions $\hat{N}_{\text{rem}}(h, m_h) = \max(1, \max(0, \mu_h - m_h) + \sum_{u > h} \mu_u)$.

- **P1 — Dynamic Budget Pacing (`dynamic_budget_pacing`):** For $F(h) < 0.88$, caps spend at $\min(B_{\text{rem}},\, \kappa B_{\text{rem}}/\hat{N}_{\text{rem}},\, \max(0, B_0 \min(1, \gamma F(h) + \delta) - B_{\text{spent}}))$ with approval pacing and survival fallback $\kappa_{\text{fb}} (B_{\text{rem}}/\hat{N}_{\text{rem}})$. Locked: $(\gamma, \delta, \kappa, \kappa_{\text{fb}}) = (1.05, 0.08, 1.25, 3.00)$.
- **P2 — Nested Protection (`nested_protection_emsrb`):** Adapts Belobaba (1989) EMSR-b (Talluri & van Ryzin, 2004) across priority tiers plus an upgrade class. Scaling moments by $\rho = \hat{N}_{\text{rem}}/\hat{N}_{\text{day}}$, Littlewood fractiles $q_j = \text{clip}(1 - r_{j+1}/\bar{r}_j, 0.05, 0.99)$ define slot/budget protection levels $y_j^{\text{slot}}(h) = \max(0, \bar{\mu}_j + z_{\text{slot}} \Phi^{-1}(q_j)\bar{\sigma}_j)$ and $y_j^{\text{budget}}(h) = \beta_{\text{buf}} y_j^{\text{slot}}(h)\bar{b}_{1..j}$, plus upgrade floor $y_{\text{basic}}^{\text{budget}}$ relaxed by $\theta_{\text{vip}} = 0.75$ for P1 VIP. Locked: $(z_{\text{slot}}, z_{\text{upg}}, \theta_{\text{vip}}, \beta_{\text{buf}}) = (0.85, 1.00, 0.75, 1.15)$.
- **P3 — Online Dual Bid-Price (`online_dual_bid_price`):** Assigns shadow prices $\boldsymbol{\lambda}_t \in \mathbb{R}_{\ge 0}^{10}$ initialized from trailing 30-day LP relaxations against $\mathbf{b}_0$ (Agrawal, Wang & Ye, 2014). Each arrival picks $\arg\min_{a \in \mathcal{A}_{\text{feas}}(i) \cup \{\varnothing\}} \{c_{i,a}^{\text{obj}} + \boldsymbol{\lambda}_t^\top \mathbf{r}_{i,a}\}$, followed by entropic Dual Mirror Descent (Balseiro, Lu & Mirrokni, 2023) with drift feedback $d_{k,t} = (1 - b_{k,\text{rem}}/b_{k,0}) - F_{\text{elapsed}}$ and endgame relaxation ($0.70\times$ when $F_{\text{elapsed}} \ge 0.85, d_{k,t} < -0.05$). Locked: prior scale $1.15$, approval damping $0.75$, $(\eta, \beta_{\text{drift}}) = (0.30, 0.50)$, mirror mode.
- **P4 — Receding-Horizon Stochastic MPC (`rolling_horizon_mpc`):** Enumerates each discrete $a \in \mathcal{A}_{\text{feas}}(i) \cup \{\varnothing\}$ and solves the exact continuous future-recourse LP across $S = 3$ quantile scenarios ($q \in \{0.20, 0.50, 0.80\}$, locked demand scale $0.90$) over historical $(\text{priority} \times \text{size})$ prototypes for $\hat{N}_{\text{rem}}'$, executing only $a_t$.
- **P5 — Hybrid Dual + Protection (`hybrid_dual_protection`):** Layers soft EMSR-b VIP/Corporate scarcity barriers onto Dual control. Locked: soft barriers, prior scale $1.00$, approval damping $0.50$, $(\eta, \beta_{\text{drift}}) = (0.20, 0.35)$, $z = 1.00$.

---

## 4. Experimental Protocol, Statistical Inference, and Solver Gap Disclosure

Chronological splits match canonical DataCo audits (`docs/audit/v32_online_allocation_study.json`): **Train** `2015-01-02..2017-03-07` (796 days, 45,467 orders; 7-day maturity gap), **Validation** `2017-03-17..2017-09-04` (172 days, 9,817 orders), and **Test** `2017-09-06..2018-01-30` (147 days, 9,766 orders). All 100 hyperparameter candidates were evaluated and archived strictly on validation (nominal + 0.70× budget) prior to reading `test.csv`.

**Statistical Inference Under Serial Autocorrelation.** Because the 147-day DataCo test horizon is a serially correlated `historical_reanalysis` with weekly seasonality and a sharp October 2017 cargo-mix shift, primary inference relies on **7-day circular block bootstrap 95% confidence intervals** (21 blocks $\times$ 7 days = 147 days, 10,000 draws, seed `2026032`) under Common Random Numbers (CRN). Two-sided Wilcoxon signed-rank $p$-values are reported solely as descriptive supplements and are separated by comparator (Myopic vs. 8-hour wave) across the five challengers; they do not imply iid live-deployment guarantees.

**Solver Status & 11-Day Non-Zero Optimality Gap Disclosure.** Solver status summaries and the 11 non-zero gap days across the 147 nominal test days are archived in `docs/audit/v32_online_allocation_study.json`, with the full 147-day per-day strict risk re-solve comparison table archived in `docs/audit/v32_joint_ablation.json`:
- `offline_clairvoyant` (OR-Tools CP-SAT, 0.25s deterministic limit, 0.5% relative gap): **135 OPTIMAL / 12 FEASIBLE** (`2017-10-09`, `10-14`, `10-19`, `12-01`, `12-05`, `12-07`, `12-25`, `2018-01-08`, `01-09`, `01-14`, `01-25`, `01-28`).
- `offline_clairvoyant_exact` (SciPy HiGHS default `mip_rel_gap = 1e-4`): **11 days with non-zero optimality gap** (`2017-09-13`, `09-20`, `10-10`, `10-12`, `10-13`, `11-01`, `11-20`, `11-22`, `12-13`, `12-21`, `12-24`; max `mip_gap = 9.835e-05`). Strict re-solving at `mip_rel_gap = 0.0` confirms max objective deviation $\le 1.128 \times 10^{-9}$ USD.
- `offline_accounting_oracle` (SciPy HiGHS strict `mip_rel_gap = 0.0`): **147 OPTIMAL / 0 non-zero gap days** (max `mip_gap = 0.0`), zero days undercut by any online policy across all 10 regimes.

All integrity gates passed: V2.6 baseline parity (`all_exact_match = True`), causal prefix invariance across nominal and V3.1 surge streams (`demand_multiplier = 1.56`), zero budget/slot/air-kg/approval violations, and exact lower bounds on both $J$ and $C_{\text{acct}}$ across 147/147 days in all 10 regimes.

---

## 5. Out-of-Sample Empirical Results (147 Test Days)

### 5.1 Main Nominal Benchmark ($1,200/day Budget, Standby = 24)

| Policy | Mean Cost ($) | vs. Myopic ($/d) | Same-Obj Rec. | Cross-Obj CP-SAT | Risk $J$ Gap | Emp. Ratio (C/$J$) | Fulfill | VIP | Depl. | p50/p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `offline_accounting_oracle` | **18,711.46** | +2,931.20 | **100.00%** | 123.90% | 69.46% | 1.0000/1.1006 | 99.65% | 99.82% | 0.0% | — |
| `offline_clairvoyant` | 19,276.92 | +2,365.74 | 80.71% | 100.00% | 99.83% | 1.0302/1.0006 | 98.23% | 96.35% | 0.0% | — |
| `offline_clairvoyant_exact` | 19,277.59 | +2,365.07 | 80.69% | 99.97% | 100.00% | 1.0303/1.0000 | 98.27% | 96.44% | 0.0% | — |
| `online_wave_8h` | 21,352.73 | +289.93 | 9.89% | 12.26% | 15.02% | 1.1412/1.2798 | 87.81% | 76.89% | 0.0% | — |
| `online_wave_4h` | 21,489.94 | +152.72 | 5.21% | 6.46% | 8.15% | 1.1485/1.3024 | 86.94% | 74.89% | 0.0% | — |
| `myopic_online` | 21,642.66 | +0.00 | 0.00% | 0.00% | 0.00% | 1.1567/1.3293 | 85.93% | 74.06% | 44.9% | 0.011/0.015 |
| `dynamic_budget_pacing` | **19,379.38** | **+2,263.28** | **77.21%** | 95.67% | 74.12% | **1.0357**/1.0852 | **98.08%** | **94.61%** | **0.0%** | **0.014/0.025** |
| `nested_protection_emsrb` | 19,399.36 | +2,243.30 | 76.53% | 94.82% | 78.10% | 1.0368/1.0721 | 97.50% | 93.97% | 0.7% | 0.018/0.028 |
| `online_dual_bid_price` | 19,463.86 | +2,178.80 | 74.33% | 92.10% | 84.65% | 1.0402/1.0505 | 95.63% | 89.04% | 4.1% | 0.018/0.027 |
| `rolling_horizon_mpc` | 19,421.30 | +2,221.36 | 75.78% | 93.90% | **85.95%** | 1.0379/**1.0463** | 96.59% | 92.51% | **0.0%** | 3.340/4.762 |
| `hybrid_dual_protection` | 19,436.54 | +2,206.12 | 75.26% | 93.25% | 84.16% | 1.0388/1.0522 | 95.55% | 89.86% | 4.8% | 0.027/0.036 |

Three key empirical conclusions emerge:

1. **Sequential Control Strongly Outperforms Micro-Batching.** All five challengers save **$2,178.80–$2,263.28/day** vs. Myopic (7-day block bootstrap 95% CIs: `[-$3,759.32, -$1,013.86]` for Pacing to `[-$3,725.26, -$881.44]` for Dual; descriptive Wilcoxon $p \le 1.820 \times 10^{-21}$) and **$1,888.87–$1,973.35/day** vs. 8-hour batching (7-day block 95% CIs strictly below -$737.07/day; descriptive Wilcoxon $p \le 1.192 \times 10^{-20}$). Same-objective accounting recovery reaches **74.33%–77.21%**, while daily loss CVaR95 drops from $80,689.21 (Myopic) to $68,655.02 (EMSR-b) and $69,149.91 (Pacing), approaching the Accounting Oracle ($66,259.58) and CP-SAT reference ($67,741.43).
2. **Two-Metric Frontier (Cash Cost vs. Risk-Adjusted Objective).** Pairwise accounting cost gaps among the five challengers vs. Dual (-$27.32 to -$84.48/day) have 7-day block 95% CIs crossing zero (`[-$222.51, +$75.13]` for Pacing $-$ Dual). On the risk-adjusted objective $J(\mathbf{x})$, however, `rolling_horizon_mpc` ($10,010.12/day, 85.95% gap closure) and `online_dual_bid_price` ($10,051.13/day, 84.65%) clearly outperform Pacing (+$331.81/day worse than Dual, 7-day block 95% CI `[+$132.76, +$586.55]`) and EMSR-b (+$206.45/day, `[+$70.66, +$383.37]`).
3. **Latency vs. Precision Trade-off.** Batch and offline solvers report `null` (not `0.000 ms`) for per-order latency. Analytical Dual control achieves 98.5% of MPC's risk-objective recovery in **0.018 ms** median latency versus **3.340 ms** for MPC (185× faster).

### 5.2 Three-Way Sequential Attribution & Six-Scenario V3.1 Causal Joint Replay

To isolate what drives online savings on the V3.1 causal generator (`docs/audit/v32_joint_ablation.json`), we decompose `myopic_online` $\to$ `flat_pacing` (uniform pacing) $\to$ `dynamic_budget_pacing` (rolling CDF forecast) $\to$ `priced_pacing` (causal LP shadow prices) across all six scenarios (PCG64 seed `2028`, 7-day circular block bootstrap 95% CI):

| V3.1 Causal Scenario | ① Threshold & Uniform Pacing ($/d, 95% Block CI) | ② Rolling CDF Forecast ($/d, 95% Block CI) | ③ Causal LP Shadow Price ($/d, 95% Block CI) |
|---|---:|---:|---:|
| `nominal` | **+$2,169.91** [+$992.14, +$3,586.49] | **+$93.37** [+$11.20, +$196.45] | **+$338.55** [+$175.91, +$548.48] |
| `demand_surge` | **+$3,242.59** [+$1,909.40, +$4,845.29] | -$0.27 [-$31.65, +$34.82] | **+$52.05** [+$14.87, +$93.91] |
| `slot_reduction` | **+$2,052.12** [+$740.03, +$3,607.83] | **+$39.49** [+$14.30, +$65.78] | **+$200.44** [+$115.92, +$302.89] |
| `freight_rate_spike` | **+$1,693.67** [+$579.37, +$3,037.58] | **+$103.24** [+$25.19, +$201.18] | **+$239.46** [+$85.72, +$436.97] |
| `sailing_cancellation` | **+$1,731.70** [+$876.46, +$2,784.45] | +$12.58 [-$47.54, +$74.61] | **+$220.34** [+$100.82, +$377.05] |
| `combined` | **+$1,056.12** [+$301.61, +$2,000.58] | -$64.93 [-$174.13, +$2.31] | **+$23.91** [+$0.91, +$55.15] |

The six-scenario V3.1 joint replay reports mean daily cost (USD) and same-objective recovery (%):

| V3.1 Scenario | `cash_oracle` | `myopic` | `wave_8h` | `pacing` | `mpc` | `dual` | `priced_pacing` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `nominal` | 18,711.46(100%) | 21,642.66(0%) | 21,352.73(9.9%) | 19,379.38(77.2%) | 19,421.30(75.8%) | 19,463.86(74.3%) | **19,040.82(88.8%)** |
| `demand_surge` | 34,377.26(100%) | 39,297.94(0%) | 38,300.22(20.3%) | 36,055.61(65.9%) | 36,240.42(62.1%) | 36,575.73(55.3%) | **36,003.57(67.0%)** |
| `slot_reduction` | 19,916.56(100%) | 22,887.12(0%) | 22,546.04(11.5%) | 20,795.52(70.4%) | 20,838.30(69.0%) | 21,111.85(59.8%) | **20,595.08(77.2%)** |
| `freight_rate_spike` | 18,711.46(100%) | 21,047.74(0%) | 20,728.89(13.7%) | 19,250.83(76.9%) | 19,197.50(79.2%) | 19,257.30(76.6%) | **19,011.37(87.2%)** |
| `sailing_cancel` | 20,212.12(100%) | 22,991.35(0%) | 22,600.16(14.1%) | 21,247.08(62.8%) | 21,081.91(68.7%) | 21,154.38(66.1%) | **21,026.73(70.7%)** |
| `combined` | 39,369.41(100%) | 42,745.91(0%) | 42,082.80(19.6%) | 41,754.73(29.4%) | **41,155.72(47.1%)** | 41,320.61(42.2%) | 41,730.83(30.1%) |

Threshold pacing drives the majority of savings (+$1,056.12 to +$3,242.59/day), causal LP shadow pricing adds gains across all six scenarios (+$23.91 to +$338.55/day, lifting nominal recovery to 88.76% via `priced_pacing`), and rolling CDF forecasting helps steady regimes (+$39.49 to +$103.24/day) but turns flat/negative under surges (-$0.27/day) and combined shocks (-$64.93/day), where `rolling_horizon_mpc` ($41,155.72/day, 47.1%) beats pacing by $599.01/day.

### 5.3 Stratified Analysis and Rolling Prior Adaptation

- **Regular ($n = 110$, $< 29$ exc.) vs. Pressure Days ($n = 37$, $\ge 29$ exc.):** On regular days, Dual ($17,804.89, 78.76% recovery) and MPC ($17,824.37, 77.98%) beat Pacing ($17,910.22, 74.54%) on both metrics. On pressure days (Accounting Oracle $22,979.38 vs. Myopic $27,219.27, 73.0% early depletion), Pacing ($23,747.15, 81.89%, 95.68% VIP) and EMSR-b ($23,761.54, 81.55%, 95.37% VIP) remain robust while Dual drops to 66.59% ($24,395.92, 78.40% VIP).
- **Pre-Shift (Sep 2017, $n = 25$) vs. Post-Shift (Oct 2017–Jan 2018, $n = 122$):** In heavy-cargo Sep 2017 (Accounting Oracle $57,339.06 vs. Myopic $69,097.61), EMSR-b leads recovery (87.45%, $58,814.68); post-shift ($10,795.97 vs. $11,918.28), Pacing leads recovery (65.91%, $11,178.52) while MPC leads risk ratio (1.0512).
- **Rolling 30-Day vs. Frozen Train/Val Prior (Full 147-Day Horizon):** Across all 147 test days (driven primarily by adaptation after the October 2017 shift), causal rolling updates cut risk objective $J$ by -$301.53/day for Dual, -$332.35/day for Hybrid, and -$148.97/day for MPC; frozen priors over-throttle into Action A, saving $114–$157/day cash at +$149–$332/day higher risk exposure.

---

## 6. Multi-Scarcity Regime Sweep (10 Out-of-Sample Regimes)

Table 4 sweeps budget multipliers (0.50×–2.00×) and capacity/demand shocks across all 147 test days (locked parameters unchanged; `demand_surge_1.65x` on V3.1 causal generator with stochastic PCG64 mod-7 draws: 117d at 1.56× and 30d at 2.20×, realized 16,528/9,766 = 1.6924× vs. ~1.65× expectation), reporting Same-Objective Accounting Recovery (%) against each regime's exact `offline_accounting_oracle`:

| Regime | Acct Oracle | Myopic | P1 Pacing | P2 EMSR-b | P3 Dual | P4 MPC | P5 Hybrid | Best Cost/$J$ |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `budget_0.50x` | 19,070.01 | 22,026.54 | 19,868.38(73.0%) | **19,658.41(80.1%)** | 20,012.68(68.1%) | 19,960.47(69.9%) | 19,993.64(68.8%) | EMSR-b/Dual |
| `budget_0.70x` | 18,782.24 | 21,838.65 | 19,236.91(85.1%) | **19,197.92(86.4%)** | 19,372.16(80.7%) | 19,417.98(79.2%) | 19,334.90(81.9%) | EMSR-b/Dual |
| `budget_0.85x` | 18,742.44 | 21,683.99 | **19,230.54(83.4%)** | 19,263.12(82.3%) | 19,448.71(76.0%) | 19,432.53(76.5%) | 19,400.19(77.6%) | Pacing/MPC |
| `budget_1.00x` | 18,711.46 | 21,642.66 | **19,379.38(77.2%)** | 19,399.36(76.5%) | 19,463.86(74.3%) | 19,421.30(75.8%) | 19,436.54(75.3%) | Pacing/MPC |
| `budget_1.20x` | 18,693.91 | 21,457.72 | 19,477.49(71.7%) | 19,664.98(64.9%) | 19,464.37(72.1%) | 19,507.57(70.6%) | **19,422.45(73.6%)** | Hybrid/Hybrid |
| `budget_2.00x` | 18,650.98 | 20,295.81 | 19,562.54(44.6%) | 19,785.62(31.0%) | **19,429.25(52.7%)** | 19,548.54(45.4%) | 19,431.08(52.6%) | Dual/Dual |
| `slot_red_0.50x` | 19,916.56 | 22,887.12 | **20,795.52(70.4%)** | 20,865.37(68.1%) | 21,111.85(59.8%) | 20,838.30(69.0%) | 21,073.23(61.1%) | Pacing/MPC |
| `surge_1.65x` | 34,377.26 | 39,297.94 | **36,055.61(65.9%)** | 36,543.34(56.0%) | 36,575.73(55.3%) | 36,240.42(62.1%) | 36,548.75(55.9%) | Pacing/MPC |
| `no_standby` | 19,225.13 | 21,587.96 | 20,315.80(53.8%) | 20,403.71(50.1%) | 20,300.23(54.5%) | 20,331.10(53.2%) | **20,281.38(55.3%)** | Hybrid/MPC |
| `tight_0.7B_0.75S` | 19,217.98 | 22,419.24 | 19,881.85(79.3%) | **19,825.87(81.0%)** | 20,097.54(72.5%) | 20,019.29(75.0%) | 20,089.66(72.8%) | EMSR-b/Dual |

This sweep confirms a three-zone phase transition: (1) under **budget starvation** (`0.50x`, `0.70x`, `tight_0.7B_0.75S`), `nested_protection_emsrb` leads accounting recovery (80.1%–86.4%) while Dual leads risk $J$; (2) under **moderate scarcity and single-dimension shocks** (`0.85x`, `1.00x`, `slot_red_0.50x`, V3.1 `surge_1.65x`), `dynamic_budget_pacing` leads recovery (65.9%–83.4%) while MPC leads risk $J$; and (3) under **relaxed budgets or zero standby** (`1.20x`, `2.00x`, `no_standby`), rigid heuristics over-throttle (EMSR-b drops to 31.0% at `2.00x`), whereas LP-informed Dual/Hybrid detect non-binding budget ($\lambda_B^{(0)} \to 0$) and lead both cost (52.7%–73.6%) and risk $J$.

---

## 7. Honest Negative Findings and Limitations

1. **Cross-Objective Denominator Pitfall:** Measuring cash savings against the CP-SAT risk reference inflates apparent recovery from 74.33%–77.21% to 92.10%–95.67% because CP-SAT buys down residual delay risk; only `offline_accounting_oracle` ($18,711.46/day) is a valid accounting lower bound.
2. **Dual Spike Vulnerability:** Because bounded mirror updates lag unforecasted intraday bursts, `online_dual_bid_price` drops to 91.06% fulfillment (78.40% VIP, 66.59% accounting recovery) on the 37 nominal pressure days, and to 80.70% fulfillment (66.83% VIP, 55.32% accounting recovery) under V3.1 `demand_surge_1.65x`.
3. **Rolling Forecast Fragility:** In three-way attribution, rolling CDF forecasting helps nominal days (+$93.37/day) but is flat under causal surges (-$0.27/day) and negative under combined shocks (-$64.93/day).
4. **Limited Hybrid Synergy & Over-Throttling:** Layering EMSR-b onto Dual yields no significant nominal gain (-$27.32/day, block 95% CI `[-$86.73, +$24.14]`), while pacing/EMSR-b degrade at `budget_2.00x` (31.0%–44.6% recovery).
5. **Retrospective `historical_reanalysis` Scope:** Results cover 147 serially correlated public DataCo test days with illustrative Tianjin-Europe parameters, not live carrier deployment trials.

---

## 8. Mapping to Freight Forwarding Desk Practice

- **Instant Causal Control vs. Batch Holds:** 4h–8h holds recover at most 9.89% of the same-objective accounting gap while risking cut-offs; causal online control recovers 74.33%–77.21% (88.76% with `priced_pacing`) in $<5$ ms.
- **Shadow Prices as Approval Hurdles:** $\lambda_B$ acts as a live discretionary spend hurdle rate, while $(\lambda_{\text{sup}}, \lambda_{\text{mgr}})$ ration Supervisor and Ops Manager escalations.
- **Production Architecture:** Combine **Dynamic Budget Pacing + Causal LP Shadow Pricing** (`priced_pacing`, $<0.05$ ms/order) with automatic fallback to **Receding-Horizon MPC** ($41,155.72/day in combined shocks) when morning arrivals breach historical P90 velocity.

---

## 9. References

1. Agrawal, S., Wang, Z., & Ye, Y. (2014). A dynamic near-optimal algorithm for online linear programming. *Operations Research*, 62(4), 876–890.
2. Balseiro, S. R., Lu, H., & Mirrokni, V. (2023). The best of many worlds: Dual mirror descent for online allocation problems. *Operations Research*, 71(1), 101–119.
3. Belobaba, P. P. (1989). Application of a probabilistic decision model to airline seat inventory control. *Operations Research*, 37(2), 183–197.
4. Rockafellar, R. T., & Uryasev, S. (2000). Optimization of conditional value-at-risk. *Journal of Risk*, 2(3), 21–41.
5. Talluri, K. T., & van Ryzin, G. J. (2004). *The Theory and Practice of Revenue Management*. Springer.
