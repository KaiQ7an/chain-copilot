# ChainCopilot — Executive Summary

**Adaptive Freight Decision Intelligence Under Uncertainty: From Predictive Analytics to Online Stochastic Optimization**

*Kaiqian Xue · Applied AI & Operations Research Portfolio (V3.1–V3.6 Full-Stack Empirical Summary)*

---

## Research Problem & Cross-Domain Thread

International ocean-air freight forwarders resolve daily operational disruptions—rollovers, booking surges, slot cuts, rate spikes, and blank sailings—under scarce budgets, vessel cut-offs, 3D container limits, and tiered human sign-off gates. **ChainCopilot** investigates how calibrated prediction, two-stage $\text{CVaR}_{0.95}$ hedging, causal online allocation, grounded multilingual RAG, constrained 3D bin packing, and tamper-evident engineering interact end to end. Conceptually, it shares a unified sequential-decision-under-uncertainty backbone with **GridPulse** (my motorsport race-strategy project): both allocate scarce, non-replenishable resources irrevocably against uncertain future arrivals (freight slots and budgets order by order vs. tyre sets and pit windows lap by lap) under tail risk. All measured outcomes below belong strictly to ChainCopilot.

## Audited Methodology & Verified Empirical Highlights

All freight allocation studies are retrospective **`historical_reanalysis`** experiments on the public Kaggle DataCo panel (65,752 unique orders partitioned chronologically with a 7-day maturity gap into zero-overlap **Train `796d / 45,467`**, **Validation `172d / 9,817`**, and **Test `147d / 9,766`** splits) with illustrative Tianjin–Europe sample tariffs and synthetic disruptions. Six iterations underwent independent blind review (`APPROVED`):

- **Predictive Calibration & Temporal Integrity (V3.0–V3.1):** Isotonic XGBoost lowers 10-bin ECE by `-29.4%` (`0.0228 → 0.0161`, `AUC 0.7729`, `N = 9,863`). Remediating a **4,272-order** legacy booking leak and replacing full-day surge duplication with a streaming quota cut intraday prefix mismatches **`8,307 → 0`** across `9,619` cuts (`17,600` replays passing all 7 temporal checks).
- **Online Stochastic Allocation & Three-Way Attribution (V3.2):** Against the exact **same-objective Offline Accounting Oracle** (`$18,711.46/day`, HiGHS `mip_rel_gap = 0.0`, `147/147` OPTIMAL), five validation-locked causal controllers (`Pacing`, `EMSR-b`, `Dual Bid-Price`, `Receding-Horizon MPC`, `Hybrid`) recover **`74.33%–77.21%`** of the accounting gap vs. `Myopic Online` (`$21,642.66/day`), saving **`$2,178.80–$2,263.28/day`** (`-10.07%` to `-10.46%`; 7-day block bootstrap 95% CIs `< -$881.44/day`) in `0.014–3.340 ms` p50 latency—strictly separated from the `92.10%–95.67%` cross-objective CP-SAT risk reference (`$19,276.92/day`). Three-way attribution decomposes nominal savings into threshold pacing (**`+$2,169.91/day`**), causal LP shadow pricing (**`+$338.55/day`**), and rolling intraday CDF forecasting (**`+$93.37/day`**, turning flat/negative at `-$0.27/day` in surges and `-$64.93/day` in combined shocks).
- **Multilingual Logistics RAG & Deterministic Approval Gates (V3.3):** Combining `16` bilingual SOPs (`49` sections), CJK n-gram + EN stem BM25, a bilingual glossary, hybrid RRF, reranking, and pre/post-LLM safety gates lifted Chinese Recall@3 from **`13.33%`** (V3.0 English ONNX) to **`96.9%`** on the 156-query held-out test set (`100.0%` on the 50-query set), `100.0%` correct abstention, `0.0%` ZH false abstention, and—with zero test-set exemptions—an honest approval **`F1 = 93.8%`** (`TP = 38, FP = 5, FN = 0`).
- **3D Bin Packing & Systems Reliability (V3.4–V3.6):** Five 3D packing solvers (`FFD/BFD/EP/GA/CP-SAT`) enforce nine physical constraints (`48/48` feasible plans witness-verified, `0` violations), closing an offset 3-layer load defect (`176 → 160 mm³`) via contact-DAG deduplication; CP-SAT solves `3` small cases optimal but hits `TIME_LIMIT` on `5/6` 25-item probes (GA `51.17%` vs. CP-SAT `48.78%` on 4 common cases). A five-locale light-first Control Tower (`64` viewport checks `0px` overflow, `8/8` views `9/10`) runs over FastAPI (`37/37` offline HTTP `200`, `0` socket calls, `31` OpenAPI digests, SHA-256 `.joblib.sha256` verification, PSI drift monitoring).

## Honest Scope & Open Boundaries

No proprietary data, live carrier credentials, or auto-booking exist. Preserved negative boundaries: primary standby fails on blank sailings (`0/15` wins), point-forecast MAE gains hurt surge costs, local `BGE-M3`/`multilingual-e5` weights are absent, Docker checks were static-only (Colima inactive locally; `image_build`/`container_probe` not run), and the finalized anonymous practitioner questionnaire plus 4 simulation tasks (`docs/industry/`) have **`0` interviews collected** to date.

**Full Documentation:** [12-Section Technical Report](Technical-Report-V3.md) · [Portfolio Case Study](portfolio/portfolio_case_study_v3.md) · [CV Project Bullets](portfolio/cv_project_bullets.md) · [3-Min Demo Script](portfolio/demo_video_script_v3.md) · [Interview Defense Q&A](portfolio/masters_interview_defense_qa.md) · [V3.7 Fact-Check Ledger](audit/v37_report_factcheck.md)
