# ChainCopilot | Adaptive Freight Decision Intelligence Under Uncertainty (V3.1–V3.6)

An end-to-end **predictive, prescriptive, online-stochastic, and human-in-the-loop** freight forwarding decision intelligence platform integrating calibrated XGBoost delay risk + Actionable TreeSHAP, causal streaming arrival generation (V3.1), five validation-locked online capacity-allocation controllers (V3.2), offline multilingual logistics RAG with deterministic approval gating (V3.3), a five-locale minimal light-first **Control Tower UI** (V3.4), five-algorithm nine-constraint 3D bin packing (V3.5), and tamper-evident SHA-256 / PSI reliability engineering (V3.6).

> **Epistemic & Scope Notice (`historical_reanalysis`).** All freight delay, forecasting, $\text{CVaR}_{0.95}$, and online allocation experiments are retrospective **historical reanalyses** of the public Kaggle DataCo Supply Chain Dataset (2015–2018; `147` locked test days, `9,766` orders) paired with explicitly labeled illustrative Tianjin–Europe (`CNTSN → NLRTM/DEHAM`) sample tariffs, capacities, approval thresholds, and synthetic disruption parameters. Three-dimensional container packing benchmarks use self-generated Bischoff–Ratcliff-style synthetic planning instances and are not certified by commercial stowage software. This is an independent research and portfolio system: **no proprietary employer records, live carrier credentials, automated booking execution, or realized enterprise savings are represented**. Negative findings, static-only Docker checks (Colima unavailable locally), and uncollected field interviews (**`0` practitioner interviews collected to date**) are disclosed transparently.

---

## Research Report, Executive Summary & Portfolio Navigation

| Document | Scope & Highlights |
|---|---|
| **[12-Section Technical Report](docs/Technical-Report-V3.md)** | Full academic paper (*Adaptive Freight Decision Intelligence Under Uncertainty: From Predictive Analytics to Online Stochastic Optimization*) covering V3.0–V3.6 across 12 sections (`Abstract` → `Conclusion & References`). |
| **[1-Page Executive Summary](docs/EXECUTIVE_SUMMARY.md)** | Concise one-page English brief (~550 words) linking ChainCopilot & GridPulse, headline V3.1–V3.6 audited numbers, and honest boundaries—ready for graduate admissions or professor outreach. |
| **[V3.7 Fact-Check & Provenance Ledger](docs/audit/v37_report_factcheck.md)** | Programmatic audit of all 6 final portfolio/report documents verifying `0` dead relative links, `0` local absolute paths, `0` brand/client leaks, `0` Mermaid syntax errors, and `0` numeric drift. |
| **[CV / Resume Project Bullets](docs/portfolio/cv_project_bullets.md)** | Audited English CV snippets in 3 tiers: 1-line summary, 3-bullet ATS resume, and 5-bullet research CV. |
| **[Portfolio Case Study](docs/portfolio/portfolio_case_study_v3.md)** | Narrative case study connecting ChainCopilot (V3.1–V3.6) and GridPulse sequential decision-making under uncertainty (EN + 中文摘要). |
| **[3-Minute Demo Video Script](docs/portfolio/demo_video_script_v3.md)** | Second-by-second English walkthrough of the light-first Control Tower, Online Decision Lab, 7-element Copilot approval gate, 3D packing, and reliability telemetry. |
| **[Master's & NUS AIS Interview Defense Q&A](docs/portfolio/masters_interview_defense_qa.md)** | 23 bilingual deep-probe Q&As defending same-objective vs. cross-objective recovery, V3.1 surge prefix leakage, V3.3 zero-exemption RAG, V3.5 contact-DAG load propagation, V3.6 integrity, and `0` field interviews. |
| **Core Iteration Audits & Archive** | [V3.1 Causal Surge Fix](docs/audit/v31_causal_surge_fix.md) · [V3.2 Online Study](docs/audit/v32_online_allocation_study.md) · [V3.2 Paper](docs/research/online_freight_capacity_allocation_v32.md) · [V3.3 Multilingual RAG](docs/audit/v33_multilingual_rag_report.md) · [V3.4 Light UI Closeout](docs/audit/v34_ui_codex_closeout.md) · [V3.0 Fact-Check](docs/audit/v30_report_factcheck.md) · [Changelog](CHANGELOG.md) |

---

## Minimal Light-First Control Tower Workbench (V3.4 `APPROVED`)

ChainCopilot V3.4 upgrades the six-page React 19 + TypeScript workbench to a **minimal light-first Control Tower** (`Light / Dark / System` theme switcher; `16px` root / `20/14/12px` type scale; `en`, `zh-CN`, `zh-TW`, `ja`, `es` localization; WCAG contrast `7.23:1` on `#F9FAFB` and `6.87:1` on `#F3F4F6`; `64` responsive viewport checks across `320px–1440px` with **`0px` horizontal overflow** and `0` console errors; `8/8` desktop views scored **`9/10`** in independent blind review):

| # | View | Capabilities & Verified Highlights | Light-First Capture (`1440×900`) |
|---:|---|---|---|
| **1** | **Executive Overview** | Explicit global metrics vs. uploaded CSV queue (`174 × $12 = $2,088` estimated demand vs. `$250` cap), **3 one-click disruption scenarios** (`Capacity Shortage`, `Demand Surge`, `Sailing Cancellation`) with 5-part human-approval packets, and 10-step export workflow. | [v34-light-01-overview.png](docs/audit/v34-light-01-overview.png) |
| **2** | **Shipment Operations** | Read-only **Carrier Slot Radar** (`OCEAN-ALPHA`–`OCEAN-DELTA`, zero auto-booking, 30m cooldown, `22:00–08:00` quiet hours, `[3,5,7,10]`m 429 backoff) + **LCL 3D Consolidation Studio** (`72/28` split, 3D cutaway + orthographic slices, CoG target, CTU Annex 7 dunnage, LCL-vs.-FCL breakevens `13.85 / 24.91 / 27.12 W/M`). | [v34-light-02-operations-radar.png](docs/audit/v34-light-02-operations-radar.png) · [v34-light-02b-operations-lcl.png](docs/audit/v34-light-02b-operations-lcl.png) |
| **3** | **Risk Intelligence** | Isotonic-calibrated XGBoost (`ECE 0.0228 → 0.0161`, `AUC 0.7729`), batch CSV upload (`≤ 2 MB`), grouped **Actionable vs. Contextual TreeSHAP** with associational caveats, and calibration / IPW-AIPW diagnostics. | [v34-light-03-risk.png](docs/audit/v34-light-03-risk.png) |
| **4** | **Decision Optimizer** | OR-Tools CP-SAT multi-order batch rerouting across 4 constraint families (`16.51 ms` p50), shift-level Dispatch replay, CSV/Markdown export, and human sign-off boundary. | [v34-light-04-optimizer.png](docs/audit/v34-light-04-optimizer.png) |
| **5** | **Simulation Lab & Online Decision Lab** | Strictly isolated 147-day $\text{CVaR}_{0.95}$ matrix (non-fallback HTTP `503`), Two-Stage Exact-PMF / MC-SAA, and the **V3.2 Online Decision Lab** intraday timeline comparing 5 causal online controllers (`74.33%–77.21%` same-objective accounting recovery, unclipped selectors across `50/50` checks). | [v34-light-05-simulation.png](docs/audit/v34-light-05-simulation.png) · [v34-light-05b-online-decision-lab.png](docs/audit/v34-light-05b-online-decision-lab.png) |
| **6** | **AI Copilot** | 100% offline multilingual RAG (`16` bilingual SOPs, `49` sections; `en/zh-CN/zh-TW/ja/es`), 7-element structured decision card with sticky, keyboard-focusable `role="alert"` **Supervisor Approval** banner (`y = 290–360px` during scroll), and deterministic pre/post-LLM safety gates. | [v34-light-06-copilot.png](docs/audit/v34-light-06-copilot.png) |

---

## V3.1–V3.6 Full-Stack Empirical Matrix & Honest Negative Findings

All numbers below trace verbatim to frozen and blind-reviewed (`APPROVED`) audit artifacts (`Train 796d / 45,467` · `Validation 172d / 9,817` · `Test 147d / 9,766` orders, 7-day label maturity gap, `0` overlap):

| Release & Audit | Headline Verified Findings | Preserved Negative Findings / Explicit Boundaries |
|---|---|---|
| **V3.0 Foundation** ([Isolation](docs/audit/cvar_isolation_95a77d0.md) · [Forecast](docs/audit/forecast_ablation_05782e8.md) · [Tail](docs/audit/tail_cvar_05782e8.md)) | Fixed 4,272-order legacy test leak; `D+_cap` proves **`100.00%`** of `E - D` batch savings (`-$100,896.23` nominal) comes from paid standby (`0.00%` mean forecast); HiGHS `mip_rel_gap = 0.0` fixes **`8/45`** suboptimal solves; `ub = 100` turns surge margin positive (`+0.51%` to `+1.00%`). | Rolling point forecasters cut MAE (`6.479 → 5.548`) yet worsen surge costs (`+$64.56` to `+$90.91/d`); primary standby beats static heuristic in **`0/15`** `sailing_cancellation` configs; `Same Day` AUC collapses `0.9918 → 0.4885` at constant hour. |
| **V3.1 Temporal Consistency** ([v31_causal_surge_fix.md](docs/audit/v31_causal_surge_fix.md)) | Deterministic streaming quota cuts surge prefix mismatches **`8,307 → 0`** across `9,619` cuts (`16,528` surge orders); passes `17,600` prefix replays (5 shocks × 7 temporal checks); 13-field SHA-256 experiment registry; NHPP vs. NB 1,000-day simulation. | Historical reanalysis only; NHPP/NB parameters are illustrative (`simulated_assumption`), not fitted to proprietary carrier logs. |
| **V3.2 Online Allocation** ([v32_online_allocation_study.md](docs/audit/v32_online_allocation_study.md) · [Joint Review](docs/audit/v32_codex_blind_review_and_joint_ablation.md)) | 5 validation-locked causal controllers achieve **`74.33%–77.21%` same-objective accounting recovery** vs. exact Accounting Oracle (`$18,711.46/d`, `147/147` OPTIMAL), saving **`$2,178.80–$2,263.28/d`** (`-10.07%` to `-10.46%` vs. Myopic `$21,642.66/d`; 7d block 95% CI `< -$881/d`; `0.014–3.340 ms` p50). 3-way nominal attribution: pacing **`+$2,169.91`**, LP shadow price **`+$338.55`**, rolling CDF **`+$93.37/d`**. | Cross-objective CP-SAT ratio (`92.10%–95.67%`) strictly separated (`dynamic_budget_pacing` undercuts CP-SAT cash on `88/147` days); CP-SAT `135 OPTIMAL / 12 FEASIBLE`; HiGHS default `11` non-zero gap days (strict diff `<= 1.128e-09 USD`); rolling CDF turns negative in surge (`-$0.27/d`) and combined shocks (`-$64.93/d`, where MPC wins at `$41,155.72/d`). |
| **V3.3 Multilingual RAG** ([v33_multilingual_rag_report.md](docs/audit/v33_multilingual_rag_report.md) · [Blind Review](docs/audit/v33_codex_blind_review.md)) | `16` bilingual SOPs (`49` sections), CJK n-gram + EN stem BM25, `26`-concept glossary, hybrid RRF, reranker & deterministic gates lift ZH Recall@3 **`13.33% → 96.9%`** (156 held-out test; `100.0%` on V3.0 50-query set), `100.0%` abstention, `0.0%` ZH false abstain, `100.0%` pair-valid citations (`655/655`), honest zero-exemption approval **`F1 = 93.8%` (`TP=38, FP=5, FN=0`)**. | `multilingual-e5` & `BGE-M3` unavailable locally and omitted; 156-query test labeled a **known-set regression benchmark** sharing 18 topics with `dev`; per-citation SOP/chunk precision `50.8% / 24.6%` at `top_k = 5`. |
| **V3.4 Light-First UI** ([v34_ui_codex_closeout.md](docs/audit/v34_ui_codex_closeout.md) · [Blind Review](docs/audit/v34_ui_codex_blind_review.md)) | Five-locale (`en/zh-CN/zh-TW/ja/es`) light-first Control Tower; `64` viewport checks `0px` overflow; `50/50` unclipped strategy selectors; sticky Copilot approval bar (`y = 290–360px`); `8/8` views `9/10`; Vite entry `113.68 kB` (`45.04 kB` gz), `vendor-recharts` `315.88 kB` (`0` warnings). | Dataset place names, solver codes, and raw SOP excerpts remain in source language; no dark-mode screenshot set archived separately. |
| **V3.5 3D Bin Packing** (`docs/audit/v35_bin_packing_study.md` · `v35_codex_blind_review.md`) | Five solvers (`FFD/BFD/EP/GA/CP-SAT`) × 11 synthetic scenarios × 9 physical constraints (`rotation`, `fragile`, `weight`, `support`, `cog`, `door`, `lifo`, `clearance`, `access`); **`48/48`** feasible plans witness-verified (`0` violations); blind-review offset 3-layer load bug closed (`176 → 160 mm³`) via contact-DAG deduplication; `56/56` tests passing. | CP-SAT certifies `3` small cases optimal (`weak-8/10/12`), returns `FEASIBLE` on `strict` (`33.59%`, `56.59%` gap), and hits **`TIME_LIMIT` on `5/6` 25-item probes** (GA `51.17%` vs. CP-SAT `48.78%` on 4 common cases); static planning model omits vehicle dynamics & lashing. |
| **V3.6 Reliability & Drift** (`docs/audit/v36_engineering_reliability_audit.md` · `v36_codex_blind_review.md`) | **`37/37`** offline `TestClient` API benchmarks HTTP `200` (`0` Python socket calls across 4 intercepted APIs); **`31`** pinned OpenAPI response-schema digests; SHA-256 `.joblib.sha256` & env pins (`RISK_MODEL_SHA256`, `TFIDF_MODEL_SHA256`) block corrupt models (`503`); PSI drift check (`0.0` ok vs. `10.3616` critical); no-CSV CI `346 passed / 34 skipped / 0 failed` (`43/43` V3.6 tests). | Colima socket `missing` locally: `docker compose config -q` & entrypoint `bash -n` `passed`, **`image_build` and `container_probe` `not run`**; Compose `/api/health` checks HTTP liveness only; CP-SAT timeout mocked; network guard scoped to Python `TestClient`. |

---

## System Architecture (V3.1–V3.6)

```mermaid
flowchart TB
    subgraph L1["1. Data, SOP & Integrity Layer"]
        RAW["Public DataCo CSV / CI Synthetic Fallback"] --> PREP["Leakage Blacklist + 7d Gap + V3.1 Causal Stream"]
        SOP["16 Bilingual SOPs (49 Sections) + Glossary"]
        SHA["SHA-256 Registry (.joblib.sha256 / Env Pin)"]
        PREP --> DB["SQLite Operational Store"]
    end
    subgraph L2["2. Predictive & Drift Monitoring"]
        ML["Isotonic XGBoost + Actionable TreeSHAP + IPW/AIPW"]
        DRIFT["V3.6 Drift Monitor (PSI / Moments / Missing / Range)"]
        PREP --> ML
        ML --> SHA
        PREP --> DRIFT
    end
    subgraph L3["3. Prescriptive & Physical Solvers"]
        CVAR["HiGHS CVaR95 (gap=0.0) + CP-SAT + Exact-PMF"]
        ONLINE["V3.2 Online Controllers (Pacing / EMSR-b / Dual / MPC / Hybrid)"]
        PACK["V3.5 3D Bin Packing (FFD / BFD / EP / GA / CP-SAT, 9 Rules)"]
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

---

## Local Development Demo

Use Python `3.11` and the committed `uv.lock` / `frontend/package-lock.json`. Start backend and frontend in separate terminals from the repository root (`scripts/audit-env.sh` enforces offline mode and isolated artifacts):

```bash
source .venv/bin/activate
source scripts/audit-env.sh
uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --strictPort
```

Open the local development dashboard at `http://localhost:5173` (health probe at `http://localhost:8000/api/health`, OpenAPI docs at `http://localhost:8000/docs`) — **local development server only, not a hosted public deployment**.

---

## Reproducible Experiment & Verification Commands

Place an authorized copy of `DataCoSupplyChainDataset.csv` at `data/raw/DataCoSupplyChainDataset.csv` (matching the SHA-256 recorded in [risk.json](docs/audit/risk.json)) for full historical reanalysis, or omit it to exercise the deterministic CI synthetic fallback:

```bash
# 1. Environment setup (zero new dependencies)
uv sync --frozen --python 3.11
(cd frontend && npm ci)
source .venv/bin/activate

# 2. Isolated disposable artifact rebuild (never overwrites frozen docs/audit/)
export AUDIT_ROOT="$PWD/.audit/run-$(date +%Y%m%d-%H%M%S)"
mkdir -p .audit
bash scripts/rebuild-audit.sh
source scripts/audit-env.sh

# 3. Core research audits (V3.1–V3.6)
python -m eval.temporal_audit --out "$AUDIT_ROOT/v31_temporal_audit.json"
python scripts/run_v32_online_allocation_study.py
python -m eval.v33_multilingual_rag_eval
python eval/v35_bin_packing_benchmark.py              # available after v35/v36 integration
python -m eval.v36_reliability_benchmark              # available after v36 integration

# 4. Quality & build gates
pytest -q
ruff check src eval tests
(cd frontend && npx tsc --noEmit && npm run build)
```

---

## Explicit Limitations & Pending Offline Items

1. **Retrospective Public Data (`historical_reanalysis`)**: All 147 test days come from public 2015–2018 DataCo paired with illustrative synthetic Tianjin–Europe tariffs, budgets, and disruption multipliers; human coordinators must verify live quotes, cut-offs, cargo compatibility, and authorization before any real operational action.
2. **Anonymous Practitioner Validation Pending (`0` Collected)**: The anonymous bilingual 5–10 minute questionnaire and four structured hands-on simulation walkthrough tasks (`docs/industry/`) are finalized and ready for offline field administration (**`0` practitioner interviews collected to date**).
3. **Offline Neural Encoders & Solver Scaling**: `multilingual-e5` / `BGE-M3` weights are not installed locally; V3.5 CP-SAT times out on `5/6` 25-item probes under a 1-second limit; and primary-carrier standby buffers structurally lose to static heuristics on blank sailings (`0/15`).
4. **Static-Only Container Checks**: Local Colima was inactive during V3.6 auditing (`docker compose config -q` and entrypoint `bash -n` passed; `image_build` and `container_probe` were not run). See [docs/aws-deployment.md](docs/aws-deployment.md) for deployment architecture notes.
