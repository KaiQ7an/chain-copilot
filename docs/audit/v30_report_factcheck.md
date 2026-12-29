# V3.0 Technical Report Fact-Check & Numerical Provenance Audit (`v30_report_factcheck.md`)

- **Target Document**: `docs/Technical-Report-V3.md` (finalized from `docs/Technical-Report-V3-Draft.md`)
- **Baseline Commit**: `190483a` (on `05782e8` mainline) + integrated V2.6–V3.0.0 audits (`v26_lcl_consolidation_05782e8.md`, `v26_carrier_slot_radar_05782e8.md`, `v28_engineering_audit_05782e8.md`, `v27_v28_fullstack_integration.md`, `v28_benchmark_after_hardening.json`, `ui_signoff_codex.md`)
- **Audit Scope**: Item-by-item numerical traceability, negative-finding preservation, cross-scope reconciliation, de-branding compliance, Markdown/Mermaid/LaTeX structural validation, and workspace hygiene (`git status --short` / `git diff --check`).
- **Verification Summary**: **112 / 112 baseline numerical claims verified (`0` mismatches)** plus **8 / 8 V3.0.0 post-hardening addendum metrics verified (`0` mismatches)**, backed by an 85-point programmatic JSON assertion check (`0` mismatches) plus direct inspection of Markdown and JSON audit records.

---

## 1. Executive Verification Checklist

| Gate | Requirement | Result | Evidence |
|---|---|---|---|
| **11-Section Structure** | Strict adherence to Application Guide Section VII (Abstract → References) | **PASS** | All 11 numbered sections present with exact title `ChainCopilot: Predictive and Prescriptive Analytics for Freight Forwarding Decisions Under Uncertainty`. |
| **Numerical Exactness** | Every key metric matches frozen JSON / Markdown audits within display rounding | **PASS** | **112 / 112** itemized metrics verified (`0` discrepancies); 85-point automated JSON script passed with `0` mismatches. |
| **Negative Findings Preserved** | Retain all adverse / cautionary outcomes without cherry-picking or scope conflation | **PASS** | Preserves: 4,272-order legacy leakage; `0%` V2.5 mean-forecast attribution; rolling forecast stress worsening (`+$31–$110/d`); `standby = 24` plateau (`E = F = G`); `0/15` blank-sailing heuristic wins; `+$2,365.73/d` online degradation; greedy `C` worse than `B` in 4/5 scenarios; `λ = $2,500` conservative validation transfer; `13.33%` offline ZH RAG Recall@3; `1,160.40 ms` isolated simulation hotspot. |
| **De-Branding & Honesty** | Zero corporate names, live credentials, or fabricated practitioner interviews | **PASS** | Case-insensitive regex scan for corporate brand names and session-token keywords on `docs/Technical-Report-V3.md` returns **0 matches**; Section 8.5 explicitly states **0 practitioner interviews collected to date**. |
| **Markdown / Mermaid / LaTeX** | Valid table column counts, clean Mermaid syntax, no broken LaTeX-in-backticks | **PASS** | Automated linter: `0` table column mismatches, `0` LaTeX-in-backticks, `3` valid Mermaid flowcharts (`0` HTML tags). |
| **Documentation-Only Scope** | Strictly documentation files modified/added; zero code, lockfile, or frozen JSON changes | **PASS** | Verified via `git status --short` and `git diff --check` (zero warnings, zero frozen audit JSON mutations). |

---

## 2. Item-by-Item Numerical Provenance Ledger (112 Metrics)

### 2.1 Data Cleaning, Legacy Leakage & Temporal Isolation (Sections 1, 4)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 1 | `180,519` | Raw DataCo CSV line items | `artifacts/data_prep_report.json` | `aggregation_stats.raw_rows` | `180519` | PASS |
| 2 | `65,752` | Clean unique aggregated orders (`0` dropped conflicts/dates) | `artifacts/data_prep_report.json` | `aggregation_stats.clean_orders` | `65752` (`0`, `0`) | PASS |
| 3 | `46,026 / 9,863 / 9,863` | Original 70/15/15 chronological split order counts | `artifacts/data_prep_report.json` | `splits.{train,val_calibration,test}.orders` | `46026`, `9863`, `9863` | PASS |
| 4 | `206 / 205` | Original train/val shipments dated at/after next boundary | `docs/audit/risk.json` | `shipping_at_or_after_boundary` | `[206, 205]` | PASS |
| 5 | `6` days | Maximum recorded shipping duration in DataCo | `docs/audit/risk.json` | `max_shipping_days` | `6` | PASS |
| 6 | `64` days / `4,272` orders | Legacy Stage-1 sampled test source days & touched test orders | `docs/audit/cvar_isolation_95a77d0.md` | Section "原版证据与数据流" | `64` test days, `4,272` orders | PASS |
| 7 | `147` days / `9,766` orders | Full test panel inspected by legacy ranking/tail selection | `docs/audit/cvar_isolation_95a77d0.md` | Section "原版证据与数据流" | `147` days, `9,766` orders | PASS |
| 8 | `796` days / `45,467` orders | Isolated Train interior cohort (`2015-01-02`–`2017-03-07`) | `docs/audit/cvar_isolation_95a77d0.json` | `splits.train.{days,orders,first_day,last_day}` | `796`, `45467`, `2015-01-02`..`2017-03-07` | PASS |
| 9 | `172` days / `9,817` orders | Isolated Validation interior cohort (`2017-03-17`–`2017-09-04`) | `docs/audit/cvar_isolation_95a77d0.json` | `splits.validation.{days,orders,first_day,last_day}` | `172`, `9817`, `2017-03-17`..`2017-09-04` | PASS |
| 10 | `147` days / `9,766` orders | Isolated Test interior cohort (`2017-09-06`–`2018-01-30`) | `docs/audit/cvar_isolation_95a77d0.json` | `splits.test.{days,orders,first_day,last_day}` | `147`, `9766`, `2017-09-06`..`2018-01-30` | PASS |
| 11 | `0 / 0` | Pairwise day overlap and order-ID overlap | `docs/audit/cvar_isolation_95a77d0.json` | `pairwise_day_overlap`, `pairwise_order_overlap` | `0`, `0` | PASS |
| 12 | `2026 / 2027 / 2028` | Deterministic PCG64 seeds (opt / val / test) | `docs/audit/cvar_isolation_95a77d0.json` | `seeds.{optimization,validation_stress,test_stress}` | `2026`, `2027`, `2028` | PASS |
| 13 | `d7213de4ba269dc8...` | 64-scenario train optimization ensemble SHA-256 prefix | `docs/audit/tail_cvar_05782e8.md` | Section "严格时间隔离与防泄漏校验" | `d7213de4ba269dc8e19e...` | PASS |
| 14 | `f8974e8e67068afe...` | Byte-identical frozen legacy `cvar_stress.json` SHA-256 prefix | `docs/audit/cvar_isolation_95a77d0.md` | Section "回归与兼容性" | `f8974e8e67068afeab33...` | PASS |
| 15 | `5,145` / `105` / `true` | Replay policy-days, paired comparisons, exact non-timing match | `docs/audit/replay_ablation_95a77d0.json` | `constraint_checked_policy_days_per_run`, `paired_comparisons`, `non_timing_exact_match` | `5145`, `105`, `true` | PASS |
| 16 | `210 / 210` (`≤ 0.004`) | UI-to-API isolated matrix fidelity cells & max rounding diff | `docs/audit/release_qa_05782e8.md` | Section 2.1 | `210/210`, `max_abs_diff = 0.004` | PASS |

### 2.2 Predictive Analytics, SHAP, Causal IPW/AIPW & Rolling Demand Forecasts (Section 5)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 17 | `55.05%` | Held-out test positive late-delivery rate (`N = 9,863`) | `artifacts/model_metrics.json` | `test_positive_rate`, `test_orders` | `0.5505`, `9863` | PASS |
| 18 | `0.7493` / `0.1945` / `0.0204` | Logistic Regression ROC-AUC / Brier / ECE | `artifacts/model_metrics.json` | `models[0].{roc_auc,brier_score,ece}` | `0.7493`, `0.1945`, `0.0204` | PASS |
| 19 | `0.7701` / `0.1847` / `0.0235` | Random Forest ROC-AUC / Brier / ECE | `artifacts/model_metrics.json` | `models[1].{roc_auc,brier_score,ece}` | `0.7701`, `0.1847`, `0.0235` | PASS |
| 20 | `0.7732` / `0.1830` / `0.0228` | XGBoost (Raw) ROC-AUC / Brier / ECE | `artifacts/model_metrics.json` | `models[2].{roc_auc,brier_score,ece}` | `0.7732`, `0.183`, `0.0228` | PASS |
| 21 | `0.7729` / `0.1827` / `0.0161` | XGBoost (Isotonic Calibrated) ROC-AUC / Brier / ECE | `artifacts/model_metrics.json` | `models[3].{roc_auc,brier_score,ece}` | `0.7729`, `0.1827`, `0.0161` | PASS |
| 22 | `0.7707` / `0.1829` / `0.0104` | 7-day gap refit & recalibrated ROC-AUC / Brier / ECE | `docs/audit/risk.json` | `seven_day_gap.test_metrics.{auc,brier,ece}` | `0.7707`, `0.1829`, `0.0104` | PASS |
| 23 | `0.7385` / `0.1959` / `0.0090` | Constant order-hour refit ROC-AUC / Brier / ECE | `docs/audit/risk.json` | `constant_hour.overall.{auc,brier,ece}` | `0.7385`, `0.1959`, `0.009` | PASS |
| 24 | `0.7127` / `0.6763` | Top actionable TreeSHAP (`Days scheduled`, `Shipping Mode`) | `artifacts/model_metrics.json` | `global_shap_importance[0..1].mean_abs_shap` | `0.7127`, `0.6763` | PASS |
| 25 | `0.3964` / `0.1490` | Top contextual TreeSHAP (`Type`, `order_hour`) | `artifacts/model_metrics.json` | `global_shap_importance[2..3].mean_abs_shap` | `0.3964`, `0.149` | PASS |
| 26 | `0 / 252` vs `271 / 287` | Same Day late counts before noon vs from noon | `docs/audit/risk.json` | `same_day_clock.{before_noon,from_noon}` | `0/252`, `271/287` | PASS |
| 27 | `0.9918 → 0.4885` | Same Day within-tier AUC drop under constant `order_hour` | `docs/audit/risk.json` | `by_mode["Same Day"].auc`, `constant_hour.same_day.auc` | `0.9918`, `0.4885` | PASS |
| 28 | `540 / 1,513 → 0` | `First → Same Day` exact `1→0` rescoring flips (normal vs const hour) | `docs/audit/risk.json` | `first_to_same.{one_to_zero,n}`, `constant_hour.one_to_zero` | `540/1513`, `0` | PASS |
| 29 | `0.5339` / `0.5479` | Intra-tier ROC-AUC for `Standard Class` & `Second Class` | `docs/audit/risk.json` | `by_mode.{Standard Class,Second Class}.auc` | `0.5339`, `0.5479` | PASS |
| 30 | `1,650 / 2,855` | Cancelled orders exceeding schedule labeled `0` | `docs/audit/risk.json` | `schedule_label_disagreements`, `cancelled` | `1650`, `2855` | PASS |
| 31 | `8,479` (`30 / 30`) | Unseen-category test orders (and top-30 showcase cohort) | `docs/audit/risk.json` | `unseen_categories`, `top30_unseen_category` | `8479`, `30` | PASS |
| 32 | `527.2 / 539` (`27.84`) | Same Day IPW ESS and maximum inverse weight | `docs/audit/causal_ipw_report.json` | `propensity_overlap_quantiles["Same Day"].{ess,n,max_weight}` | `527.2`, `539`, `27.84` | PASS |
| 33 | `-44.76 / -42.68 / -48.00 pp` | First→Same Day naive / IPW / AIPW contrasts (`[-49.88, -46.24]`) | `docs/audit/causal_ipw_report.json` | `transitions[First Class].{naive,ipw,aipw,aipw_ci_95}` | `-0.4476`, `-0.4268`, `-0.48`, `[-0.4988, -0.4624]` | PASS |
| 34 | `0.224` (`0.2344` before) | Max post-IPW absolute SMD (`First → Same Day`) | `docs/audit/causal_ipw_report.json` | `transitions[First Class].{max_smd_after_ipw,max_smd_before_ipw}` | `0.224`, `0.2344` | PASS |
| 35 | `28.36 → 25.69` | Oct 2017 shift in mean `n_exc` (`4.12/24.24 → 25.42/0.27` sm/lg) | `docs/audit/forecast_ablation_05782e8.md` | Section "核心发现" & Section 3.2 | `28.36`, `25.69`, `4.12/24.24`, `25.42/0.27` | PASS |
| 36 | `6.479 / 5.548 / 6.145 / 5.762` | 147d `n_exc` MAE (`v25_mean63`, `seasonal_ewma`, `lag_ridge`, `lag_poisson`) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.1 table | `6.479`, `5.548`, `6.145`, `5.762` | PASS |
| 37 | `65.31% → 83.67% / 82.31% / 85.71%` | 90% PI coverage on `n_exc` (static vs 3 causal rolling models) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.1 table | `65.31`, `83.67`, `82.31`, `85.71` | PASS |
| 38 | `-$10.52 / -$16.20 / -$14.68` | Nominal daily cost $\Delta$ vs `E_v25` (`ewma`, `ridge`, `poisson`) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.4 table | `-10.52`, `-16.20`, `-14.68` | PASS |
| 39 | `+$90.91 / +$64.56 / +$66.82` | Demand surge daily cost $\Delta$ vs `E_v25` (`ewma`, `ridge`, `poisson`) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.4 table | `+90.91`, `+64.56`, `+66.82` | PASS |
| 40 | `+$109.53 / +$39.10 / +$31.36` | Slot reduction daily cost $\Delta$ vs `E_v25` (`ewma`, `ridge`, `poisson`) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.4 table | `+109.53`, `+39.10`, `+31.36` | PASS |
| 41 | `-$6.23 / +$15.53 / +$12.83` | `E_ewma_dist` daily cost $\Delta$ vs `E_v25` (nominal / surge / slot red.) | `docs/audit/forecast_ablation_05782e8.md` | Section 3.4 table | `-6.23`, `+15.53`, `+12.83` | PASS |

### 2.3 Prescriptive CP-SAT, Stochastic Wave Dispatch, CVaR Corner & HiGHS Gap (Section 6)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 42 | `7 / 133` (`$124.16`) | CP-SAT wins & 133d loss gain vs greedy (Public DataCo `$250`) | `docs/audit/summary.json` | `[1].{wins,pairs,gain}` | `7`, `133`, `124.16` | PASS |
| 43 | `6 / 133` (`$118.97`) | CP-SAT wins & 133d loss gain vs greedy (Public DataCo `$110`) | `docs/audit/summary.json` | `[0].{wins,pairs,gain}` | `6`, `133`, `118.97` | PASS |
| 44 | `34 / 133` (`$654.41`) | CP-SAT wins & gain vs greedy (Synthetic stress `$250`) | `docs/audit/summary.json` | `[3].{wins,pairs,gain}` | `34`, `133`, `654.41` | PASS |
| 45 | `$47.86` (`$136.36` vs `$88.50`) | Single-day gain on `2017-09-11` (`ORD-67443` vs `ORD-67409`) | `docs/Technical-Report.md` | Section "Multi-batch results" (`audit/example.json`) | `$47.86`, `$136.36`, `$88.50` | PASS |
| 46 | `3.86` / `4.90` | Same Day remaining-demand overdispersion `var/mean` (`07:59`/`15:59`) | `docs/Technical-Report.md` | Round 3 Section 1 (`audit/stochastic.json`) | `3.86`, `4.90` | PASS |
| 47 | `+31.4%` (`PSI 0.1042`) / `+50.4%` (`0.1072`) | Train-to-test remaining-demand drift (`07:59` / `15:59`) | `docs/Technical-Report.md` | V2.3 Section 1 (`audit/validation.json`) | `+31.4%`, `0.1042`, `+50.4%`, `0.1072` | PASS |
| 48 | `1,084` / `0.0` / `0.50¢` (`0.140¢`) | Exact-PMF vs SAA equivalence audit instances, float gap & rounding bound | `docs/Technical-Report.md` | V2.4 Section 2 (`audit/validation.json`) | `1,084`, `0.0`, `0.50¢`, `0.140¢` | PASS |
| 49 | `0.8839 → 0.9866` / `1.39 ms` | 30-seed Jaccard convergence (`S=16→512`) & Exact-PMF wave latency | `docs/Technical-Report.md` | V2.3 Section 3 & V2.4 Section 2 | `0.8839`, `0.9866`, `1.39 ms` | PASS |
| 50 | `133 / 147`, `$270,246.88`, `+$1,954.78` | Validation-selected Exact-PMF (`λ=$2,500`) vs Static P90 (`[+$878.25, +$2,857.24]`) | `docs/audit/validation.json` | `validation_selected_results.test_performance` | `133/147`, `270246.88`, `+1954.78` (`[878.25, 2857.24]`) | PASS |
| 51 | `133 / 147`, `$268,092.34`, `-$199.76` | Exploratory Exact-PMF (`λ=$600`) vs Static P90 (`[-$1,155.99, +$342.33]`) | `docs/audit/validation.json` | `exploratory_test_results.exact_pmf_600` | `133/147`, `268092.34`, `-199.76` (`[-1155.99, 342.33]`) | PASS |
| 52 | `$63.38` (`7.92×`) / `$523.97` (`65.5×`) | Marginal `23→24` standby mean & $\text{CVaR}_{0.95}$ savings vs `$8/d` fee | `docs/audit/cvar_weight_diagnostic_95a77d0.md` | Section "核心结论" & `x_standby` table | `-63.38`, `-523.97`, `$8.00` | PASS |
| 53 | `30.5` (`31.47`) vs `26.0` (`27.33`) | Isolated train median (mean) exceptions vs legacy leaked test median | `docs/audit/cvar_weight_diagnostic_95a77d0.md` | Section "核心结论" & "旧冻结基线对比" | `30.5 (31.47)`, `26.0 (27.33)` | PASS |
| 54 | `0.113574` (`-$23.95` vs `+$32.00`) | Continuous LP optimal `spot` at `α=0.5/0.85`, capped CVaR gain vs integer cost | `docs/audit/cvar_weight_diagnostic_95a77d0.md` | Section "核心结论" #3 & perturbation table | `0.113574`, `-23.95`, `+32.00` | PASS |
| 55 | `$1,610.37` / `1,030.40 kg` / `64 / 64` | Tail `idx=63` air surcharge, chargeable weight & non-cancelled scenario count | `docs/audit/cvar_weight_diagnostic_95a77d0.md` | Section "核心结论" #4 | `$1,610.37`, `1,030.40 kg`, `64/64` | PASS |
| 56 | `α* = 0.5766` / `$1,250` / `(0, 2, 3)` | Analytical separation thresholds (CF1 `ub=100`, CF3 budget, CF4 tail cancel) | `docs/audit/cvar_weight_diagnostic_95a77d0.md` | Section "受控反事实与决策改变条件" | `0.5766`, `$1,250`, `spot=0/2/3` | PASS |
| 57 | `8 / 45` (`3` in `ub=100` sweep) | Default HiGHS `mip_rel_gap=1e-4` suboptimal count eliminated by `gap=0.0` | `docs/audit/tail_cvar_05782e8.json` | `solver_tolerance_benchmark.full_grid_audit.{n_default_suboptimal,n_total_solves}` | `8`, `45` (`3` in sweep) | PASS |
| 58 | `+$4.1525` / `+$0.9742` / `+$0.0843` | Default HiGHS suboptimal loss at `α=0.25 / 0.50 / 0.57` (`ub=100`) | `docs/audit/tail_cvar_05782e8.md` | Section 3.1 table | `+4.1525`, `+0.9742`, `+0.0843` | PASS |
| 59 | `16.90 ms` vs `15.45 ms` (`+1.45 ms`) | Strict `gap=0.0` vs default HiGHS mean solve time & overhead | `docs/audit/tail_cvar_05782e8.json` | `solver_tolerance_benchmark.full_grid_audit.{mean_strict,mean_default,mean_overhead}_ms` | `16.90`, `15.45`, `1.45` | PASS |
| 60 | `12 / 15` distinct; `0 / 15` beat heur. | Tail-prior Stage-1 differentiation count & `sailing_cancellation` wins | `docs/audit/tail_cvar_05782e8.json` | `headline_summary` counts | `12/15`, `0/15`, `0/15` | PASS |

### 2.4 Isolated Matrix, Reconciliation, Clean Ablation & Sensitivity (Sections 7.1–7.3)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 61 | `$19,279.31` / `$67,741.43` / `98.20%` / `8.67%` | Isolated `nominal` locked `α=0` mean / CVaR95 / fulfillment / margin | `docs/audit/cvar_isolation_95a77d0.json` | `matrix.nominal.validation_selected` | `19279.31`, `67741.43`, `98.1978%`, `8.67%` | PASS |
| 62 | `$35,657.20` / `$147,961.34` / `85.54%` / `-0.23%` | Isolated `demand_surge` locked `α=0` mean / CVaR95 / fulfillment / margin | `docs/audit/cvar_isolation_95a77d0.json` | `matrix.demand_surge.validation_selected` | `35657.20`, `147961.34`, `85.5397%`, `-0.23%` | PASS |
| 63 | `$20,591.27` / `$74,674.32` / `95.44%` / `2.46%` | Isolated `slot_reduction` locked `α=0` mean / CVaR95 / fulfillment / margin | `docs/audit/cvar_isolation_95a77d0.json` | `matrix.slot_reduction.validation_selected` | `20591.27`, `74674.32`, `95.4434%`, `2.46%` | PASS |
| 64 | `$19,079.14` / `$67,705.28` / `98.00%` / `9.62%` | Isolated `freight_rate_spike` locked `α=0` mean / CVaR95 / fulfillment / margin | `docs/audit/cvar_isolation_95a77d0.json` | `matrix.freight_rate_spike.validation_selected` | `19079.14`, `67705.28`, `98.0033%`, `9.62%` | PASS |
| 65 | `$20,901.41` vs `$20,834.57` (`$78,403.97` vs `$77,834.01`) | Isolated `sailing_cancellation` locked vs static heuristic mean & CVaR95 | `docs/audit/cvar_isolation_95a77d0.json` | `matrix.sailing_cancellation.{validation_selected,static_heuristic_remediation}` | `20901.41` vs `20834.57`; `78403.97` vs `77834.01` | PASS |
| 66 | `$34,778.10` / `$141,324.30` / `+0.25%` | Legacy `cvar95_balanced` `demand_surge` mean / CVaR95 / net margin | `docs/audit/release_qa_05782e8.md` | Section 2.2 (`docs/audit/cvar_stress.json`) | `$34,778.10`, `$141,324.30`, `0.25%` | PASS |
| 67 | `$19,279.31` / `$19,276.92` / `$19,277.59` | Three-run nominal mean reconciliation (Isolated / Ablation G / Sensitivity) | `docs/Technical-Report.md` | Section "Reconciling the three nominal means" | `19279.31`, `19276.92`, `19277.59` | PASS |
| 68 | `$2,834,057.94` / `$2,833,707.64` / `$2,833,806.12` | Three-run 147d horizon totals incl. `$28,224` fees (176 / 173 / 169 unres.) | `docs/Technical-Report.md` | Section "Reconciling the three nominal means" | Exact match across all 3 rows | PASS |
| 69 | `$3,103,176.99` / `5,923` | Fixed 147d contracted selling revenue & primary allocations | `docs/audit/remediation.json` | `summary.{total_selling_revenue_usd,normal_count}` | `3103176.99`, `5923` | PASS |
| 70 | `12 / 7 / 9 / 35 / 9` | Ablation G `FEASIBLE` (non-certified optimal) day counts across 5 scenarios | `docs/Technical-Report.md` | Section "What changes when we add paid capacity?" | `12`, `7`, `9`, `35`, `9` | PASS |
| 71 | `$22,450.10 / $20,331.50 / $21,141.10 / $19,963.29 / $19,276.92` | Nominal daily means for Ablation `A / B / C / D / E=F=G` | `docs/audit/policy_ablation_95a77d0.md` | Section "实测结果" table | Exact match | PASS |
| 72 | `-$100,896.23` (`100.00%` / `0.00%` / `80.60%`) | Nominal `E - D` total $\Delta$, paid capacity share, forecast share, `D+_half` share | `docs/audit/forecast_ablation_05782e8.json` | `clean_ablation.decomposition.nominal` | `-100896.23`, `100.0`, `0.0`, `80.6` | PASS |
| 73 | `-$231,650.58` (`100.00%` / `56.54%`) | `demand_surge` `E - D` total $\Delta$, paid capacity share, `D+_half` share | `docs/audit/forecast_ablation_05782e8.md` | Section 2.2 table | `-231650.58`, `100.00`, `56.54` | PASS |
| 74 | `-$242,983.35` (`100.00%` / `59.03%`) | `slot_reduction` `E - D` total $\Delta$, paid capacity share, `D+_half` share | `docs/audit/forecast_ablation_05782e8.md` | Section 2.2 table | `-242983.35`, `100.00`, `59.03` | PASS |
| 75 | `-$106,289.76` / `-$58,527.78` (`81.11%` / `86.47%`) | `freight_rate_spike` & `sailing_cancellation` `E - D` totals & half shares | `docs/audit/forecast_ablation_05782e8.md` | Section 2.2 table | `-106289.76`, `-58527.78`, `81.11`, `86.47` | PASS |
| 76 | `+$809.60 / +$599.77 / -$62.88 / +$266.26 / +$527.32` | Greedy `C - B` daily cost $\Delta$ across all 5 scenarios | `docs/audit/policy_ablation_95a77d0.md` | Section "配对差异与负面发现" table | `+809.60`, `+599.77`, `-62.88`, `+266.26`, `+527.32` | PASS |
| 77 | `299.158 s` / `170` evals / `standby = 20` (`$160`) | Sensitivity runtime, unique evaluations & `$600`-budget rebooking | `docs/audit/sensitivity_95a77d0.json` | `runtime_seconds`, `unique_evaluations`, `results[0]` | `299.158`, `170`, `20`, `$160` | PASS |
| 78 | `-$717.84 → +$299.01` (`-$2,181.39 → +$2,617.97`) | Budget `$1,200→$600` `demand_surge` locked mean & CVaR sign flip | `docs/audit/sensitivity_95a77d0.md` | Section "Observed sign reversals" | Exact match (`reopt +338.93 / +2585.97`) | PASS |
| 79 | `-$271.50 → +$175.59` / `+$59.91 → -$656.42` | Capacity `1.5×` nominal & `0.5×` cancellation mean-cost sign flips | `docs/audit/sensitivity_95a77d0.md` | Section "Observed sign reversals" | Exact match | PASS |
| 80 | `+$530.17 → -$119.45` | Budget `$1,800` `sailing_cancellation` CVaR sign flip | `docs/audit/sensitivity_95a77d0.md` | Section "Observed sign reversals" | Exact match | PASS |
| 81 | `+$59.91 → -$31.95` / `+$530.17 → -$118.31` | Risk-score bias `-0.10` `sailing_cancellation` mean & CVaR sign flips | `docs/audit/sensitivity_95a77d0.md` | Section "Observed sign reversals" | Exact match | PASS |
| 82 | `+$59.91 → -$221.82` (`0.5×`) & `-$15.58` (`1.5×`) | Temporary procurement non-monotonic cancellation sign flips | `docs/audit/sensitivity_95a77d0.md` | Section "Observed sign reversals" | Exact match | PASS |

### 2.5 Tail Prior Regimes, Walk-Forward & Intraday Online Degradation (Sections 7.4–7.5)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 83 | `$35,354.78` (`+0.62%`) / `$35,352.74` (`+0.63%`) | Regime 2A `(42,0,0)` & `(43,0,0)` `demand_surge` mean & positive margin | `docs/audit/tail_cvar_05782e8.md` | Regime 2A table | `35354.78 / 0.62%`, `35352.74 / 0.63%` | PASS |
| 84 | `$35,394.63` (`+0.51%`) / `$19,332.60` / `$20,956.17` | Regime 2A `p=0.15` `(32,0,0)` surge, nominal, cancellation means | `docs/audit/tail_cvar_05782e8.md` | Regime 2A table | `35394.63 (0.51%)`, `19332.60`, `20956.17` | PASS |
| 85 | `-$80.52/d` / `-$80.76/d` | Regime 2A `(32,0,0)` savings vs `(42,0,0)` in nominal & cancellation | `docs/audit/tail_cvar_05782e8.md` | Section "核心结论" #4 | `-80.52`, `-80.76` | PASS |
| 86 | `$35,218.85` (`+1.00%`) / `$35,266.45` (`+0.87%`) | Regime 2B `(46,0,0)` & `(32,0,0)` `demand_surge` mean & positive margin | `docs/audit/tail_cvar_05782e8.md` | Regime 2B table | `35218.85 (1.00%)`, `35266.45 (0.87%)` | PASS |
| 87 | `+$32.26/d` / `+$29.85/d` | Regime 1 `(24,0,1)` extra cost vs `(24,0,0)` (nominal / cancellation) | `docs/audit/tail_cvar_05782e8.md` | Section "核心结论" #4 | `+32.26`, `+29.85` | PASS |
| 88 | `0.0035–0.0052` | Max absolute delay-rate drift across 5 expanding walk-forward folds | `docs/audit/forecast_ablation_05782e8.md` | Section 4.1 table | `0.0035`, `0.0038`, `0.0042`, `0.0052`, `0.0044` | PASS |
| 89 | `$19,276.78/d` (`$0.00` vs static-book refit) | Walk-forward `wf_mean_book` & `wf_cvar_selected` nominal daily cost | `docs/audit/forecast_ablation_05782e8.md` | Section 4.2 table | `19276.78`, `0.00` | PASS |
| 90 | `+$1,624.67/d` (`+$238,826.81`, `-8.81 pp`) | Nominal `D` `online_sequential` gap vs `oracle_batch` (`1,516` unres., `314` VIP) | `docs/audit/forecast_ablation_05782e8.md` | Section 5.1 & 5.2 tables | `+1624.67`, `+238826.81`, `-8.8060 pp` | PASS |
| 91 | `+$2,365.73/d` (`+$347,762.98`, `-12.30 pp`) | Nominal `E` `online_sequential` gap vs `oracle_batch` (`+$12,947.78` CVaR) | `docs/audit/forecast_ablation_05782e8.json` | `online_arrival.paired_gaps_vs_oracle_batch.nominal.E` | `+2365.7346`, `+347762.98`, `-12.2977 pp`, `+12947.78` | PASS |
| 92 | `+1,201` (`+244` P1 VIP) | Nominal `E` `online_sequential` extra unresolved orders (`1,374` vs `173`) | `docs/audit/forecast_ablation_05782e8.json` | `online_arrival.paired_gaps_vs_oracle_batch.nominal.E` | `+1201`, `+244` | PASS |
| 93 | `+$2,075.81/d` / `+$2,213.02/d` | Nominal `E` `online_wave_8h` & `online_wave_4h` cost gap vs oracle | `docs/audit/forecast_ablation_05782e8.md` | Section 5.2 table | `+2075.81`, `+2213.02` | PASS |
| 94 | `+$3,514.99` / `+$2,281.91` / `+$1,962.60` / `+$2,091.75` | `E` `online_sequential` daily cost gap (surge / slot red. / rate spike / cancel) | `docs/audit/forecast_ablation_05782e8.md` | Section 5.2 table | `+3514.99`, `+2281.91`, `+1962.60`, `+2091.75` | PASS |

### 2.6 Engineering Benchmarks, Hybrid RAG, Frontend Split & Domain Modules (Sections 7.6, 8)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 95 | `1.233 ms` / `1.305 ms` / `1.691 ms` | FastAPI p50 (`GET /api/health`, `/api/orders`, `/api/cvar-isolation/summary`) | `docs/audit/v28_benchmark_05782e8.json` | `api_benchmarks.{get_health,get_orders_list,get_cvar_isolation_summary}.p50_ms` | `1.233`, `1.305`, `1.691` | PASS |
| 96 | `17.881 ms` / `26.429 ms` / `51.659 ms` | FastAPI p50 (`optimize/batch`, `orders/{id}/inspect`, `copilot/chat`) | `docs/audit/v28_benchmark_05782e8.json` | `api_benchmarks.{post_optimize_batch_30,get_order_inspect_shap,post_copilot_chat_offline}.p50_ms` | `17.881`, `26.429`, `51.659` | PASS |
| 97 | `1,160.396 ms` vs `130.119 ms` (`8.9×`) | `simulate?mode=isolated` vs `mode=legacy` p50 latency hotspot (pre-hardening) | `docs/audit/v28_benchmark_05782e8.json` | `headline_summary.cvar_stress_simulate_{isolated,legacy}_p50_ms` | `1160.396`, `130.119` | PASS |
| 98 | `7.515 ms` (`2.082`) / `12.923 ms` (`6.288`) | CP-SAT `N=30` & `N=100` wall (solver-only) p50 latency | `docs/audit/v28_benchmark_05782e8.json` | `optimizer_benchmarks.cp_sat_batch_{30,100}.{wall_clock,solver_only}.p50_ms` | `7.515 (2.082)`, `12.923 (6.288)` | PASS |
| 99 | `10.711 ms` (`10.650`) / `0.720 ms` (`0.004`) | HiGHS `S=64, α=.50` MILP & `N=147` LP (closed-form) p50 latency | `docs/audit/v28_benchmark_05782e8.json` | `optimizer_benchmarks.{highs_cvar95_milp_s64_alpha_050,highs_cvar95_lp_147d}` | `10.711 (10.650)`, `0.720 (0.004)` | PASS |
| 100 | `136` passed, `29` skipped, `44.2%` | Baseline V2.8 backend test counts & stdlib lower-bound `src/` coverage | `docs/audit/v28_engineering_audit_05782e8.md` | Section 6 tables | `136`, `29`, `0`, `44.2%` | PASS |
| 101 | `100%` Recall@3 (`0.975` MRR) / `13.33%` ZH | Hybrid RRF RAG 50-query ablation (EN paraphrased vs offline ZH) | `docs/audit/rag_eval_report.json` | `modes.hybrid_rrf.{EN_paraphrased,ZH_crosslingual}` | `1.0`, `0.975`, `0.1333` | PASS |
| 102 | `935.44 kB → 45.17 kB` (`-95.2%`) | Entry JS bundle reduction (gzip `269.24 → 16.92 kB`, `-93.7%`) | `docs/audit/frontend_bundle_split_05782e8.md` | Section 3.1 table | `935.44`, `45.17`, `-95.2%` | PASS |
| 103 | `305.04 kB` (`-67.4%`) / `285.25 kB` (`-69.5%`) | Largest single chunk & initial preload after Vite bundle split | `docs/audit/frontend_bundle_split_05782e8.md` | Section 3.1 table | `305.04`, `-67.4%`, `285.25`, `-69.5%` | PASS |
| 104 | `131.01 kB` / `0` warnings / `0` cycles / `0` errors | Deferred Copilot/Markdown size, Vite warnings, DAG cycles, console errors | `docs/audit/frontend_bundle_split_05782e8.md` | Sections 3.1, 4, 5 | `131.01 kB`, `0`, `0`, `0` | PASS |
| 105 | `35% / 30% / 20% / 15%` | Slot Radar alternate-carrier scoring weights (cap / rate / rel / transit) | `docs/audit/v26_carrier_slot_radar_05782e8.md` | Section 2 table | `35%`, `30%`, `20%`, `15%` | PASS |
| 106 | `[3, 5, 7, 10]` min / `30` min / `22:00–08:00` | Slot Radar 429 backoff, alert cooldown, quiet-hours audio suppression | `docs/audit/v26_carrier_slot_radar_05782e8.md` | Section 2 table | `[3,5,7,10]`, `30`, `22:00–08:00` | PASS |
| 107 | `10 / 10` tests (`0` brand leaks) | Slot Radar & LCL Studio unit/API test verification counts | `docs/audit/v26_carrier_slot_radar_05782e8.md` & `docs/audit/v26_lcl_consolidation_05782e8.md` | Section 5 & Section 6 | `10 passed`, `10 passed`, `0` leaks | PASS |
| 108 | `59/59`, `58.7%` vol, `26.1%` wt (`$630.45` save) | LCL Preset 1 (`machinery_consolidation_20gp`, `20GP` `$1,850` vs `$2,480.45`) | `docs/audit/v26_lcl_consolidation_05782e8.md` | Section 3 | `59/59`, `19.429/33.081`, `58.7%`, `5,664 kg`, `$630.45` | PASS |
| 109 | `74/74`, `46.9%` vol, `24.5%` wt (`$967.00` save) | LCL Preset 2 (`multipallet_highcube_benchmark`, `40HQ` `$3,350` vs `$4,317`) | `docs/audit/v26_lcl_consolidation_05782e8.md` | Section 3 | `74/74`, `35.681/76.048`, `46.9%`, `6,481 kg`, `$967` | PASS |
| 110 | `32/32`, `35.7%` vol, `32.4%` wt (LCL `$1,619.81`) | LCL Preset 3 (`heavy_nonstack_constraints`, LCL vs `20GP` `$1,850`) | `docs/audit/v26_lcl_consolidation_05782e8.md` | Section 3 | `32/32`, `11.813/33.081`, `35.7%`, `7,036 kg`, `$1,619.81` | PASS |
| 111 | `13.85 / 24.91 / 27.12 W/M` | LCL-vs.-FCL synthetic breakeven thresholds (`20GP / 40GP / 40HQ`) | `docs/audit/v26_lcl_consolidation_05782e8.md` | Section 2 | `13.85`, `24.91`, `27.12` | PASS |
| 112 | `0` interviews collected | Practitioner validation field status (protocol finalized; pending collection) | `docs/industry/` (Anonymous Practitioner Validation Guide) | Section 6 (blank log `P02–P05`, example `P01` only) | `0` real responses recorded | PASS |

### 2.7 V3.0.0 Post-Hardening Integration & Six-Page UI Sign-Off Addendum (8 Metrics)

| # | Report Value | Metric Description | Source Audit File | Exact JSON Field / Section | Source Value | Status |
|---:|---|---|---|---|---|---|
| 113 | `1,160.40 ms → 108.54 ms` (`-90.6%`, `10.7×`) | `GET /api/cvar-stress/simulate?mode=isolated` p50 speedup (22d synthetic parity, `9.21 req/s`) | `docs/audit/v28_benchmark_after_hardening.json` & `docs/audit/v27_v28_fullstack_integration.md` | `headline_summary.cvar_stress_simulate_isolated_p50_ms` / Section 2.3 | `108.54 ms` (`1,160.40 ms` before) | PASS |
| 114 | `3,196.4 ms → 595.2 ms` (`-81.4%`, `5.4×`) | Real DataCo 37-day `simulate_isolated_stress` cold vs warm cache | `docs/audit/v27_v28_fullstack_integration.md` | Section 2.3 benchmark table | `3,196.4 ms` cold / `595.2 ms` warm | PASS |
| 115 | `26` paths / `7` tags | Mounted OpenAPI 3.1 endpoints & semantic tag groups | `docs/audit/v27_v28_fullstack_integration.md` | Section 2.1 | `26` paths, `7` tags | PASS |
| 116 | `200` passed, `0` skipped, `0` failed | Full integrated pytest regression under public DataCo config (`ruff` 0 errors) | `docs/audit/v27_v28_fullstack_integration.md` | Section 4 verification table | `200 passed, 0 skipped, 0 failed` | PASS |
| 117 | `2,223` modules / `305.05 kB` / `0` warnings | Final Round 7 Vite production build largest JS chunk (`vendor-recharts`) | `docs/audit/ui_signoff_codex.md` & `docs/audit/v3-lcl-responsive/README.md` | Round 7 verification | `2,223` modules, `305.05 kB`, `0` warnings | PASS |
| 118 | `829.44 / 322.56 px` (`~72:28`) | Desktop `1440px` LCL canvas vs inspector split (canvas `787 / 787 px`, `13.96 px` label) | `docs/audit/ui_signoff_codex.md` | Round 7 verification | `829.44 / 322.56 px`, `787/787`, `13.96 px` | PASS |
| 119 | `30 / 30` + `201` widths (`0` errors) | LCL responsive checks (`320–1920px`, min `12.80 px` SVG label, `59 → 10` Floor filter) | `docs/audit/v3-lcl-responsive/README.md` & `docs/audit/ui_signoff_codex.md` | Summary & Round 7 verification | `30` checks, `201` widths, `12.80 px`, `0` errors | PASS |
| 120 | `10m` / `120s` / exit `0` | Nginx upload cap, proxy timeout & `docker compose config --quiet` | `docs/audit/v27_v28_fullstack_integration.md` | Section 2.2 & Section 4 | `10m`, `120s`, exit `0` | PASS |

---

## 3. Pending User Inputs Before Final PDF / Submission Export

1. **Anonymous Practitioner Interview Results (`Section 8.5` & `Section 10`):** The 5–10 minute bilingual anonymous practitioner questionnaire is finalized and documented honestly as *pending collection*. Once anonymized responses (`P01–P05+`) are collected, summarize aggregate triage rankings, empirical Auto/Supervisor/Manager threshold bands, and 1–5 card-clarity scores in Section 8.5 without adding any employer, client, or B/L identifiers.
2. **Optional Rendered Figures for PDF Export:** The three Mermaid architecture/protocol diagrams (`Sections 3.1, 4.4, 8.1`), legacy/isolated CVaR figures (`docs/audit/cvar-*.png`), and final V3.0.0 six-page Maritime Precision UI captures (`docs/audit/v3-final-01-overview.png` through `v3-final-06-copilot.png`) can be rendered cleanly into vector SVG/PDF if exporting to LaTeX/Overleaf or Pandoc PDF.
3. **Final Version Tag Alignment:** After merging all V3.0.0 branches into `v30-release`, update the header baseline reference (`190483a`) to the final integrated V3.0.0 release commit hash if exporting a publication PDF.
