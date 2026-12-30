# Decision-Making Under Uncertainty: From Global Logistics to Motorsport Strategy

**ChainCopilot V3.1–V3.6 · Applied AI, Online Stochastic Optimization & Systems Engineering · Retrospective Light-First Control Tower**

Would you pay for the last slot on a ship that might never sail—and if orders arrive one by one, how much daily budget should noon leave for dusk? I built **ChainCopilot** (now upgraded across six independently blind-reviewed releases, V3.1–V3.6) as a full-stack freight decision intelligence platform and retrospective historical reanalysis laboratory to answer both questions honestly. Every major breakthrough came from catching my own flaws: a 4,272-order test leak, an `8,307`-prefix surge leak, a cross-objective denominator trap (`74.33%–77.21%` true recovery vs. `92.10%–95.67%` cross-objective reference), a test-set RAG exemption, and an offset three-layer 3D stacking physics bug.

## From the forwarding desk

During my international freight forwarding internship, I tracked air and ocean imports and exports as vessel allocations tightened before CY cut-off. A single missed cut-off or rollover could cascade across multiple shippers sharing one LCL container. Waiting kept cheaper standby slots open, yet spending discretionary recovery budget too early in the morning left afternoon priority shipments stranded.

I reconstructed this sequential decision problem as a strictly causal **`historical_reanalysis`** on public Kaggle DataCo orders paired with explicitly labeled illustrative Tianjin–Europe (`CNTSN → NLRTM/DEHAM`) sample rates, capacities, approvals, and synthetic disruptions—alongside self-generated Bischoff–Ratcliff-style synthetic 3D container packing benchmarks. **No proprietary employer records, live carrier credentials, automated booking execution, or realized enterprise savings are represented.** An anonymous bilingual practitioner validation guide and four structured simulation tasks are finalized in `docs/industry/` and ready for offline field collection (**`0` practitioner interviews collected to date**).

## One question across two projects (ChainCopilot ↔ GridPulse)

*How much scarce flexibility should I commit now versus reserve for an uncertain future?* This is the shared mathematical thread connecting **ChainCopilot** and **GridPulse** (my motorsport race-strategy study). The motorsport column maps the parallel sequential decision questions; every empirical number in this case study belongs strictly to ChainCopilot.

| Decision Dimension | ChainCopilot (Freight Forwarding) | GridPulse (Motorsport Analogue) |
|---|---|---|
| Predictive calibration | Calibrated shipment delay risk (`XGBoost + Isotonic`) | Lap-pace & tyre-degradation curves |
| Uncertainty sampling | Demand surges, slot cuts, rate spikes, blank sailings | Safety-car timing & weather transitions |
| Scarce resources | Daily `$1,200` budget, carrier slots, air kg, approval caps | Fresh tyre sets & pit-window opportunities |
| Sequential online control | Pacing, EMSR-b, Dual Bid-Price, Receding-Horizon MPC | Pit now vs. extend stint under uncertainty |
| Tail risk | $\text{CVaR}_{0.95}$ worst-5% daily disruption loss | Exposure to an unlucky safety-car lap |
| Causal historical replay | Reveal orders in strict `(hour, id)` streaming order | Reveal telemetry in strict lap order |
| Governance & physical reality | 9-constraint 3D stowage + deterministic SOP sign-off | Track limits, fuel/tyre rules & race-engineer sign-off |

## How the V3.1–V3.6 Light-First Control Tower Works

1. **Triage & Calibrated Risk (`Executive Overview` · `Risk Intelligence`)** — Three one-click disruption scenarios (**Capacity Shortage**, **Demand Surge**, **Sailing Cancellation**) open standardized five-part human-approval packets anchored to the 10-step export workflow. Isotonic-calibrated XGBoost (`ECE 0.0228 → 0.0161`, `AUC 0.7729`) scores shipments while Actionable vs. Contextual TreeSHAP separates controllable levers from structural context (explicitly disclosing DataCo's noon clock-rule collapse `0.9918 → 0.4885` and associational IPW/AIPW limits).
2. **Offline $\text{CVaR}_{0.95}$ & Online Stochastic Control (`Simulation Lab` · `Online Decision Lab`)** — HiGHS (`mip_rel_gap = 0.0`) solves Stage-1 contingency capacity under strict train/validation/test isolation, while **Online Decision Lab** replays five validation-locked causal controllers (`Dynamic Budget Pacing`, `EMSR-b`, `Online Dual Bid-Price`, `Receding-Horizon MPC`, `Hybrid`) order by order over the zero-leakage V3.1 streaming generator against the exact **same-objective Offline Accounting Oracle** (`$18,711.46/day`, `147/147` OPTIMAL).
3. **Physical Packing, Slot Monitoring & Grounded Multilingual Copilot (`Shipment Operations` · `Decision Optimizer` · `AI Copilot`)** — **Shipment Operations** unites the read-only **Carrier Slot Radar** (`OCEAN-ALPHA`–`OCEAN-DELTA`, zero auto-booking) and the **LCL 3D Consolidation Studio** (`72/28` blueprint split, CoG target, CTU Annex 7 dunnage, LCL-vs.-FCL breakevens `13.85 / 24.91 / 27.12 W/M`), complemented by the V3.5 five-algorithm, nine-constraint 3D packing benchmark (`FFD`, `BFD`, `EP`, `GA`, `CP-SAT`). **AI Copilot** serves a 100% offline multilingual RAG pipeline (`16` bilingual SOPs, `49` sections) emitting a 7-element structured card with a sticky Supervisor Approval banner. Humans verify every live quote, cut-off, stowage plan, and authorization before execution.

## Audited Evidence That Changed My Design

All 147-day operational studies run on zero-overlap DataCo splits (**Train `796d / 45,467`**, **Validation `172d / 9,817`**, **Test `147d / 9,766`** orders, 7-day label maturity gap). Costs are modeled USD/day; each row retains its exact evaluation scope.

| Audit Milestone | Verified Result | Design Lesson & Honest Boundary |
|---|---|---|
| **Prediction** ([Technical Report](../Technical-Report-V3.md)) · `9,863` test | Isotonic ECE `0.0228 → 0.0161`, AUC `0.7732 → 0.7729` | Better probability calibration; `Same Day` AUC collapses to `0.4885` at constant hour |
| **V3.0 Capacity vs. Forecast** ([forecast ablation](../audit/forecast_ablation_05782e8.md)) | `E - D = -$100,896.23` nominal (`100.00%` paid capacity, `0.00%` forecast); EWMA surge `+$90.91/d` | Asymmetric shortage penalties punish MAE-optimal point forecasts |
| **V3.1 Temporal Consistency** ([causal surge fix](../audit/v31_causal_surge_fix.md)) | Surge prefix mismatches **`8,307 → 0`** across `9,619` cuts; `17,600` replays `7/7` checks | Legacy surge read full-day length $n$; streaming quota guarantees causal prefixes |
| **V3.2 Online Allocation** ([online study](../audit/v32_online_allocation_study.md)) | **Same-objective accounting recovery `74.33%–77.21%`** (`-$2,178.80` to `-$2,263.28/d`, block 95% CI `< -$881/d`) | Separated from `92.10%–95.67%` cross-objective CP-SAT ratio (Pacing undercuts CP-SAT cash on `88/147` days) |
| **V3.2 Three-Way Attribution** ([joint ablation](../audit/v32_codex_blind_review_and_joint_ablation.md)) | Nominal: pacing **`+$2,169.91`**, LP shadow price **`+$338.55`**, rolling CDF **`+$93.37/d`** | Rolling CDF turns negative under surges (`-$0.27/d`) and combined shocks (`-$64.93/d`, where MPC wins) |
| **V3.3 Multilingual RAG** ([RAG report](../audit/v33_multilingual_rag_report.md)) | ZH Recall@3 **`13.33% → 96.9%`** (test `156`), `100.0%` abstain, approval **`F1 = 93.8%` (`FP=5, FN=0`)** | Removed `$38` test-set exemption; labeled a known-set regression suite without local BGE-M3 |
| **V3.5 3D Bin Packing** (`v35_bin_packing_study.md`) | `48/48` feasible plans witness-verified (`0` violations across 9 rules); GA `51.17%` vs CP-SAT `48.78%` (4 common) | Blind review caught offset 3-layer load bug (`176 → 160 mm³`); CP-SAT hits `TIME_LIMIT` on `5/6` 25-item probes |
| **V3.4 UI & V3.6 Reliability** ([UI closeout](../audit/v34_ui_codex_closeout.md)) | `64` viewport checks `0px` overflow (`8/8` views `9/10`); `37/37` offline HTTP `200`, `0` socket calls, `PSI = 0.0` vs `10.3616` | SHA-256 `.joblib.sha256` & env pins block damaged models (`503`); Colima absent so Docker check is static-only |

## Why Keeping Failures Matters

Independent blind reviews (`APPROVED` across V3.1–V3.6) repeatedly strengthened the system by exposing real flaws before sign-off: removing test-informed scenario generation turned surge margin from an illusory `+0.25%` to `-0.23%`; enforcing same-objective accounting lower bounds lowered headline recovery from `95.67%` to an honest `77.21%`; stripping a `$38` RAG exemption dropped approval F1 from `97.4%` to an honest `93.8%` (`FN = 0`); and a 3-box offset stacking counterexample forced a full contact-DAG transitive load rewrite in both validator and CP-SAT. Keeping negative results visible—including `0/15` blank-sailing heuristic wins, static-only Docker checks, and `0` practitioner interviews collected to date—turns a portfolio demo into auditable applied research.

**Engineering Stack (V3.1–V3.6)** · Python 3.11, FastAPI (`31` OpenAPI schema digests, `37/37` offline `200` benchmarks, structured JSON logging + 512-entry ring buffer, disabled raw access logs), OR-Tools CP-SAT (`9.15.6755`), SciPy HiGHS (`mip_rel_gap = 0.0`), XGBoost, React 19, TypeScript, Vite (entry `113.68 kB` / `45.04 kB` gz, largest chunk `vendor-recharts` `315.88 kB` / `75.84 kB` gz, `0` chunk warnings). Automated verification: `346 passed / 34 skipped / 0 failed` in no-CSV CI reproduction, `43/43` V3.6 reliability tests, `56/56` V3.5 3D packing tests, `22/22` V3.3 RAG tests, and `78/78` V3.2 online allocation tests.

**Companion Documents** · [12-Section Technical Report](../Technical-Report-V3.md) · [1-Page Executive Summary](../EXECUTIVE_SUMMARY.md) · [CV Project Bullets](cv_project_bullets.md) · [3-Min Demo Video Script](demo_video_script_v3.md) · [Interview Defense Q&A](masters_interview_defense_qa.md) · [V3.7 Fact-Check Ledger](../audit/v37_report_factcheck.md)

---

## 中文摘要

我把国际货代实习中截港抢舱、预算节流、拼箱配载与合规审批的真实取舍沉淀为 **ChainCopilot（V3.1–V3.6 全栈实证版）**，并与赛车策略项目 **GridPulse** 共享“不确定性下的序贯稀缺资源决策”核心主线。全周期历经六轮独立盲审全部 `APPROVED`：V3.1 将需求激增前缀泄露从 **`8,307 / 9,619` 降至 `0`**；V3.2 在同目标精确会计下界（`$18,711.46/日`，HiGHS 零间隙）上实现 **`74.33%–77.21%`** 同目标会计恢复率（与跨目标 CP-SAT 参考 `92.10%–95.67%` 严格分列），三元归因拆出阈值节流 `+$2,169.91`、LP 影子价 `+$338.55`、滚动预测 `+$93.37/日`（组合冲击下转负）；V3.3 将离线中文 RAG Recall@3 从 **`13.33%` 升至 `96.9%`**，清除测试集特判后诚实报告审批 **`F1 = 93.8%`（`FP=5, FN=0`）**；V3.4 完成五语极简浅色 Control Tower（`64` 次视口 `0px` 溢出，`8/8` 桌面实拍 `9/10`）；V3.5 对比五算法九项物理约束三维装箱并闭环盲审发现的错位三层传载缺陷（`176 → 160 mm³`，`48/48` 可行方案见证通过，同时诚实披露 CP-SAT 25 件限时超时）；V3.6 落地 `37` 组离线 HTTP `200` 延迟基准、SHA-256 模型防篡改与 PSI 漂移监控，并如实注明本机 Colima 未启（Docker 仅静态核验）及匿名从业者访谈当前收集数为 **`0`**（问卷与 4 项模拟任务已备待线下收集）。全部费用均为公开 DataCo 历史再分析与合成参数下的模拟结果。
