# Changelog

All notable changes to **ChainCopilot** are documented in this file. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). All quantitative metrics are traced to frozen audit records in `docs/audit/` and [v30_report_factcheck.md](docs/audit/v30_report_factcheck.md).

---

## [3.0.0] - 2026-12-29

### Added

- **Six-Page Maritime Precision Workbench (V2.7 → V3.0.0 UI Craft)**:
  - Refactored the frontend SPA into six lazy-loaded, multilingual (`en`, `zh-CN`, `zh-TW`, `ja`, `es`) pages under the unified **Maritime Precision Instrument** design system (`Executive Overview`, `Shipment Operations`, `Risk Intelligence`, `Decision Optimizer`, `Simulation Lab`, `AI Copilot`).
  - Added **3 one-click disruption demo scenarios** (`Capacity Shortage`, `Demand Surge`, `Sailing Cancellation`) on `Executive Overview` with structured 5-part human-approval packets, deep links to operational workbenches, and the **10-step export freight forwarding workflow** (incorporating the LCL customs manifest gate).
  - Achieved Round 7 independent UI sign-off (**`APPROVED`**, [ui_signoff_codex.md](docs/audit/ui_signoff_codex.md)) with 7 final desktop captures (`docs/audit/v3-final-01-overview.png` through `v3-final-06-copilot.png`), zero console/HTTP errors across 13 live API classes, complete `zh-TW` localization parity, sanitized error-path handling, and verified responsive LCL operation across `320px–1920px` (`30/30` interactions + `201`-width sweep, min SVG label `12.80px`, desktop **72/28** canvas-inspector split at `829.44 / 322.56 px`; [v3-lcl-responsive/README.md](docs/audit/v3-lcl-responsive/README.md)).
- **De-Branded Freight Domain Modules (V2.6)**:
  - **Carrier Capacity & Slot Radar** (`src/reasoning/carrier_slot_radar.py`, `src/api/radar_routes.py`, `CarrierSlotRadarPanel.tsx`, [v26_carrier_slot_radar_05782e8.md](docs/audit/v26_carrier_slot_radar_05782e8.md)): Read-only monitoring contract (`read_only_monitoring=True`, `auto_booking_enabled=False`) over synthetic carrier codes (`OCEAN-ALPHA`–`OCEAN-DELTA`), UN/LOCODE & equipment canonicalization, 30m alert cooldown, `22:00–08:00` quiet-hours audio muting, `[3, 5, 7, 10]` min progressive HTTP 429 backoff, and multi-factor alternate carrier ranking (`35% / 30% / 20% / 15%`).
  - **LCL 3D Container Consolidation Studio** (`src/reasoning/lcl_consolidation.py`, `src/api/lcl_routes.py`, `LclConsolidationStudio.tsx`, [v26_lcl_consolidation_05782e8.md](docs/audit/v26_lcl_consolidation_05782e8.md)): Deterministic 3D extreme-point bin packing (`space`, `safety`, `efficiency`) for ISO `20GP`/`40GP`/`40HQ` containers with rear-door aperture clearance, transitive vertical load DAG, Center-of-Gravity safety auditing, CTU Code Annex 7 §2.3.8 dunnage recommendations, interactive 3D isometric + 2D orthographic SVG blueprints, and synthetic LCL-vs.-FCL breakeven calculator (`13.85 / 24.91 / 27.12 W/M`).
  - **Anonymous Practitioner Validation Guide** (`docs/industry/`): Finalized 5–10 minute bilingual anonymous ocean freight forwarding validation questionnaire ready for offline field administration (**0 interviews collected to date**).
- **V2.6 Prescriptive & Forecasting Research Audits**:
  - **Tail Sailing-Cancellation Prior & HiGHS Strict-Gap Study** ([tail_cvar_05782e8.md](docs/audit/tail_cvar_05782e8.md)): Verified that enforcing `mip_rel_gap=0.0` eliminates `8/45` suboptimal default HiGHS solutions at `+1.45 ms` overhead; showed relaxing `ub_standby = 100` turns `demand_surge` margin positive (`+0.51%` to `+1.00%` vs `-0.23%`), while documenting that `0/15` regimes beat the static heuristic under `sailing_cancellation`.
  - **Causal Rolling Forecast, Clean Capacity Attribution & Intraday Online Arrival Audit** ([forecast_ablation_05782e8.md](docs/audit/forecast_ablation_05782e8.md)): Proved via forecast-free `D+_cap`/`D+_half` controls that **100.00%** of `E - D` cost savings (`-$100,896.23` nominal) comes from paid standby capacity and **0.00%** from V2.5's 63-day mean forecast; quantified the asymmetric newsvendor shortage paradox (`seasonal_ewma`/`lag_ridge`/`lag_poisson` cut MAE `6.479 → 5.548–6.145` but add `+$31.36` to `+$109.53/d` in stress); verified 5-fold expanding walk-forward stability; and exposed `+$2,365.73/d` (`-12.30 pp` fulfillment) intraday sequential arrival degradation vs. same-day batch oracle.
- **V3.0.0 Research Report, Release Notes & Application Portfolio Kit**:
  - Finalized the 11-section applied research paper [docs/Technical-Report-V3.md](docs/Technical-Report-V3.md) and its 112+8 metric provenance audit [docs/audit/v30_report_factcheck.md](docs/audit/v30_report_factcheck.md).
  - Added executive release notes [docs/RELEASE_NOTES_V3.0.0.md](docs/RELEASE_NOTES_V3.0.0.md) and the three-part application portfolio kit under `docs/portfolio/`: [demo_video_script_v3.md](docs/portfolio/demo_video_script_v3.md), [portfolio_case_study_v3.md](docs/portfolio/portfolio_case_study_v3.md), and [masters_interview_defense_qa.md](docs/portfolio/masters_interview_defense_qa.md).
  - Added layered system architecture specification [docs/architecture/system_architecture.md](docs/architecture/system_architecture.md) and reproducible latency benchmark harness (`eval/benchmark_v28.py`).

### Changed & Hardened (V2.8 Engineering Integration)

- **API Surface & OpenAPI 3.1**: Mounted LCL and Slot Radar routers into `src/api/main.py`, expanding `/openapi.json` from `18` to **26 paths** across **7 semantic tags** with typed response models, request examples, explicit `400`/`404`/`503` declarations, and CSV `> 500`-row truncation warnings ([v27_v28_fullstack_integration.md](docs/audit/v27_v28_fullstack_integration.md)).
- **Isolated Simulation Latency (`10.7×` Faster)**: Added fingerprint-keyed `@lru_cache` around `lock_policy` (`st_ino`, `st_mtime_ns`, `st_size` of train/val/raw files, strictly excluding `test.csv`), reducing `GET /api/cvar-stress/simulate?mode=isolated` p50 from **`1,160.40 ms` → `108.54 ms`** (`-90.6%`, `9.21 req/s`) on 22d synthetic parity and real DataCo 37d cold `3,196.4 ms` → warm **`595.2 ms`** (`-81.4%`; [v28_benchmark_after_hardening.json](docs/audit/v28_benchmark_after_hardening.json)).
- **Frontend Code Splitting**: Split React 19 / Vite bundle via `React.lazy` and acyclic vendor `manualChunks`, cutting entry JS by `-95.2%` (`935.44 kB → 45.17–49.76 kB`) and largest single chunk to **`305.05 kB`** (`vendor-recharts`, `0` chunk warnings; [frontend_bundle_split_05782e8.md](docs/audit/frontend_bundle_split_05782e8.md)).
- **Operational Reliability & Container Hygiene**: Replaced uncaught HTTP `500` responses on missing artifacts (`/api/remediation/{day}`, `/api/copilot/chat`) with structured HTTP `503` envelopes, added `X-Request-ID` middleware and global exception handler, replaced runtime `print()` calls with structured Python `logging`, hardened Nginx (`client_max_body_size 10m`, `proxy_read_timeout 120s`, `/openapi.json` & `/docs` proxying), added `.dockerignore`, and switched container commands to `uv run --no-sync`.
- **Full Verification**: Integrated backend test suite expanded to **`200 passed, 0 skipped, 0 failed`** (`ruff` `0` errors); `README.md` upgraded to V3.0.0 and fully de-branded.

### Known Limitations & Pending Offline Items

- **Anonymous Practitioner Interviews**: Questionnaire finalized; **0 interviews collected to date** (pending offline field administration).
- **Preserved Negative Research Results**: `E = F = G` corner plateau at `ub = 24`; `0/15` tail-prior configs beat static heuristic under `sailing_cancellation`; `demand_surge` margin stays `-0.23%` at `ub = 24`; causal rolling point forecasts worsen surge/slot-reduction costs; unpaced intraday online arrival adds `+$2,365.73/d`; offline English ONNX Chinese RAG Recall@3 remains `13.33%`.
- **Optional Local Ops & Metadata**: Local launchd auto-start across reboot/logout is not configured; package/API metadata strings (`pyproject.toml`, `frontend/package.json`, `src/api/main.py`) remain at `2.4.0` until final release-tag alignment so frozen audit schemas stay untouched.

---

## [2.5.0] - 2026-12-27

See [docs/releases/v2.5.0.md](docs/releases/v2.5.0.md) and [docs/audit/release_qa_05782e8.md](docs/audit/release_qa_05782e8.md).

### Added & Fixed
- Discovered and eliminated a **4,272-order test-set contamination leak** in legacy Stage-1 $\text{CVaR}_{0.95}$ booking; switched default freight stress view to strictly isolated `/api/cvar-isolation/summary?source=frozen` with HTTP `503` non-fallback behavior ([cvar_isolation_95a77d0.md](docs/audit/cvar_isolation_95a77d0.md)).
- Added seven-policy ablation `A–G` (`5,145` policy-days) with byte-for-byte deterministic two-process replay ([policy_ablation_95a77d0.md](docs/audit/policy_ablation_95a77d0.md), [replay_ablation_95a77d0.json](docs/audit/replay_ablation_95a77d0.json)).
- Added Stage-2 dual shadow-price corner diagnostic explaining the `(24, 0, 0, 0, 0)` plateau ([cvar_weight_diagnostic_95a77d0.md](docs/audit/cvar_weight_diagnostic_95a77d0.md)) and six-factor sensitivity sweep with observed sign-reversal brackets ([sensitivity_95a77d0.md](docs/audit/sensitivity_95a77d0.md)).
- Reconciled three nominal daily cost means across isolated CP-SAT (`$19,279.31`), ablation CP-SAT (`$19,276.92`), and HiGHS sensitivity (`$19,277.59`) runs in [docs/Technical-Report.md](docs/Technical-Report.md).

---

## [2.4.0] - 2026-12-20

### Added
- Delivered calibrated XGBoost delay prediction + Actionable vs. Contextual TreeSHAP + IPW/AIPW confounding audit ([risk.json](docs/audit/risk.json), [causal_ipw_report.json](docs/audit/causal_ipw_report.json)).
- Added multi-order CP-SAT batch rerouting, three-shift wave dispatch with Exact-PMF / MC-SAA equivalence (`1,084` instances, `≤ 0.50¢` rounding bound), and validation-selected vs. exploratory disclosure ([stochastic.json](docs/audit/stochastic.json), [validation.json](docs/audit/validation.json)).
- Added six-action freight exception remediation (`A–F` + tiered approval governance, [remediation.json](docs/audit/remediation.json)), archived legacy 64-scenario $\text{CVaR}_{0.95}$ stress simulation ([cvar_stress.json](docs/audit/cvar_stress.json)), and offline-first Hybrid RAG Copilot ([rag_eval_report.json](docs/audit/rag_eval_report.json)).
