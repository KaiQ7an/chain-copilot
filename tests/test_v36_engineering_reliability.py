"""V3.6 operational contracts and offline fault injection."""

import asyncio
import hashlib
import json
import logging
import os
import sqlite3
from collections import deque
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from eval.v36_reliability_benchmark import (
    BATCH,
    CHAT,
    OPS,
    OUTPUT,
    cases,
    contract,
    failures,
    offline,
    run_case,
)
from src.api.main import app
from src.config import settings
from src.ops import structured_logging as audit
from src.ops.drift_monitor import check_drift, psi
from src.ops.model_registry import inventory

client = TestClient(app)
DRIFT = OPS + "drift-check"


def test_registry_tracks_bytes_and_missing_assets(tmp_path):
    name = "xgb_calibrated_bundle.joblib"

    def snapshot():
        return inventory(tmp_path, tmp_path)["items"][name]

    assert snapshot()["degraded"] and not snapshot()["exists"]
    file = tmp_path / name
    file.write_bytes(b"first")
    assert snapshot()["sha256"] == hashlib.sha256(b"first").hexdigest()
    file.write_bytes(b"second")
    assert snapshot()["sha256"] == hashlib.sha256(b"second").hexdigest()
    file.write_bytes(b"")
    assert snapshot()["degraded"] and snapshot()["exists"]
    assert "/Users/" not in json.dumps(inventory(tmp_path, tmp_path))


def test_drift_components():
    assert psi([1] * 5, [1] * 10) == 0
    assert psi([1] * 5, [2] * 5) > 0.25
    ref = {"sales": [1, 2] * 10}
    assert check_drift(ref, ref)["level"] == "ok"
    assert check_drift(ref, {"sales": [1, 2] * 9 + [None, None]})["level"] == "warning"
    result = check_drift(ref, {"sales": [4, 4, None]})
    assert result["level"] == "critical"
    feature = result["features"]["sales"]
    assert feature["mean_shift"] == 5 and feature["std_shift"] == -1
    assert feature["missing_delta"] == pytest.approx(1 / 3)
    assert feature["out_of_range"] == 1
    assert set(feature["alerts"]) == {
        "psi",
        "mean_shift",
        "std_shift",
        "missing_delta",
        "out_of_range",
    }


@pytest.mark.parametrize(
    "body",
    [
        {"extra": 1},
        {"reference": None},
        {"reference": {}, "current": {}},
        {"reference": {"a": [0]}},
        {"reference": {"a": [1]}, "current": {"b": [1]}},
        {"reference": {"a": [None]}, "current": {"a": [1]}},
        *[
            {"reference": {"a": [1]}, "current": {"a": v}}
            for v in ([], [True], ["2"], [{}], [1e13], [1] * 4097)
        ],
    ],
)
def test_strict_input(body):
    assert client.post(DRIFT, json=body).status_code == 422


def test_self_check_and_missing_observations():
    stable = client.post(DRIFT, json={}).json()
    assert stable["self_check"] and stable["level"] == "ok"
    result = client.post(DRIFT, json={"reference": {"a": [1]}, "current": {"a": [None]}}).json()
    assert result["level"] == "critical" and result["features"]["a"]["psi"] is None


def test_startup_without_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    with TestClient(app) as cold:
        assert cold.get("/health").json()["model_ready"] is False
        assert cold.get("/api/orders").status_code == 503
        report = cold.get(OPS + "reliability").json()
        assert report["status"] == "degraded"
        assert report["capabilities"]["order_scoring"] == "unavailable"
        assert report["release"] == "3.6" and report["version"] == app.version
        assert audit.recent()[-1]["degraded_mode"]


def test_audit_sanitization(caplog):
    with caplog.at_level(logging.INFO, logger=audit.__name__):
        response = client.get(
            "/api/orders/alice@example.org/inspect?token=SECRET",
            headers={"X-Request-ID": "/Users/alice/SECRET", "Authorization": "Bearer SECRET"},
        )
    record = audit.recent()[-1]
    assert record["request_id"] == response.headers["X-Request-ID"]
    assert record["route"] == "/api/orders/{order_id}/inspect" and record["method"] == "GET"
    assert record["status_code"] == 404 and record["error_code"] == "HTTP_404"
    assert record["latency_ms"] >= 0
    logs = [r.message for r in caplog.records if r.name == audit.__name__]
    assert json.loads(logs[-1]) == record
    assert all(s not in logs[-1] for s in ("/Users/", "alice", "SECRET", "Bearer", "example.org"))
    record.clear()
    assert audit.recent()[-1] and audit.counts()["requests"] <= audit.counts()["capacity"]


def test_database_error_never_exposes_exception(caplog):
    with patch("sqlite3.connect", side_effect=sqlite3.OperationalError("/Users/private/token")):
        response = client.get("/api/orders/abc/inspect")
        assert response.status_code == 503 and audit.recent()[-1]["degraded_mode"]
        assert client.get("/health").status_code == 200
    assert "/Users/" not in response.text + caplog.text and "Traceback" not in response.text


def test_fault_matrix():
    with offline() as c:
        report = failures(c)
        assert report["corrupt_sqlite"] == report["missing_model"] == 503
        assert audit.recent()[-1]["error_code"] == "TIME_LIMIT"


def test_body_limit_without_content_length(monkeypatch):
    monkeypatch.setattr(audit, "MAX_BYTES", 64)
    response = client.post(
        CHAT,
        content=iter([b'{"message":"', b"a" * 65, b'"}']),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_input(raw):
    for url in (BATCH, DRIFT):
        response = client.post(
            url,
            content='{"total_budget":' + raw + "}",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422 and "detail" in response.json()


def test_offline_core_apis():
    with offline() as c:
        for path, body in cases(c):
            run_case(c, path, body)
        assert c.get("/health").json()["llm_effective_mode"] == "offline"
        assert c.get(OPS + "reliability").json()["capabilities"]["copilot_provider"] == "offline"


def test_openapi_response_contract():
    spec = client.get("/openapi.json").json()
    expected = json.loads(OUTPUT.with_suffix(".json").read_text())["contract"]
    actual = contract(spec)
    assert len(expected) >= 31
    for operation, digest in expected.items():
        assert actual[operation] == digest, operation
    for path, method in ((DRIFT, "post"), (OPS + "reliability", "get")):
        assert spec["paths"][path][method]["tags"] == ["Operations & Reliability"]


def test_validation_does_not_reflect_user_data():
    response = client.post("/api/v1/online-decision/replay", json={"policy": "/Users/demo/SECRET"})
    assert response.status_code == 422
    assert "SECRET" not in response.text and "/Users/" not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "policy"]


def test_audit_ring_evicts_oldest(monkeypatch):
    monkeypatch.setattr(audit, "_events", deque(maxlen=2))
    for url in ("/health", "/api/health", "/not-found"):
        client.get(url)
    assert [e["route"] for e in audit.recent()] == ["/api/health", "unmatched"]
    assert audit.counts() == {"capacity": 2, "requests": 2, "degraded": 0, "errors": 1}


def test_corrupt_audit_and_health_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    (tmp_path / "validation.json").write_text("[]")
    (tmp_path / "rag_index_meta.json").write_text("{")
    assert client.get("/health").json()["embedding_mode"] == "uninitialized"
    response = client.get("/api/validation/summary?source=rebuilt")
    assert response.status_code == 503 and str(tmp_path) not in response.text


@pytest.mark.parametrize(("missing", "level"), [(3, "warning"), (6, "critical")])
@pytest.mark.parametrize("reverse", [True, False])
def test_exact_missing_rate_thresholds(missing, level, reverse):
    ref = [1] * 9 + [None]
    obs = [1] * (20 - missing) + [None] * missing
    if reverse:
        ref, obs = obs, ref
    report = check_drift({"x": ref}, {"x": obs})
    assert report["level"] == level
    assert report["features"]["x"]["alerts"] == ["missing_delta"]
    assert report["features"]["x"]["missing_delta"] == (-1 if reverse else 1) * (missing - 2) / 20


def test_empty_panel_fails_explicitly():
    with pytest.raises(ValueError):
        check_drift({"x": [1]}, {"x": []})


@pytest.mark.parametrize("warm", [False, True])
def test_corrupt_model_cannot_use_cache_or_load_unknown_bytes(tmp_path, monkeypatch, warm):
    from src.ml.predict import get_predictor
    from src.ops.model_registry import RISK_MODEL, record_digest

    source = settings.artifacts_path / RISK_MODEL
    local = tmp_path / RISK_MODEL
    local.write_bytes(source.read_bytes())
    record_digest(local)
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    get_predictor.cache_clear()
    try:
        with TestClient(app) as isolated:
            if warm:
                assert isolated.get("/api/orders").status_code == 200
                assert (
                    isolated.get(OPS + "reliability").json()["capabilities"]["risk_model"]
                    == "loaded"
                )
            old = local.stat()
            local.write_bytes(b"broken")
            os.utime(local, ns=(old.st_atime_ns, old.st_mtime_ns))
            with patch("joblib.load") as deserialize:
                health = isolated.get("/health")
                assert health.status_code == 200 and not health.json()["model_ready"]
                report = isolated.get(OPS + "reliability").json()
                assert report["status"] == "degraded" and report["items"][RISK_MODEL]["degraded"]
                assert report["capabilities"]["order_scoring"] == "unavailable"
                for path in ("/api/orders", "/api/metrics"):
                    response = isolated.get(path)
                    assert (
                        response.status_code == 503 and "MODEL_BUNDLE_UNAVAILABLE" in response.text
                    )
                    assert str(tmp_path) not in response.text
                deserialize.assert_not_called()
    finally:
        get_predictor.cache_clear()


def test_verified_but_incompatible_bundle_fails_closed(tmp_path, monkeypatch):
    from src.ml.predict import get_predictor
    from src.ops.model_registry import RISK_MODEL, record_digest

    path = tmp_path / RISK_MODEL
    path.write_bytes(b"incompatible")
    record_digest(path)
    monkeypatch.delenv("RISK_MODEL_SHA256", raising=False)
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    get_predictor.cache_clear()
    try:
        with patch("joblib.load", side_effect=ValueError("/Volumes/private token=FAKE")) as load:
            assert (
                client.get(OPS + "reliability").json()["capabilities"]["risk_model"] == "verified"
            )
            load.assert_not_called()
            r = client.get("/api/orders")
            assert r.status_code == 503 and "FAKE" not in r.text
            assert not client.get("/health").json()["model_ready"]
            assert client.get(OPS + "reliability").json()["items"][RISK_MODEL]["degraded"]
    finally:
        get_predictor.cache_clear()


def test_all_access_log_outputs(caplog, capsys):
    from src.config import ROOT_DIR

    with caplog.at_level(logging.INFO):
        logging.getLogger("uvicorn.access").info(
            '%s - "%s %s HTTP/%s" %d', "addr", "GET", "/health?token=FAKE", "1.1", 200
        )
        client.get("/api/orders/FAKE/inspect?token=FAKE")
        try:
            raise ValueError("/data/private token=FAKE")
        except ValueError:
            logging.getLogger("uvicorn.error").exception("FAKE")
    streams = capsys.readouterr()
    output = caplog.text + streams.out + streams.err
    assert "/api/orders/{order_id}/inspect" in output
    assert "FAKE" not in output and "Traceback" not in output
    assert "--no-access-log" in (ROOT_DIR / "scripts/docker_entrypoint.sh").read_text()
    assert "access_log off;" in (ROOT_DIR / "nginx.conf").read_text()


def test_interrupted_asgi_response(caplog):
    async def failing(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise ExceptionGroup("outer", [OSError("/Users/FAKE")])

    messages = []

    async def send(message):
        messages.append(message)

    asyncio.run(audit.AuditMiddleware(failing)({"type": "http", "method": "GET"}, None, send))
    assert len(messages) == 1
    row = audit.recent()[-1]
    assert row["status_code"] == 200 and row["interrupted"] and row["degraded_mode"]
    assert row["error_code"] == "RESPONSE_INTERRUPTED" and "FAKE" not in caplog.text


def test_no_reflected_exceptions_or_audit_paths():
    with patch(
        "src.reasoning.dispatch.compare", side_effect=ValueError("/data/private token=FAKE")
    ):
        r = client.get("/api/dispatch/abc")
        assert r.status_code == 422 and "FAKE" not in r.text and "/data" not in r.text
    report = {
        "resolved_path": "/Volumes/private/f.json",
        "scope": {"nested": {"source": "/Users/private"}},
        "study_title": "token=FAKE",
        "load_source": "rebuilt_artifacts_dir",
        "data_source": [
            "C:\\private\\data",
            "/tmp/secret",
            "opaque confidential text",
            {"token=FAKE": 1},
        ],
    }
    with patch("src.reasoning.provenance.load_audit_artifact", return_value=report):
        r = client.get("/api/validation/summary")
        assert r.status_code == 200 and r.json()["resolved_path"] == "validation.json"
        assert not any(
            s in r.text for s in ("private", "FAKE", "confidential", "secret", "/Volumes", "/Users")
        )
        assert report["resolved_path"] == "/Volumes/private/f.json"


@pytest.mark.parametrize(
    "payload",
    [
        {"token=FAKE": "secret-value"},
        {"reference": {"FAKE": ["secret-value"]}, "current": {"FAKE": [1]}},
        {"reference": {"FAKE": [None]}, "current": {"FAKE": [1]}},
    ],
)
def test_validation_keys_and_values_are_private(payload):
    response = client.post(DRIFT, json=payload)
    assert response.status_code == 422 and response.json()["detail"]
    assert "FAKE" not in response.text and "secret-value" not in response.text
