# ChainCopilot V2.8 System Architecture & Engineering Specification

> **Baseline Commit**: `05782e8` (`origin/main`)\
> **Scope**: Documents the production-hardened layered architecture of ChainCopilot (combining implemented `05782e8` modules with the planned V2.8 Freight Domain and Frontend code-splitting integration boundaries), strict temporal isolation and provenance governance, and local Docker Compose deployment topology.

---

## 1. End-to-End Layered System Architecture

ChainCopilot separates **predictive modeling** (calibrated delay probabilities + grouped Actionable vs. Contextual SHAP), **prescriptive optimization** (deterministic CP-SAT, two-stage SAA / Exact-PMF, and Rockafellar-Uryasev CVaR95 MILP), **freight domain modules** (P1 6-action remediation on `05782e8`, with Slot Radar and LCL Consolidation integrating in parallel V2.8 branches), and **grounded human-in-the-loop review** (FastAPI REST + Hybrid RAG + React UI).

```mermaid
flowchart TB
    subgraph L1["1. Data & Synthetic Feeds Layer"]
        D_RAW["DataCo Public CSV (180,519 line items)"]
        D_SYN["Exact-Schema Synthetic Fallback (12,000 orders, seed=42)"]
        D_SOP["Enterprise SOP Corpus (6 Markdown SOPs, 18 sections)"]
        D_PREP["prepare_dataco.py (Leakage Guard + Order Aggregation + 70/15/15 Split)"]
        D_DB["SQLite Operational DB (500 recent orders + shipping_options)"]
        D_RAW --> D_PREP
        D_SYN --> D_PREP
        D_PREP --> D_DB
    end

    subgraph L2["2. Predictive ML & Explainability Layer"]
        ML_TRAIN["src/ml/train.py (LogReg, RF, XGBoost Raw + Isotonic Calibration)"]
        ML_PRED["src/ml/predict.py (CalibratedRiskPredictor + TreeSHAP)"]
        ML_IPW["src/ml/causal_ipw.py (IPW / AIPW Confounding Audit)"]
        ML_TRAIN --> ML_PRED
        D_PREP --> ML_TRAIN
        D_PREP --> ML_IPW
    end

    subgraph L3["3. Prescriptive Optimization & Risk Layer"]
        OPT_BATCH["src/reasoning/optimizer.py (OR-Tools CP-SAT + 4 Constraint Families)"]
        OPT_SAA["src/reasoning/stochastic.py & validation.py (Exact-PMF + 2-Stage SAA)"]
        OPT_CVAR["src/reasoning/cvar_stress.py & cvar_isolation.py (HiGHS CVaR95 MILP, S=64)"]
        OPT_DISP["src/reasoning/dispatch.py (Multi-Shift Wave & Reserve Replay)"]
        ML_PRED --> OPT_BATCH
        D_DB --> OPT_BATCH
        D_PREP --> OPT_DISP
        OPT_DISP --> OPT_SAA
        D_PREP --> OPT_CVAR
    end

    subgraph L4["4. Freight Domain & Grounded Agent Layer"]
        FR_REM["src/reasoning/remediation.py (P1 6-Action A-F Freight Remediation)"]
        FR_RADAR["Slot Radar Module (V2.8 Parallel Integration Target)"]
        FR_LCL["LCL Consolidation Module (V2.8 Parallel Integration Target)"]
        RAG_HYB["src/rag/retriever.py (BM25 + Chroma ONNX/OpenAI + Raw-Score Abstention)"]
        AGENT_CP["src/agent/copilot.py & providers.py (OpenAI 20s Timeout -> Offline Fallback)"]
        D_SOP --> RAG_HYB
        OPT_CVAR --> FR_REM
        ML_PRED --> AGENT_CP
        OPT_BATCH --> AGENT_CP
        RAG_HYB --> AGENT_CP
    end

    subgraph L5["5. Serving API & Frontend Presentation Layer"]
        API["src/api/main.py (FastAPI 3.1 OpenAPI, 18 REST Endpoints)"]
        UI["React 19 + Vite + Recharts SPA (Lazy-Loaded Views Target in V2.8)"]
        D_DB --> API
        ML_PRED --> API
        OPT_BATCH --> API
        OPT_SAA --> API
        OPT_CVAR --> API
        FR_REM --> API
        FR_RADAR -.-> API
        FR_LCL -.-> API
        AGENT_CP --> API
        API <--> UI
    end
```

### Layer Contracts & Baseline vs. V2.8 Status

| Layer | Core Modules (`05782e8` Baseline) | Key Runtime Guarantee | V2.8 Integration Delta |
|---|---|---|---|
| **Data & Feeds** | `src/data/leakage_audit.py`, `src/data/prepare_dataco.py` | Zero leaky post-delivery columns; strict chronological 70/15/15 split; deterministic synthetic fallback | Preserve strict split parity; add input boundary tests |
| **Predictive ML** | `src/ml/train.py`, `src/ml/predict.py`, `src/ml/causal_ipw.py` | Isotonic calibration on validation split; separated Actionable vs. Contextual SHAP; explicit associational caveat | Add model/dataset digest tracking into `model_metrics.json` |
| **Prescriptive** | `optimizer.py`, `dispatch.py`, `stochastic.py`, `validation.py`, `cvar_stress.py`, `cvar_isolation.py` | Exact integer-cent CP-SAT verification; Rockafellar-Uryasev discrete `CVaR95 >= P95`; no legacy fallback on isolated route | Add reproducible latency benchmarks (`eval/benchmark_v28.py`) |
| **Freight Domain & Agent** | `remediation.py`, `rag/index.py`, `rag/retriever.py`, `agent/copilot.py`, `agent/providers.py` | 6-action A–F remediation; raw-score RAG abstention gate (separate from RRF); 20s LLM timeout -> offline deterministic fallback | Integrate parallel `Slot Radar` and `LCL Consolidation` branches |
| **API & Frontend** | `src/api/main.py` (18 endpoints), `frontend/src/` (React 19 + Vite) | Provenance-tagged audit responses (`source=frozen|rebuilt|auto`); CORS + Pydantic query/body validation | Add OpenAPI tags/response models, structured logging, `React.lazy` route/panel splitting |

---

## 2. Strict Temporal Isolation & Experiment Provenance Pipeline

To eliminate data leakage and test-set overfitting across ML training, stochastic forecast selection, and CVaR95 buffer booking, ChainCopilot enforces chronological boundaries, maturity gaps, SHA-256 content digests, and automated CI checks.

```mermaid
flowchart LR
    subgraph S1["Chronological Data Partitioning"]
        RAW["Raw Order History (Order-Id Aggregated)"]
        AUDIT["Leakage Audit (Blacklist 8 Post-Outcome Columns)"]
        SPLIT["Strict Ascending Split (70% Train / 15% Val / 15% Test)"]
        GAP["7-Day Maturity Gap (Exclude Shared Boundary Dates)"]
        RAW --> AUDIT --> SPLIT --> GAP
    end

    subgraph S2["Isolated Fitting & Selection"]
        TR["Train Split Only (XGBoost Fit, Delay Rates, S=64 CVaR Ensemble)"]
        VA["Validation Split Only (Isotonic Calibrator, Alpha & Penalty Selection)"]
        TE["Locked Test Split (147 Interior Days, First Read After Selection)"]
        GAP --> TR --> VA --> TE
    end

    subgraph S3["Provenance & Audit Serialization"]
        DIG["compute_data_digest() (SHA-256 over CSV Splits + Prep Canonical JSON)"]
        META["Provenance Envelope (experiment_version, schema_version, base_commit, data_digest)"]
        FRZ["Frozen Evidence (docs/audit/*.json, load_source=frozen_docs_audit)"]
        REB["Rebuilt Evidence (.audit/artifacts/*.json, load_source=rebuilt_artifacts_dir)"]
        TE --> DIG --> META
        META --> FRZ
        META --> REB
    end

    subgraph S4["Automated Verification & CI Gate"]
        LINT["Ruff Static Lint (src, eval, tests)"]
        PIPE["CI Fixture Pipeline Smoke (prepare -> train -> opt -> rag -> eval)"]
        TEST["Pytest Contract & Isolation Suite (Zero Overlap + Non-Fallback)"]
        BENCH["V2.8 Benchmark & Audit Check (eval/benchmark_v28.py)"]
        FRZ --> TEST
        REB --> TEST
        LINT --> PIPE --> TEST --> BENCH
    end
```

### Isolation & Provenance Invariants

1. **Zero Identifier & Calendar Overlap**: `check_separation()` verifies `left.day.max() < right.day.min()` and disjoint `order_id` / `Order Id` sets across Train, Validation, and Test splits.
2. **Train-Only Booking & Validation-Only Selection**: `cvar_isolation.py` fits failure rates and builds the 64-scenario optimization ensemble strictly on pre-gap Train days, selects `alpha` on Validation nominal CVaR95, and reads Test only once after the policy is locked.
3. **Strict Artifact Role Separation**: `src/reasoning/provenance.py` distinguishes `frozen_docs_audit` (`docs/audit/`) from `rebuilt_artifacts_dir` (`.audit/artifacts/` or overridden `ARTIFACTS_DIR`). `/api/cvar-isolation/summary` returns HTTP `503` if isolated evidence is missing or malformed and never silently falls back to `cvar_stress.json`.
4. **Content-Addressable Digests**: `compute_data_digest()` hashes ordered split CSV bytes plus canonicalized `data_prep_report.json` fields (`data_source`, `aggregation_stats`, `splits`), and `cvar_isolation_95a77d0.json` additionally records `source_files` SHA-256 hashes, per-split `order_ids_sha256`, and `optimization_ensemble_sha256`.

---

## 3. Docker Compose Local One-Click Deployment & Port Topology

The local container stack packages the frontend SPA behind Nginx (`5173:80`) and the FastAPI backend (`8000:8000`) with read-only image seed bootstrapping into two mutable Docker named volumes so SOP updates in the image are never shadowed by stale volumes.

```mermaid
flowchart LR
    USER["Developer Browser / API Client"]

    subgraph DOCKER["Docker Compose Bridge Network"]
        subgraph FE["chain-copilot-frontend (nginx:1.27-alpine)"]
            NGX_STATIC["Static Vite Dist (/usr/share/nginx/html)"]
            NGX_PROXY["Reverse Proxy (/api/* -> http://backend:8000/api/*)"]
        end

        subgraph BE["chain-copilot-backend (python:3.11-slim + uv)"]
            ENTRY["docker_entrypoint.sh (First-Boot Seed Copy)"]
            UVICORN["Uvicorn ASGI (0.0.0.0:8000 -> src.api.main:app)"]
            SEED["Pre-Baked Image Seeds (/app/seed/chain_copilot.db & /app/seed/chroma_db)"]
            SOP_RO["Image SOP Markdown (/app/data/sops/*.md, Never Masked)"]
            HEALTH["Docker Healthcheck (curl -f http://localhost:8000/api/health every 20s)"]
            SEED --> ENTRY --> UVICORN
            SOP_RO --> UVICORN
            HEALTH -.-> UVICORN
        end

        VOL_DB[("Named Volume: sqlite_data (/app/data/db)")]
        VOL_CHROMA[("Named Volume: chroma_data (/app/artifacts/chroma_db)")]
        ENTRY --> VOL_DB
        ENTRY --> VOL_CHROMA
        UVICORN <--> VOL_DB
        UVICORN <--> VOL_CHROMA
    end

    EXT_LLM["Optional OpenAI API (HTTPS, 20s Timeout; Bypassed in offline Mode)"]

    USER -->|"HTTP :5173 -> :80"| NGX_STATIC
    USER -->|"HTTP :5173/api/*"| NGX_PROXY
    USER -->|"Direct API / Swagger :8000"| UVICORN
    NGX_PROXY -->|"Internal HTTP :8000"| UVICORN
    UVICORN -.->|"Only if LLM_PROVIDER=openai & valid key"| EXT_LLM
```

### Port, Dependency & Volume Matrix

| Component | Host Port | Container Port | Startup Gate / Persistence | Notes (`05782e8` Audit) |
|---|---|---|---|---|
| `frontend` (`Dockerfile.frontend`) | `5173` | `80` | `depends_on: backend (service_healthy)` | Multi-stage `node:22-alpine` build -> `nginx:1.27-alpine`; proxies `/api/` to `backend:8000` |
| `backend` (`Dockerfile.backend`) | `8000` | `8000` | `healthcheck: curl -f http://localhost:8000/api/health` (20s interval, 5s timeout, 3 retries) | Pre-builds DB, XGBoost model, sensitivity JSON, Chroma ONNX index & RAG eval at image build time |
| `sqlite_data` volume | — | `/app/data/db` | Seeded from `/app/seed/chain_copilot.db` if empty | Keeps `/app/data/sops/*.md` outside volume mounts |
| `chroma_data` volume | — | `/app/artifacts/chroma_db` | Seeded from `/app/seed/chroma_db` if empty | Isolates vector persistence from tracked JSON artifacts |

> **Deployment Findings Tracked for Integration**: See [v28_engineering_audit_05782e8.md](../audit/v28_engineering_audit_05782e8.md) for concrete Docker improvements identified during V2.8 static audit (missing `.dockerignore`, `uv run --no-sync` runtime hygiene, Node 20 vs. Node 22 parity between CI and `Dockerfile.frontend`, non-root `USER`, and Nginx `proxy_read_timeout` for long stress simulations).
