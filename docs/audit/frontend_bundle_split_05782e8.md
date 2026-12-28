# Frontend Bundle Split Audit (`05782e8`)

- **Baseline Commit**: `05782e8` (`origin/main`)
- **Worktree**: `v25-frontend-split`
- **Package Policy**: Zero packages installed (`package.json` and `package-lock.json` untouched). Read-only temporary symlink to existing `frontend/node_modules` was used for type-checking, build, and preview, and removed immediately after verification.
- **Vite Warning Threshold**: `build.chunkSizeWarningLimit` remains untouched at Vite's default **500 kB**.

---

## 1. Baseline Diagnosis (Before Split)

Running `npm --prefix frontend run build` (`tsc -b && vite build`, Vite v6.4.6) on baseline `05782e8` produced a single monolithic JS bundle and triggered Vite's >500 kB chunk warning:

```text
✓ 2213 modules transformed.
dist/index.html                   0.79 kB │ gzip:   0.45 kB
dist/assets/index-BvmSygRY.css   52.34 kB │ gzip:   9.80 kB
dist/assets/index-CcwViAna.js   935.44 kB │ gzip: 269.24 kB

(!) Some chunks are larger than 500 kB after minification.
```

Rollup module size attribution (unminified rendered length totaling `2,455,971` bytes before minification) identified three primary contributors bundled eagerly into `index.js`:

| Contributor Group | Key Packages / Modules | Unminified Rendered Size | Share of Bundle |
| :--- | :--- | ---: | ---: |
| Charting stack | `recharts` (535.42 kB), `lodash` (186.84 kB), `d3-*` (~157 kB), `decimal.js-light` (48.42 kB), `react-smooth` (37.71 kB), `fast-equals` (32.68 kB), `recharts-scale` (16.31 kB), `eventemitter3` (9.83 kB) | ~1,024 kB | ~41.7% |
| React core | `react-dom` (638.38 kB), `react` (20.68 kB), `scheduler` (11.15 kB) | ~670 kB | ~27.3% |
| Markdown / unified stack (Copilot-only) | `micromark-core-commonmark` (106.44 kB), `mdast-util-to-hast` (38.86 kB), `micromark` (38.49 kB), `property-information` (32.65 kB), `mdast-util-from-markdown` (30.71 kB), `vfile` (30.54 kB), `unified` (29.17 kB), `hast-util-to-jsx-runtime` (20.26 kB), `react-markdown` (7.04 kB), plus remark/rehype/unist helpers | ~435 kB | ~17.7% |
| Application code | `RiskBatchPage.tsx` (80.57 kB), `StochasticPanel.tsx` (31.44 kB), `i18n.tsx` (29.26 kB), `ValidationPanel.tsx` (26.94 kB), `RemediationStressPanel.tsx` (24.41 kB), `CopilotPage.tsx` (18.65 kB), `App.tsx` (10.47 kB) | ~222 kB | ~9.0% |
| Icons | `lucide-react` | ~16.8 kB | ~0.7% |

Key inefficiency: `CopilotPage` and the entire `react-markdown` / `unified` / `micromark` stack were statically imported into the initial Triage view even though users only need them when switching to the **ChainCopilot AI** tab; similarly, heavy below-the-fold analytical panels and the collapsed `<details>` methodology drawer were eagerly bundled into the entry chunk.

---

## 2. Splitting Strategy

### 2.1 Route / Panel Code-Splitting (`React.lazy` + `Suspense`)

1. **Top-level view split (`frontend/src/App.tsx`)**:
   - Converted `RiskBatchPage` and `CopilotPage` to `React.lazy(...)` imports wrapped in `<Suspense fallback={<PanelFallback ... />}>`.
   - `CopilotPage` and its `vendor-markdown` dependency are no longer fetched or parsed on initial Triage load.
2. **Below-the-fold analytical panels (`frontend/src/views/RiskBatchPage.tsx`)**:
   - Converted `Dispatch`, `StochasticPanel`, `ValidationPanel`, and `RemediationStressPanel` to `React.lazy(...)` with individual `<Suspense fallback={<PanelFallback ... />}>` boundaries sized to prevent layout jumps.
3. **Collapsed methodology drawer (`frontend/src/components/MethodologyDetailsPanel.tsx`)**:
   - Extracted the collapsible Calibration `LineChart`, 50-Query RAG Ablation, and Causal IPW/AIPW audit table into `MethodologyDetailsPanel.tsx`, mounted lazily only when the user opens the `<details>` element (`onToggle`).
4. **Stable dark-slate fallback (`frontend/src/components/ui.tsx`)**:
   - Added `PanelFallback` (`role="status"`, `aria-live="polite"`) matching existing dark-slate card geometry and styling.

### 2.2 Vendor Chunking (`frontend/vite.config.ts`)

Configured `build.rollupOptions.output.manualChunks` using normalized package-name resolution (symlink-safe across worktrees) into an acyclic vendor DAG (**0 circular chunk dependencies verified**):

- `vendor-react`: `react`, `react-dom`, `scheduler`, `react-is`, `prop-types`
- `vendor-icons`: `lucide-react`
- `vendor-recharts`: `recharts`, `recharts-scale`, `react-smooth`, `victory-vendor`, `eventemitter3`, `fast-equals`, `decimal.js-light`, `clsx`, `tiny-invariant`
- `vendor-chart-utils`: `lodash`, `d3-*`, `internmap`
- `vendor-markdown`: `react-markdown`, `unified`, `remark-*`, `rehype-*`, `micromark*`, `mdast-*`, `hast-*`, `unist-*`, `vfile*`, `property-information`, and companion parsers (loaded strictly on demand with `CopilotPage`)

Also mirrored `server.proxy` into `preview.proxy` (defaulting to `http://127.0.0.1:8000`, with optional `VITE_API_PROXY_TARGET` override for isolated preview smoke testing).

---

## 3. Before vs. After Build Comparison

### 3.1 Summary Metrics

| Metric | Before (`05782e8`) | After Split | Change |
| :--- | ---: | ---: | ---: |
| Vite >500 kB chunk warnings | **1 warning** | **0 warnings** | Cleared (limit untouched at 500 kB) |
| Circular chunk dependencies | N/A (single chunk) | **0 cycles** | Verified DAG |
| Largest single JS chunk (raw / gzip) | **935.44 kB** / 269.24 kB | **305.04 kB** / 73.83 kB | **-67.4%** raw / **-72.6%** gzip |
| Entry `index-*.js` chunk (raw / gzip) | **935.44 kB** / 269.24 kB | **45.17 kB** / 16.92 kB | **-95.2%** raw / **-93.7%** gzip |
| Initial HTML shell preload (`index` + `vendor-react` + `vendor-icons`) | 935.44 kB / 269.24 kB | **285.25 kB** / 90.56 kB | **-69.5%** raw / **-66.4%** gzip |
| Deferred until Copilot tab (`CopilotPage` + `vendor-markdown`) | 0 kB (eagerly loaded) | **131.01 kB** / 40.04 kB | Loaded only on Copilot navigation |
| Deferred until Methodology `<details>` expanded | 0 kB (eagerly loaded) | **8.33 kB** / 2.36 kB | Loaded only on drawer expand |

### 3.2 Full Artifact Inventory (After Split)

| Artifact | Load Trigger | Raw Size | Gzip Size |
| :--- | :--- | ---: | ---: |
| `dist/index.html` | Initial document | 0.96 kB | 0.50 kB |
| `dist/assets/index-SgZPVO8u.css` | Initial stylesheet | 52.54 kB | 9.83 kB |
| `dist/assets/index-BRNxtAYM.js` | Initial entry (shell, i18n, API client) | 45.17 kB | 16.92 kB |
| `dist/assets/vendor-react-BZREDsFS.js` | Initial preload (React core) | 226.58 kB | 70.42 kB |
| `dist/assets/vendor-icons-Dy_hJEJg.js` | Initial preload (`lucide-react`) | 13.50 kB | 3.22 kB |
| `dist/assets/RiskBatchPage-DB9Xvh-U.js` | Triage view (lazy) | 43.68 kB | 12.46 kB |
| `dist/assets/vendor-recharts-BaBVA5eo.js` | Triage charts (shared lazy vendor) | 305.04 kB | 73.83 kB |
| `dist/assets/vendor-chart-utils-k7vLpsa-.js` | Triage charts (`d3-*` + `lodash`) | 112.61 kB | 37.40 kB |
| `dist/assets/Dispatch-BSPvy91_.js` | Shift planning panel (lazy) | 5.02 kB | 2.43 kB |
| `dist/assets/StochasticPanel-Dm2TO5pq.js` | Stochastic SAA panel (lazy) | 16.86 kB | 5.86 kB |
| `dist/assets/ValidationPanel-BvgKetbC.js` | Credibility validation panel (lazy) | 17.14 kB | 5.18 kB |
| `dist/assets/RemediationStressPanel-2r3w6Bwl.js` | Remediation & CVaR95 panel (lazy) | 14.55 kB | 5.24 kB |
| `dist/assets/MethodologyDetailsPanel-jZfj8DaH.js` | On `<details>` expand (lazy) | 8.33 kB | 2.36 kB |
| `dist/assets/CopilotPage-DUOpSwTY.js` | On ChainCopilot AI tab switch (lazy) | 10.22 kB | 3.05 kB |
| `dist/assets/vendor-markdown-CXT_k4vD.js` | On ChainCopilot AI tab switch (lazy) | 120.79 kB | 36.99 kB |

---

## 4. Verification Commands & Results

1. **TypeScript check**:
   ```sh
   (cd frontend && npx tsc --noEmit)
   ```
   Result: **Passed** (exit code 0, zero diagnostics).

2. **Production build**:
   ```sh
   (cd frontend && npm run build)
   ```
   Result: **Passed** (`2215 modules transformed`, built in `1.07s`, **zero** chunk size warnings).

3. **Chunk dependency DAG check**:
   Programmatic Rollup output inspection verified **0 circular chunk dependencies** across all 13 JS chunks.

4. **Whitespace / patch hygiene**:
   ```sh
   git diff --check
   ```
   Result: **Passed** (clean).

---

## 5. Isolated Browser Smoke Test (`orca browser`)

- **Isolated Ports**:
  - FastAPI backend: `http://127.0.0.1:18771` (`LLM_PROVIDER=offline`, isolated copy of artifacts/SQLite DB, isolated missing `CHROMA_DIR`)
  - Vite production preview: `http://127.0.0.1:18772` (`VITE_API_PROXY_TARGET=http://127.0.0.1:18771`)
- **Browser Automation**: Opened a dedicated Orca embedded browser tab (`orca browser tab create`), enabled console & network capture from `about:blank`, then navigated to `http://127.0.0.1:18772/`.

### Observed Lazy-Load & Interaction Sequence

1. **Initial Triage Load (`http://127.0.0.1:18772/`)**:
   - Shell loaded `index-BRNxtAYM.js`, `vendor-react-BZREDsFS.js`, `vendor-icons-Dy_hJEJg.js` (HTTP 200).
   - Triage view and analytical panels loaded `RiskBatchPage-DB9Xvh-U.js`, `vendor-recharts-BaBVA5eo.js`, `vendor-chart-utils-k7vLpsa-.js`, `Dispatch-BSPvy91_.js`, `StochasticPanel-Dm2TO5pq.js`, `ValidationPanel-BvgKetbC.js`, `RemediationStressPanel-2r3w6Bwl.js` (all HTTP 200).
   - Verified DOM mounted `[data-testid=dispatch]`, `[data-testid=stochastic]`, `[data-testid=validation]`, `[data-testid=remediation-cvar]`, `[data-testid=review]`, and 94 SVG elements.
   - Confirmed `CopilotPage`, `vendor-markdown`, and `MethodologyDetailsPanel` were **not** downloaded on initial Triage load.
2. **Switch to ChainCopilot AI Tab**:
   - Triggered on-demand fetch of `CopilotPage-DUOpSwTY.js` and `vendor-markdown-CXT_k4vD.js` (both HTTP 200).
   - Verified heading `ChainCopilot AI`, `#copilot-input`, and Markdown welcome card (`.cc-prose`) rendered cleanly.
3. **Return to Triage, Switch Locale to `zh-CN`, and Expand Methodology `<details>`**:
   - Switched back to Triage and changed language to `简体中文` (`风险看板与批量优化`), confirming all four lazy analytical panels remained healthy.
   - Clicked `main > div > details.cc-details > summary`, triggering on-demand fetch of `MethodologyDetailsPanel-jZfj8DaH.js` (HTTP 200) and rendering calibration benchmarks (`XGBoost (Isotonic Calibrated)`, AUC `0.7729`, Brier `0.1827`, ECE `0.0161`), calibration `LineChart` (4 SVGs), 50-query RAG ablation (`hybrid_rrf`), and IPW/AIPW table.
4. **Console Audit**:
   - `orca browser console` recorded **`0` entries** (zero errors, zero warnings) across the entire session.
5. **Cleanup**:
   - Closed only the smoke-test browser tab via `orca browser tab close --page <id>`.
   - Stopped temporary backend (`18771`) and preview (`18772`) processes, deleted temporary runtime copy, and removed temporary `frontend/node_modules` symlink.

---

## 6. Modified & Added Files

- `frontend/vite.config.ts` — Added symlink-safe `manualChunks` vendor grouping and `preview.proxy` support (without raising `chunkSizeWarningLimit`).
- `frontend/src/App.tsx` — Lazy-loaded `RiskBatchPage` and `CopilotPage` with `Suspense`.
- `frontend/src/views/RiskBatchPage.tsx` — Lazy-loaded `Dispatch`, `StochasticPanel`, `ValidationPanel`, `RemediationStressPanel`, and `MethodologyDetailsPanel` with `Suspense`.
- `frontend/src/components/MethodologyDetailsPanel.tsx` — Extracted collapsible methodology/calibration/RAG/IPW panel for on-demand lazy loading.
- `frontend/src/components/ui.tsx` — Added `PanelFallback` for layout-stable `Suspense` fallbacks.
- `docs/audit/frontend_bundle_split_05782e8.md` — This audit report.
