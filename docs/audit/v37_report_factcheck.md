# V3.7 Final Technical Report & Application Portfolio Fact-Check Audit (`v37_report_factcheck.md`)

- **Audit Date**: `2026-12-30`
- **Baseline Branch / Commit**: `KaiQ7an/v37-report-portfolio` on `main` (`0a49f10`)
- **Audited Core Deliverables (`7` files including root `README.md`, `0` source/config/frozen-JSON edits)**:
  1. `docs/Technical-Report-V3.md` (12-section full academic technical report, V3.1–V3.6 full-stack empirical edition)
  2. `docs/EXECUTIVE_SUMMARY.md` (1-page English Executive Summary, `614` words — within `400–650` target)
  3. `docs/portfolio/cv_project_bullets.md` (3-tier English CV / Resume bullets: 1-line / 3-bullet ATS / 5-bullet research CV)
  4. `docs/portfolio/demo_video_script_v3.md` (3-minute second-by-second English demo script)
  5. `docs/portfolio/portfolio_case_study_v3.md` (Admissions/recruiter case study with ChainCopilot ↔ GridPulse thread, EN + 中文摘要)
  6. `docs/portfolio/masters_interview_defense_qa.md` (23 bilingual NUS MTech AIS / Applied AI & OR defense Q&As)
  7. `README.md` (Root English repository overview, V3.1–V3.6 empirical matrix, Mermaid architecture & navigation)
- **Authoritative Read-Only Evidence Sources**:
  - Current `main` (`0a49f10`) frozen V3.0–V3.4 JSON/MD audits (`docs/audit/risk.json`, `cvar_isolation_95a77d0.*`, `policy_ablation_95a77d0.*`, `forecast_ablation_05782e8.*`, `tail_cvar_05782e8.*`, `sensitivity_95a77d0.*`, `validation.json`, `rag_eval_report.json`, `v31_temporal_audit.json`, `v31_causal_surge_fix.md`, `v32_online_allocation_study.*`, `v32_codex_blind_review_and_joint_ablation.md`, `v33_multilingual_rag_eval.json`, `v33_multilingual_rag_report.md`, `v33_codex_blind_review.md`, `v34_ui_codex_closeout.md`, `v34_ui_codex_blind_review.md`, `docs/research/online_freight_capacity_allocation_v32.md`).
  - Independently blind-reviewed (`APPROVED`) sibling V3.5 & V3.6 audit artifacts (`v35_bin_packing_study.json`/`.md`, `v35_codex_blind_review.md`, `v36_engineering_reliability_audit.json`/`.md`, `v36_codex_blind_review.md`).

---

## 1. Automated Quality Gate Summary

| Quality Gate | Scope Checked | Result | Verified Outcome |
|---|---|---:|---|
| **12-Section Academic Structure** | `docs/Technical-Report-V3.md` H2 headings | **PASS** | Exact 12 sections (`1. Abstract` through `12. Conclusion` + References), `10,661` whitespace tokens (~14–18 academic pages with tables & math). |
| **Executive Summary Word Budget** | `docs/EXECUTIVE_SUMMARY.md` | **PASS** | **`614` words** (`wc -w` equivalent) — strictly inside `400–650` word A4 one-page target. |
| **Relative Markdown Link Audit** | All `7` deliverables + this fact-check file | **PASS** | **`0` dead relative links** across `77` checked relative links (every clickable Markdown link resolves on disk; pending V3.5/V3.6 sibling audits referenced as repo-relative code spans until `v36-integrated` merges). |
| **Local Absolute Path Leak Scan** | Regex scanning macOS, Linux, and Windows local absolute filesystem roots | **PASS** | **`0` absolute path leaks** across all `8` final documentation files. |
| **Brand / Client / Employer Leak Scan** | Case-insensitive carrier & forwarder regex (`20+` major brands) | **PASS** | **`0` brand/client leaks** (anonymous questionnaire referenced strictly via `docs/industry/` directory). |
| **Mermaid Diagram Syntax Audit** | All `4` Mermaid flowcharts (`Technical-Report-V3.md` × 3, `README.md` × 1) | **PASS** | **`0` syntax errors**, `0` HTML tags, `0` unquoted special-char node labels. |
| **Markdown Table Column Alignment** | All tables across all `8` documentation files | **PASS** | **`0` column-count mismatches**. |
| **Quantitative Provenance Audit** | `45`-point programmatic JSON-to-document assertion ledger | **PASS** | **`45 / 45` claims verified (`0` numeric drift)** against authoritative V3.0–V3.6 JSON/MD sources. |
| **Workspace Hygiene & File Boundary** | `git status --short` & `git diff --check` | **PASS** | **`0` diff warnings**; strictly documentation/portfolio edits only; `0` code/config/lockfile/frozen-JSON changes; `0` temp files left. |

---

## 2. Deliverable Inventory & Word Count Summary

| # | Document Path | Role | Words (`\S+`) | Lines | Bytes |
|---:|---|---|---:|---:|---:|
| 1 | [docs/Technical-Report-V3.md](../Technical-Report-V3.md) | 12-Section Full Academic Technical Report (V3.1–V3.6) | 10,661 | 489 | 83,889 |
| 2 | [docs/EXECUTIVE_SUMMARY.md](../EXECUTIVE_SUMMARY.md) | 1-Page English Executive Summary (400–650w target) | 614 | 25 | 5,149 |
| 3 | [docs/portfolio/cv_project_bullets.md](../portfolio/cv_project_bullets.md) | 3-Tier English CV / Resume Bullets (1-line / 3-bullet / 5-bullet) | 808 | 29 | 6,473 |
| 4 | [docs/portfolio/demo_video_script_v3.md](../portfolio/demo_video_script_v3.md) | 3-Minute Second-by-Second English Demo Video Script | 1,283 | 72 | 9,774 |
| 5 | [docs/portfolio/portfolio_case_study_v3.md](../portfolio/portfolio_case_study_v3.md) | Admissions / Recruiter Case Study + GridPulse Thread (EN + 中文) | 1,359 | 60 | 11,556 |
| 6 | [docs/portfolio/masters_interview_defense_qa.md](../portfolio/masters_interview_defense_qa.md) | 23 Bilingual NUS MTech AIS / Applied AI & OR Defense Q&As | 3,567 | 164 | 34,739 |
| 7 | [README.md](../../README.md) | Root English README (Light Control Tower, V3.1–V3.6 Matrix, Mermaid) | 2,022 | 156 | 17,358 |

---

## 3. Quantitative Provenance Ledger (V3.0–V3.6 Key Claims)

| # | Domain / Release | Verified Reported Value | Authoritative Source Artifact & Field | Status |
|---:|---|---|---|---|
| 1 | V3.0 DataCo Splits | `65,752` unique orders (`180,519` rows); Train `796d / 45,467`, Val `172d / 9,817`, Test `147d / 9,766` (`0/0` overlap) | `docs/audit/cvar_isolation_95a77d0.json` (`splits.*`) | PASS |
| 2 | V3.0 Predictive Calibration | Isotonic XGBoost `ECE 0.0228 → 0.0161`, `AUC 0.7732 → 0.7729`, `Brier 0.1830 → 0.1827` (`N = 9,863`) | `docs/audit/risk.json` & `artifacts/model_metrics.json` | PASS |
| 3 | V3.0 Structural Diagnostics | `Same Day` constant-hour AUC `0.9918 → 0.4885`; `1,650 / 2,855` late cancellations labeled `0`; `8,479` unseen-category test orders | `docs/audit/risk.json` (`by_mode`, `constant_hour`, `unseen_categories`) | PASS |
| 4 | V3.0 IPW / AIPW Audit | `First → Same Day` IPW `-42.68 pp`, AIPW `-48.00 pp` (`[-49.88, -46.24]`), max post-IPW SMD `0.224` | `docs/audit/causal_ipw_report.json` (`transitions`) | PASS |
| 5 | V3.0 Legacy Leakage & Isolation | `4,272`-order legacy booking leak removed; surge margin `+0.25% → -0.23%`; `D+_cap` proves `100.00%` paid capacity / `0.00%` forecast | `docs/audit/cvar_isolation_95a77d0.md`, `forecast_ablation_05782e8.md` | PASS |
| 6 | V3.0 HiGHS Gap & Tail Prior | `mip_rel_gap = 0.0` eliminates `8/45` suboptimal solves (`+1.45 ms`); `ub = 100` surge margin `+0.51%–+1.00%`; `0/15` beat heuristic in cancellation | `docs/audit/tail_cvar_05782e8.json` (`solver_tolerance_benchmark`, `headline_summary`) | PASS |
| 7 | V3.0 Exact-PMF Wave Transfer | `<= 0.50¢` across `1,084` instances (`1.39 ms/wave`); val-selected `λ = $2,500` `+$1,954.78` vs Static P90 (`[+$878.25, +$2,857.24]`) | `docs/audit/validation.json` (`validation_selected_results`) | PASS |
| 8 | **V3.1 Causal Surge Prefix** | `9,619` non-empty prefixes: legacy `8,307` (`86.36%`) mismatches → causal **`0`**; `16,528` surge orders (`117d 1.56×`, `30d 2.20×`) | `docs/audit/v31_temporal_audit.json` (`prefix`), `v31_causal_surge_fix.md` | PASS |
| 9 | **V3.1 Temporal Checks & Arrival** | `5` shocks × `7` checks (`3,520` cutoffs/shock = `17,600` replays) all pass; `13`-field registry; 1,000-day NHPP vs NB variance (`103.02` vs `2,289.41` bulk) | `docs/audit/v31_causal_surge_fix.md`, `v31_temporal_audit.json` | PASS |
| 10 | **V3.2 Dual Oracles** | Exact Accounting Oracle **`$18,711.46/d`** (`147/147` OPTIMAL, `0` non-zero gap) vs CP-SAT risk ref `$19,276.92/d` (`135 OPTIMAL / 12 FEASIBLE`) vs Myopic `$21,642.66/d` | `docs/audit/v32_online_allocation_study.json` (`main_benchmark_147d`, `solver_gap_disclosure`) | PASS |
| 11 | **V3.2 Primary Recovery** | Five challengers save `$2,178.80–$2,263.28/d` (`-10.07%` to `-10.46%`); **same-objective accounting recovery `74.33%–77.21%`** (strictly separated from `92.10%–95.67%` cross-objective CP-SAT ratio) | `docs/audit/v32_online_allocation_study.json` (`main_benchmark_147d.summaries.*`) | PASS |
| 12 | **V3.2 Block Inference & Gap** | 7-day circular block bootstrap 95% CIs strictly `< -$881.44/d` vs Myopic (`< -$737.07/d` vs 8h); HiGHS default `11` non-zero gap days (max `9.835e-05`, strict diff `<= 1.128e-09 USD`) | `docs/audit/v32_online_allocation_study.json` (`statistical_tests`, `solver_gap_disclosure`) | PASS |
| 13 | **V3.2 Three-Way Attribution** | Nominal: threshold pacing **`+$2,169.91`**, causal LP shadow price **`+$338.55`**, rolling intraday CDF **`+$93.37/d`** (`-$0.27/d` surge, `-$64.93/d` combined; MPC `$41,155.72/d`) | `docs/audit/v32_online_allocation_study.json` (`three_way_attribution_ablation.scenarios`) | PASS |
| 14 | **V3.3 Multilingual RAG** | `16` bilingual SOPs (`49` sections), `260` queries (`dev=104`, `test=156`); ZH R@3 **`13.33% → 96.9%`** (`100.0%` on V3.0 50-query set), EN `96.9%`, Mixed `100.0%`, Multi-Doc `96.2%` (`92.3%` Full@5), Abstain `100.0%`, ZH False Abstain `0.0%` | `docs/audit/v33_multilingual_rag_eval.json`, `docs/audit/rag_eval_report.json` | PASS |
| 15 | **V3.3 Honest Approval & Citations** | Zero test-set exemptions: **`F1 = 93.8%`** (`TP = 38, FP = 5, TN = 113, FN = 0`, `Precision = 88.4%`, `Recall = 100.0%`); `100.0%` pair-valid across `655` citations (`50.8% / 24.6%` per-citation SOP/chunk precision); `180/180` signed 3D parser tests | `docs/audit/v33_multilingual_rag_eval.json` (`approval_confusion_matrix`), `v33_codex_blind_review.md` | PASS |
| 16 | **V3.4 Minimal Light UI** | 5 locales (`en/zh-CN/zh-TW/ja/es`), `Light/Dark/System`, contrast `7.23:1` / `6.87:1`, `64` viewport checks `0px` overflow, `50/50` unclipped strategy selectors, sticky Copilot approval (`y = 290–360px`), `8/8` views `9/10`, entry `113.68 kB` (`45.04 kB` gz), `vendor-recharts` `315.88 kB` | `docs/audit/v34_ui_codex_closeout.md`, `v34_ui_codex_blind_review.md` | PASS |
| 17 | **V3.5 3D Bin Packing** | 5 solvers (`FFD/BFD/EP/GA/CP-SAT`) × 11 synthetic scenarios × 9 physical constraints; `48/48` feasible plans witness-verified (`0` violations); 4-case common util: GA `51.17%` vs CP-SAT `48.78%`; CP-SAT `3 OPTIMAL / 1 FEASIBLE / 5 TIME_LIMIT`; offset 3-layer contact-DAG fix `176 → 160 mm³`; `56/56` tests | `v35_bin_packing_study.json`/`.md`, `v35_codex_blind_review.md` (sibling `APPROVED` snapshot) | PASS |
| 18 | **V3.6 Reliability & Drift** | `37/37` offline `TestClient` API benchmarks HTTP `200` (`0` Python socket calls across 4 intercepted APIs); `31` OpenAPI schema digests; SHA-256 `.joblib.sha256` & env pins (`RISK_MODEL_SHA256`, `TFIDF_MODEL_SHA256`); `503`/`422`/timeout matrix; PSI `0.0` ok vs `10.3616` critical; no-CSV CI `346 passed / 34 skipped / 0 failed` (`43/43` V3.6); Colima socket `missing` (`image_build` & `container_probe` `not run`) | `v36_engineering_reliability_audit.json`/`.md`, `v36_codex_blind_review.md` (sibling `APPROVED` snapshot) | PASS |
| 19 | **Section 10 Industry Validation** | Anonymous bilingual questionnaire (`docs/industry/`) + 4 structured simulation walkthrough tasks ready; **`0` practitioner interviews collected to date** | `docs/industry/` & V3.7 explicit honesty disclosure | PASS |

---

## 4. Honest Boundary & Disclosure Verification

Every single deliverable preserves all mandatory scientific-honesty boundaries:
- **Retrospective `historical_reanalysis`**: Explicitly stated in `Technical-Report-V3.md`, `EXECUTIVE_SUMMARY.md`, `cv_project_bullets.md`, `demo_video_script_v3.md`, `portfolio_case_study_v3.md`, `masters_interview_defense_qa.md`, and `README.md`.
- **Same-Objective (`74.33%–77.21%`) vs. Cross-Objective (`92.10%–95.67%`) Separation**: Strictly separated everywhere; never conflated as accounting recovery or worst-case theoretical competitive ratio.
- **Preserved Negative Findings**: Legacy `4,272`-order and `8,307`-prefix leaks; `0.00%` V2.5 mean-forecast attribution; rolling point-forecast stress worsening; `0/15` blank-sailing heuristic wins; rolling CDF negative under surges (`-$0.27/d`) and combined shocks (`-$64.93/d`); V3.3 known-set regression label & missing local `BGE-M3`/`multilingual-e5`; V3.5 CP-SAT 25-item `TIME_LIMIT` (`5/6`); V3.6 Colima absent / Docker static-only (`image_build` and `container_probe` `not run`) & mocked timeout; and **`0` practitioner field interviews collected to date**.
