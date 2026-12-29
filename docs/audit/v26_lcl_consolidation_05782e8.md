# V2.6 Module 1 — LCL Container Consolidation Studio Integration Audit

- **Base Commit (`HEAD`)**: `05782e8` (`origin/main`)
- **Worktree**: `v26-lcl-consolidation`
- **Read-Only Reference Sources**:
  - `/Users/kaiq7an/.gemini/antigravity/scratch/dsv-lcl-planner` (container specs, 3D extreme-point packing rules, topological step DAG, CTU Code dunnage gap heuristics, isometric/2D projection ideas)
  - `/Users/kaiq7an/.gemini/antigravity/scratch/lcl-manifest-animation` (LCL consolidation terminology and multi-shipment manifest flow concepts)
- **Package Policy**: Zero new packages installed (no `uv sync`, `pip install`, or `npm install`). Read-only reuse of existing Python `.venv` and temporary read-only `frontend/node_modules` symlink (removed prior to completion).
- **Trunk File Isolation**: Zero modifications to `src/api/main.py`, `frontend/src/App.tsx`, `frontend/vite.config.ts`, `frontend/src/components/ui.tsx`, `README.md`, `docs/Technical-Report.md`, or any frozen audit artifact.

---

## 1. Delivered Files (5 New Isolated Files)

1. `src/reasoning/lcl_consolidation.py` — Pure-Python deterministic 3D LCL packing solver, weight-balance/CoG analyzer, topological step builder, CTU Code dunnage recommender, synthetic LCL vs FCL economic comparator, and 3 synthetic demo presets.
2. `src/api/lcl_routes.py` — Standalone FastAPI `APIRouter` (`prefix="/api/v1/lcl"`, tag `"LCL Consolidation"`) with strict Pydantic v2 validation and OpenAPI examples.
3. `tests/test_lcl_consolidation.py` — 10 unit and API contract tests covering 3D non-overlap geometry, boundary & door-aperture enforcement, stacking/fragile/transitive top-load limits, overweight & CoG warnings, determinism, LCL vs FCL economics, de-branding compliance, and FastAPI 200/422 paths.
4. `frontend/src/components/LclConsolidationStudio.tsx` — Standalone React + TypeScript + Tailwind + Lucide component with interactive SVG 3D isometric cutaway, 2D top/side/door orthographic slices, editable manifest table, KPI cards, balance & CTU dunnage diagnostics, and LCL vs FCL comparison table.
5. `docs/audit/v26_lcl_consolidation_05782e8.md` — This audit and verification record.

---

## 2. Core Packing Capabilities Reused & Adapted

From the read-only inspection of `dsv-lcl-planner`, the following engineering highlights were ported and strengthened in Python:

- **ISO Dry Container Specifications & Door Aperture Validation**:
  - `20GP`: `589 × 235 × 239 cm` inner (`234 × 228 cm` rear door, `21,700 kg` payload, `33.081 CBM` inner)
  - `40GP`: `1203 × 235 × 239 cm` inner (`234 × 228 cm` rear door, `26,600 kg` payload, `67.567 CBM` inner)
  - `40HQ`: `1203 × 235 × 269 cm` inner (`234 × 258 cm` rear door, `26,400 kg` payload, `76.048 CBM` inner)
  - Enforces rear-door clearance (`w <= door_width_cm`, `h <= door_height_cm`) in addition to inner wall bounds.
- **Deterministic 3D Extreme-Point Solver (`plan_lcl_consolidation`)**:
  - Three strategies: `space` (maximize CBM), `safety` (heavy-on-bottom & lateral CoG symmetry), and `efficiency` (LIFO unloading priority & SKU clustering).
  - Full deterministic sorting & tie-breaking (`item_id`, `piece_index`, sorted extreme points).
  - Enforces zero 3D AABB overlap, configurable `min_support_ratio` (default `0.72`), `stackable` / `non-stackable` / `floor-no-load` / `top-only` modes, `max_stack_layers`, fragile base protection (only lightweight `CTN <= 25 kg` permitted above fragile cargo), horizontal (`L↔W`) or 3D rotation (`allow_rotation`, `keep_upright`), and **transitive vertical load propagation** across the support DAG to strictly enforce `max_load_above_kg` on multi-layer stacks.
- **Center of Gravity & Axle Load Balance (`_compute_weight_balance`)**:
  - Computes 3D CoG `(x, y, z)`, longitudinal & lateral offset percentages (`±22%` / `±14%` tolerance thresholds), front/rear & left/right proportional weight splits, safety score, and explicit warnings for overweight requests, CoG imbalance, or elevated vertical CoG (`> 52%` height).
- **Topological Loading Sequence & CTU Code Dunnage**:
  - Builds a support-DAG topological loading plan guaranteeing `0` gravity support violations (every base box loads before any upper box resting on it).
  - Detects door-end voids, lateral voids, and heavy floor zones with CTU Code Annex 7 §2.3.8 securing notes (forbidding unrestrained air bags at doors).
- **LCL vs FCL Economic Comparison (`compare_lcl_vs_fcl`)**:
  - Evaluates chargeable revenue tons (`W/M = max(min_wm, total_cbm, total_weight_kg / 1000)`), runs real 3D packing across `20GP`, `40GP`, and `40HQ`, computes breakeven `W/M` thresholds (`20GP: 13.85 W/M`, `40GP: 24.91 W/M`, `40HQ: 27.12 W/M` under default synthetic tariffs), and outputs a cost-and-feasibility recommendation clearly tagged as `synthetic_demo_rates`.

---

## 3. De-Branding & Compliance Audit

- **Removed all corporate branding and real-world manifest identifiers** present in the reference tool (company names, carrier notes, real shippers/consignees, shipment IDs, MBL/container/seal numbers, operator names, and CFS warehouse bay names).
- **Generic naming**: Module branded strictly as **LCL Container Consolidation Studio**.
- **Synthetic Demo Presets (`data_source: "synthetic_demo_data"`)**:
  1. `machinery_consolidation_20gp` (`CNSHA → DEHAM`, `20GP` / `safety`): 59/59 placed (`19.429 / 33.081 CBM`, `58.7%` vol, `5,664 kg`, `26.1%` wt, `8` steps, `0` support violations; recommends `20GP` FCL at `$1,850` vs LCL `$2,480.45`, saving `$630.45`).
  2. `multipallet_highcube_benchmark` (`CNNGB → NLRTM`, `40HQ` / `space`): 74/74 placed in `40HQ` (`35.681 / 76.048 CBM`, `46.9%` vol, `6,481 kg`, `24.5%` wt; `236 cm` racks cleanly rejected in `20GP`/`40GP` due to `228 cm` door height; recommends `40HQ` FCL at `$3,350` vs LCL `$4,317`, saving `$967`).
  3. `heavy_nonstack_constraints` (`CNSHA → SGSIN`, `20GP` / `efficiency`): 32/32 placed (`11.813 / 33.081 CBM`, `35.7%` vol, `7,036 kg`, `32.4%` wt; recommends `LCL` at `$1,619.81` vs `20GP` `$1,850`).
- **Automated Leak Scan**: Verified `0` matches across `src/reasoning/lcl_consolidation.py`, `src/api/lcl_routes.py`, and `frontend/src/components/LclConsolidationStudio.tsx` via `grep` and unit test `test_debranding_and_synthetic_data_compliance`.

---

## 4. API Contract (`src/api/lcl_routes.py`)

Exported router: `router = APIRouter(prefix="/api/v1/lcl", tags=["LCL Consolidation"])`

| Method & Path | Purpose | Validation / Error Behavior |
|---|---|---|
| `GET /api/v1/lcl/presets` | Returns 3 synthetic presets, ISO container specs (`20GP`/`40GP`/`40HQ`), and synthetic default tariff | Always returns `data_source="synthetic_demo_data"` |
| `POST /api/v1/lcl/plan` | Deterministic 3D packing plan, CoG/balance report, topological loading steps, dunnage notes | HTTP `422` on empty items, `<= 0` dims/weights, `NaN`/`Inf`, duplicate `item_id`, invalid container/strategy, or `> 1500` expanded units |
| `POST /api/v1/lcl/compare-fcl` | LCL vs `20GP`/`40GP`/`40HQ` cost, 3D fit, breakeven W/M thresholds, and recommendation | HTTP `422` on invalid cargo items or non-positive tariff overrides |

---

## 5. Frontend Visualization (`frontend/src/components/LclConsolidationStudio.tsx`)

- **Zero new dependencies**: Uses only existing `react`, `lucide-react`, Tailwind CSS utilities, and ChainCopilot's existing `.table-wrapper` / `.cc-table` responsive table styles.
- **Interactive SVG 3D + 2D Rendering**:
  - **3D Isometric Cutaway** with painter's-algorithm back-to-front sorting, shaded Left/Front/Top faces, pallet base visual cues, cutaway container wireframe, `L/W/H` callouts, and 3D CoG projection.
  - **2D Orthographic Slices**: Synchronized Top (`X–Y`), Side Elevation (`X–Z` with door-height line), and Door Cross-Section (`Y–Z`) views with CoG markers.
  - **Interactive Inspection**: Click any box or topological loading step to highlight and inspect coordinates, dimensions, layer depth, rotation, and fragility; filter by `All` / `Floor` / `Upper` layers.
- **Honest Error Handling**: Fetches live endpoints under `/api/v1/lcl/*` with explicit error banner and Retry button when the API is unavailable (no silent fake-data fallback).

---

## 6. Verification Results

Executed from `/Users/kaiq7an/orca/workspaces/chain-copilot/v26-lcl-consolidation` using read-only existing `.venv` and temporary `frontend/node_modules` symlink (removed immediately after `tsc`):

- **Pytest**:
  - Command: `pytest -v tests/test_lcl_consolidation.py`
  - Result: **10 passed in 0.66s** (all 3 presets × 3 strategies 3D non-overlap & support invariants, door-height rejection/acceptance, non-stackable/fragile/transitive `max_load_above_kg`, overweight & CoG imbalance alerts, deterministic reproducibility, LCL vs FCL breakeven economics, de-branding compliance, and FastAPI 200/422 contract tests).
- **Ruff**:
  - Command: `ruff check src/reasoning/lcl_consolidation.py src/api/lcl_routes.py tests/test_lcl_consolidation.py`
  - Result: **All checks passed!** (0 warnings/errors).
- **TypeScript Compile Check**:
  - Command: `(cd frontend && ./node_modules/.bin/tsc --noEmit)`
  - Result: **0 errors** (strict mode, `noUnusedLocals`, `noUnusedParameters`).
- **Workspace Hygiene**:
  - `git diff --check`: Clean (0 whitespace/patch issues).
  - `git status --short`: Only the 5 specified untracked new files; 0 modified trunk files; 0 leftover symlinks.

---

## 7. Known Limitations & Next-Step Integration

1. **Heuristic 3D Packing vs Global Exact MIP**: The extreme-point heuristic runs in milliseconds and guarantees deterministic, collision-free, gravity-supported placements, but is not a globally optimal 3D bin-packing MIP solver.
2. **Synthetic Reference Tariffs**: LCL (`$95/W/M` + `$285` fixed + `$18/W/M` CFS) and FCL (`20GP: $1,850`, `40GP: $3,100`, `40HQ: $3,350`) rates are synthetic demo tariffs and must be overridden with live carrier/consolidator quotes in production.
3. **Standard Dry Containers Only**: Current scope covers `20GP`, `40GP`, and `40HQ` rear-door dry boxes; Open-Top (`20OT`/`40OT`) and Open-Side (`20OS`/`40OS`) special equipment can be added in a future iteration.
4. **Pending Main-App Mount (By Design for Zero-Conflict Merge)**:
   - Mount `from src.api.lcl_routes import router as lcl_router` and `app.include_router(lcl_router)` in `src/api/main.py` during integration.
   - Mount `<LclConsolidationStudio />` in `frontend/src/App.tsx` as a dedicated tab/route during integration.
