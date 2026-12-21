"""Auth and health tests for the TrialGuard API."""

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_graph, get_hitl_gate
from api.main import app
from config.settings import settings

ANALYSIS_BODY = {
    "task": "Find completed trials with missing results",
    "nct_ids": [],
    "max_studies": 10,
    "jurisdiction": "US_FDAAA_801",
}


class FakeGraph:
    async def ainvoke(self, state):
        return {
            "signals": [],
            "agents_activated": ["missing_results_agent"],
            "final_brief": "clean brief",
        }


class FakeGate:
    async def process_signal(self, signal):
        return {"action": "saved"}

    async def process_human_decision(self, **kwargs):
        return {"success": True, "signal_id": "signal-1"}


@pytest.fixture
def client():
    app.dependency_overrides[get_graph] = lambda: FakeGraph()
    app.dependency_overrides[get_hitl_gate] = lambda: FakeGate()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_health_returns_app_name(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "TrialGuard"
    assert body["status"] in ("healthy", "degraded")


def test_write_endpoints_open_when_no_token_is_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "trialguard_api_token", "")

    assert client.post("/api/v1/analyze", json=ANALYSIS_BODY).status_code == 200
    assert (
        client.patch(
            "/api/v1/review/queue-1", json={"decision": "approve"}
        ).status_code
        == 200
    )


def test_analyze_rejects_missing_and_wrong_token(client, monkeypatch):
    monkeypatch.setattr(settings, "trialguard_api_token", "secret123")

    missing = client.post("/api/v1/analyze", json=ANALYSIS_BODY)
    wrong = client.post(
        "/api/v1/analyze",
        json=ANALYSIS_BODY,
        headers={"Authorization": "Bearer not-the-token"},
    )
    right = client.post(
        "/api/v1/analyze",
        json=ANALYSIS_BODY,
        headers={"Authorization": "Bearer secret123"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert right.status_code == 200
    assert wrong.headers.get("WWW-Authenticate") == "Bearer"


def test_review_patch_rejects_missing_and_wrong_token(client, monkeypatch):
    monkeypatch.setattr(settings, "trialguard_api_token", "secret123")

    missing = client.patch("/api/v1/review/queue-1", json={"decision": "approve"})
    wrong = client.patch(
        "/api/v1/review/queue-1",
        json={"decision": "approve"},
        headers={"Authorization": "Bearer bad"},
    )
    right = client.patch(
        "/api/v1/review/queue-1",
        json={"decision": "approve"},
        headers={"Authorization": "Bearer secret123"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert right.status_code == 200
    assert right.json()["success"] is True
