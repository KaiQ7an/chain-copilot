# ChainCopilot V3.0.0 | Maritime Precision Freight Decision Intelligence

An end-to-end **predictive, prescriptive, and human-in-the-loop** freight forwarding decision-support platform combining calibrated shipment delay risk modeling, actionable TreeSHAP explainability, OR-Tools CP-SAT multi-order optimization, strictly isolated Rockafellar–Uryasev $\text{CVaR}_{0.95}$ contingency capacity planning, read-only **Carrier Slot Radar**, **LCL 3D Consolidation Studio**, and a grounded Hybrid RAG **AI Copilot**.

> **Epistemic & Scope Notice.** All quantitative experiments are retrospective historical reanalyses of the public Kaggle DataCo Supply Chain Dataset (2015–2018) paired with explicitly labeled illustrative Tianjin–Europe sample freight rates, capacities, approval thresholds, and synthetic disruption parameters. This is an independent research and portfolio system: **no proprietary employer records, live carrier credentials, automated booking execution, or realized enterprise savings are represented**. Negative empirical findings are preserved in full alongside positive results. An anonymous bilingual ocean-freight practitioner validation questionnaire is finalized under `docs/industry/` and ready for offline collection (**0 practitioner interviews collected to date**).

---

## Research Report, Release Notes & Portfolio Navigation

| Document | Scope & Highlights |
|---|---|
| **[Technical Report V3.0.0](docs/Technical-Report-V3.md)** | 11-section applied research paper (*Abstract → References*): leakage discovery & temporal isolation, calibrated ML/SHAP/IPW, clean `A–G` + `D+_cap` ablations, causal rolling forecasts, HiGHS `mip_rel_gap=0.0` & tail cancellation priors, intraday online degradation, and V3.0.0 systems architecture. |
| **[Fact-Check & Provenance Ledger](docs/audit/v30_report_factcheck.md)** | **112 / 112** baseline numerical claims + **8 / 8** V3.0.0 post-hardening integration metrics traced verbatim to frozen JSON and Markdown audits (`0` mismatches). |
| **[V3.0.0 Release Notes](docs/RELEASE_NOTES_V3.0.0.md)** | Executive summary of V2.4/V2.5 → V3.0.0 upgrades, verified performance/test gates, preserved negative results, and pending offline items. |
| **[Changelog](CHANGELOG.md)** | Complete chronological release history (`v3.0.0`, `v2.5.0`, `v2.4.0`). |
| **[Portfolio Case Study](docs/portfolio/portfolio_case_study_v3.md)** | Recruiter- and admissions-ready narrative bridging freight disruption strategy, experimental evidence, and systems engineering (EN + 中文摘要). |
| **[2:40 Demo Video Script](docs/portfolio/demo_video_script_v3.md)** | Timecoded walkthrough aligned to the six-page V3.0.0 Maritime Precision workbench and 3 one-click demo scenarios. |
| **[Master's Interview Defense Q&A](docs/portfolio/masters_interview_defense_qa.md)** | 22 bilingual technical defense Q&As covering Applied AI, Data Science, Operations Research, Business Analytics, and V3.0.0 systems verification. |
| **Historical Reference Archive** | [V2.4/V2.5 Technical Report](docs/Technical-Report.md) · [V2.5.0 Release Notes](docs/releases/v2.5.0.md) · [Verification Guide](docs/Verification.md) · [System Architecture Spec](docs/architecture/system_architecture.md) |

---

## Six-Page Maritime Precision Workbench (V3.0.0)

ChainCopilot V3.0.0 organizes all operational tools and research audits into **six lazy-loaded pages** under a unified **Maritime Precision Instrument** design system (Round 7 UI sign-off **`APPROVED`** across `320px`, `390px`, `1366px`, and `1440px`; `0` console errors; `0` HTTP errors):

| # | Page | Core Capabilities & Verified V3.0.0 Highlights | Final Desktop Capture |
|---:|---|---|---|
| **1** | **Executive Overview** | Operational risk KPIs + model/RAG telemetry, **3 one-click disruption demo scenarios** (`Capacity Shortage`, `Demand Surge`, `Sailing Cancellation`) with structured 5-part human-approval packets, deep links to Radar / Simulation Lab, and the **10-step export forwarding workflow** (including the LCL customs manifest gate). | [v3-final-01-overview.png](docs/audit/v3-final-01-overview.png) |
| **2** | **Shipment Operations** | Sub-tabbed operational workbench uniting **Carrier Capacity & Slot Radar** (read-only monitoring over synthetic carriers `OCEAN-ALPHA`–`OCEAN-DELTA`, zero auto-booking, 30m cooldown, `22:00–08:00` quiet hours, `[3, 5, 7, 10]`m 429 backoff, multi-factor alternate ranking) and **LCL 3D Consolidation Studio** (**72/28** desktop canvas-and-inspector split at `829.44 / 322.56 px`, 3D isometric cutaway + 2D orthographic slices, Center-of-Gravity target, CTU Code Annex 7 §2.3.8 dunnage, LCL-vs.-FCL breakevens `13.85 / 24.91 / 27.12 W/M`, verified `320–1920px` responsive). | [v3-final-02-operations-radar.png](docs/audit/v3-final-02-operations-radar.png) · [v3-final-02b-operations-lcl.png](docs/audit/v3-final-02b-operations-lcl.png) |
| **3** | **Risk Intelligence** | Isotonic-calibrated XGBoost delay triage (`ECE 0.0228 → 0.0161`, `AUC 0.7729`), batch CSV upload (`≤ 2 MB`) & template download, grouped **Actionable vs. Contextual TreeSHAP** with associational caveats, and expandable calibration / IPW-AIPW / 50-query RAG methodology benchmarks. | [v3-final-03-risk.png](docs/audit/v3-final-03-risk.png) |
| **4** | **Decision Optimizer** | Multi-order OR-Tools CP-SAT batch rerouting across 4 constraint families (budget, tier capacity, cut-off hour, per-market upgrade cap), daily historical replay, greedy comparison, shift-level **Dispatch** wave replay, CSV/Markdown proposal export, and explicit human approval boundary. | [v3-final-04-optimizer.png](docs/audit/v3-final-04-optimizer.png) |
| **5** | **Simulation Lab** | Defaults to strictly **Isolated 147-Day $\text{CVaR}_{0.95}$ & 6-Action Remediation** (`/api/cvar-isolation/summary?source=frozen`, zero silent fallback to legacy simulation, HTTP `503` on missing artifacts), explicit legacy toggle, independent 37-day custom stress explorer, **Two-Stage Exact-PMF / MC-SAA Pareto**, and **Credibility & Drift Validation**. | [v3-final-05-simulation.png](docs/audit/v3-final-05-simulation.png) |
| **6** | **AI Copilot** | Deterministic-first multilingual exception Copilot (`en`, `zh-CN`, `zh-TW`, `ja`, `es`) anchored to live order context, Hybrid RAG (`BM25 + Chroma` RRF) with fixed *a priori* raw-score abstention gate, SOP citations before execution trace, and automatic offline fallback. | [v3-final-06-copilot.png](docs/audit/v3-final-06-copilot.png) |

---

## Core Quantitative Evidence & Honest Negative Findings

All numbers below match the frozen JSON artifacts in `docs/audit/` and the [112+8 Metric Fact-Check Ledger](docs/audit/v30_report_factcheck.md) verbatim. Removing a self-discovered **4,272-order test-set contamination leak** in legacy Stage-1 booking partitioned DataCo's 65,752 unique orders into zero-overlap **Train** (`796` days / `45,467` orders, 7-day label maturity gap), **Validation** (`172` days / `9,817` orders), and **Test** (`147` days / `9,766` orders) splits (`0` date overlap, `0` order-ID overlap).

| Audit Study | Key Verified Finding (147-Day Locked Test / Separate ML Test) | Preserved Negative Finding / Boundary |
|---|---|---|
| **[Isolated CVaR95](docs/audit/cvar_isolation_95a77d0.md)** | Nominal locked policy (`standby = 24`, `$192/d`): `$19,279.31/d` mean, `$67,741.43/d` $\text{CVaR}_{0.95}$, `98.20%` fulfillment, `8.67%` margin (`slot_reduction` lifts fulfillment `43.07% → 95.44%`, margin `-15.89% → +2.46%`). | All three risk weights `α ∈ {0, 0.50, 0.85}` book identical `standby = 24` (validation selects `α = 0`). Locked policy **loses to static heuristic under `sailing_cancellation`** (`$20,901.41` vs `$20,834.57/d`, $\text{CVaR}_{0.95}$ `$78,403.97` vs `$77,834.01/d`) and stays **loss-making in `demand_surge`** (`-0.23%` margin vs legacy leaked `+0.25%`). |
| **[Policy Ablation A–G](docs/audit/policy_ablation_95a77d0.md)** & **[Replay](docs/audit/replay_ablation_95a77d0.json)** | `5,145` policy-days & `105` paired comparisons verified byte-for-byte reproducible (`non_timing_exact_match = true`). Daily CP-SAT `D` (`$19,963.29/d`) improves over rules `B` (`$20,331.50/d`) and greedy `C` (`$21,141.10/d`). | `E = F = G` produce identical outcomes (`$19,276.92/d` nominal; `F - E = $0.00`, `G - F = $0.00`). Marginal greedy `C` is **worse than arrival-order rule `B` in 4/5 scenarios** (`+$809.60/d` nominal). |
| **[Forecast & Online Ablation](docs/audit/forecast_ablation_05782e8.md)** | Inserting forecast-free `D+_cap` (`standby = 24`) proves **100.00%** of `E - D` savings (`-$100,896.23` nominal; `-$231,650.58` surge; `-$242,983.35` slot reduction) comes from paid capacity and **0.00%** from V2.5's 63-day mean forecast. | Strictly causal rolling forecasters (`seasonal_ewma`, `lag_ridge`, `lag_poisson`) cut exception MAE (`6.479 → 5.548–6.145`) but **worsen surge & slot-reduction costs** (`+$31.36` to `+$109.53/d`) due to asymmetric shortage penalties. Removing same-day batch lookahead degrades policy `E` by **`+$2,365.73/d`** (`-12.30 pp` fulfillment, `+244` P1 VIP unresolved) under `online_sequential` arrivals. |
| **[Risk-Weight Diagnostic](docs/audit/cvar_weight_diagnostic_95a77d0.md)** & **[Tail Cancellation Prior](docs/audit/tail_cvar_05782e8.md)** | Marginal slot `23 → 24` saves `$63.38/d` mean (`7.92×` `$8` fee) and `$523.97/d` $\text{CVaR}_{0.95}$ (`65.5×`). Enforcing HiGHS `mip_rel_gap = 0.0` eliminates **`8/45` suboptimal defaults** at `+1.45 ms` overhead. Relaxing `ub = 100` turns `demand_surge` margin **positive (`+0.51%` to `+1.00%`)**. | At `ub = 100`, surge protection raises nominal quiet-day cost (`+$133.81/d` for `standby = 42` vs `24`). Even with training Bernoulli cancellation priors ($p_{\text{cancel}} \in [0, 0.15]$) separating `12/15` Stage-1 regimes, **`0/15` configurations beat the static heuristic in `sailing_cancellation`**. |
| **[Six-Factor Sensitivity](docs/audit/sensitivity_95a77d0.md)** | `18` factor-level settings × `5` scenarios (`170` HiGHS evaluations) bracket exact policy-vs.-heuristic sign reversals (budget, capacity, temporary procurement, scoring bias). | Halving daily recourse budget `$1,200 → $600` reverses `demand_surge` advantage into a loss (`-$717.84 → +$299.01/d` mean; `-$2,181.39 → +$2,617.97/d` $\text{CVaR}_{0.95}$). |
| **[Wave Validation & Exact-PMF](docs/audit/validation.json)** | Exact-PMF matches MC-SAA within `0.50¢` across `1,084` instances in `1.39 ms/wave` with zero sampling variance (`0/30` seeds put Static P90 on the online Pareto frontier). | Validation-selected Exact-PMF (`λ = $2,500`) completes `133/147` days but costs **`+$1,954.78`** more than Static P90 on `129` common days (95% CI `[+$878.25, +$2,857.24]`). Exploratory `λ = $600` (`-$199.76`) has a 95% CI spanning zero (`[-$1,155.99, +$342.33]`). |
| **[Predictive Risk & Hybrid RAG](docs/audit/risk.json)** & **[RAG Eval](docs/audit/rag_eval_report.json)** | Isotonic XGBoost achieves `AUC 0.7729`, `Brier 0.1827`, `ECE 0.0161` (`N = 9,863`). Hybrid RRF RAG achieves **`100%` Recall@3** (`0.975` MRR) on English paraphrased SOP queries. | Within-tier `Same Day` AUC drops `0.9918 → 0.4885` under constant `order_hour`; `1,650/2,855` late cancellations carry `0` label; `8,479` test orders have unseen categories; offline English ONNX Chinese RAG Recall@3 is **`13.33%`**. |

---

## V2.8 → V3.0.0 Engineering Hardening & Verification Gates

Full integration and post-hardening verification details are documented in [v27_v28_fullstack_integration.md](docs/audit/v27_v28_fullstack_integration.md), [v28_benchmark_after_hardening.json](docs/audit/v28_benchmark_after_hardening.json), [ui_signoff_codex.md](docs/audit/ui_signoff_codex.md), and [v3-lcl-responsive/README.md](docs/audit/v3-lcl-responsive/README.md):

- **OpenAPI 3.1 & P0/P1 Backend Hardening**: **26 REST paths** grouped under **7 semantic tags** (`Health & Telemetry`, `Orders & Risk Intelligence`, `Batch & Shift Optimization`, `Stochastic & CVaR Audit`, `AI Copilot`, `LCL Consolidation`, `Freight Operations & Slot Radar`), typed response models, structured HTTP `503` missing-artifact guards (eliminating uncaught HTTP `500` on `/api/remediation/{day}` and `/api/copilot/chat`), `X-Request-ID` correlation middleware, structured Python `logging`, Nginx `client_max_body_size 10m` / `proxy_read_timeout 120s`, `.dockerignore`, and `uv run --no-sync`.
- **Fingerprint-Keyed `lock_policy` Cache Speedup** (strictly excluding `test.csv` from cache keys to preserve temporal isolation):
  - `GET /api/cvar-stress/simulate?mode=isolated` (22d synthetic parity): **`1,160.40 ms → 108.54 ms`** p50 (**`-90.6%`**, **`10.7×` faster**, `9.21 req/s`).
  - Real DataCo 37-day `simulate_isolated_stress`: `3,196.4 ms` cold → **`595.2 ms`** warm (**`-81.4%`**, **`5.4×` faster**).
  - Core solver kernels: OR-Tools CP-SAT `N = 30` `1.71 ms` solver (`6.17 ms` wall), `N = 100` `11.17 ms` wall; HiGHS `S = 64, α = 0.50` MILP `10.05 ms` p50.
- **Automated Quality & Build Gates**:
  - **Backend Regression**: **`200 passed, 0 skipped, 0 failed`** (`pytest -q` under public DataCo env) · `ruff check src eval tests` (`0` errors).
  - **Frontend Production Build**: `tsc --noEmit` (`0` errors) · `npm run build` (`2,223` modules, **`0` chunk warnings**, entry `49.76 kB` / `18.50 kB` gz, largest chunk `vendor-recharts` **`305.05 kB`**, down `-67.4%` from `935.44 kB`).
  - **Docker Compose Lint**: `docker compose config --quiet` (exit `0`).
  - **Browser & Responsive Sign-Off**: Round 7 **`APPROVED`** across all 6 pages, 3 demo scenarios, 13 live API classes (`0` console/HTTP errors), plus `30/30` narrow-screen LCL checks and a `201`-width sweep (`320–1920px`, min SVG label `12.80px`).

---

## System Architecture

```mermaid
flowchart TB
    subgraph L1["1. Data & SOP Feeds"]
        D_RAW["Public DataCo CSV / Synthetic CI Fallback"] --> D_PREP["Leakage Blacklist + 70/15/15 Split + 7d Maturity Gap"]
        D_SOP["Illustrative SOP Corpus (6 SOPs, 18 Sections)"]
        D_PREP --> D_DB["SQLite Operational Store"]
    end
    subgraph L2["2. Predictive & Causal Layer"]
        ML["Isotonic-Calibrated XGBoost + Actionable TreeSHAP"]
        IPW["IPW / AIPW Confounding Audit"]
        FC["Causal Rolling Forecasters (EWMA / Ridge / Poisson)"]
        D_PREP --> ML
        D_PREP --> IPW
        D_PREP --> FC
    end
    subgraph L3["3. Prescriptive Solvers"]
        CPSAT["OR-Tools CP-SAT (Batch Rerouting & 6-Action Remediation)"]
        SAA["Exact-PMF & MC-SAA Multi-Wave Dispatch"]
        CVAR["HiGHS Rockafellar-Uryasev CVaR95 MILP (mip_rel_gap=0.0)"]
        ML --> CPSAT
        FC --> CVAR
        D_PREP --> SAA
    end
    subgraph L4["4. Freight Domain & Grounded Copilot"]
        RADAR["Carrier Slot Radar (Read-Only, Synthetic Codes)"]
        LCL["LCL 3D Consolidation Studio (Extreme-Point + CTU)"]
        COP["Hybrid RAG (BM25 + Chroma RRF) + Offline Fallback Copilot"]
        D_SOP --> COP
        CPSAT --> COP
        CVAR --> COP
    end
    subgraph L5["5. Serving & Six-Page Governance UI"]
        API["FastAPI OpenAPI 3.1 (26 Paths, 7 Tags, Non-Fallback 503)"]
        UI["React 19 + Vite Six-Page Maritime Precision SPA"]
        RADAR --> API
        LCL --> API
        COP --> API
        API <--> UI
    end
```

---

## Local Development Demo

Use Python `3.11` and the committed `uv.lock` / `frontend/package-lock.json`. From a prepared checkout, start the backend and frontend in separate terminals at the repository root. Sourcing `scripts/audit-env.sh` selects isolated artifacts and enforces offline mode even when an API key is present locally.

```bash
source .venv/bin/activate
source scripts/audit-env.sh
uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --strictPort
```

Open the local development dashboard at `http://localhost:5173` and verify offline health at `http://localhost:8000/api/health` (and Swagger UI at `http://localhost:8000/docs`) — **local development server only, not a hosted public deployment**. Stop each process with `Ctrl+C`.

> **Quick Walkthrough on the Six-Page Workbench**
> 1. **Executive Overview**: Click through **Capacity Shortage**, **Demand Surge**, and **Sailing Cancellation** to inspect each 5-part decision packet and follow its jump link into **Carrier Slot Radar** or **Simulation Lab**.
> 2. **Shipment Operations**: Inspect the read-only **Carrier Slot Radar** release feed and switch to **LCL 3D Consolidation Studio** (`72/28` split) to rotate/filter layers (`All` / `Floor` / `Upper`), inspect `SYN-MCH-04#001`, check the CoG target, and compare LCL vs. `20GP`/`40GP`/`40HQ` FCL economics.
> 3. **Risk Intelligence & Decision Optimizer**: Inspect calibrated risk vs. Actionable/Contextual SHAP, replay `2017-09-11` (`ORD-67443` vs `ORD-67409`, [worked example](docs/audit/example.json)) or `2017-09-26` (capacity infeasibility), and compare Wave vs. Reserve CP-SAT in **Shift Planning**.
> 4. **Simulation Lab & AI Copilot**: Inspect the default frozen 147-day isolated CVaR95 matrix (`/api/cvar-isolation/summary?source=frozen`), verify explicit negative findings without legacy fallback, run a 37-day custom isolated exploration, and test **AI Copilot** SOP citations and out-of-scope abstention.

---

## Reproduce From Scratch

Place an authorized copy of `DataCoSupplyChainDataset.csv` at `data/raw/DataCoSupplyChainDataset.csv` matching the SHA-256 recorded in [risk.json](docs/audit/risk.json). Strict rebuilds perform zero synthetic fallback; a fresh environment needs a local Chroma `all-MiniLM-L6-v2` cache for fully offline vector retrieval.

```bash
# Initial checkout setup
uv sync --frozen --python 3.11
(cd frontend && npm ci)
source .venv/bin/activate

# Isolated disposable rebuild (never overwrites frozen docs/audit/)
export AUDIT_ROOT="$PWD/.audit/run-$(date +%Y%m%d-%H%M%S)"
mkdir -p .audit
bash scripts/rebuild-audit.sh
source scripts/audit-env.sh

# Verification gates
pytest -q
ruff check src eval tests
(cd frontend && npx tsc --noEmit && npm run build)
```

Keep frozen evidence in `docs/audit/` strictly separate from rebuilt artifacts in `$ARTIFACTS_DIR`. Individual audits can be re-run inside an active isolated environment (`python -m eval.decision_audit`, `python -m eval.stochastic`, `python -m eval.validation`, `python -m eval.remediation`, `python -m eval.cvar_stress`, `python -m eval.benchmark_v28`). Docker Compose local container packaging (`docker-compose.yml`) and [AWS deployment notes](docs/aws-deployment.md) remain separate from the offline research rebuild.

---

## Explicit Limitations & Pending Offline Items

1. **Retrospective Public Data & Illustrative Tariffs**: The 147-day DataCo test cohort has been evaluated iteratively across V2.3–V2.6; all buying/selling rates, standby/spot/air fees, CBM/weight distributions, and approval caps are illustrative synthetic parameters. A human coordinator must verify live quotes, cut-offs, space, cargo compatibility, and approval authority before any operational action.
2. **Anonymous Practitioner Interviews Pending Offline Collection (`0` Collected)**: The bilingual 5–10 minute validation questionnaire and anonymized summary log (`docs/industry/`) are finalized and ready for field administration, with **0 responses collected to date**; no empirical practitioner scores or quotes are fabricated anywhere in this repository.
3. **Offline Cross-Lingual Retrieval**: Under local English-only ONNX `all-MiniLM-L6-v2` embeddings, Chinese SOP queries achieve `13.33%` Recall@3 (vs. `100%` on English paraphrased queries); production multilingual deployment requires multilingual embeddings.
4. **Local Service Persistence & Package Metadata**: Optional reboot/logout auto-start for local launchd services is not configured by default. Package/API metadata strings (`pyproject.toml`, `frontend/package.json`, `src/api/main.py`) remain at `2.4.0` prior to final release-tag alignment so frozen V2.4/V2.5 audit schemas remain untouched; `V3.0.0` designates this integrated full-stack, research, and six-page UI milestone.
