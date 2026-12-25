# ChainCopilot V2.2 (Hardened Engineering Edition)

An end-to-end **supply-chain fulfillment delay risk prediction, multi-order combinatorial optimization, and grounded SOP exception copilot** designed around methodological honesty, explicit leakage controls, deterministic execution boundaries, and verifiable offline resilience.

---

## Architecture Overview

```mermaid
flowchart TB
    UI["Lean 2-Page React Control Tower\n(Page 1: Risk Table + Inline SHAP + Batch CP-SAT | Page 2: Copilot)"]
    API["FastAPI Backend (src/api/main.py)"]

    subgraph DataML["1. Leakage-Audited Data & Calibrated ML"]
        PREP["Order-Id Aggregation + Label-Conflict Drop\nStrict Chronological 70/15/15 Split\n(Target: Late_delivery_risk)"]
        ML["XGBoost + Isotonic Calibration\n(Brier, ECE, 10-bin Reliability Curve)"]
        SHAP["Separated Actionable vs Contextual SHAP\n+ Upgrade-Only Associational Counterfactual"]
    end

    subgraph Opt["2. Multi-Order Combinatorial Optimization"]
        CPSAT["OR-Tools CP-SAT (Integerized ×100 cents)\nShared Tier Capacities + Global Budget\nvs Bang-for-Buck Greedy + Penalty Sensitivity"]
    end

    subgraph RAG["3. Hybrid RAG & Deterministic-First Copilot"]
        RET["BM25 / Vector / Hybrid RRF\n(RRF = Ranking ONLY · Raw Scores = Abstention Gate)"]
        AGENT["Bounded Pipeline + Single LLMProvider\n(OpenAI 20s Timeout -> Deterministic Offline Fallback)"]
    end

    DB[("SQLite + ChromaDB\n(Docker Named Persistent Volumes)")]

    UI --> API
    API --> ML
    API --> CPSAT
    API --> AGENT
    PREP --> ML --> SHAP
    SHAP -->|"Associational Δp (Mode -> Derived Days)"| CPSAT
    AGENT --> DB
    AGENT --> SHAP
    AGENT --> CPSAT
    AGENT --> RET
```

---

## Core Engineering & Methodological Guarantees

### 1. Explicit Leakage Controls & Chronological Splits (`src/data/leakage_audit.py`, `src/data/prepare_dataco.py`)
- **Explicit target**: `TARGET_COLUMN = "Late_delivery_risk"`; `assert_no_leakage()` fails fast if the target or any post-outcome / settlement column (`Days for shipping (real)`, `Delivery Status`, `Order Status`, `shipping date (DateOrders)`, profit ratios) enters feature pipelines.
- **Order-level aggregation & conflict drop**: Multi-line-item rows sharing an `Order Id` are checked for conflicting `Late_delivery_risk` labels (conflicting orders are dropped and counted rather than silently picking the first row) before chronological splitting.
- **Zero cross-split order leakage**: Strict ascending **70% train / 15% validation (calibration) / 15% test** split with disjoint `Order Id` sets and non-decreasing timestamps.
- **Derived schedule integrity**: `Days for shipment (scheduled)` is empirically calibrated from the training split mode per `Shipping Mode` (`Same Day: 0`, `First Class: 1`, `Second Class: 2`, `Standard Class: 4`) so counterfactual scoring never constructs impossible `(mode, scheduled_days)` combinations.

### 2. Probability Calibration & Honest Reporting (`src/ml/train.py`, `src/ml/predict.py`)
- Benchmarks 4 models on the held-out chronological test split: **Logistic Regression**, **Random Forest**, **XGBoost (Raw)**, and **XGBoost (Isotonic Calibrated)** fitted on the validation split.
- Tracks **ROC-AUC, PR-AUC, F1, Brier Score, ECE**, and **10-bin reliability curves**.
- **Monotonicity note**: Isotonic regression is a monotonic transformation; ranking (`ROC-AUC`) remains effectively unchanged aside from step-function ties, and calibration targets probability reliability needed for expected-cost optimization (subject to temporal adjacency between validation and test splits).
- **Actionable vs Contextual SHAP**: Separates the intervenable lever (`Shipping Mode` + derived `Days for shipment (scheduled)`) from non-intervenable context (`Market`, `Order Region`, `Type`, `order_month`, price, etc.).

### 3. Multi-Order Batch CP-SAT Optimizer (4 Operational Constraint Families) (`src/reasoning/optimizer.py`)
- Jointly allocates `N` concurrent high-risk orders using **Google OR-Tools CP-SAT** (`COST_SCALE = 100` exact USD cents) across **4 real constraint families**:
  1. **Shared Daily Tier Capacity** ($\sum_i x_{i,m} \le \text{Cap}_m$)
  2. **Global Incremental Upgrade Budget** ($\sum_{i,m} \text{Cost}_{i,m} x_{i,m} \le B_{\max}$)
  3. **Carrier Cut-Off Time Windows** (`order_hour <= cutoff_hour[mode]`, e.g., Same Day closes at `14:00`)
  4. **Regional Hub Daily Express Handling Capacity** (`<= 3` upgraded express dispatches per `Market` hub)
- **Keep-current (`UpgradeCost = $0`)** is always included so `$0` budgets remain feasible; **downgrades are strictly forbidden**.
- Benchmarked against **two baselines** enforcing the exact same 4 constraint families:
  - **Bang-for-Buck Greedy (Strong Baseline)**: ranks positive-cost upgrades (`cost > 0` to prevent division by zero) by `Δexpected_penalty / upgrade_cost`.
  - **Risk-First Greedy (Naive Baseline)**: sorts by baseline delay risk descending.
- Includes a **penalty multiplier sensitivity sweep** (`0.05×`, `0.15×`, `0.30×` of order sales) and explicit `INFEASIBLE` conflict diagnostics.

### 4. Hybrid RAG with Raw-Score Abstention Gate (`src/rag/index.py`, `src/rag/retriever.py`)
- Supports `bm25_only`, `vector_only`, and `hybrid_rrf`.
- **RRF is used strictly for rank fusion ordering**, never for abstention thresholding.
- **Abstention Gate** evaluates raw cosine similarity and raw BM25 scores against **fixed a priori thresholds** from `src/config.py` (`RAG_VECTOR_MIN_SIM_ONLINE=0.34`, `RAG_VECTOR_MIN_SIM_OFFLINE=0.28`, `RAG_BM25_MIN_SCORE=4.5`), **never tuned on the 50-query eval set**.
- **Graceful degradation**: Vector backend failures fall back transparently to BM25 (`mode_effective = "bm25_only_fallback"`, `embedding_error` recorded).

### 5. Single `LLMProvider` & Deterministic-First Copilot (`src/agent/providers.py`, `src/agent/copilot.py`)
- Replaces unbounded tool-calling loops with a fixed bounded pipeline: `Order Lookup → Calibrated ML/SHAP → Batch CP-SAT → Hybrid RAG Raw-Score Gate → Synthesis`.
- Single `LLMProvider` protocol with `OpenAIProvider` (`20s` timeout, `max_retries=0`) and `DeterministicOfflineProvider` (zero-network fallback).
- Explicitly handles 4 failure modes: **LLM timeout**, **embedding outage**, **CP-SAT `INFEASIBLE`**, and **order not found**.

---

## Verified Benchmark Results (Real Kaggle DataCo CSV & Offline English ONNX)

> [!NOTE]
> Trained and evaluated on the **real Kaggle DataCo Smart Supply Chain CSV** (`data/raw/DataCoSupplyChainDataset.csv`, `180,519` raw line items aggregated to `65,752` unique `Order Id` records; `0` conflicting-label orders dropped; strict chronological split `46,026 train / 9,863 val / 9,863 test`). RAG ablation ran under **offline English ONNX** (`chromadb:all-MiniLM-L6-v2`).

### Model Benchmark (Real DataCo Chronological Test Split, `n = 9,863`)
| Model | ROC-AUC | F1 | Brier | ECE |
| :--- | :---: | :---: | :---: | :---: |
| Logistic Regression (Baseline) | 0.7493 | 0.6738 | 0.1945 | 0.0204 |
| Random Forest | 0.7701 | 0.6967 | 0.1847 | 0.0235 |
| XGBoost (Raw) | 0.7732 | 0.6974 | 0.1830 | 0.0228 |
| **XGBoost (Isotonic Calibrated)** | **0.7729** | **0.6969** | **0.1827** | **0.0161** |

*Isotonic calibration leaves ranking (`ROC-AUC`) virtually unchanged (`0.7732 -> 0.7729`) while cutting Expected Calibration Error (`ECE`) by **29.4%** (`0.0228 -> 0.0161`) and lowering Brier Score (`0.1830 -> 0.1827`).*

### Propensity Score (IPW) & Doubly-Robust (AIPW) Confounding Audit (`src/ml/causal_ipw.py`, `n = 9,863`)
| Upgrade Transition | Naive ATE | XGB Associational | Stabilized IPW | Doubly-Robust AIPW (95% CI) | max SMD (Pre → Post) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `First Class → Same Day` | -44.8 pp | -47.0 pp | -42.7 pp | **-48.0 pp** `[-49.9, -46.2]` | `0.202 → 0.219` |
| `Second Class → Same Day` | -26.6 pp | -27.3 pp | -24.5 pp | **-30.1 pp** `[-32.7, -27.8]` | `0.169 → 0.208` |
| `Standard Class → Same Day` | +12.2 pp | +10.3 pp | +14.4 pp | **+9.1 pp** `[+7.3, +11.2]` | `0.196 → 0.159` |
| `Standard Class → First Class` | +57.0 pp | +57.3 pp | +57.1 pp | **+57.1 pp** `[+55.6, +58.6]` | `0.021 → 0.079` |

*Propensity clip fraction = `0.0000` (strong overlap on `[0.02, 0.98]`). Two domain & statistical nuances worth noting explicitly:*
1. ***Why `Standard Class → First Class` shows `+57.1 pp` higher late risk (SLA-Definition Trap)***: *In DataCo, `Late_delivery_risk` is defined **relative to each tier's promised schedule** (`Days for shipping (real) > Days for shipment (scheduled)`), not absolute transit time. `First Class` tightens the SLA promise from 4 days to **1 day** (missing ~95% of the time in DataCo), whereas `Standard Class` promises 4 days (~38% late). Tightening the SLA clock faster than transit time improves causes the late-rate jump — which is also why our CP-SAT optimizer rationally avoids upgrading `Standard` orders into `First Class`.*
2. ***Why linear IPW did not improve max SMD on every pair (`0.202 → 0.219`)***: *Standard multinomial logistic regression optimizes propensity log-loss rather than direct covariate balance across high-cardinality categorical features (`Order Region`, `Category Name`, `Market`). This motivates reporting **Doubly-Robust AIPW** alongside IPW (consistent if either the outcome model or propensity model is well-specified; production causal balance would use Entropy Balancing / CBPS or online A/B testing).*

### Batch CP-SAT Sensitivity (Real DataCo Top-30, 4 Constraint Families, Budget = `$250`, Exact Cents ×100)
| Penalty Multiplier | CP-SAT Savings | Bang-for-Buck Greedy | CP-SAT Gain | Reroute Rate |
| :---: | :---: | :---: | :---: | :---: |
| `0.05×` | $0.00 | $0.00 | +$0.00 | 0.0% (rationally no upgrade) |
| `0.15×` | $25.11 | $25.11 | +$0.00 | 10.0% (bounded by 14:00 cut-off & hub cap) |
| `0.30×` | $122.25 | $122.25 | +$0.00 | 10.0% (bounded by 14:00 cut-off & hub cap) |

*In real DataCo, top-30 highest-risk orders are concentrated in `First Class` (historical late rate ~95%), so all feasible upgrades share identical incremental cost (`First Class -> Same Day`, `$24`), where Bang-for-Buck Greedy ties exact CP-SAT as expected. The UI also exposes a `mixed_tier_high_risk` cohort selector alongside `top_risk` to inspect the regime boundary (homogeneous vs heterogeneous multi-tier costs and tight shared-slot contention) where combinatorial gains emerge vs tie.*

### 50-Query Segmented RAG Ablation (`offline_english_onnx`, Raw-Score Gate Un-Tuned)
| Mode | EN Paraphrased (20) R@3 | ZH Cross-lingual (15) R@3 | Multi-SOP (5) R@3 | Abstention (10) Rate |
| :--- | :---: | :---: | :---: | :---: |
| `bm25_only` | 0.95 (MRR 0.950) | 0.07 (FalseAbstain 0.93) | 1.00 | 0.90 |
| `vector_only` | 1.00 (MRR 0.975) | 0.07 (FalseAbstain 0.93) | 0.80 | 0.80 |
| `hybrid_rrf` | **1.00 (MRR 0.975)** | 0.13 (FalseAbstain 0.87) | 0.80 | 0.70 |

### 50-Query Segmented RAG Ablation (`online_openai_embedding`: `gemini-embedding-001`, Un-Tuned `0.34` Gate)
| Mode | EN Paraphrased (20) R@3 | ZH Cross-lingual (15) R@3 | Multi-SOP (5) R@3 | Abstention (10) Rate |
| :--- | :---: | :---: | :---: | :---: |
| `bm25_only` | 0.95 (MRR 0.950) | 0.07 (FalseAbstain 0.93) | 1.00 | 0.90 |
| `vector_only` | 1.00 (MRR 0.950) | **1.00 (MRR 0.956)** | 0.80 | 0.00 *(see note)* |
| `hybrid_rrf` | **1.00 (MRR 0.942)** | 0.87 *(2/15 429-fallback)* | **1.00 (MRR 0.867)** | 0.00 *(see note)* |

*Key empirical findings (reported honestly without test-set threshold tuning):*
1. *Switching from offline English ONNX (`all-MiniLM-L6-v2`) to multilingual `gemini-embedding-001` raised Chinese→English SOP Recall@3 from **`0.13` → `1.00`** (`vector_only`, MRR `0.956`) and lifted `hybrid_rrf` Multi-SOP Recall@3 to **`1.00`** (beating `vector_only` `0.80`).*
2. *During `hybrid_rrf`, 2 of 15 Chinese queries hit the Gemini Free Tier `100 RPM` quota and automatically degraded to BM25 fallback without crashing.*
3. ***Encoder-specific abstention calibration**: The fixed a-priori `0.34` cosine threshold (sized for OpenAI `text-embedding-3-small`) yielded `0.00` abstention on `gemini-embedding-001` because `gemini-embedding-001` exhibits higher baseline cosine anisotropy on out-of-domain text. Per evaluation discipline, we did NOT tune the threshold on the 50-query test set; production deployments must calibrate the raw-score gate on an encoder-specific validation split.*

---

## Limitations & Transparency Disclosures

1. **Simulated Public Dataset**: Kaggle DataCo is a publicly released synthetic/simulated retail supply-chain dataset; metrics and dollar figures do **not** extrapolate directly to real production SLA contracts.
2. **Associational Counterfactual Confounding**: Re-scoring predicted delay risk after modifying `Shipping Mode` yields an **associational counterfactual estimate**, not a causal treatment effect. Historical mode assignment is confounded by urgency, order value, and lane characteristics.
3. **Calibration Monotonicity & Temporal Adjacency**: Isotonic calibration assumes temporal stationarity between validation and test splits and does not improve ranking metrics (`ROC-AUC`).
4. **Self-Authored 50-Query RAG Benchmark**: `eval/rag_eval_50.json` is a **self-authored ablation benchmark** designed solely to compare `bm25_only` vs `vector_only` vs `hybrid_rrf` and audit raw-score abstention behavior. EN and ZH scores are never pooled under offline English ONNX embeddings; cross-lingual Chinese retrieval intentionally exposes the limitation of an English-only local encoder without glossary hacks (enable OpenAI multilingual `text-embedding-3-small` for production Chinese recall).

---

## Quickstart

### 1. Prepare Real DataCo CSV (Optional Fallback Included)
Download Kaggle's [DataCo Smart Supply Chain dataset](https://www.kaggle.com/datasets/shashwatwork/dataco-smart-supply-chain-for-big-data-analysis) and place `DataCoSupplyChainDataset.csv` at `data/raw/DataCoSupplyChainDataset.csv`.

> [!NOTE]
> **Reproducing Exact README Numbers**: If `data/raw/DataCoSupplyChainDataset.csv` is omitted, `prepare_dataco` automatically falls back to a 12,000-order DataCo-schema fixture so the pipeline still runs end-to-end, **but its ML and optimizer metrics will differ from the real 65,752-order DataCo benchmarks above**. The exact real-DataCo JSON reports (`artifacts/model_metrics.json`, `artifacts/data_prep_report.json`, `artifacts/optimizer_sensitivity.json`, `artifacts/rag_eval_offline.json`) are tracked directly in this repository for inspection.

```bash
cp .env.example .env  # Add OPENAI_API_KEY for online LLM & multilingual embeddings; omit for offline mode

# Run full V2.1 pipeline (strict real CSV check: add --strict-real)
.venv/bin/python -m src.data.prepare_dataco
.venv/bin/python -m src.ml.train
.venv/bin/python -m src.reasoning.optimizer
.venv/bin/python -m src.rag.index          # Add --force-local to build offline ONNX index
.venv/bin/python -m eval.eval_rag
```

### 2. Tests, Lint & Frontend Build
```bash
uv run ruff check src eval tests
uv run pytest -v
cd frontend && npm ci && npm run build
```

### 3. Run Locally or via Docker Compose
```bash
# Local dev (SQLite DB at data/db/chain_copilot.db; /api/orders cold 52.9ms -> mtime-cached 1.5ms)
uv run uvicorn src.api.main:app --reload --port 8000
cd frontend && npm run dev

# Docker (mounts ONLY mutable sqlite_data:/app/data/db & chroma_data:/app/artifacts/chroma_db
# so image updates to /app/data/sops/*.md are never masked by stale named-volume contents)
docker compose up --build
```

GitHub Actions CI (`.github/workflows/ci.yml`) runs read-only verification (`ruff`, CI fixture smoke pipeline, `pytest`, and `frontend` `npm ci && npm run build`) on every push/PR without mutating or committing repository artifacts.

For cloud deployment architecture and optional AWS Bedrock provider extensions, see [`docs/aws-deployment.md`](docs/aws-deployment.md).
