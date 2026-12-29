"""ChainCopilot V2.8 — Reproducible Engineering Performance Benchmark.

Measures latency distributions (min / mean / p50 / p95 / p99 / max ms) and throughput (req/s)
across:
  1. Core FastAPI REST endpoints via `TestClient` (health, order list, ML+SHAP inspect,
     batch CP-SAT optimization, frozen isolated CVaR matrix, interactive stress simulation,
     and deterministic offline Copilot chat).
  2. Core prescriptive solver kernels directly (OR-Tools CP-SAT N=30 & N=100, SciPy HiGHS
     two-stage Rockafellar-Uryasev CVaR95 MILP S=64 at alpha=0.50 & alpha=0.85, and
     HiGHS discrete CVaR95 LP on 147-day loss vectors).

Isolation & safety guarantee:
- Runs strictly offline (`LLM_PROVIDER=offline`, `OPENAI_API_KEY=""`).
- Never mutates tracked `artifacts/` or `data/` files: when the real Kaggle DataCo CSV is
  absent, bootstraps a deterministic DataCo-schema synthetic fixture (`seed=42`, 12,000 orders)
  inside an isolated temporary directory and cleans it up automatically on exit.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from src.config import ROOT_DIR, settings

DEFAULT_OUTPUT_PATH = ROOT_DIR / "docs" / "audit" / "v28_benchmark_05782e8.json"
BENCHMARK_VERSION = "v2.8"

TRACKED_LIBRARIES: tuple[str, ...] = (
    "fastapi",
    "pydantic",
    "uvicorn",
    "httpx",
    "ortools",
    "scipy",
    "xgboost",
    "shap",
    "pandas",
    "numpy",
    "scikit-learn",
    "chromadb",
    "rank-bm25",
    "pytest",
    "ruff",
)


def _git_short_head() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT_DIR,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def _collect_hardware_info() -> dict[str, Any]:
    cpu_brand = platform.processor() or platform.machine()
    memory_gb: float | None = None
    if sys.platform == "darwin":
        with suppress(OSError, ValueError, subprocess.SubprocessError):
            cpu_brand = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            mem_bytes = int(
                subprocess.check_output(
                    ["sysctl", "-n", "hw.memsize"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
            )
            memory_gb = round(mem_bytes / (1024**3), 2)
    elif sys.platform.startswith("linux"):
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    memory_gb = round(kb / (1024**2), 2)
                    break

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "cpu_brand": cpu_brand,
        "cpu_count": os.cpu_count() or 1,
        "memory_gb": memory_gb,
    }


def _collect_library_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for dist_name in TRACKED_LIBRARIES:
        try:
            versions[dist_name] = importlib.metadata.version(dist_name)
        except importlib.metadata.PackageNotFoundError:
            versions[dist_name] = "not_installed"
    return versions


def summarize_latencies(samples_ms: list[float]) -> dict[str, float]:
    """Compute reproducible latency percentiles (ms) and steady-state throughput (ops/sec)."""
    if not samples_ms:
        raise ValueError("samples_ms must be non-empty")
    arr = np.asarray(samples_ms, dtype=float)
    mean_ms = float(np.mean(arr))
    total_sec = float(np.sum(arr)) / 1000.0
    throughput = float(len(arr) / total_sec) if total_sec > 0 else 0.0
    return {
        "iterations": int(arr.size),
        "min_ms": round(float(np.min(arr)), 3),
        "mean_ms": round(mean_ms, 3),
        "p50_ms": round(float(np.quantile(arr, 0.50, method="linear")), 3),
        "p95_ms": round(float(np.quantile(arr, 0.95, method="linear")), 3),
        "p99_ms": round(float(np.quantile(arr, 0.99, method="linear")), 3),
        "max_ms": round(float(np.max(arr)), 3),
        "throughput_ops_per_sec": round(throughput, 2),
    }


def _time_callable(
    fn: Callable[[], Any],
    *,
    iterations: int,
    warmup: int = 1,
) -> tuple[dict[str, float], Any]:
    last_result: Any = None
    for _ in range(warmup):
        last_result = fn()

    samples_ms: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        last_result = fn()
        samples_ms.append((time.perf_counter() - t0) * 1000.0)

    return summarize_latencies(samples_ms), last_result


def _clear_runtime_caches() -> None:
    """Clear LRU and module caches so isolated benchmark state never leaks across runs."""
    from src.api import main as api_main
    from src.ml.predict import get_predictor
    from src.rag.retriever import get_retriever
    from src.reasoning import (
        cvar_interactive,
        cvar_stress,
        dispatch,
        remediation,
        stochastic,
        validation,
    )

    for fn in (
        get_predictor,
        get_retriever,
        dispatch.inputs,
        stochastic.demand_artifacts,
        validation.chronological_panel,
        remediation._load_enriched_panel_cached,
        cvar_stress._build_scenario_ensemble_cached,
    ):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    if hasattr(cvar_interactive, "clear_interactive_caches"):
        cvar_interactive.clear_interactive_caches()
    api_main._SCORED_ORDERS_CACHE["key"] = None
    api_main._SCORED_ORDERS_CACHE["rows"] = []


@contextmanager
def _isolated_benchmark_environment(
    *,
    synthetic_orders: int = 12_000,
    seed: int = 42,
):
    """Prepare a clean, isolated runtime workspace without mutating tracked repository files."""
    saved_settings = {
        "llm_provider": settings.llm_provider,
        "openai_api_key": settings.openai_api_key,
        "raw_dataco_csv": settings.raw_dataco_csv,
        "processed_dir": settings.processed_dir,
        "artifacts_dir": settings.artifacts_dir,
        "chroma_dir": settings.chroma_dir,
        "sqlite_db_path": settings.sqlite_db_path,
    }
    saved_env = {
        k: os.environ.get(k)
        for k in ("LLM_PROVIDER", "OPENAI_API_KEY", "ANONYMIZED_TELEMETRY")
    }

    from src.data import prepare_dataco as prep_mod
    from src.ml import train as train_mod

    saved_prep_processed = prep_mod.PROCESSED_DIR
    saved_train_processed = train_mod.PROCESSED_DIR

    os.environ["LLM_PROVIDER"] = "offline"
    os.environ["OPENAI_API_KEY"] = ""
    os.environ["ANONYMIZED_TELEMETRY"] = "False"
    settings.llm_provider = "offline"
    settings.openai_api_key = ""

    real_csv = settings.raw_dataco_path
    use_real_csv = real_csv.is_file()

    with tempfile.TemporaryDirectory(prefix="chain_copilot_bench_v28_") as tmp_str:
        tmp = Path(tmp_str)
        processed_dir = tmp / "processed"
        artifacts_dir = tmp / "artifacts"
        chroma_dir = tmp / "chroma_db"
        db_path = tmp / "db" / "chain_copilot.db"
        raw_csv_path = real_csv if use_real_csv else (tmp / "raw" / "DataCoSupplyChainDataset.csv")

        settings.raw_dataco_csv = str(raw_csv_path)
        settings.processed_dir = str(processed_dir)
        settings.artifacts_dir = str(artifacts_dir)
        settings.chroma_dir = str(chroma_dir)
        settings.sqlite_db_path = str(db_path)
        prep_mod.PROCESSED_DIR = processed_dir
        train_mod.PROCESSED_DIR = processed_dir

        _clear_runtime_caches()

        t_boot_start = time.perf_counter()
        if not use_real_csv:
            raw_csv_path.parent.mkdir(parents=True, exist_ok=True)
            raw_df = prep_mod._generate_exact_schema_fallback(n_orders=synthetic_orders, seed=seed)
            raw_df.to_csv(raw_csv_path, index=False, encoding="latin-1")

        t0 = time.perf_counter()
        prep_report = prep_mod.prepare_dataco(csv_path=raw_csv_path, allow_fallback=False)
        t1 = time.perf_counter()

        # Record honest provenance for benchmark output; temp data_prep_report.json retains
        # prepare_dataco's CSV schema contract so downstream stress-sim endpoints run end-to-end.
        data_source = (
            "kaggle_dataco_real_csv" if use_real_csv else "synthetic_dataco_schema_fallback"
        )

        train_metrics = train_mod.train_and_evaluate()
        t2 = time.perf_counter()

        from src.rag.index import build_index

        rag_meta = build_index(force_local=True)
        t3 = time.perf_counter()

        _clear_runtime_caches()

        bootstrap_info = {
            "data_source": data_source,
            "clean_orders": int(prep_report["aggregation_stats"]["clean_orders"]),
            "train_orders": int(prep_report["splits"]["train"]["orders"]),
            "val_orders": int(prep_report["splits"]["val_calibration"]["orders"]),
            "test_orders": int(prep_report["splits"]["test"]["orders"]),
            "sqlite_operational_orders": int(prep_report["sqlite_operational_orders"]),
            "selected_model": train_metrics["selected_model"],
            "embedding_backend": rag_meta["embedding_backend"],
            "embedding_mode": rag_meta["embedding_mode"],
            "timings_ms": {
                "prepare_dataco_ms": round((t1 - t0) * 1000.0, 2),
                "train_and_evaluate_ms": round((t2 - t1) * 1000.0, 2),
                "rag_index_ms": round((t3 - t2) * 1000.0, 2),
                "total_bootstrap_ms": round((t3 - t_boot_start) * 1000.0, 2),
            },
        }

        try:
            yield bootstrap_info
        finally:
            _clear_runtime_caches()
            for key, value in saved_settings.items():
                setattr(settings, key, value)
            prep_mod.PROCESSED_DIR = saved_prep_processed
            train_mod.PROCESSED_DIR = saved_train_processed
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def run_benchmark(
    *,
    api_iterations: int = 20,
    solver_iterations: int = 15,
    stress_iterations: int = 5,
    warmup: int = 2,
    synthetic_orders: int = 12_000,
    seed: int = 42,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Execute the full V2.8 API + optimizer benchmark suite and optionally write JSON."""
    t_suite_start = time.perf_counter()

    with _isolated_benchmark_environment(
        synthetic_orders=synthetic_orders, seed=seed
    ) as bootstrap_info:
        from fastapi.testclient import TestClient

        from src.api.main import app
        from src.data.leakage_audit import ALL_MODEL_FEATURES
        from src.reasoning.cvar_stress import (
            CVAR_BETA,
            build_cvar_scenario_ensemble,
            compute_cvar95_lp,
            compute_discrete_cvar95,
            optimize_cvar_buffers,
        )
        from src.reasoning.optimizer import load_batch_orders, solve_batch_optimization

        client = TestClient(app)

        # Fetch deterministic sample order from operational SQLite DB
        orders_resp = client.get("/api/orders?limit=5")
        if orders_resp.status_code != 200:
            raise RuntimeError(f"/api/orders bootstrap failed: {orders_resp.status_code}")
        sample_order = orders_resp.json()["items"][0]
        sample_order_id = str(sample_order["order_id"])
        custom_order_payload = {
            "order_id": "BENCH-ORD-001",
            **{col: sample_order[col] for col in ALL_MODEL_FEATURES},
        }

        # ------------------------------------------------------------------
        # 1. API Endpoint Benchmarks (FastAPI TestClient, in-process ASGI)
        # ------------------------------------------------------------------
        api_benchmarks: dict[str, Any] = {}

        def _req_health() -> int:
            r = client.get("/api/health")
            assert r.status_code == 200
            return r.status_code

        stats, code = _time_callable(_req_health, iterations=max(api_iterations, 30), warmup=warmup)
        api_benchmarks["get_health"] = {
            "endpoint": "GET /api/health",
            "input_scale": "stateless health + artifact metadata read",
            "http_status": code,
            **stats,
        }

        def _req_orders() -> dict[str, Any]:
            r = client.get("/api/orders?limit=50")
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(_req_orders, iterations=api_iterations, warmup=warmup)
        api_benchmarks["get_orders_list"] = {
            "endpoint": "GET /api/orders?limit=50",
            "input_scale": f"{body['total']} cached scored operational orders, page_size=50",
            "http_status": 200,
            **stats,
        }

        def _req_inspect() -> dict[str, Any]:
            r = client.get(f"/api/orders/{sample_order_id}/inspect")
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(_req_inspect, iterations=api_iterations, warmup=warmup)
        api_benchmarks["get_order_inspect_shap"] = {
            "endpoint": "GET /api/orders/{order_id}/inspect",
            "input_scale": "1 order: calibrated XGBoost + TreeSHAP + upgrade counterfactuals",
            "http_status": 200,
            "sample_order_id": sample_order_id,
            **stats,
        }

        def _req_custom_inspect() -> dict[str, Any]:
            r = client.post("/api/orders/inspect", json=custom_order_payload)
            assert r.status_code == 200
            return r.json()

        stats, _ = _time_callable(_req_custom_inspect, iterations=api_iterations, warmup=warmup)
        api_benchmarks["post_order_inspect_custom"] = {
            "endpoint": "POST /api/orders/inspect",
            "input_scale": "1 custom order payload: validation + XGBoost + TreeSHAP",
            "http_status": 200,
            **stats,
        }

        def _req_cvar_isolation() -> dict[str, Any]:
            r = client.get("/api/cvar-isolation/summary?source=frozen")
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(_req_cvar_isolation, iterations=api_iterations, warmup=warmup)
        api_benchmarks["get_cvar_isolation_summary"] = {
            "endpoint": "GET /api/cvar-isolation/summary?source=frozen",
            "input_scale": (
                f"5 scenarios x 6 policies frozen isolated matrix "
                f"({body['days_evaluated']} days, finite-metric verification)"
            ),
            "http_status": 200,
            **stats,
        }

        batch_payload = {
            "batch_size": 30,
            "total_budget": 250.0,
            "penalty_multiplier": 0.15,
            "selection_strategy": "mixed_tier_high_risk",
            "enable_operational_constraints": True,
            "include_sensitivity": False,
        }

        def _req_optimize_batch() -> dict[str, Any]:
            r = client.post("/api/optimize/batch", json=batch_payload)
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(
            _req_optimize_batch, iterations=solver_iterations, warmup=warmup
        )
        api_benchmarks["post_optimize_batch_30"] = {
            "endpoint": "POST /api/optimize/batch",
            "input_scale": "batch_size=30, budget=$250, 4 constraint families, sensitivity=false",
            "http_status": 200,
            "solver_status": body["status"],
            **stats,
        }

        def _req_cvar_simulate() -> dict[str, Any]:
            r = client.get(
                "/api/cvar-stress/simulate"
                "?shock_type=demand_surge&severity=1.0&cvar_alpha=0.5&mode=legacy"
            )
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(
            _req_cvar_simulate, iterations=stress_iterations, warmup=1
        )
        api_benchmarks["get_cvar_stress_simulate_legacy"] = {
            "endpoint": "GET /api/cvar-stress/simulate?shock_type=demand_surge&severity=1.0&cvar_alpha=0.5&mode=legacy",
            "input_scale": (
                f"stratified interactive horizon ({body['days_evaluated']} days) "
                "+ HiGHS S=64 MILP + 3-policy CP-SAT replay"
            ),
            "http_status": 200,
            "days_evaluated": body["days_evaluated"],
            **stats,
        }

        def _req_cvar_simulate_isolated() -> dict[str, Any]:
            r = client.get(
                "/api/cvar-stress/simulate"
                "?shock_type=demand_surge&severity=1.0&cvar_alpha=0.5&mode=isolated"
            )
            assert r.status_code == 200
            return r.json()

        stats_iso, body_iso = _time_callable(
            _req_cvar_simulate_isolated, iterations=min(stress_iterations, 3), warmup=1
        )
        api_benchmarks["get_cvar_stress_simulate_isolated"] = {
            "endpoint": "GET /api/cvar-stress/simulate?shock_type=demand_surge&severity=1.0&cvar_alpha=0.5&mode=isolated",
            "input_scale": (
                f"train-only fit/book/select + stratified test slice ({body_iso['days_evaluated']} days) "
                "+ HiGHS S=64 MILP + 3-policy CP-SAT replay"
            ),
            "http_status": 200,
            "days_evaluated": body_iso["days_evaluated"],
            **stats_iso,
        }

        copilot_payload = {
            "message": f"Diagnose delay risk and reroute options for {sample_order_id} under $60 budget",
            "order_id": sample_order_id,
            "provider": "offline",
            "language": "en",
        }

        def _req_copilot_chat() -> dict[str, Any]:
            r = client.post("/api/copilot/chat", json=copilot_payload)
            assert r.status_code == 200
            return r.json()

        stats, body = _time_callable(
            _req_copilot_chat, iterations=min(api_iterations, 12), warmup=warmup
        )
        api_benchmarks["post_copilot_chat_offline"] = {
            "endpoint": "POST /api/copilot/chat",
            "input_scale": "order lookup + XGBoost/SHAP + CP-SAT + Hybrid RAG + offline synthesis",
            "http_status": 200,
            "provider_used": body["provider_used"],
            **stats,
        }

        # ------------------------------------------------------------------
        # 2. Direct Optimizer Kernel Benchmarks
        # ------------------------------------------------------------------
        optimizer_benchmarks: dict[str, Any] = {}

        batch_30 = load_batch_orders(batch_size=30, selection_strategy="mixed_tier_high_risk")
        batch_100 = load_batch_orders(batch_size=100, selection_strategy="mixed_tier_high_risk")

        cp30_solver_ms: list[float] = []

        def _solve_cp30() -> dict[str, Any]:
            res = solve_batch_optimization(
                batch_size=len(batch_30),
                total_budget=250.0,
                penalty_multiplier=0.15,
                orders=batch_30,
                selection_strategy="mixed_tier_high_risk",
                enable_operational_constraints=True,
            )
            assert res["status"] in ("OPTIMAL", "FEASIBLE")
            return res

        for _ in range(warmup):
            _solve_cp30()
        cp30_wall_ms: list[float] = []
        cp30_last: dict[str, Any] = {}
        for _ in range(solver_iterations):
            t0 = time.perf_counter()
            cp30_last = _solve_cp30()
            cp30_wall_ms.append((time.perf_counter() - t0) * 1000.0)
            cp30_solver_ms.append(float(cp30_last["solver_metadata"]["solve_time_ms"]))

        optimizer_benchmarks["cp_sat_batch_30"] = {
            "engine": "Google OR-Tools CP-SAT",
            "input_scale": f"N={len(batch_30)} orders, 4 shipping tiers, 4 constraint families, budget=$250",
            "solver_status": cp30_last["status"],
            "wall_clock": summarize_latencies(cp30_wall_ms),
            "solver_only": summarize_latencies(cp30_solver_ms),
        }

        cp100_solver_ms: list[float] = []
        cp100_wall_ms: list[float] = []
        cp100_last: dict[str, Any] = {}

        def _solve_cp100() -> dict[str, Any]:
            res = solve_batch_optimization(
                batch_size=len(batch_100),
                total_budget=600.0,
                penalty_multiplier=0.15,
                orders=batch_100,
                selection_strategy="mixed_tier_high_risk",
                enable_operational_constraints=True,
            )
            assert res["status"] in ("OPTIMAL", "FEASIBLE")
            return res

        for _ in range(warmup):
            _solve_cp100()
        for _ in range(min(solver_iterations, 10)):
            t0 = time.perf_counter()
            cp100_last = _solve_cp100()
            cp100_wall_ms.append((time.perf_counter() - t0) * 1000.0)
            cp100_solver_ms.append(float(cp100_last["solver_metadata"]["solve_time_ms"]))

        optimizer_benchmarks["cp_sat_batch_100"] = {
            "engine": "Google OR-Tools CP-SAT",
            "input_scale": f"N={len(batch_100)} orders (API max), 4 shipping tiers, 4 constraint families, budget=$600",
            "solver_status": cp100_last["status"],
            "wall_clock": summarize_latencies(cp100_wall_ms),
            "solver_only": summarize_latencies(cp100_solver_ms),
        }

        # Pre-build S=64 CVaR scenario ensemble once so MILP solver timing is cleanly separated
        t_ens0 = time.perf_counter()
        ensemble_64 = build_cvar_scenario_ensemble(n_scenarios=64, seed=2026)
        ensemble_build_ms = round((time.perf_counter() - t_ens0) * 1000.0, 2)

        for key, alpha_val in (
            ("highs_cvar95_milp_s64_alpha_050", 0.50),
            ("highs_cvar95_milp_s64_alpha_085", 0.85),
        ):
            milp_wall_ms: list[float] = []
            milp_solver_ms: list[float] = []
            milp_last: dict[str, Any] = {}
            for _ in range(warmup):
                optimize_cvar_buffers(
                    alpha=alpha_val,
                    beta=CVAR_BETA,
                    n_scenarios=64,
                    seed=2026,
                    scenario_ensemble=ensemble_64,
                )
            for _ in range(solver_iterations):
                t0 = time.perf_counter()
                milp_last = optimize_cvar_buffers(
                    alpha=alpha_val,
                    beta=CVAR_BETA,
                    n_scenarios=64,
                    seed=2026,
                    scenario_ensemble=ensemble_64,
                )
                milp_wall_ms.append((time.perf_counter() - t0) * 1000.0)
                milp_solver_ms.append(float(milp_last["solver_ms"]))
                assert milp_last["solver_success"] is True

            optimizer_benchmarks[key] = {
                "engine": milp_last["solver_name"],
                "input_scale": (
                    f"S=64 scenarios, beta=0.95, alpha={alpha_val:.2f}, "
                    "6 Stage-1 vars (4 integer + 2 continuous) + 960 Stage-2 vars"
                ),
                "ensemble_build_ms": ensemble_build_ms,
                "solver_success": bool(milp_last["solver_success"]),
                "optimal_buffers": milp_last["optimal_buffers"],
                "wall_clock": summarize_latencies(milp_wall_ms),
                "solver_only": summarize_latencies(milp_solver_ms),
            }

        # Discrete CVaR95 LP vs closed-form on a 147-day loss vector
        rng = np.random.Generator(np.random.PCG64(2026))
        losses_147 = rng.lognormal(mean=9.8, sigma=0.65, size=147)
        lp_stats, (lp_val, _eta) = _time_callable(
            lambda: compute_cvar95_lp(losses_147, beta=CVAR_BETA),
            iterations=max(api_iterations, 30),
            warmup=warmup,
        )
        cf_stats, cf_val = _time_callable(
            lambda: compute_discrete_cvar95(losses_147, beta=CVAR_BETA),
            iterations=max(api_iterations, 50),
            warmup=warmup,
        )
        optimizer_benchmarks["highs_cvar95_lp_147d"] = {
            "engine": "SciPy HiGHS linprog vs closed-form Rockafellar-Uryasev",
            "input_scale": "N=147 daily losses, beta=0.95 (seed=2026 lognormal)",
            "lp_vs_closed_form_abs_diff": round(abs(lp_val - cf_val), 9),
            "lp_highs": lp_stats,
            "closed_form": cf_stats,
        }

    total_runtime_s = round(time.perf_counter() - t_suite_start, 2)

    report: dict[str, Any] = {
        "benchmark_version": BENCHMARK_VERSION,
        "git_commit": _git_short_head(),
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "total_runtime_seconds": total_runtime_s,
        "methodology": {
            "execution_mode": "offline_in_process_isolated",
            "api_transport": "FastAPI TestClient (ASGI in-process, zero network overhead)",
            "seed": seed,
            "warmup_iterations": warmup,
            "api_iterations": api_iterations,
            "solver_iterations": solver_iterations,
            "stress_iterations": stress_iterations,
            "data_isolation_note": (
                "Bootstraps into an ephemeral TemporaryDirectory without touching tracked "
                "artifacts/ or docs/audit/ frozen files. Automatically uses real DataCo CSV "
                "if present at data/raw/DataCoSupplyChainDataset.csv; otherwise falls back to "
                "the exact-schema deterministic synthetic DataCo generator."
            ),
        },
        "environment": {
            "python_version": platform.python_version(),
            "hardware": _collect_hardware_info(),
            "libraries": _collect_library_versions(),
        },
        "dataset_bootstrap": bootstrap_info,
        "api_benchmarks": api_benchmarks,
        "optimizer_benchmarks": optimizer_benchmarks,
        "headline_summary": {
            "health_p50_ms": api_benchmarks["get_health"]["p50_ms"],
            "health_p95_ms": api_benchmarks["get_health"]["p95_ms"],
            "order_inspect_shap_p50_ms": api_benchmarks["get_order_inspect_shap"]["p50_ms"],
            "order_inspect_shap_p95_ms": api_benchmarks["get_order_inspect_shap"]["p95_ms"],
            "cvar_isolation_summary_p50_ms": api_benchmarks["get_cvar_isolation_summary"]["p50_ms"],
            "cvar_isolation_summary_p95_ms": api_benchmarks["get_cvar_isolation_summary"]["p95_ms"],
            "cvar_stress_simulate_legacy_p50_ms": api_benchmarks["get_cvar_stress_simulate_legacy"]["p50_ms"],
            "cvar_stress_simulate_legacy_p95_ms": api_benchmarks["get_cvar_stress_simulate_legacy"]["p95_ms"],
            "cvar_stress_simulate_isolated_p50_ms": api_benchmarks["get_cvar_stress_simulate_isolated"]["p50_ms"],
            "cvar_stress_simulate_isolated_p95_ms": api_benchmarks["get_cvar_stress_simulate_isolated"]["p95_ms"],
            "copilot_offline_chat_p50_ms": api_benchmarks["post_copilot_chat_offline"]["p50_ms"],
            "copilot_offline_chat_p95_ms": api_benchmarks["post_copilot_chat_offline"]["p95_ms"],
            "cp_sat_batch_30_wall_p50_ms": optimizer_benchmarks["cp_sat_batch_30"]["wall_clock"]["p50_ms"],
            "cp_sat_batch_30_solver_p50_ms": optimizer_benchmarks["cp_sat_batch_30"]["solver_only"]["p50_ms"],
            "cp_sat_batch_100_wall_p50_ms": optimizer_benchmarks["cp_sat_batch_100"]["wall_clock"]["p50_ms"],
            "highs_cvar_milp_s64_a050_p50_ms": optimizer_benchmarks["highs_cvar95_milp_s64_alpha_050"]["wall_clock"]["p50_ms"],
            "highs_cvar_milp_s64_a050_p95_ms": optimizer_benchmarks["highs_cvar95_milp_s64_alpha_050"]["wall_clock"]["p95_ms"],
            "highs_cvar_milp_s64_a085_p50_ms": optimizer_benchmarks["highs_cvar95_milp_s64_alpha_085"]["wall_clock"]["p50_ms"],
            "all_checks_passed": True,
        },
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run ChainCopilot V2.8 reproducible API & optimizer performance benchmarks."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Path to write JSON benchmark report (default: {DEFAULT_OUTPUT_PATH}).",
    )
    parser.add_argument("--api-iterations", type=int, default=20)
    parser.add_argument("--solver-iterations", type=int, default=15)
    parser.add_argument("--stress-iterations", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--synthetic-orders", type=int, default=12_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = run_benchmark(
        api_iterations=args.api_iterations,
        solver_iterations=args.solver_iterations,
        stress_iterations=args.stress_iterations,
        warmup=args.warmup,
        synthetic_orders=args.synthetic_orders,
        seed=args.seed,
        output_path=args.output,
    )

    print(
        f"ChainCopilot {report['benchmark_version']} benchmark ({report['git_commit']}) "
        f"finished in {report['total_runtime_seconds']}s "
        f"[data_source={report['dataset_bootstrap']['data_source']}]"
    )
    print(f"Wrote benchmark report -> {args.output}")
    print("\n--- API Endpoints (ms) ---")
    for name, item in report["api_benchmarks"].items():
        print(
            f"  {name:30s} p50={item['p50_ms']:7.2f}  p95={item['p95_ms']:7.2f}  "
            f"max={item['max_ms']:7.2f}  rps={item['throughput_ops_per_sec']:7.1f}"
        )
    print("\n--- Optimizer Solvers (ms) ---")
    for name, item in report["optimizer_benchmarks"].items():
        if "wall_clock" in item:
            wc = item["wall_clock"]
            so = item["solver_only"]
            print(
                f"  {name:34s} wall_p50={wc['p50_ms']:7.2f}  wall_p95={wc['p95_ms']:7.2f}  "
                f"solver_p50={so['p50_ms']:7.2f}"
            )
        else:
            lp = item["lp_highs"]
            cf = item["closed_form"]
            print(
                f"  {name:34s} lp_p50={lp['p50_ms']:7.3f}  closed_p50={cf['p50_ms']:7.3f}  "
                f"abs_diff={item['lp_vs_closed_form_abs_diff']}"
            )


if __name__ == "__main__":
    main()
