# ChainCopilot V3.0.0 Release Notes

- **Release Date**: `2026-12-29`
- **Milestone Scope**: Full-stack upgrade from `V2.4/V2.5` (`05782e8` → `190483a` + integrated V2.6–V3.0.0 branches) uniting new prescriptive/forecasting research audits, de-branded ocean freight domain modules, V2.8 P0/P1 engineering hardening, the six-page **Maritime Precision** workbench, an 11-section applied research report, and an application portfolio kit.
- **Study Boundary**: Retrospective reanalysis of the public Kaggle DataCo dataset paired with illustrative Tianjin–Europe sample tariffs and synthetic carrier/cargo presets. No proprietary employer records, live carrier connections, automated booking execution, or realized enterprise profit claims are represented.

---

## 1. Upgrade Overview: V2.4/V2.5 → V3.0.0

| Pillar | V2.4 / V2.5 Baseline (`05782e8`) | ChainCopilot V3.0.0 |
|---|---|---|
| **Information Architecture & UI** | Single-scroll dashboard + Copilot tab (`935.44 kB` monolithic JS bundle warning) | **Six-page Maritime Precision workbench** (`Executive Overview`, `Shipment Operations`, `Risk Intelligence`, `Decision Optimizer`, `Simulation Lab`, `AI Copilot`); **3 one-click demo scenarios** + 10-step export workflow; largest JS chunk **`305.05 kB`** (`0` warnings); Round 7 UI sign-off **`APPROVED`** (`320–1920px` responsive). |
| **Freight Domain Modules** | P1 6-action remediation only | Mounted **Carrier Capacity & Slot Radar** (read-only, synthetic `OCEAN-ALPHA`–`OCEAN-DELTA`, zero auto-booking) and **LCL 3D Consolidation Studio** (**72/28** canvas-inspector split, 3D isometric + 2D orthographic SVG, CoG safety target, CTU Code dunnage, LCL-vs.-FCL breakeven `13.85 / 24.91 / 27.12 W/M`). |
| **Algorithmic Validation** | Isolated CVaR95 (`95a77d0`), A–G ablation, corner diagnostic, 6-factor sensitivity | Added **clean `D+_cap`/`D+_half` capacity-vs.-forecast attribution** (`100.00%` paid capacity / `0.00%` mean forecast), **3 causal rolling forecasters**, **5-fold walk-forward stability**, **intraday online arrival audit** (`+$2,365.73/d` unpaced degradation), **HiGHS `mip_rel_gap=0.0`** (`8/45` suboptimalities eliminated), and **training Bernoulli cancellation priors** (`ub=100` positive surge margin `+0.51%`–`+1.00%`). |
| **API & Engineering Hardening** | `18` flat OpenAPI routes, uncached isolated simulation (`1,160.40 ms` p50), 2 uncaught `500` paths, `15` raw `print()` calls, no `.dockerignore` | **26 OpenAPI 3.1 paths** across **7 semantic tags**; fingerprint-keyed `lock_policy` cache (**`108.54 ms`** p50, **`-90.6%` / `10.7×` faster**, excluding `test.csv`); HTTP `503` missing-artifact guards; `X-Request-ID` & structured `logging`; Nginx `10m`/`120s`; `.dockerignore`; `uv run --no-sync`. |
| **Verification & Tests** | `110` pytest (real CSV) / `81` CI fixture passes | **`200 passed, 0 skipped, 0 failed`** full pytest suite (public DataCo config), `ruff` `0` errors, `tsc` `0` errors, `docker compose config --quiet` exit `0`, `30/30` LCL responsive checks + `201`-width sweep. |
| **Research & Portfolio Docs** | V2.4/V2.5 `Technical-Report.md` & `v2.5.0.md` | Finalized **11-section [Technical-Report-V3.md](Technical-Report-V3.md)**, **[v30_report_factcheck.md](audit/v30_report_factcheck.md)** (`112 + 8` verified claims, `0` mismatches), **[README.md](../README.md)**, **[CHANGELOG.md](../CHANGELOG.md)**, and **3-part portfolio kit** under `docs/portfolio/`. |

---

## 2. Headline Quantitative Results (100% Traced to Audits)

- **Temporal Isolation & Clean Attribution**: On the zero-overlap 147-day locked test cohort (`45,467` train / `9,817` val / `9,766` test orders, 7-day label maturity gap), forecast-free `D+_cap` (`standby = 24`, `$192/d`) reproduces policy `E` identically (`E - D+_cap = $0.00` across all 5 scenarios), proving **100.00%** of `E - D` cost savings (`-$100,896.23` nominal; `-$231,650.58` surge; `-$242,983.35` slot reduction) is attributable to paid standby capacity and **0.00%** to V2.5's mean forecast ([forecast_ablation_05782e8.md](audit/forecast_ablation_05782e8.md)).
- **HiGHS Strict Gap & Tail Cancellation Priors**: Setting `mip_rel_gap = 0.0` removes `8/45` suboptimal default solves at `+1.45 ms` overhead (`16.90 ms` vs `15.45 ms`). Relaxing `ub_standby: 24 → 100` turns `demand_surge` net margin positive for the first time (`+0.51%` to `+1.00%` vs `-0.23%` at `ub = 24`), with $p_{\text{cancel}} = 0.15$ (`standby = 32`) recovering `-$80.52/d` nominal and `-$80.76/d` cancellation vs `standby = 42` ([tail_cvar_05782e8.md](audit/tail_cvar_05782e8.md)).
- **Engineering Speedup**: Fingerprint-keyed `lock_policy` caching cuts `GET /api/cvar-stress/simulate?mode=isolated` p50 from **`1,160.40 ms` → `108.54 ms`** (`-90.6%`, `10.7×` faster on 22d synthetic parity) and real DataCo 37d cold `3,196.4 ms` → warm **`595.2 ms`** (`-81.4%`, `5.4×` faster; [v28_benchmark_after_hardening.json](audit/v28_benchmark_after_hardening.json)).
- **LCL 3D Benchmarks (Synthetic Presets)**: `machinery_consolidation_20gp` (`59/59`, `58.7%` vol, recommends `20GP` FCL saving `$630.45`), `multipallet_highcube_benchmark` (`74/74`, `46.9%` vol, `236 cm` racks cleanly enforced to `40HQ` `258 cm` door, saves `$967.00`), `heavy_nonstack_constraints` (`32/32`, `35.7%` vol, recommends `LCL` `$1,619.81` vs `20GP` `$1,850.00`; [v26_lcl_consolidation_05782e8.md](audit/v26_lcl_consolidation_05782e8.md)).

---

## 3. Preserved Negative Results & Scientific Honesty

V3.0.0 explicitly preserves every adverse empirical finding across UI cards, technical reports, and portfolio materials:

1. **Blank-Sailing Structural Failure**: Even with training cancellation priors separating `12/15` Stage-1 configurations, **`0/15` regimes beat the static heuristic under `sailing_cancellation`** (baseline locked policy `$20,901.41` vs `$20,834.57/d`, $\text{CVaR}_{0.95}$ `$78,403.97` vs `$77,834.01/d`).
2. **Asymmetric Shortage-Cost Paradox**: Causal rolling forecasters (`seasonal_ewma`, `lag_ridge`, `lag_poisson`) reduce daily exception MAE (`6.479 → 5.548–6.145`) across DataCo's Oct 2017 shift but **increase surge and slot-reduction costs** (`+$31.36` to `+$109.53/d`) by under-booking standby slots.
3. **Intraday Online Arrival Bottleneck**: Unpaced `online_sequential` execution degrades nominal policy `E` by **`+$2,365.73/d`** (`-12.30 pp` fulfillment, `+244` unresolved P1 VIP orders) vs. same-day batch oracle (`online_wave_8h` still adds `+$2,075.81/d`).
4. **Budget Sign Reversal & Wave Parameter Transfer**: Halving daily recourse budget (`$1,200 → $600`) reverses `demand_surge` advantage into a loss (`-$717.84 → +$299.01/d`). Validation-selected Exact-PMF (`λ = $2,500`) costs `+$1,954.78` more than Static P90 on `129` common days (95% CI `[+$878.25, +$2,857.24]`).
5. **Offline Chinese RAG Limit**: Offline English-only ONNX `all-MiniLM-L6-v2` embeddings score `100%` Recall@3 on English paraphrased SOP queries (`0.975` MRR) but only **`13.33%` Recall@3** on cross-lingual Chinese queries.

---

## 4. Verification Summary

| Gate | Scope | Verified Outcome | Reference |
|---|---|---|---|
| **Backend Tests** | Full pytest under public DataCo env | **`200 passed, 0 skipped, 0 failed`** | [v27_v28_fullstack_integration.md](audit/v27_v28_fullstack_integration.md) |
| **Static Lint & Types** | `ruff check src eval tests` & `tsc --noEmit` | **`0` errors** | [v27_v28_fullstack_integration.md](audit/v27_v28_fullstack_integration.md) |
| **Frontend Build** | `npm run build` (`Vite 6.4.6`) | `2,223` modules, **`0` chunk warnings**, max chunk **`305.05 kB`** | [ui_signoff_codex.md](audit/ui_signoff_codex.md) |
| **UI & Responsive QA** | 6 pages + 3 scenarios + 13 API classes + LCL `320–1920px` | Round 7 **`APPROVED`**, `30/30` interactions + `201` widths, **`0` errors** | [ui_signoff_codex.md](audit/ui_signoff_codex.md) · [v3-lcl-responsive/README.md](audit/v3-lcl-responsive/README.md) |
| **Docker Config Lint** | `docker compose config --quiet` | **Exit `0`** | [v27_v28_fullstack_integration.md](audit/v27_v28_fullstack_integration.md) |
| **Numerical Fact-Check** | Report + addendum provenance audit | **`112 / 112` + `8 / 8` verified (`0` mismatches)** | [v30_report_factcheck.md](audit/v30_report_factcheck.md) |

---

## 5. Pending Offline Items (Honestly Disclosed)

1. **Anonymous Practitioner Interviews (`0` Collected to Date)**: The bilingual 5–10 minute questionnaire and anonymized summary table (`docs/industry/`) are finalized and ready for offline field administration; findings will be appended to Section 8.5 of [Technical-Report-V3.md](Technical-Report-V3.md) once collected.
2. **Optional Local Service Reboot Persistence**: Local launchd services switched during Round 7 verification bind strictly to loopback and are **not** configured to auto-start after logout or system reboot; configure manually only if persistent local startup is desired.
3. **Final Release Tag & Version Metadata Alignment**: Package and API version strings (`pyproject.toml`, `frontend/package.json`, `src/api/main.py`) intentionally remain at `2.4.0` on parallel branches to keep frozen V2.4/V2.5 audit envelopes intact; bump to `3.0.0` only during the final coordinated `v30-release` tagging step if desired.
4. **Future P2 Engineering**: Multilingual offline RAG embeddings (to resolve `13.33%` Chinese Recall@3), environment-scoped CORS configuration, and intraday dual-price budget pacing for online arrivals.
