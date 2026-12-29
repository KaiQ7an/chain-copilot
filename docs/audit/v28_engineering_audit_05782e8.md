# ChainCopilot V2.8 Engineering Quality Audit (`05782e8`)

> **Baseline Commit**: `05782e8` (`origin/main`)\
> **Audit Date (UTC)**: `2026-12-28`\
> **Execution Mode**: Read-only audit of existing baseline + standalone V2.8 deliverables (`eval/benchmark_v28.py`, `tests/test_v28_engineering.py`, `docs/architecture/system_architecture.md`, `docs/audit/v28_benchmark_05782e8.json`, `docs/audit/v28_engineering_audit_05782e8.md`). Zero new packages installed; zero tracked trunk files modified.

---

## 1. Environment & Tooling Snapshot

| Item | Observed State | Notes |
|---|---|---|
| Git `HEAD` | `05782e8` | Matches `origin/main` |
| Python Runtime | `3.11.18` (reused existing sibling `.venv`) | No `uv sync` / `pip install` executed |
| Hardware | Apple M4 Pro (12 CPU cores, 48.0 GB RAM), macOS Darwin 27.3.0 (`arm64`) | Used for reproducible local benchmark |
| Key Libraries | `fastapi 0.168.4`, `pydantic 2.14.4`, `ortools 9.15.6755`, `scipy 1.17.1`, `xgboost 3.2.0`, `shap 0.51.0`, `chromadb 1.5.9`, `pytest 9.2.0`, `ruff 0.17.8` | Full inventory in `v28_benchmark_05782e8.json` |
| `pytest-cov` / `coverage` | **Not installed** in `.venv` | Used Python stdlib `sys.settrace` for statement coverage audit |
| Docker CLI / Daemon | CLI `29.10.2` installed; Colima daemon **not running** (`~/.colima/default/docker.sock` absent) | `docker compose config --quiet` passed; container build/boot audited statically |
| Dataset Mode | Real Kaggle CSV absent in clean worktree | Verified via deterministic offline DataCo-schema synthetic fixture (`seed=42`, 12,000 orders) and committed frozen audits in `docs/audit/` |

---

## 2. V2.8 Engineering Checklist Summary

| # | Audit Dimension | Status | Evidence & Key Gap |
|---|---|---|---|
| 1 | **OpenAPI & API Docs** | **Partial** | Valid OpenAPI 3.1.0 across all 18 routes; lacks `tags`, typed `response_model`s, 7 route docstrings, `examples`, and declared 400/404/503 responses |
| 2 | **Docker One-Click Local Boot** | **Partial** | `docker compose config --quiet` passes and volume/seed isolation is well-designed; missing `.dockerignore`, `uv run --no-sync`, non-root user, Node 20/22 mismatch; daemon unavailable locally |
| 3 | **GitHub Actions CI** | **Partial** | Covers Ruff, offline fixture pipeline smoke, Pytest, and Vite build; missing coverage reporting, Docker config lint, benchmark smoke, and frontend test/lint |
| 4 | **Test Suite & Coverage** | **Partial** | Existing 15 suites: `81 passed, 29 skipped` on CI fixture (`44.2%` stdlib trace statement coverage across `src/`); new `tests/test_v28_engineering.py` adds **55 passing checks** |
| 5 | **Performance Benchmark** | **Pass (with hotspot)** | Core API & solvers sub-30 ms p50 (`GET /api/health` 1.23 ms, CP-SAT N=30 solver 2.08 ms, HiGHS CVaR S=64 MILP 10.65 ms); `simulate?mode=isolated` spikes to **1,160.40 ms** p50 due to uncached `lock_policy()` |
| 6 | **Input Validation** | **Partial** | Strong Pydantic query/body bounds & `validate_orders()`; `POST /api/orders/inspect` accepts untyped `dict[str, Any]` |
| 7 | **Logging & Error Handling** | **Gap** | **Zero** `logging` module usage in `src/` (15 raw `print()` calls); verified uncaught **HTTP 500** on `GET /api/remediation/{day}` and `POST /api/copilot/chat` when artifacts/data are missing; overly permissive CORS |
| 8 | **Model & Experiment Tracking** | **Partial** | Strong SHA-256 provenance in `provenance.py` & V2.4/95a77d0 audits; 10 legacy audit JSONs and `artifacts/model_metrics.json` lack unified digest/commit/version metadata |
| 9 | **Synthetic / CI Demo Dataset** | **Pass (with scope note)** | Exact-schema 12,000-order fallback runs cleanly offline with conflict-label & leakage guards; 29 tests skip in CI because `dispatch.inputs()` requires `data_source == "kaggle_dataco_real_csv"` |

---

## 3. API Documentation & OpenAPI 3.1 Schema Audit

Inspected live `app.openapi()` from `src/api/main.py` (`OpenAPI 3.1.0`, `title="ChainCopilot API"`, `version="2.4.0"`, 18 paths):

- **Strengths**:
  - All 18 routes emit non-empty `summary`, `operationId`, and HTTP `200` response entries.
  - All `$ref` pointers in `paths` and `components.schemas` resolve cleanly (verified by `tests/test_v28_engineering.py`).
  - Query and body parameter constraints (`ge`/`le`, `min_length`/`max_length`, `pattern`, `Literal` enums, `allow_inf_nan=False`) are accurately reflected in OpenAPI JSON Schema.
- **Concrete Gaps**:
  1. **Zero OpenAPI `tags`**: All 18 endpoints render in a single flat `default` group in `/docs`. Recommend grouping into `Health & Telemetry`, `Orders & Risk`, `Batch & Shift Optimization`, `Stochastic & CVaR Audit`, and `Copilot`.
  2. **Missing route descriptions (7 of 18)**: `GET /api/health`, `GET /api/metrics`, `GET /api/orders`, `GET /api/orders/{order_id}/inspect`, `POST /api/optimize/batch`, `POST /api/copilot/chat`, and `GET /api/cvar-isolation/summary` lack docstrings/descriptions.
  3. **Zero typed Pydantic `response_model` definitions**: Only 4 request models (`BatchOptimizeRequest`, `UploadOrdersRequest`, `CopilotChatRequest`, `ChatHistoryItem`) plus FastAPI's validation error models appear in `components.schemas`. All JSON responses are untyped `dict[str, Any]`.
  4. **Zero request/response `examples`**: No `model_config = {"json_schema_extra": {"example": ...}}` on request models, degrading Swagger "Try it out" ergonomics.
  5. **Undeclared non-200 error codes**: Endpoints actively raise `400`, `404`, and `503` (e.g., missing DB/frozen audit), but OpenAPI only lists `200` and `422`.
  6. **Untyped custom inspect body**: `POST /api/orders/inspect` (`src/api/main.py:296`) accepts `order: dict[str, Any]` instead of a typed Pydantic `OrderRecordRequest`.

---

## 4. Docker One-Click Local Startup & Static Configuration Audit

### Runtime Verification Status
- `docker --version`: `Docker version 29.10.2, build 57d3ebd50e`.
- `docker info`: Failed to connect (`unix:///Users/kaiq7an/.colima/default/docker.sock: no such file or directory`) because Colima is not started in this environment. Per task constraints, no daemon was started and no image build was fabricated.
- `docker compose config --quiet`: **Passed (exit code 0)** — compose YAML syntax, env interpolation, volume declarations, and healthcheck dependency wiring are valid.

### Static Review Findings (`Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`, `nginx.conf`, `scripts/docker_entrypoint.sh`)

| File | Finding | Severity | Recommended Integration Fix |
|---|---|---|---|
| Repository root | **Missing `.dockerignore`**: `Dockerfile.backend` executes `COPY . .` (line 13), sending `.git/`, `frontend/node_modules/`, `docs/audit/*.png`, and `.audit/` into the build context. | **High** | Add `.dockerignore` excluding `.git`, `.venv`, `.audit`, `frontend/node_modules`, `frontend/dist`, `__pycache__`, `.pytest_cache`, `*.png`. |
| `Dockerfile.backend` & `scripts/docker_entrypoint.sh` | **Implicit `uv run` re-sync**: `Dockerfile.backend:11` installs with `uv sync --frozen --no-dev`, but lines 17–21 and `docker_entrypoint.sh:18` invoke `uv run ...` without `--no-sync` (or `--no-dev`). At container boot this can attempt to re-sync dev dependencies or touch network/cache. | **High** | Use `uv run --no-sync` (or add `/app/.venv/bin` to `PATH` and run `python`/`uvicorn` directly). |
| `Dockerfile.backend` | **Runs as `root`**: No non-root `USER` instruction in the runtime image. | **Medium** | Create a dedicated `appuser`, `chown` `/app/data/db` & `/app/artifacts/chroma_db`, and switch to `USER appuser`. |
| `Dockerfile.frontend` vs `.github/workflows/ci.yml` | **Node major version drift**: `Dockerfile.frontend:1` builds on `node:22-alpine`, while CI (`.github/workflows/ci.yml:49`) tests on `node-version: "20"`. | **Low** | Align both to Node `22` (LTS) or `20` consistently. |
| `nginx.conf` | **Default 60s proxy timeout & unproxied OpenAPI docs**: `location /api/` sets no `proxy_read_timeout` or `client_max_body_size` (CSV uploads allow up to 2 MB; Nginx default is `1m`, which rejects valid 1.1–2.0 MB uploads to `/api/orders/upload` with HTTP 413!). Also `/docs` and `/openapi.json` are not proxied. | **High** | Set `client_max_body_size 3m;`, `proxy_read_timeout 120s;`, and optionally proxy `/docs` and `/openapi.json`. |
| `docker-compose.yml` | **Incomplete OpenAI env passthrough & static `container_name`**: `environment:` forwards `LLM_PROVIDER`, `OPENAI_API_KEY`, `OPENAI_MODEL`, but omits `OPENAI_BASE_URL` and `OPENAI_EMBEDDING_MODEL` (relying solely on optional `.env`). | **Low** | Pass optional `${OPENAI_BASE_URL:-https://api.openai.com/v1}` and `${OPENAI_EMBEDDING_MODEL:-text-embedding-3-small}`. |
| `docker-compose.yml` + `scripts/docker_entrypoint.sh` | **Well-designed volume isolation (Strength)**: Only `/app/data/db` and `/app/artifacts/chroma_db` are mounted as named volumes, preserving image updates to `/app/data/sops/*.md`, with first-boot seed copy from `/app/seed/`. | **Verified Good** | Keep intact. |

---

## 5. GitHub Actions CI & Dependency Hygiene Audit

Reviewed `.github/workflows/ci.yml` and `pyproject.toml`:

- **Currently Covered in CI**:
  - `backend-check` (`ubuntu-latest`, Python 3.11, `uv sync --frozen`): `ruff check src eval tests`, full offline fixture pipeline smoke (`prepare_dataco` -> `train` -> `optimizer` -> `rag.index --force-local` -> `eval_rag`), and `pytest -v`.
  - `frontend-build` (`ubuntu-latest`, Node 20): `npm ci` + `npm run build` (`tsc -b && vite build`).
- **Identified CI & Packaging Gaps**:
  1. **Undeclared direct dependency (`scipy`)**: `scipy.optimize` (`milp`, `linprog`), `scipy.sparse.csc_matrix`, and `scipy.stats` are directly imported across `src/reasoning/{remediation,cvar_stress,stochastic,validation}.py`, yet `scipy` is **absent from `pyproject.toml` `[project].dependencies`** (currently satisfied only transitively via `scikit-learn`/`shap`).
  2. **Unused dead dependency (`boto3>=1.35.0`)**: Listed in `pyproject.toml:8`, but `grep -rn "boto3" src/ eval/ tests/` returns **zero references** (runtime Bedrock code was removed in V2.1; only documented in `docs/aws-deployment.md`).
  3. **Missing CI quality gates**: No coverage collection (`pytest-cov` absent from `dev` group), no `docker compose config --quiet` check, no `git diff --check`, no `eval/benchmark_v28.py` smoke regression, and no frontend ESLint/Vitest step.
  4. **Frontend bundle size**: `frontend/src/App.tsx` statically imports both `RiskBatchPage` and `CopilotPage` (zero `React.lazy` calls on `05782e8`), producing the ~935 kB Vite bundle warning noted in `docs/audit/api_isolation_integration.md` (addressed by parallel frontend-split work).

---

## 6. Test Suite Distribution & Module Coverage Audit

Because `pytest-cov` and `coverage` are **not installed** in the existing `.venv` (and installing packages is prohibited), we measured:
1. Exact test execution on the CI synthetic fixture pipeline (`prepare_dataco` -> `train` -> `optimizer` -> `rag.index --force-local` -> `eval_rag`) in an isolated temp workspace;
2. Per-module executable statement coverage across `src/` via Python stdlib `sys.settrace` paired with AST executable statement line counting;
3. Execution of the new `tests/test_v28_engineering.py` robustness suite.

### Test Suite Results

| Scope | Files | Collected | Passed | Skipped | Failed | Duration |
|---|---:|---:|---:|---:|---:|---:|
| Existing suite (`tests/test_*.py` on CI synthetic fixture) | 15 | 110 | **81** | 29 | 0 | 10.64 s |
| New V2.8 suite (`tests/test_v28_engineering.py`, standalone) | 1 | 55 | **55** | 0 | 0 | 1.76 s |
| **Combined** | **16** | **165** | **136** | **29** | **0** | — |

> **Why 29 existing tests skip on CI fixture**: Tests guarded by `public_data_available` (e.g., `test_dispatch.py`, `test_stochastic.py`, `test_validation.py`, `test_remediation.py`, `test_cvar_stress.py`, `test_cvar_isolation.py`) skip when `data_source != "kaggle_dataco_real_csv"`.

### Per-Module Statement Coverage (`sys.settrace` during CI-fixture `pytest`)

> **Methodology Note**: `sys.settrace` starts immediately before `pytest.main(["tests"])`. Top-level import/class/def lines of modules imported prior to trace activation and code executed inside subprocess pipeline setup (`src/ml/train.py`, `src/rag/index.py`) are conservatively excluded from hits. Numbers therefore represent **lower-bound runtime execution coverage** under CI fixture mode.

| Module | Executed / Statements | Coverage | Assessment |
|---|---:|---:|---|
| `src/config.py` | 33 / 35 | **94.3%** | High |
| `src/reasoning/optimizer.py` | 296 / 315 | **94.0%** | High |
| `src/ml/predict.py` | 100 / 107 | **93.5%** | High |
| `src/ml/causal_ipw.py` | 113 / 124 | **91.1%** | High |
| `src/rag/retriever.py` | 120 / 135 | **88.9%** | High |
| `src/agent/copilot.py` | 85 / 107 | **79.4%** | Good |
| `src/data/leakage_audit.py` | 33 / 51 | **64.7%** | Moderate |
| `src/reasoning/cvar_weight_diagnostic.py` | 322 / 500 | **64.4%** | Moderate |
| `src/reasoning/validation.py` | 318 / 509 | **62.5%** | Moderate |
| `src/agent/providers.py` | 76 / 132 | **57.6%** | Moderate (OpenAI online branch untested offline) |
| `src/reasoning/cvar_stress.py` | 270 / 483 | **55.9%** | Moderate (public-CSV tests skipped in CI) |
| `src/reasoning/sensitivity.py` | 57 / 112 | **50.9%** | Moderate |
| `src/data/prepare_dataco.py` | 69 / 156 | **44.2%** | Low (main CLI runs in pipeline smoke, not pytest) |
| `src/reasoning/stochastic.py` | 97 / 223 | **43.5%** | Low in CI (real-CSV tests skipped) |
| `src/reasoning/dispatch.py` | 48 / 142 | **33.8%** | Low in CI (real-CSV tests skipped) |
| `src/reasoning/cvar_isolation.py` | 28 / 100 | **28.0%** | Low in CI (real-CSV tests skipped) |
| `src/reasoning/isolation_ablation_support.py` | 28 / 100 | **28.0%** | Low in CI |
| `src/api/main.py` | 65 / 266 | **24.4%** | **Gap** (improved by new `test_v28_engineering.py` hitting all 18 routes & error paths) |
| `src/reasoning/cvar_interactive.py` | 4 / 17 | **23.5%** | Low (mocked in `test_cvar_api.py`) |
| `src/ml/train.py` | 30 / 128 | **23.4%** | Runs in CI smoke step rather than unit tests |
| `src/reasoning/remediation.py` | 137 / 646 | **21.2%** | Low in CI (real-CSV tests skipped) |
| `src/reasoning/remediation_ablation_support.py` | 126 / 647 | **19.5%** | Duplicated ablation helper |
| `src/rag/index.py` | 21 / 110 | **19.1%** | Runs in CI smoke step |
| `src/reasoning/provenance.py` | 16 / 98 | **16.3%** | **Gap** (now directly tested in `test_v28_engineering.py`) |
| `src/reasoning/cvar_ablation_support.py` | 39 / 483 | **8.1%** | Duplicated ablation helper |
| **Total (`src/`, 25 non-empty modules)** | **2,531 / 5,726** | **44.2%** | Add `pytest-cov` in dev group & unit-test `api/main.py`, `provenance.py`, and synthetic-panel remediation paths |

---

## 7. Reproducible Performance Benchmark Results

Executed via `python -m eval.benchmark_v28` (output saved to [v28_benchmark_05782e8.json](v28_benchmark_05782e8.json), total suite runtime `12.18 s`, isolated ephemeral temp workspace using `synthetic_dataco_schema_fallback` 12,000 orders / 11,999 unique orders, `seed=42`, Apple M4 Pro 12c / 48 GB RAM, Python 3.11.18):

- **Bootstrap timings**: `prepare_dataco` **232.93 ms**, `train_and_evaluate` (4 models + isotonic calibration) **772.82 ms**, `rag_index` (`chromadb:all-MiniLM-L6-v2` local ONNX) **299.04 ms** (`total_bootstrap_ms = 2,028.04 ms`).

### 7.1 FastAPI Core Endpoint Latency (`TestClient`, ASGI in-process)

| Endpoint | Input Scale | Iter | Mean (ms) | p50 (ms) | p95 (ms) | Max (ms) | Throughput (req/s) |
|---|---|---:|---:|---:|---:|---:|---:|
| `GET /api/health` | Stateless health + artifact meta | 30 | 1.264 | **1.233** | **1.503** | 1.580 | 791.36 |
| `GET /api/orders?limit=50` | 500 cached scored orders, page 50 | 20 | 1.348 | **1.305** | **1.566** | 1.588 | 742.00 |
| `GET /api/cvar-isolation/summary?source=frozen` | 5×6 frozen matrix (147d) + finite check | 20 | 1.757 | **1.691** | **2.023** | 2.028 | 569.22 |
| `POST /api/optimize/batch` | N=30, budget=$250, 4 constraints, no sens. | 15 | 17.853 | **17.881** | **18.580** | 18.858 | 56.01 |
| `GET /api/orders/{order_id}/inspect` | 1 order: XGBoost + TreeSHAP + CFs | 20 | 26.238 | **26.429** | **28.056** | 28.422 | 38.11 |
| `POST /api/orders/inspect` | 1 custom order: validate + XGB + SHAP | 20 | 28.830 | **26.254** | **29.771** | 75.718 | 34.69 |
| `POST /api/copilot/chat` (offline) | Lookup + SHAP + CP-SAT + Hybrid RAG | 12 | 52.203 | **51.659** | **54.985** | 56.082 | 19.16 |
| `GET /api/cvar-stress/simulate` (`mode=legacy`) | Stratified 22d + HiGHS S=64 + 3-policy CP-SAT | 5 | 130.498 | **130.119** | **132.146** | 132.316 | 7.66 |
| `GET /api/cvar-stress/simulate` (`mode=isolated`) | Uncached `lock_policy()` + 22d + 3-policy CP-SAT | 3 | 1,152.266 | **1,160.396** | **1,162.047** | 1,162.230 | 0.87 |

### 7.2 Prescriptive Optimizer Kernel Latency (Direct Python Calls)

| Solver Kernel | Problem Scale | Iter | Wall Mean (ms) | Wall p50 (ms) | Wall p95 (ms) | Solver-Only p50 (ms) | Wall Max (ms) |
|---|---|---:|---:|---:|---:|---:|---:|
| OR-Tools CP-SAT (`batch_30`) | N=30 orders, 4 tiers, 4 constraint families | 15 | 7.541 | **7.515** | **8.511** | **2.082** | 8.602 |
| OR-Tools CP-SAT (`batch_100`) | N=100 orders (API max), 4 tiers, 4 constraints | 10 | 13.000 | **12.923** | **13.429** | **6.288** | 13.458 |
| HiGHS CVaR95 MILP (`S=64, α=0.50`) | 6 Stage-1 (4 int + 2 cont) + 960 Stage-2 vars | 15 | 10.669 | **10.711** | **10.940** | **10.650** | 11.045 |
| HiGHS CVaR95 MILP (`S=64, α=0.85`) | 6 Stage-1 (4 int + 2 cont) + 960 Stage-2 vars | 15 | 10.647 | **10.628** | **10.843** | **10.580** | 10.894 |
| HiGHS CVaR95 LP (`N=147`) | 148 LP vars (`abs_diff vs closed-form = 0.0`) | 30 | 0.745 | **0.720** | **0.877** | 0.004 *(closed-form)* | 0.906 |

### Performance Engineering Insight
- **Core kernels are fast**: CP-SAT solves N=100 orders to provable `OPTIMAL` in **6.29 ms** solver time (**12.92 ms** wall), and HiGHS solves the S=64 two-stage Rockafellar-Uryasev MILP in **10.65 ms** (with warm scenario ensemble).
- **Verified Latency Bottleneck**: `GET /api/cvar-stress/simulate?mode=isolated` is **8.9× slower** than `mode=legacy` (**1,160.40 ms** vs **130.12 ms** p50 on the 22-day synthetic slice, and ~4.6 s on 37-day public DataCo per `api_isolation_integration.md`) because `src/reasoning/cvar_interactive.py:16` invokes `lock_policy(...)` from scratch on every HTTP request (re-reading CSVs, re-fitting rates, rebuilding the 64-scenario ensemble, and re-scoring all 3 validation candidates). Caching `lock_policy` keyed by `(processed_path, raw_path, mtime_ns)` will cut isolated interactive latency by ~85%.

---

## 8. Input Validation, Logging & Error Handling Audit

### 8.1 Data Input Validation
- **Strengths**:
  - `validate_orders()` (`src/api/main.py:61–84`) checks empty batches, missing features, NaNs, duplicate `order_id`, non-empty text categoricals, deterministic `Shipping Mode -> Days for shipment (scheduled)` parity, finite numeric bounds (`[-1e10, 1e10]`), `order_hour in 0..23`, and `Sales >= 0`.
  - Pydantic request models enforce `batch_size ∈ [1, 100]`, `total_budget ∈ [0, 5000]`, `penalty_multiplier ∈ [0.01, 1.0]`, ISO date regex on `replay_day`, `allow_inf_nan=False` on `severity`/`cvar_alpha`, and CSV text cap at 2 MB.
- **Gaps**:
  - `POST /api/orders/inspect` accepts raw `dict[str, Any]` (returns 400 if `Shipping Mode` missing, 422 via `validate_orders` for other columns — inconsistent 400 vs 422 contract).
  - `POST /api/orders/upload` silently truncates batches exceeding 500 rows (`df = df.head(500).copy()`, `src/api/main.py:322`) without appending a warning to `warnings[]`.

### 8.2 Logging & Error Handling
- **Zero structured logging in `src/`**: `grep -rn "import logging\|logging\." src/` returns **0 matches**; instead, `src/` contains **15 raw `print()` calls** (`src/data/prepare_dataco.py`, `src/ml/train.py`, `src/ml/causal_ipw.py`, `src/rag/index.py`, `src/rag/retriever.py`, `src/reasoning/optimizer.py`).
- **Missing API middleware & exception handlers**:
  - No `X-Request-ID` correlation middleware or structured request/latency/status JSON logging.
  - No global `@app.exception_handler(Exception)` to guarantee consistent JSON error envelopes and prevent raw `Internal Server Error` responses.
  - **Verified Uncaught HTTP 500 Leaks** (reproduced in isolated temp test):
    1. `GET /api/remediation/{day}` (`src/api/main.py:501–511`): Calls `load_enriched_test_orders_by_day()` without `try/except FileNotFoundError` -> returns **HTTP 500** when processed splits/raw CSV are absent (whereas `/api/dispatch/{day}` and `/api/stochastic/{day}` cleanly catch `FileNotFoundError` and return **HTTP 503**).
    2. `POST /api/copilot/chat` (`src/api/main.py:451–459`): Calls `run_copilot_chat()` -> `get_predictor()` without catching `FileNotFoundError` when `xgb_calibrated_bundle.joblib` is missing -> returns **HTTP 500** instead of **HTTP 503**.
- **CORS Hardening**: `src/api/main.py:52–58` sets `allow_origins=["*"]` with `allow_credentials=True`. For production deployments, restrict `allow_origins` via an environment variable (e.g. `CORS_ALLOW_ORIGINS`) and disable `allow_credentials` when wildcard origins are used.

---

## 9. Model & Experiment Version Tracking Audit

Audited all 19 JSON files in `docs/audit/` and 8 tracked JSON files in `artifacts/`:

| Category | Files | Metadata Present | Gap |
|---|---:|---|---|
| **V2.4 Provenance Envelope** (`provenance.py`) | 4 (`stochastic.json`, `validation.json`, `remediation.json`, `cvar_stress.json`) | `experiment_version="v2.4"`, `version="2.4.0"`, `data_digest` (SHA-256), `load_source`, `generated_at_utc` | Strong; does not record `git_commit` or library versions |
| **95a77d0 Isolated/Ablation Audits** | 5 (`cvar_isolation_95a77d0.json`, `isolation_reference_ablation.json`, `cvar_weight_diagnostic_95a77d0.json`, `policy_ablation_95a77d0.json`, `sensitivity_95a77d0.json`) | `base_commit="95a77d0"`, `runtime_seconds`; `cvar_isolation` also records `source_files` SHA-256, `order_ids_sha256`, `optimization_ensemble_sha256` | Does not embed `provenance.py`'s `experiment_version`/`version`/`generated_at_utc` envelope |
| **Legacy / Earlier Audit JSONs** | 10 (`causal_ipw_report.json`, `dispatch.json`, `example.json`, `legacy.json`, `rag_eval_report.json`, `replay.json`, `replay_ablation_95a77d0.json`, `risk.json`, `rolling.json`, `summary.json`) | Domain payload only | No provenance envelope (`experiment_version`, `base_commit`, or `data_digest`) |
| **Model & Prep Metadata** (`artifacts/`) | `model_metrics.json`, `data_prep_report.json`, `shipping_mode_schedule_map.json` | `trained_at`, `prepared_at`, split counts, leakage pass flag | `model_metrics.json` omits `git_commit`, `data_digest`, `bundle_sha256`, and `xgboost`/`sklearn` versions |
| **Package/API Version Strings** | `pyproject.toml`, `src/api/main.py`, `frontend/package.json` | All aligned at `2.4.0` | Ready for synchronized version bump at V2.8 release |

---

## 10. Synthetic / CI Demo Dataset Audit

- **Generator**: `src/data/prepare_dataco.py:_generate_exact_schema_fallback(n_orders=12_000, seed=42)`.
- **Verified Properties** (tested in `tests/test_v28_engineering.py`):
  - Produces exact Kaggle DataCo column schema including post-outcome columns (`Days for shipping (real)`, `Delivery Status`, `shipping date (DateOrders)`) so both leakage blacklisting and downstream delay-rate modules are exercisable.
  - Injects multi-item label-conflict orders (1 dropped in default 12,000-order run -> 11,999 clean unique orders: 8,399 train / 1,800 val / 1,800 test) to exercise conflict filtering end-to-end.
  - Zero NaN primary keys (`Order Id`, `order_id`), strictly deterministic `Shipping Mode -> Days for shipment (scheduled)` mapping (`{Same Day: 0, First Class: 1, Second Class: 2, Standard Class: 4}`), and monotonic chronological split timestamps with zero ID overlap.
  - Persists 500 recent orders + 4 shipping options into SQLite with indexes on `order_id` and `Market`.
- **SOP Demo Corpus**: `data/sops/` contains 6 markdown SOP files (`SOP-01` through `SOP-06`), cleanly parsed into 18 cited sections and indexed offline by local Chroma ONNX (`all-MiniLM-L6-v2`) + TF-IDF fallback in `299 ms`.
- **Gap**: Because `src/reasoning/dispatch.py:90` hard-checks `prep["data_source"] == "kaggle_dataco_real_csv"`, the synthetic CI fixture cannot exercise `/api/dispatch/{day}`, `/api/stochastic/{day}`, or `/api/remediation/{day}` in CI without a separate test-fixture mode (accounting for all 29 skipped tests in CI).

---

## 11. Prioritized Integration Fix Backlog (For Post-Merge Hardening)

| Priority | Target File(s) | Concrete Defect & Fix |
|---|---|---|
| **P0** | `src/api/main.py:501-511`, `src/api/main.py:451-459` | Wrap `GET /api/remediation/{day}` and `POST /api/copilot/chat` `FileNotFoundError` paths to return HTTP `503` instead of uncaught HTTP `500`. |
| **P0** | `nginx.conf` | Add `client_max_body_size 3m;` (align with FastAPI's 2 MB CSV upload limit) and `proxy_read_timeout 120s;` for long stress simulations. |
| **P0** | `.dockerignore`, `Dockerfile.backend`, `scripts/docker_entrypoint.sh` | Add `.dockerignore`; switch `uv run` to `uv run --no-sync` (or direct `.venv/bin` invocation) and add a non-root `USER`. |
| **P1** | `src/reasoning/cvar_interactive.py:16` | Cache `lock_policy(...)` keyed by split/raw file mtimes + `n_scenarios` to cut `GET /api/cvar-stress/simulate?mode=isolated` p50 from ~1,160 ms down to ~150 ms. |
| **P1** | `src/api/main.py` & `src/**/*.py` | Introduce Python `logging` (JSON/structured formatter), `X-Request-ID` middleware, global exception handler, and replace 15 raw `print()` calls. |
| **P1** | `pyproject.toml` | Explicitly declare `scipy` in `[project].dependencies`; remove unused `boto3`; add `pytest-cov` to `[dependency-groups].dev`. |
| **P1** | `src/api/main.py` | Add OpenAPI `tags`, missing 7 route descriptions, typed Pydantic `response_model`s, request `examples`, declared `400/404/503` responses, and explicit truncation warning when `upload_and_score_orders` caps >500 rows. |
| **P2** | `src/api/main.py:52-58` | Replace `allow_origins=["*"]` + `allow_credentials=True` with env-configured `CORS_ALLOW_ORIGINS`. |
| **P2** | `src/ml/train.py`, `src/reasoning/provenance.py` | Embed `git_commit`, `data_digest`, `bundle_sha256`, and ML library versions into `artifacts/model_metrics.json`. |
| **P2** | `.github/workflows/ci.yml`, `Dockerfile.frontend` | Align Node version (20 vs 22); add `docker compose config --quiet`, `git diff --check`, coverage threshold, and `python -m eval.benchmark_v28 --api-iterations 5 --solver-iterations 3` smoke step. |
