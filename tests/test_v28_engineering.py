"""ChainCopilot V2.8 — Engineering Robustness, OpenAPI Contract & Provenance Tests.

Covers:
1. FastAPI OpenAPI 3.x schema completeness (routes, summaries, responses, Pydantic $ref integrity).
2. Boundary inputs & failure paths (4xx/503 responses, zero uncaught 500 stack-trace leaks).
3. Offline synthetic / CI fixture dataset integrity (schema, non-null keys, leakage-free splits, SQLite).
4. Model/experiment provenance metadata, SHA-256 digest determinism, and frozen audit self-checks.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from eval.benchmark_v28 import DEFAULT_OUTPUT_PATH, summarize_latencies
from src.api.main import app
from src.config import ROOT_DIR, settings
from src.data.leakage_audit import (
    ALL_MODEL_FEATURES,
    DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS,
    DERIVED_ACTIONABLE_FEATURE,
    PRIMARY_ACTIONABLE_FEATURE,
    TARGET_COLUMN,
    assert_no_leakage,
)
from src.data.prepare_dataco import (
    _generate_exact_schema_fallback,
    aggregate_to_order_level,
    persist_sqlite_operational_db,
    temporal_order_split,
)
from src.reasoning.cvar_stress import STRESS_SCENARIOS
from src.reasoning.provenance import (
    EXPERIMENT_VERSION,
    SCHEMA_VERSION,
    build_experiment_metadata,
    compute_data_digest,
    infer_artifact_role,
    load_audit_artifact,
)

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

EXPECTED_CORE_ROUTES: tuple[tuple[str, str], ...] = (
    ("get", "/api/health"),
    ("get", "/api/metrics"),
    ("get", "/api/orders"),
    ("get", "/api/orders/{order_id}/inspect"),
    ("post", "/api/orders/inspect"),
    ("get", "/api/orders/template"),
    ("post", "/api/orders/upload"),
    ("post", "/api/optimize/batch"),
    ("post", "/api/copilot/chat"),
    ("get", "/api/dispatch/{day}"),
    ("get", "/api/stochastic/summary"),
    ("get", "/api/stochastic/{day}"),
    ("get", "/api/validation/summary"),
    ("get", "/api/remediation/summary"),
    ("get", "/api/remediation/{day}"),
    ("get", "/api/cvar-stress/summary"),
    ("get", "/api/cvar-stress/simulate"),
    ("get", "/api/cvar-isolation/summary"),
)


def _client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def _valid_sample_order(order_id: str = "TEST-ORD-1") -> dict[str, Any]:
    return {
        "order_id": order_id,
        "Shipping Mode": "Standard Class",
        "Days for shipment (scheduled)": 4,
        "Order Region": "Southeast Asia",
        "Market": "Pacific Asia",
        "Category Name": "Cleats",
        "Department Name": "Fan Shop",
        "Customer Segment": "Corporate",
        "Type": "DEBIT",
        "Order Item Quantity": 2,
        "Sales": 450.0,
        "Order Item Discount Rate": 0.05,
        "Order Item Product Price": 225.0,
        "Latitude": 1.3521,
        "Longitude": 103.8198,
        "order_month": 6,
        "order_dayofweek": 2,
        "order_hour": 11,
        "item_count": 1,
    }


def _collect_refs(node: Any) -> set[str]:
    refs: set[str] = set()
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str):
            refs.add(node["$ref"])
        for value in node.values():
            refs.update(_collect_refs(value))
    elif isinstance(node, list):
        for item in node:
            refs.update(_collect_refs(item))
    return refs


# =============================================================================
# 1. OpenAPI Schema Completeness & Structural Integrity
# =============================================================================


def test_openapi_schema_structure_and_core_routes():
    spec = app.openapi()
    # Must serialize cleanly to JSON
    encoded = json.dumps(spec)
    assert len(encoded) > 1000

    assert spec["openapi"].startswith("3.")
    assert spec["info"]["title"] == "ChainCopilot API"
    assert spec["info"]["version"]
    assert spec["info"]["description"]

    paths = spec["paths"]
    for method, route in EXPECTED_CORE_ROUTES:
        assert route in paths, f"Missing route in OpenAPI schema: {route}"
        assert method in paths[route], f"Missing method {method.upper()} for {route}"
        op = paths[route][method]
        assert isinstance(op.get("summary"), str) and op["summary"].strip()
        assert isinstance(op.get("operationId"), str) and op["operationId"].strip()
        responses = op.get("responses", {})
        assert "200" in responses, f"Route {method.upper()} {route} missing 200 response"
        assert responses["200"].get("content"), f"Route {method.upper()} {route} empty 200 content"


def test_openapi_pydantic_request_schemas_resolve_cleanly():
    spec = app.openapi()
    schemas = spec.get("components", {}).get("schemas", {})

    required_models = {
        "BatchOptimizeRequest",
        "UploadOrdersRequest",
        "CopilotChatRequest",
        "ChatHistoryItem",
        "HTTPValidationError",
        "ValidationError",
    }
    assert required_models.issubset(schemas.keys())

    # Every $ref in paths and components must resolve to a defined component schema
    all_refs = _collect_refs(spec["paths"]) | _collect_refs(schemas)
    assert all_refs, "Expected non-empty $ref definitions in OpenAPI spec"
    for ref in all_refs:
        assert ref.startswith("#/components/schemas/"), f"Unexpected ref format: {ref}"
        target_name = ref.removeprefix("#/components/schemas/")
        assert target_name in schemas, f"Broken OpenAPI $ref: {ref}"

    batch_props = schemas["BatchOptimizeRequest"]["properties"]
    assert batch_props["batch_size"]["minimum"] == 1
    assert batch_props["batch_size"]["maximum"] == 100
    assert batch_props["total_budget"]["minimum"] == 0.0
    assert batch_props["total_budget"]["maximum"] == 5000.0
    assert batch_props["penalty_multiplier"]["minimum"] == 0.01
    assert batch_props["penalty_multiplier"]["maximum"] == 1.0

    chat_props = schemas["CopilotChatRequest"]["properties"]
    assert chat_props["message"]["minLength"] == 1
    assert chat_props["message"]["maxLength"] == 2000


def test_openapi_query_parameter_constraints_declared():
    spec = app.openapi()
    sim_params = {
        p["name"]: p["schema"]
        for p in spec["paths"]["/api/cvar-stress/simulate"]["get"]["parameters"]
    }
    assert sim_params["severity"]["minimum"] == 0.25
    assert sim_params["severity"]["maximum"] == 2.0
    assert sim_params["cvar_alpha"]["minimum"] == 0.0
    assert sim_params["cvar_alpha"]["maximum"] == 1.0
    assert set(sim_params["mode"]["enum"]) == {"isolated", "legacy"}

    iso_params = {
        p["name"]: p["schema"]
        for p in spec["paths"]["/api/cvar-isolation/summary"]["get"]["parameters"]
    }
    assert set(iso_params["source"]["enum"]) == {"auto", "frozen", "rebuilt"}


# =============================================================================
# 2. Boundary Inputs & Failure Paths (Clean 4xx / 503, Zero Uncaught 500)
# =============================================================================


@pytest.mark.parametrize(
    "url",
    [
        "/api/orders?limit=0",
        "/api/orders?limit=201",
        "/api/orders?offset=-1",
        "/api/orders?risk_level=Critical",
        "/api/cvar-stress/simulate?severity=0.10",
        "/api/cvar-stress/simulate?severity=3.50",
        "/api/cvar-stress/simulate?severity=nan",
        "/api/cvar-stress/simulate?cvar_alpha=-0.1",
        "/api/cvar-stress/simulate?cvar_alpha=1.5",
        "/api/cvar-stress/simulate?cvar_alpha=inf",
        "/api/cvar-stress/simulate?shock_type=unknown_shock",
        "/api/cvar-stress/simulate?mode=unsupported",
        "/api/cvar-isolation/summary?source=bad_source",
        "/api/cvar-stress/summary?source=bad_source",
        "/api/validation/summary?source=bad_source",
        "/api/stochastic/summary?source=bad_source",
        "/api/remediation/summary?source=bad_source",
        "/api/dispatch/2017-10-24?budget=-1",
        "/api/dispatch/2017-10-24?slots=500",
        "/api/stochastic/2018-01-28?scenarios=4",
        "/api/stochastic/2018-01-28?shortage_penalty=-10",
    ],
)
def test_boundary_query_params_return_422_without_traceback(url: str):
    resp = _client().get(url)
    assert resp.status_code == 422, f"Expected 422 for {url}, got {resp.status_code}: {resp.text}"
    assert "Traceback" not in resp.text
    assert "detail" in resp.json()


@pytest.mark.parametrize(
    ("endpoint", "payload", "expected_codes"),
    [
        ("/api/optimize/batch", {"custom_orders": []}, {422}),
        ("/api/optimize/batch", {"batch_size": 0}, {422}),
        ("/api/optimize/batch", {"batch_size": 101}, {422}),
        ("/api/optimize/batch", {"total_budget": -5.0}, {422}),
        ("/api/optimize/batch", {"penalty_multiplier": 2.5}, {422}),
        ("/api/optimize/batch", {"replay_day": "2026/01/01"}, {422}),
        ("/api/optimize/batch", {"capacity_overrides": {"Invalid Tier": 5}}, {422}),
        ("/api/optimize/batch", {"capacity_overrides": {"Same Day": -2}}, {422}),
        (
            "/api/optimize/batch",
            {"custom_orders": [_valid_sample_order("DUP-1"), _valid_sample_order("DUP-1")]},
            {422},
        ),
        (
            "/api/optimize/batch",
            {"custom_orders": [{**_valid_sample_order(), "Days for shipment (scheduled)": 0}]},
            {422},
        ),
        (
            "/api/optimize/batch",
            {"custom_orders": [{**_valid_sample_order(), "Sales": -100.0}]},
            {422},
        ),
        (
            "/api/optimize/batch",
            {"custom_orders": [{**_valid_sample_order(), "order_hour": 25}]},
            {422},
        ),
        ("/api/orders/inspect", {"order_id": "MISSING-MODE"}, {400}),
        ("/api/orders/inspect", {"Shipping Mode": "Standard Class"}, {422}),
        ("/api/orders/upload", {"csv_text": "short"}, {422}),
        ("/api/orders/upload", {"csv_text": "order_id,Sales,Shipping Mode\n"}, {400}),
        (
            "/api/orders/upload",
            {"csv_text": "order_id,Sales,Shipping Mode\nU-1,-50.0,Standard Class\n"},
            {422},
        ),
        ("/api/copilot/chat", {"message": ""}, {422}),
        ("/api/copilot/chat", {"message": "x" * 2001}, {422}),
        ("/api/copilot/chat", {"message": "hello", "provider": "unknown"}, {422}),
        ("/api/copilot/chat", {"message": "hello", "language": "fr"}, {422}),
    ],
)
def test_boundary_post_payloads_return_clean_4xx(
    endpoint: str,
    payload: dict[str, Any],
    expected_codes: set[int],
):
    resp = _client().post(endpoint, json=payload)
    assert resp.status_code in expected_codes, (
        f"Expected {expected_codes} for POST {endpoint}, got {resp.status_code}: {resp.text}"
    )
    assert "Traceback" not in resp.text
    assert "detail" in resp.json()


def test_missing_db_and_artifacts_return_503_gracefully(monkeypatch, tmp_path: Path):
    from src.api import main as api_main
    from src.reasoning import provenance

    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "missing.db"))
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path / "empty_artifacts"))
    monkeypatch.setattr(settings, "processed_dir", str(tmp_path / "empty_processed"))
    monkeypatch.setattr(provenance, "ROOT_DIR", tmp_path)
    api_main._SCORED_ORDERS_CACHE["key"] = None
    api_main._SCORED_ORDERS_CACHE["rows"] = []

    client = _client()

    # Health stays 200 and honestly reports unready DB/model
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    health_body = health_resp.json()
    assert health_body["db_ready"] is False
    assert health_body["model_ready"] is False

    # Missing operational DB & missing audit artifacts must return 503, never 500
    endpoints_503 = [
        "/api/orders",
        "/api/metrics",
        "/api/orders/template",
        "/api/stochastic/summary?source=frozen",
        "/api/validation/summary?source=frozen",
        "/api/remediation/summary?source=frozen",
        "/api/cvar-stress/summary?source=frozen",
        "/api/cvar-isolation/summary?source=frozen",
        "/api/cvar-isolation/summary?source=rebuilt",
    ]
    for url in endpoints_503:
        resp = client.get(url)
        assert resp.status_code == 503, f"Expected 503 for {url}, got {resp.status_code}: {resp.text}"
        assert "Traceback" not in resp.text
        assert "detail" in resp.json()

    # Unknown order lookup returns clean 404
    not_found = client.get("/api/orders/ORD-NONEXISTENT-999999/inspect")
    assert not_found.status_code == 404
    assert "Traceback" not in not_found.text


# =============================================================================
# 3. Synthetic / CI Fixture Dataset Integrity (Offline Schema & Splits)
# =============================================================================


def test_synthetic_fixture_schema_non_null_keys_and_temporal_splits(tmp_path: Path):
    assert_no_leakage(ALL_MODEL_FEATURES)

    raw_df = _generate_exact_schema_fallback(n_orders=600, seed=42)
    required_raw_cols = {
        "Order Id",
        "order date (DateOrders)",
        "shipping date (DateOrders)",
        "Days for shipping (real)",
        "Delivery Status",
        PRIMARY_ACTIONABLE_FEATURE,
        DERIVED_ACTIONABLE_FEATURE,
        TARGET_COLUMN,
    }
    assert required_raw_cols.issubset(raw_df.columns)
    assert raw_df["Order Id"].notna().all()
    assert raw_df["order date (DateOrders)"].notna().all()
    assert raw_df[TARGET_COLUMN].isin([0, 1]).all()

    orders_df, stats = aggregate_to_order_level(raw_df)
    # Conflict-label filter must drop injected multi-item label conflicts
    assert stats["dropped_conflicting_orders"] >= 1
    assert stats["dropped_invalid_dates"] == 0
    assert orders_df["Order Id"].is_unique
    assert orders_df["order_id"].is_unique

    model_cols = ["order_id", "Order Id", "order_date", *ALL_MODEL_FEATURES, TARGET_COLUMN]
    assert not orders_df[model_cols].isna().any().any()
    assert (orders_df["Sales"] >= 0).all()
    assert orders_df["order_hour"].between(0, 23).all()
    assert (
        orders_df[PRIMARY_ACTIONABLE_FEATURE]
        .map(DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS)
        .eq(orders_df[DERIVED_ACTIONABLE_FEATURE])
        .all()
    )

    train_df, val_df, test_df = temporal_order_split(orders_df)
    assert len(train_df) + len(val_df) + len(test_df) == len(orders_df)
    assert set(train_df["Order Id"]).isdisjoint(set(val_df["Order Id"]))
    assert set(train_df["Order Id"]).isdisjoint(set(test_df["Order Id"]))
    assert set(val_df["Order Id"]).isdisjoint(set(test_df["Order Id"]))
    assert train_df["order_date"].max() <= val_df["order_date"].min()
    assert val_df["order_date"].max() <= test_df["order_date"].min()

    # Verify offline SQLite operational persistence
    db_file = tmp_path / "fixture.db"
    persist_sqlite_operational_db(test_df, db_file)
    assert db_file.is_file()

    conn = sqlite3.connect(db_file)
    try:
        order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        null_keys = conn.execute("SELECT COUNT(*) FROM orders WHERE order_id IS NULL").fetchone()[0]
        tier_count = conn.execute("SELECT COUNT(*) FROM shipping_options").fetchone()[0]
    finally:
        conn.close()

    assert order_count == min(500, len(test_df))
    assert null_keys == 0
    assert tier_count == 4


# =============================================================================
# 4. Experiment Provenance, SHA-256 Digest & Frozen Audit Self-Checks
# =============================================================================


def test_provenance_data_digest_is_deterministic_and_tamper_sensitive(tmp_path: Path):
    for name, body in (
        ("train.csv", "order_id,Sales\nORD-1,100.0\n"),
        ("val.csv", "order_id,Sales\nORD-2,200.0\n"),
        ("test.csv", "order_id,Sales\nORD-3,300.0\n"),
    ):
        (tmp_path / name).write_text(body, encoding="utf-8")

    prep_stub = {
        "data_source": "synthetic_dataco_schema_fallback",
        "aggregation_stats": {"clean_orders": 3},
        "splits": {"train": {"orders": 1}, "val_calibration": {"orders": 1}, "test": {"orders": 1}},
    }
    (tmp_path / "data_prep_report.json").write_text(json.dumps(prep_stub), encoding="utf-8")

    d1 = compute_data_digest(processed_dir=tmp_path)
    d2 = compute_data_digest(processed_dir=tmp_path)
    assert d1 == d2
    assert SHA256_RE.match(d1["digest"])
    assert d1["short_digest"] == d1["digest"][:12]
    assert len(d1["files"]) == 4

    meta = build_experiment_metadata(
        artifact_role="rebuilt_artifacts_dir",
        processed_dir=tmp_path,
    )
    assert meta["experiment_version"] == EXPERIMENT_VERSION
    assert meta["version"] == SCHEMA_VERSION
    assert meta["data_digest"] == d1["digest"]
    assert meta["load_source"] == "rebuilt_artifacts_dir"

    assert infer_artifact_role(ROOT_DIR / "docs/audit/sample.json") == "frozen_docs_audit"
    assert infer_artifact_role(tmp_path / "sample.json") == "rebuilt_artifacts_dir"

    # Tampering a single byte must alter the SHA-256 digest
    (tmp_path / "test.csv").write_text("order_id,Sales\nORD-3,300.1\n", encoding="utf-8")
    d3 = compute_data_digest(processed_dir=tmp_path)
    assert d3["digest"] != d1["digest"]


@pytest.mark.parametrize(
    "filename",
    ["stochastic.json", "validation.json", "remediation.json", "cvar_stress.json"],
)
def test_frozen_v24_audits_have_valid_provenance_envelope(filename: str):
    payload = load_audit_artifact(filename, source="frozen")
    assert payload["experiment_version"] == EXPERIMENT_VERSION
    assert payload["version"] == SCHEMA_VERSION
    assert payload["load_source"] == "frozen_docs_audit"
    assert SHA256_RE.match(str(payload["data_digest"]))
    assert isinstance(payload.get("generated_at_utc"), str) and payload["generated_at_utc"]


def test_frozen_cvar_isolation_audit_sha256_and_structure():
    payload = load_audit_artifact("cvar_isolation_95a77d0.json", source="frozen")
    assert payload["base_commit"] == "95a77d0"
    assert payload["pairwise_day_overlap"] == 0
    assert payload["pairwise_order_overlap"] == 0
    assert SHA256_RE.match(str(payload["optimization_ensemble_sha256"]))

    source_files = payload["source_files"]
    assert len(source_files) == 4
    for digest in source_files.values():
        assert SHA256_RE.match(str(digest))

    for split_name in ("train", "validation", "test"):
        split = payload["splits"][split_name]
        assert split["orders"] > 0
        assert SHA256_RE.match(str(split["order_ids_sha256"]))

    assert set(payload["matrix"].keys()) == set(STRESS_SCENARIOS.keys())
    for cells in payload["matrix"].values():
        for policy_name in (
            "baseline_no_remediation",
            "static_heuristic_remediation",
            "risk_neutral_expected",
            "cvar95_balanced",
            "cvar95_conservative",
            "validation_selected",
        ):
            cell = cells[policy_name]
            assert math.isfinite(cell["mean_total_cost_usd"])
            assert math.isfinite(cell["p95_total_cost_usd"])
            assert math.isfinite(cell["cvar95_total_cost_usd"])
            assert cell["cvar95_total_cost_usd"] + 1e-6 >= cell["p95_total_cost_usd"]


def test_tracked_model_metrics_and_data_prep_metadata_integrity():
    prep = json.loads((ROOT_DIR / "artifacts/data_prep_report.json").read_text(encoding="utf-8"))
    assert prep["leakage_audit_passed"] is True
    assert prep["aggregation_stats"]["clean_orders"] > 0
    assert prep["sqlite_operational_orders"] == 500

    metrics = json.loads((ROOT_DIR / "artifacts/model_metrics.json").read_text(encoding="utf-8"))
    assert metrics["selected_model"] == "XGBoost (Isotonic Calibrated)"
    assert len(metrics["models"]) == 4
    for model_row in metrics["models"]:
        for key in ("roc_auc", "pr_auc", "f1", "brier_score", "ece"):
            val = float(model_row[key])
            assert 0.0 <= val <= 1.0 and math.isfinite(val)

    sched = json.loads(
        (ROOT_DIR / "artifacts/shipping_mode_schedule_map.json").read_text(encoding="utf-8")
    )
    assert sched["mapping"] == DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS


def test_v28_benchmark_summarizer_and_artifact_contract():
    with pytest.raises(ValueError, match="non-empty"):
        summarize_latencies([])

    summary = summarize_latencies([10.0, 20.0, 30.0, 40.0, 50.0])
    assert summary["iterations"] == 5
    assert summary["min_ms"] <= summary["p50_ms"] <= summary["p95_ms"] <= summary["max_ms"]
    assert summary["throughput_ops_per_sec"] > 0

    if DEFAULT_OUTPUT_PATH.is_file():
        bench = json.loads(DEFAULT_OUTPUT_PATH.read_text(encoding="utf-8"))
        assert bench["benchmark_version"] == "v2.8"
        assert bench["headline_summary"]["all_checks_passed"] is True
        assert bench["environment"]["python_version"]
        assert bench["environment"]["hardware"]["cpu_count"] >= 1
        assert len(bench["api_benchmarks"]) >= 7
        assert len(bench["optimizer_benchmarks"]) >= 4
        for item in bench["api_benchmarks"].values():
            assert item["http_status"] == 200
            assert 0.0 < item["min_ms"] <= item["p50_ms"] <= item["p95_ms"] <= item["max_ms"]
            assert item["throughput_ops_per_sec"] > 0


# =============================================================================
# 5. V2.8 P0/P1 Hardening & V2.6 Route Mounting Regression Tests
# =============================================================================


def test_v26_mounted_routes_and_openapi_tags_present():
    spec = app.openapi()
    paths = spec["paths"]

    expected_v26_routes = (
        ("get", "/api/v1/lcl/presets"),
        ("post", "/api/v1/lcl/plan"),
        ("post", "/api/v1/lcl/compare-fcl"),
        ("get", "/api/v1/freight/workflow"),
        ("get", "/api/v1/freight/radar/feed"),
        ("post", "/api/v1/freight/radar/evaluate"),
        ("get", "/api/v1/freight/scenarios"),
        ("get", "/api/v1/freight/scenarios/{scenario_id}"),
    )
    for method, route in expected_v26_routes:
        assert route in paths, f"Missing V2.6 route in OpenAPI: {route}"
        assert method in paths[route]
        op = paths[route][method]
        assert op.get("tags"), f"Missing tags on {method.upper()} {route}"
        assert op.get("summary"), f"Missing summary on {method.upper()} {route}"

    # All core routes must also declare tags and descriptions after V2.8 P1 hardening
    for method, route in EXPECTED_CORE_ROUTES:
        op = paths[route][method]
        assert op.get("tags"), f"Missing tags on {method.upper()} {route}"
        assert op.get("description"), f"Missing description on {method.upper()} {route}"


def test_p0_remediation_day_and_copilot_chat_return_503_when_artifacts_missing(
    monkeypatch, tmp_path: Path
):
    from src.ml.predict import get_predictor
    from src.rag.retriever import get_retriever
    from src.reasoning import remediation

    get_predictor.cache_clear()
    get_retriever.cache_clear()
    remediation._load_enriched_panel_cached.cache_clear()

    monkeypatch.setattr(settings, "raw_dataco_csv", str(tmp_path / "missing_raw.csv"))
    monkeypatch.setattr(settings, "processed_dir", str(tmp_path / "empty_processed"))
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path / "empty_artifacts"))
    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "missing.db"))

    client = _client()

    rem_resp = client.get("/api/remediation/2017-10-24")
    assert rem_resp.status_code == 503, f"Expected 503, got {rem_resp.status_code}: {rem_resp.text}"
    assert "Traceback" not in rem_resp.text
    assert "detail" in rem_resp.json()
    assert rem_resp.headers.get("X-Request-ID")

    chat_resp = client.post(
        "/api/copilot/chat",
        json={"message": "What is the escalation budget?", "provider": "offline"},
    )
    assert chat_resp.status_code == 503, f"Expected 503, got {chat_resp.status_code}: {chat_resp.text}"
    assert "Traceback" not in chat_resp.text
    assert "detail" in chat_resp.json()

    get_predictor.cache_clear()
    get_retriever.cache_clear()
    remediation._load_enriched_panel_cached.cache_clear()


def test_p0_nginx_and_docker_hardening_configs():
    nginx_text = (ROOT_DIR / "nginx.conf").read_text(encoding="utf-8")
    assert "client_max_body_size 10m;" in nginx_text
    assert "proxy_read_timeout" in nginx_text

    dockerignore = ROOT_DIR / ".dockerignore"
    assert dockerignore.is_file()
    ignore_lines = {line.strip() for line in dockerignore.read_text(encoding="utf-8").splitlines()}
    assert ".venv" in ignore_lines
    assert "frontend/node_modules" in ignore_lines
    assert ".git" in ignore_lines

    dockerfile_backend = (ROOT_DIR / "Dockerfile.backend").read_text(encoding="utf-8")
    assert "uv run --no-sync" in dockerfile_backend
    entrypoint = (ROOT_DIR / "scripts/docker_entrypoint.sh").read_text(encoding="utf-8")
    assert "uv run --no-sync" in entrypoint


def test_p1_lock_policy_cache_hits_and_invalidates_on_data_change(monkeypatch, tmp_path: Path):
    from src.reasoning import cvar_interactive

    cvar_interactive.clear_interactive_caches()
    processed = tmp_path / "processed"
    processed.mkdir()
    raw_file = tmp_path / "raw.csv"
    for name in ("train.csv", "val.csv", "test.csv"):
        (processed / name).write_text("col\n1\n", encoding="utf-8")
    raw_file.write_text("raw\n1\n", encoding="utf-8")

    monkeypatch.setattr(settings, "processed_dir", str(processed))
    monkeypatch.setattr(settings, "raw_dataco_csv", str(raw_file))

    call_count = {"lock": 0}

    def fake_lock_policy(root: Path, raw_path: Path, n_scenarios: int, backend: str):
        call_count["lock"] += 1
        return {
            "train": "t",
            "validation_frame": "v",
            "rates": {},
            "ensemble": [{"day": "2020-01-01"}],
            "selected": {"alpha": 0.0},
        }

    monkeypatch.setattr(cvar_interactive, "lock_policy", fake_lock_policy)
    monkeypatch.setattr(cvar_interactive, "optimize_cvar_buffers", lambda **kw: {
        "optimal_buffers": {"Same Day": 1},
        "upfront_reservation_cost_per_day_usd": 10.0,
    })
    monkeypatch.setattr(cvar_interactive, "read_split", lambda root, name: "test_df")
    monkeypatch.setattr(cvar_interactive, "interior", lambda df: df)
    monkeypatch.setattr(cvar_interactive, "check_separation", lambda a, b: None)
    monkeypatch.setattr(cvar_interactive, "panel", lambda df, rates: {"2020-01-05": []})
    monkeypatch.setattr(cvar_interactive, "stress_draws", lambda days, seed: {"2020-01-05": 1})
    monkeypatch.setattr(
        cvar_interactive,
        "evaluate_policy_on_scenario",
        lambda *args, **kwargs: {
            "mean_total_cost_usd": 100.0,
            "p95_total_cost_usd": 110.0,
            "cvar95_total_cost_usd": 120.0,
            "unfulfilled_order_ratio": 0.0,
            "gross_margin_change_pct": 0.0,
        },
    )

    cvar_interactive.simulate_isolated_stress("demand_surge", 1.0, 0.5)
    cvar_interactive.simulate_isolated_stress("slot_reduction", 1.25, 0.5)
    assert call_count["lock"] == 1, "Expected second isolated call to reuse cached lock_policy"

    # Mutating test.csv must NOT invalidate train/val lock_policy cache
    (processed / "test.csv").write_text("col\n1\n2\n3\n", encoding="utf-8")
    cvar_interactive.simulate_isolated_stress("demand_surge", 1.0, 0.5)
    assert call_count["lock"] == 1, "test.csv mutation must not affect train/val lock_policy"

    # Mutating train.csv MUST invalidate lock_policy cache
    (processed / "train.csv").write_text("col\n1\n2\n3\n4\n", encoding="utf-8")
    cvar_interactive.simulate_isolated_stress("demand_surge", 1.0, 0.5)
    assert call_count["lock"] == 2, "train.csv mutation must invalidate cached lock_policy"

    cvar_interactive.clear_interactive_caches()
