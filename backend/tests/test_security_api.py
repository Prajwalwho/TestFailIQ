from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import main
import security
import storage.diagnosis_store as ds
from rag.generator import DiagnosisResult
from rag.retriever import RetrievedEvidence

LOG = "FAILED tests/test_cart.py::test_total - AssertionError: assert 10 == 11"
EMPTY = RetrievedEvidence([], [], None, 0.0)


class FakeStore:
    size = 1

    def __init__(self):
        self.added = []

    def add(self, record, search_text):
        self.added.append((record, search_text))

    def save(self):
        pass


@pytest.fixture
def seen():
    return []


@pytest.fixture
def client(tmp_path, monkeypatch, seen):
    monkeypatch.setattr(ds, "STORE_PATH", str(tmp_path / "diagnoses.json"))
    monkeypatch.setattr(ds, "_store", ds.DiagnosisStore())
    monkeypatch.setattr(main, "retrieve", lambda parsed, top_k=5: EMPTY)

    def fake_generate(parsed, evidence):
        seen.append(parsed.raw_log)
        return DiagnosisResult(
            root_cause="x", confidence=0.1, explanation="", next_steps=[], fix_snippet=None,
            model_used="fake", similar_failures_used=0, kb_entry_used=None)

    monkeypatch.setattr(main, "generate_diagnosis", fake_generate)
    return TestClient(main.app)


def test_ingest_is_disabled_without_admin_token(client):
    assert client.post("/api/ingest", json={"log_text": LOG}).status_code == 403


def test_ingest_rejects_wrong_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "right-token")
    response = client.post("/api/ingest", json={"log_text": LOG}, headers={"X-Admin-Token": "wrong"})
    assert response.status_code == 401


def test_ingest_with_token_masks_secrets(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "right-token")
    store = FakeStore()
    monkeypatch.setattr(main, "get_store", lambda: store)
    body = {"log_text": LOG + "\nGITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789"}
    response = client.post("/api/ingest", json=body, headers={"X-Admin-Token": "right-token"})
    assert response.status_code == 200
    stored_log = store.added[0][0].log_text
    assert "ghp_" not in stored_log


def test_diagnose_masks_secrets_before_anything_else_sees_them(client, seen):
    body = {"log_text": LOG + "\nGITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789"}
    response = client.post("/api/diagnose", json=body)
    assert response.status_code == 200
    assert response.json()["redactions"] >= 1
    assert "ghp_" not in seen[0]


def test_diagnose_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(security, "_minute", security.RateLimiter(2, 60))
    codes = [client.post("/api/diagnose", json={"log_text": LOG}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_health_reports_whether_ingest_is_enabled(client, monkeypatch):
    monkeypatch.setattr(main, "get_store", lambda: SimpleNamespace(size=3))
    assert client.get("/api/health").json()["ingest_enabled"] is False
    monkeypatch.setenv("ADMIN_TOKEN", "x")
    assert client.get("/api/health").json()["ingest_enabled"] is True