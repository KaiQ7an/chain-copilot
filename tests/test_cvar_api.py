"""API contract for isolated audits and explicitly labelled historical compatibility."""
import json

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import ROOT_DIR, settings

client = TestClient(app)


def test_default_isolated_matches_frozen_numbers():
    frozen = json.loads((ROOT_DIR / "docs/audit/cvar_isolation_95a77d0.json").read_text())
    response = client.get("/api/cvar-isolation/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["audit_mode"] == "isolated_retrospective"
    assert data["load_source"] == "frozen_docs_audit"
    assert data["matrix"] == frozen["matrix"]
    assert data["selected"]["alpha"] == 0
    assert data["days_evaluated"] == 147
    assert len(data["matrix"]) == 5


def test_sources_and_missing_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    assert client.get("/api/cvar-isolation/summary?source=rebuilt").status_code == 503
    assert client.get("/api/cvar-isolation/summary?source=unknown").status_code == 422
    artifact = tmp_path / "cvar_isolation_95a77d0.json"
    artifact.write_text((ROOT_DIR / "docs/audit" / artifact.name).read_text())
    for source in ("rebuilt", "auto"):
        data = client.get(f"/api/cvar-isolation/summary?source={source}").json()
        assert data["load_source"] == "rebuilt_artifacts_dir"
        assert data["resolved_path"] == artifact.name
        assert str(tmp_path) not in json.dumps(data)
    artifact.write_text("{}")
    assert client.get("/api/cvar-isolation/summary?source=rebuilt").status_code == 503
    artifact.write_text("bad json")
    assert client.get("/api/cvar-isolation/summary?source=rebuilt").status_code == 503


def test_missing_frozen_is_not_replaced_by_legacy(monkeypatch, tmp_path):
    from src.reasoning import provenance
    monkeypatch.setattr(provenance, "ROOT_DIR", tmp_path)
    response = client.get("/api/cvar-isolation/summary?source=frozen")
    assert response.status_code == 503
    assert "no legacy fallback" in response.text


def test_legacy_summary_is_explicit():
    data = client.get("/api/cvar-stress/summary?source=frozen").json()
    assert data["audit_mode"] == "legacy_simulation"
    assert "not isolated" in data["scope"]


@pytest.mark.parametrize("query", ["severity=0.24", "severity=2.01", "severity=nan",
    "cvar_alpha=-0.01", "cvar_alpha=1.01", "cvar_alpha=inf", "mode=unknown",
    "shock_type=nominal", "shock_type=unknown"])
def test_simulation_rejects_invalid_parameters(query):
    assert client.get(f"/api/cvar-stress/simulate?{query}").status_code == 422


@pytest.mark.parametrize("severity,alpha", [(0.25, 0), (2, 1)])
def test_custom_mode_routing_and_boundaries(monkeypatch, severity, alpha):
    from src.reasoning import cvar_interactive, cvar_stress
    monkeypatch.setattr(cvar_interactive, "simulate_isolated_stress",
                        lambda *args: {"args": args, "audit_mode": "isolated_exploratory"})
    monkeypatch.setattr(cvar_stress, "simulate_custom_stress", lambda **kwargs: kwargs)
    url = f"/api/cvar-stress/simulate?severity={severity}&cvar_alpha={alpha}"
    assert client.get(url).json()["audit_mode"] == "legacy_simulation"
    assert client.get(url + "&mode=isolated").json()["args"] == ["demand_surge", severity, alpha]


def test_isolated_simulation_missing_inputs_never_falls_back(monkeypatch):
    from src.reasoning import cvar_interactive
    def missing(*args):
        raise FileNotFoundError("test input")
    monkeypatch.setattr(cvar_interactive, "simulate_isolated_stress", missing)
    response = client.get("/api/cvar-stress/simulate?mode=isolated")
    assert response.status_code == 503
    assert "no fallback" in response.text
