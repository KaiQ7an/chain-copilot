# ChainCopilot V3.1–V3.6 | 3-Minute Demo Video Script (Second-by-Second)

**Recording Plan · 3:00 (180 seconds)** — Read only the blockquotes. Use the exact second-by-second cues as edit points. Preload the English **Light-First Control Tower** (`v34-light-*` minimal light theme, `Light / Dark / System` switcher visible, 5 locales `en / zh-CN / zh-TW / ja / es`) in 100% offline/synthetic demo mode (`0` external API calls). Use only synthetic carrier codes (`OCEAN-ALPHA`–`OCEAN-DELTA`) and public DataCo historical replays; keep all proprietary employer systems off screen.

---

## 0:00–0:25 · The Real-World Decision & Light-First Control Tower

> During my international freight forwarding internship, I managed air and ocean exceptions under tight cut-off clocks. When a vessel sells out or a surge hits at 10 AM, how much daily budget should noon reserve for dusk—and how do you keep physical container stowage, multilingual SOP compliance, and human sign-off aligned? I built ChainCopilot across six blind-reviewed iterations to answer that question honestly.

- **0:00–0:08** Open **Executive Overview** (`v34-light-01-overview.png`) in the minimal light-first Control Tower. Highlight the clean 4-KPI bar, explicit budget-demand estimate (`174 × $12 = $2,088` vs. `$250` cap), and 10-step export workflow.
- **0:08–0:16** Click **Capacity Shortage**, **Demand Surge**, and **Sailing Cancellation** to flash the standardized 5-part human-approval packets (`cannot_auto_execute = True`).
- **0:16–0:25** Toggle `Light / Dark` and flash the 5-locale selector (`en`, `zh-CN`, `zh-TW`, `ja`, `es`).
- **Lower Third** · ChainCopilot V3.1–V3.6 · Light-First Control Tower · Historical Reanalysis (Public DataCo + Synthetic Tariffs)

---

## 0:25–0:55 · Causal Integrity, Calibrated Risk & Batch Optimization (V3.0–V3.1)

> Every experiment is a strictly causal historical reanalysis on public DataCo orders—partitioned by date with a seven-day label maturity gap into nearly ten thousand locked test orders. In V3.0 and V3.1, self-audits uncovered two leaks: a four-thousand-order booking leak and an intraday surge generator that peeked at full-day length on 8,307 of 9,619 prefixes. Replacing it with a deterministic streaming quota dropped prefix mismatches to zero.

- **0:25–0:36** Cut to **Risk Intelligence** (`v34-light-03-risk.png`). Highlight Isotonic XGBoost (`ECE 0.0228 → 0.0161`, `AUC 0.7729`) and expand an order row showing **Actionable vs. Contextual TreeSHAP** (with associational caveat).
- **0:36–0:46** Cut to **Decision Optimizer** (`v34-light-04-optimizer.png`) showing OR-Tools CP-SAT multi-order allocation (`16.5 ms` p50) against budget, slot, cut-off, and approval limits.
- **0:46–0:55** Overlay the V3.1 causal audit badge: `9,619 prefixes: 8,307 → 0 mismatches · 17,600 replays passed`.
- **Lower Third** · Train 45,467 · Val 9,817 · Test 9,766 (147d) | V3.1 Causal Prefix Mismatches: 8,307 → 0

---

## 0:55–1:40 · Online Decision Lab: Closing the Morning Budget-Burn Gap (V3.2)

> Offline batch optimization is unrealistic when morning cut-offs close before afternoon orders arrive. Unpaced Myopic Online burns the 1,200-dollar budget before 70 percent of the day on 44.9 percent of test days, costing 21,642 dollars a day. Here in the Online Decision Lab, five validation-locked causal controllers—from Dynamic Budget Pacing to Online Dual Bid-Price and Receding-Horizon MPC—cut daily cost by over 2,178 to 2,263 dollars in sub-millisecond to 3-millisecond latency. Against the exact same-objective Accounting Oracle at 18,711 dollars, they recover 74.33 to 77.21 percent of the achievable gap—strictly separated from the 92 to 95 percent cross-objective CP-SAT ratio. Three-way attribution reveals why: threshold pacing drives 2,170 dollars, causal LP shadow pricing adds 339 dollars, while rolling intraday forecasting adds 93 dollars nominally—and actually turns negative during combined shocks.

- **0:55–1:08** Open **Simulation Lab** (`v34-light-05-simulation.png`) showing frozen isolated $\text{CVaR}_{0.95}$ and honest blank-sailing disclosure, then click into **Online Decision Lab** (`v34-light-05b-online-decision-lab.png`).
- **1:08–1:24** Compare `Greedy (Myopic Online)` vs. `Dynamic Budget Pacing` and `Shadow Price (Online Dual)` on the intraday timeline—watch remaining budget stay protected through dusk (`0.0%` early depletion for Pacing & MPC) and P1 VIP fulfillment climb from `74.06%` to `94.61%`.
- **1:24–1:40** Scroll down to the **Same-Objective Accounting Recovery** (`74.33%–77.21%`) vs. Cross-Objective CP-SAT (`92.10%–95.67%`) comparison table and the 3-way attribution bar (`+$2,169.91 / +$338.55 / +$93.37`).
- **Lower Third** · Same-Objective Accounting Recovery: 74.33%–77.21% (Block 95% CI < −$881/d) | 0.014–3.340 ms

---

## 1:40–2:15 · Grounded Multilingual Copilot & 7-Element Approval Gate (V3.3 + V3.4)

> Frontline desks work across languages and strict compliance rules. Our V3.0 English embeddings achieved only 13.33 percent Recall@3 on Chinese SOP queries. In V3.3, adding CJK n-gram BM25, a bilingual logistics glossary, hybrid fusion, and deterministic guardrails lifted held-out Chinese Recall@3 to 96.9 percent—100 percent offline. When I ask for a 60-dollar carrier reroute, the 7-element structured card pins the Supervisor Approval banner to the top of the viewport, citing exact SOP clauses. And if I try to release cargo without an original bill of lading or misdeclare lithium batteries, pre-LLM guardrails abstain and escalate deterministically—achieving zero false negatives and an honest 93.8 percent approval F1 after removing all test-set exemptions.

- **1:40–1:54** Open **AI Copilot** (`v34-light-06-copilot.png`) showing a `$60` supervisor-escalation response. Scroll the long 7-element card (`1,058 px`) to demonstrate the sticky, keyboard-focusable `role="alert"` **Supervisor Approval Required** banner staying pinned at the top.
- **1:54–2:05** Run a Chinese SOP query (`zh-CN` / `zh-TW`) showing instant offline citations (`43–46 ms` p50, `0` external API calls) and `100.0%` `(sop_id, chunk_id)` pair validity.
- **2:05–2:15** Trigger an unauthorized red-line prompt (*release container without original B/L*) to show immediate deterministic abstention and mandatory escalation.
- **Lower Third** · Offline Multilingual RAG: ZH R@3 13.33% → 96.9% · Honest Approval F1 93.8% (FP=5, FN=0)

---

## 2:15–2:45 · Slot Radar, 9-Constraint 3D Bin Packing & Engineering Reliability (V3.5 + V3.6)

> Recommendations also have to survive physical and engineering reality. In Shipment Operations, Carrier Slot Radar monitors synthetic sailings strictly read-only—zero auto-booking—while LCL 3D Consolidation checks rear-door clearance, center of gravity, and LCL-versus-FCL breakevens. In V3.5, I benchmarked five 3D packing solvers—FFD, BFD, Extreme Point, Genetic Algorithm, and CP-SAT—across nine physical constraints, closing a blind-review-caught offset three-layer stacking load bug via contact-DAG deduplication, with all 48 feasible plans witness-verified at zero violations while honestly reporting CP-SAT 25-item timeouts. Under the hood in V3.6, SHA-256 artifact digests block tampered models with safe 503 responses, PSI drift monitoring catches covariate shifts, and all 37 offline API benchmarks pass at HTTP 200 with zero socket calls.

- **2:15–2:24** Cut to **Shipment Operations → Carrier Slot Radar** (`v34-light-02-operations-radar.png`, read-only `OCEAN-ALPHA`–`OCEAN-DELTA`), then switch to **LCL 3D Consolidation Studio** (`v34-light-02b-operations-lcl.png`, `72/28` split, `Floor / Upper` cutaway, CoG target, `8` loading steps).
- **2:24–2:36** Overlay V3.5 5-algorithm scorecard (`48/48` witness-verified, `0` violations across 9 rules; contact-DAG `176 → 160 mm³` fix; GA `51.17%` vs. CP-SAT `48.78%` on 4 common cases; CP-SAT `5/6` 25-item `TIME_LIMIT`).
- **2:36–2:45** Overlay V3.6 engineering card (`37/37` offline HTTP `200`, `0` socket calls, `31` OpenAPI digests, SHA-256 `.joblib.sha256` integrity, PSI `0.0` ok vs. `10.3616` critical).
- **Lower Third** · V3.5 3D Packing: 9 Constraints, 48/48 Witness-Verified | V3.6: 37/37 Offline 200, SHA-256 + PSI

---

## 2:45–3:00 · Honest Boundaries & Next Steps

> Finally, what this system does not claim: every dollar figure is a retrospective historical reanalysis with synthetic tariffs; Docker validation is currently static-only because Colima was inactive locally; and our anonymous practitioner questionnaire plus four simulation tasks are ready for offline field collection, with zero interviews conducted yet. That discipline—showing exactly where models break—is what makes ChainCopilot ready for real research.

- **2:45–2:54** Show a crisp closing summary card: `Historical Reanalysis (147d DataCo)` · `Static-Only Docker Check` · `0 Practitioner Interviews Collected (Protocol Ready)` · `6/6 Blind Reviews APPROVED`.
- **2:54–3:00** End card with repository navigation: `docs/Technical-Report-V3.md` · `docs/EXECUTIVE_SUMMARY.md` · `ChainCopilot ↔ GridPulse`.
- **Lower Third** · ChainCopilot V3.7 Portfolio · All Costs Simulated · Zero Proprietary Data

---

**Edit & Provenance References** — [12-Section Technical Report](../Technical-Report-V3.md) · [1-Page Executive Summary](../EXECUTIVE_SUMMARY.md) · [V3.1 Surge Fix](../audit/v31_causal_surge_fix.md) · [V3.2 Online Study](../audit/v32_online_allocation_study.md) · [V3.3 RAG Report](../audit/v33_multilingual_rag_report.md) · [V3.4 UI Closeout](../audit/v34_ui_codex_closeout.md) · `docs/audit/v35_bin_packing_study.md` · `docs/audit/v36_engineering_reliability_audit.md`.
