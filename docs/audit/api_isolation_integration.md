# Isolated CVaR API and UI integration

Workspace: `v25-api`, base `95a77d0`. Read-only copies of the uncommitted isolation implementation and its two audit artifacts came from `v24-cvar-isolated`; version-related source, documentation and package metadata came from `v24-version`. Neither source worktree was edited. No install, commit, push, merge, deployment or enterprise-data access was performed.

## Contract

- New `/api/cvar-isolation/summary` defaults to frozen isolated results. `source=frozen|rebuilt|auto` resolves only the isolated filename and returns actual `load_source` and `resolved_path`. Missing or malformed artifacts return 503; invalid source returns 422. There is no fallback to the old audit. Auto retains the shared loader's source-selection rules, explicitly shown in UI provenance.
- Existing `/api/cvar-stress/summary` keeps its existing schema and adds `audit_mode=legacy_simulation` and a test-informed scope warning. Original `docs/audit/cvar_stress.json` and `eval/cvar_stress.py` remain byte-identical to the baseline.
- Existing `/api/cvar-stress/simulate` defaults to historical simulation for compatibility. Explicit `mode=isolated` runs train-only fit/book/select, books the user alpha on the same train ensemble, then first reads test. It keeps seeds 2026/2027/2028, all original scenario and cost definitions, and evaluates the deterministic every-fourth-day 37-day slice with the full test shock map. This is exploratory; it cannot update the frozen audit or selected alpha. Severity bounds remain 0.25–2, alpha 0–1; non-finite numbers are rejected. Missing inputs return 503 without fallback.
- UI defaults to isolated/frozen, supports explicit legacy and artifact-source switches, clears stale results, cancels obsolete summary fetches and shows errors. The matrix reads all figures directly from API cells, displaying fulfilled/unfulfilled rates, net margin and margin change in percentage points. Fulfillment is not on-time delivery.

The copied isolation audit documents all split dates, maturity gap, grid, seeds, source digests and limitations. Its historical statement that the original API was still legacy describes that earlier audit, not this integration. No candidate grid, split, seed, five-scenario definitions or cost semantics were retuned. Negative findings remain visible in the UI and documentation.

## Verification environment and commands

Existing Python environment: `$PUBLIC_ROOT/.venv`; existing frontend dependencies from that project's `frontend/node_modules` were temporarily symlinked, with no installation. Public processed splits and raw CSV came from that project's `data/`. The extended regression copies model/artifact files and the public SQLite database to the independent temporary directory `$RUN_DIR`; Chroma points to a missing temp directory to avoid remote embedding or touching shared persistence.

Commands from this workspace, using `PUBLIC_ROOT` for the existing public project and `RUN_DIR` for that temp directory:

```sh
PROCESSED_DIR="$PUBLIC_ROOT/data/processed" RAW_DATACO_CSV="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" ARTIFACTS_DIR="$RUN_DIR/artifacts" SQLITE_DB_PATH="$RUN_DIR/public.db" CHROMA_DIR="$RUN_DIR/no-chroma" LLM_PROVIDER=offline "$PUBLIC_ROOT/.venv/bin/python" -m pytest -q tests/test_cvar_api.py tests/test_cvar_isolation.py tests/test_cvar_stress.py tests/test_rag_and_failure_modes.py
npm --prefix frontend run build
"$PUBLIC_ROOT/.venv/bin/ruff" check src/api/main.py src/reasoning/cvar_stress.py src/reasoning/cvar_isolation.py src/reasoning/cvar_interactive.py eval/cvar_isolation.py tests/test_cvar_api.py tests/test_cvar_isolation.py
git diff --check
git diff --exit-code 95a77d0 -- docs/audit/cvar_stress.json eval/cvar_stress.py
```

Initial targeted regression: 23 passed in 15.92 seconds. The first expanded run had 26 passed and 5 configuration failures because this fresh worktree lacked the model and SQLite database; the corrected run uses the copied public artifacts and database described above. Final corrected result is recorded below.

Final expanded regression: **31 passed in 15.44 seconds**, zero skips. A pre-final run was interrupted when the legacy CLI-guard test inherited the temporary artifact override and started a full old-suite rebuild instead of exercising its guard. `tests/test_cvar_stress.py` now explicitly sets `ARTIFACTS_DIR=artifacts` for that subprocess, making the guard independent of the caller environment. Only this worker's two known test/subprocess PIDs were stopped; no pre-existing service was interrupted.

The isolation evidence uses portable input paths for publication. The unchanged legacy frozen SHA256 is `f8974e8e67068afeab3352dfebc88c1fe5b5281cdf0abf33521f2af8ab6591f3`. Version-copy changes remain present alongside this integration. The temporary dependency symlink and worker-owned port 18765 service were removed/stopped after validation; verification artifacts remain in the independent temp directory for inspection.

Production build succeeded: TypeScript and Vite, 2,213 modules. Vite warns about the existing large bundle (~935 kB before gzip). Ruff passed and the frozen-baseline comparison passed.

Live FastAPI plus built static UI used only `127.0.0.1:18765` via a temporary wrapper. HTTP probes returned: isolated default 200 (147 days); missing rebuilt 503; invalid source 422; legacy frozen 200 with legacy label; historical custom severity .25/alpha 0 returned 200 (37 days, 1.423 s); isolated custom severity .25/alpha 0 returned 200 (37 days, 4.627 s); severity 2.01 and alpha NaN returned 422. Actual isolated cancellation severity 2/alpha 1 returned 200 (37 days, train-booked standby 24, selected alpha still 0, mean cost 25508.10). These custom numbers are exploratory and do not replace frozen matrix figures. API tests compare the entire isolated matrix exactly against the copied JSON.

## Browser verification

After the Chrome host failed, the Orca embedded browser opened the production build and FastAPI at 127.0.0.1:18765. The first snapshot showed isolated, frozen, selected α=0 and 147 days with 9,766 orders. Switching to legacy exposed the test-informed warning and cleared the previous simulation. Choosing missing rebuilt data showed an alert and removed the matrix. Selecting frozen restored it.

Using Orca browser click and snapshot for each of the five scenarios, all 210 numeric cells (six policies × seven metrics × five scenarios) matched the live isolated summary within 0.005 of the displayed units. The cancellation row showed $20,901.41 mean and $78,403.97 CVaR95. Demand surge showed $35,657.20 and $147,961.34.

The custom controls run independently of the matrix scenario. With demand surge, severity 1 and α=0.5, both modes returned HTTP 200. The 37-day custom cards showed mean and CVaR95 of $39,648 and $151,085 for isolated, $37,194 and $150,101 for legacy, rounded to whole dollars. Both views retained the 147-day matrix label. The browser tab and temporary server were closed.

The two source-view screenshots are cropped above the machine-specific path for publication. Both matrix screenshots are unchanged.

[Isolated source](cvar-isolated.png) · [Isolated matrix and custom results](cvar-isolated-custom.png) · [Historical warning](cvar-legacy.png) · [Historical matrix and custom results](cvar-legacy-custom.png)

## Integrated checks

The integrated public-data run passed 110 tests in 30.80 seconds with offline settings. Ruff passed across src, eval and tests. TypeScript and Vite built 2,213 modules with a 935 kB main bundle warning. The original 210-value browser check predates the correction of two English scenario labels to 1.56×/2.20× demand and a 50% capacity cut. The stored matrix screenshots retain the original labels. No browser rerun was performed after the text correction.
