# Release QA & Documentation Consistency Audit (`05782e8`)

- **Baseline commit**: `05782e8` (`origin/main`, incorporating `63eecdb`, `b5ea384`, `8e860e6`, `05782e8` on top of `95a77d0`)
- **Scope**: End-to-end Orca embedded browser verification of the built `05782e8` frontend + live FastAPI service, refreshed screenshot capture (`docs/audit/cvar-*.png`), and cross-document consistency audit across `README.md`, `docs/Technical-Report.md`, and `docs/audit/*.md`.
- **Environment discipline**: Zero packages installed; reused existing `.venv`, `frontend/node_modules` (temporary symlink removed after build), and public DataCo splits. Isolated temporary loopback ports (`127.0.0.1:18775` backend, `127.0.0.1:18776` static production bundle + `/api` proxy) and temporary scratch artifacts/DB were stopped and cleaned up immediately after verification.

---

## 1. Production Build & Live HTTP Contract Checks

- **Frontend production build**: `npm --prefix frontend run build` (`tsc -b && vite build`) succeeded cleanly in `1.16 s`, transforming `2,213` modules (`dist/assets/index-*.js` `935.44 kB` / `269.24 kB` gzip; existing Vite `>500 kB` advisory warning unchanged).
- **Live HTTP probes against `127.0.0.1:18776` → `127.0.0.1:18775`**:
  - `GET /api/health` → `200 OK` (`version: "2.4.0"`, `llm_effective_mode: "offline"`, `data_source: "kaggle_dataco_real_csv"`, `model_ready: true`, `db_ready: true`).
  - `GET /api/cvar-isolation/summary?source=frozen` → `200 OK`.
  - `GET /api/cvar-isolation/summary?source=rebuilt` → `503 Service Unavailable` (missing rebuilt artifact; no legacy fallback).
  - `GET /api/cvar-stress/summary?source=frozen` → `200 OK` (`audit_mode: "legacy_simulation"`).

---

## 2. Orca Embedded Browser Interactive Regression (`05782e8`)

Executed in Orca's built-in browser at `1440×960` viewport (`deviceScaleFactor=2`) against `http://127.0.0.1:18776/`:

### 2.1 Default Isolated View (`isolated_retrospective`, `frozen_docs_audit`, `α = 0`)
- **Provenance banner verified**:
  - `isolated_retrospective · frozen_docs_audit · retrospective public DataCo reanalysis; not new external validation`
  - `Validation-selected α=0. 相同预订，风险权重无额外增益 / Identical bookings; no added benefit from risk weights.`
  - Split counts displayed: `train: 2015-01-02 → 2017-03-07, 796 days / 45467 orders`; `validation: 2017-03-17 → 2017-09-04, 172 days / 9817 orders`; `test: 2017-09-06 → 2018-01-30, 147 days / 9766 orders`.
  - Explicit negative-finding notice displayed: cancellation costs exceed heuristic; demand-surge margin remains negative.
- **All 5 corrected English scenario button labels verified**:
  1. `Nominal (Baseline)`
  2. `Demand Surge (1.56×/2.20×)` *(corrected from `+50%/+100%`)*
  3. `Slot Reduction (-50%)` *(corrected from `-20%/-40%`)*
  4. `Freight Rate Spike`
  5. `Sailing Cancellation`
- **Full matrix numeric fidelity**: All **210 / 210 displayed cells** (6 policies × 7 metrics × 5 scenarios) matched live `/api/cvar-isolation/summary?source=frozen` within display rounding (`max_abs_diff = 0.004`, threshold `≤ 0.005`, **0 mismatches**):

| Scenario (`validation_selected`, `α = 0`) | Button Label | Mean Cost/d | CVaR95/d | Fulfilled % | Net Margin % | Gross Margin Δ |
|---|---|---:|---:|---:|---:|---:|
| `nominal` | Nominal (Baseline) | $19,279.31 | $67,741.43 | 98.20% | 8.67% | -11.67 pp |
| `demand_surge` | Demand Surge (1.56×/2.20×) | $35,657.20 | $147,961.34 | 85.54% | -0.23% | -20.58 pp |
| `slot_reduction` | Slot Reduction (-50%) | $20,591.27 | $74,674.32 | 95.44% | 2.46% | -17.88 pp |
| `freight_rate_spike` | Freight Rate Spike | $19,079.14 | $67,705.28 | 98.00% | 9.62% | -10.72 pp |
| `sailing_cancellation` | Sailing Cancellation | $20,901.41 | $78,403.97 | 85.16% | 0.99% | -19.35 pp |

- **Missing rebuilt source check**: Switching `Artifact source` to `Rebuilt` rendered a `role="alert"` error explicitly stating `No legacy fallback.` and removed the matrix (`hasTable = false`). Restoring `Frozen` restored the full 147-day matrix.

### 2.2 Legacy Historical Simulation Switch (`legacy_simulation`, `frozen_docs_audit`)
- Switching `Audit mode` to `历史模拟 / Legacy test-informed simulation`:
  - Displayed explicit historical warning: `legacy_simulation · frozen_docs_audit · Historical simulation: test orders informed reservation optimization; not isolated validation`.
  - Cleared the prior isolated custom simulation cards immediately (`legacy_cleared_prev_sim = true`).
  - Displayed all 5 corrected scenario labels and matched all **175 / 175 displayed cells** (5 policies × 7 metrics × 5 scenarios) against `/api/cvar-stress/summary?source=frozen` (`max_abs_diff = 0.0041`, **0 mismatches**).
  - Key legacy `cvar95_balanced` figures confirmed distinct from isolated: `demand_surge` `$34,778.10` mean / `$141,324.30` CVaR95 / `0.25%` net margin; `sailing_cancellation` `$20,861.68` mean / `$78,236.23` CVaR95 / `1.18%` net margin.

### 2.3 37-Day Custom Stress Simulation (`demand_surge`, `severity = 1.0`, `α = 0.5`)
- Both modes returned HTTP `200` and kept the frozen 147-day matrix heading (`P2 CVaR95 Risk-Averse Optimization & Extreme Stress Matrix (147 Days)`) intact alongside the explicit `37-day slice; custom α and severity do not update the frozen 147-day audit or validation selection.` notice:
  - **Isolated (`mode=isolated`)**: No Remediation `Mean $44636 · CVaR95 $169449 · Unfulfilled 52.78% · Margin Δ -35.00 pp`; Static Heuristic `Mean $40497 · CVaR95 $150568 · Unfulfilled 26.82% · Margin Δ -24.37 pp`; Custom CVaR (α=0.5) `Mean $39648 · CVaR95 $151085 · Unfulfilled 18.35% · Margin Δ -22.19 pp`.
  - **Legacy (`mode=legacy`)**: No Remediation `Mean $42015 · CVaR95 $167412 · Unfulfilled 50.02% · Margin Δ -33.94 pp`; Static Heuristic `Mean $37877 · CVaR95 $151557 · Unfulfilled 22.62% · Margin Δ -22.75 pp`; Custom CVaR (α=0.5) `Mean $37194 · CVaR95 $150101 · Unfulfilled 13.87% · Margin Δ -20.91 pp`.
- **Browser console errors**: `0`.

---

## 3. Refreshed Screenshots Verification

All four screenshots in `docs/audit/` were recaptured from the live `05782e8` build and visually inspected:

| Screenshot | Dimensions | Visual Inspection Result |
|---|---:|---|
| [cvar-isolated.png](cvar-isolated.png) | 1440×436 | Shows `Isolated retrospective` + `Frozen` selectors and `isolated_retrospective · frozen_docs_audit` scope line; cropped cleanly above local filesystem path (zero path leak). |
| [cvar-isolated-custom.png](cvar-isolated-custom.png) | 1440×960 | Shows updated `Demand Surge (1.56×/2.20×)` and `Slot Reduction (-50%)` buttons, 6-row `Sailing Cancellation` matrix, and 37-day isolated custom simulation cards cleanly separated from the 147-day matrix; zero path leak. |
| [cvar-legacy.png](cvar-legacy.png) | 1440×436 | Shows `Legacy test-informed simulation` + `Frozen` selectors and `Historical simulation: test orders informed reservation optimization; not isolated validation` warning; cropped cleanly above local filesystem path (zero path leak). |
| [cvar-legacy-custom.png](cvar-legacy-custom.png) | 1440×960 | Shows updated `Demand Surge (1.56×/2.20×)` and `Slot Reduction (-50%)` buttons, 5-row legacy `Sailing Cancellation` matrix, and 37-day legacy custom simulation cards cleanly separated from the 147-day matrix; zero path leak. |

---

## 4. Documentation & Code Consistency Audit

| Item | Checked Locations | Finding | Resolution / Recommendation |
|---|---|---|---|
| `docs/demo/` directory | Repository `docs/` | `docs/demo/` does not exist on `05782e8`. | No edits needed; recorded as N/A. |
| V2.5 audit coverage in `README.md` | `README.md` vs `docs/Technical-Report.md` & `docs/audit/*_95a77d0.md` | `README.md` (last updated in `63eecdb`) omitted links/summaries for `policy_ablation_95a77d0.md`, `replay_ablation_95a77d0.json`, `cvar_weight_diagnostic_95a77d0.md`, `sensitivity_95a77d0.md`, and `/api/cvar-isolation/summary?source=frozen` in the local-demo endpoint list, and did not tag `cvar_stress.json` as legacy in the evidence table. | **Fixed in `README.md`**: synced evidence table, intro links, and local-demo endpoint list to match `05782e8`. |
| Numerical alignment across audits & Technical Report | `docs/Technical-Report.md` vs `cvar_isolation_95a77d0.md`, `policy_ablation_95a77d0.md`, `cvar_weight_diagnostic_95a77d0.md`, `sensitivity_95a77d0.md`, `replay_ablation_95a77d0.json` | **Consistent**: all split dates/counts, isolated α=0 metrics, A–G ablation metrics (`D→E -$686.37/d`, `E=F=G`), cross-run nominal reconciliation (`$19,279.31` / `$19,276.92` / `$19,277.59`), diagnostic corner/counterfactual thresholds (`α*=0.5766`, `$1,250` budget, `spot=0/2/3` under tail cancellation), and all 6 sensitivity sign-reversal brackets match exactly. | Verified; no discrepancies. |
| UI scenario labels vs backend JSON `scenario_label` | `frontend/src/components/RemediationStressPanel.tsx` vs `src/reasoning/cvar_stress.py`, `docs/audit/cvar_stress.json`, `docs/audit/cvar_isolation_95a77d0.json` | Frontend buttons show `Demand Surge (1.56×/2.20×)` and `Slot Reduction (-50%)`, matching `_day_shock_kwargs()` (`1.0 + 0.56*sev` / `1.0 + 1.20*sev` and `0.50*sev`). However, `STRESS_SCENARIOS["demand_surge"]["label"]` in `src/reasoning/cvar_stress.py` (and embedded in frozen JSONs) still reads `"Demand Surge (+65%, 2.2x Peaks)"`. | **Out of scope** (`src/` and frozen JSONs untouched); logged here so a future code pass can align `STRESS_SCENARIOS["demand_surge"]["label"]` if desired. |
| Historical screenshot note in `api_isolation_integration.md` & `Technical-Report.md` | `docs/audit/api_isolation_integration.md:52`, `docs/Technical-Report.md:7` | `api_isolation_integration.md` (written prior to this QA pass) notes that stored screenshots still had old labels and no post-fix browser rerun had occurred; `Technical-Report.md` links to it for browser verification. | **Out of scope** (`docs/Technical-Report.md` untouched); superseded by this `release_qa_05782e8.md` record and refreshed `docs/audit/cvar-*.png`. |
| Package / API / UI / Report version strings | `pyproject.toml`, `frontend/package.json`, `src/api/main.py`, `frontend/src/App.tsx`, `frontend/src/i18n.tsx`, `docs/Technical-Report.md`, `README.md` | All package manifests, FastAPI `/api/health`, UI header/welcome strings, and `Technical-Report.md` line 9 currently remain at `2.4.0` / `V2.4`. | **Out of scope** for this QA pass; before tagging `v2.5.0`, align `pyproject.toml`, `uv.lock`, `frontend/package*.json`, `src/api/main.py`, `frontend/src/{App,i18n}.tsx`, `README.md` H1, and `docs/Technical-Report.md` header to `2.5.0` / `V2.5` in a dedicated release-bump commit. |
