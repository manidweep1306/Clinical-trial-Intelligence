"""Routing metrics tests for the symbolic agent tier.

The tests check three things:
- AnalysisResponse keeps the agents_symbolic list when FastAPI serialises it.
- A new run starts with a clean agents_symbolic list.
- get_routing_metrics() outside a run still returns the key.
"""

import pytest
from fastapi.testclient import TestClient

from agents import router as llm_router
from api.dependencies import get_graph, get_hitl_gate
from api.main import app
from api.routers import analysis
from api.schemas import AnalysisResponse
from config.settings import settings

BASE_BODY = {
    "task": "Find completed trials with missing results",
    "nct_ids": [],
    "max_studies": 10,
    "jurisdiction": "US_FDAAA_801",
}


class FakeGraph:
    """Return a fixed agent list, so the test controls the symbolic tier."""

    def __init__(self, agents):
        self.agents = agents

    async def ainvoke(self, state):
        return {
            "signals": [],
            "agents_activated": list(self.agents),
            "final_brief": "test brief",
        }


class FakeGate:
    async def process_signal(self, signal):
        return {"action": "saved"}


@pytest.fixture
def client_for(monkeypatch):
    """Return a function that builds a client for one agent list."""
    monkeypatch.setattr(settings, "trialguard_api_token", "")
    monkeypatch.setattr(settings, "use_neuro_symbolic", True)
    analysis.clear_analysis_cache()

    def build(agents):
        app.dependency_overrides[get_graph] = lambda: FakeGraph(agents)
        app.dependency_overrides[get_hitl_gate] = lambda: FakeGate()
        return TestClient(app)

    try:
        yield build
    finally:
        app.dependency_overrides.clear()
        analysis.clear_analysis_cache()


def _post(client, **overrides):
    body = {**BASE_BODY, **overrides}
    response = client.post("/api/v1/analyze", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_analysis_response_keeps_agents_symbolic(client_for):
    client = client_for(["missing_results_agent", "side_effect_agent"])

    body = _post(client)

    assert body["routing_metrics"]["agents_symbolic"] == ["missing_results_agent"]

    # The model must accept the dict unchanged, so no field is dropped.
    parsed = AnalysisResponse.model_validate(body)
    assert parsed.routing_metrics["agents_symbolic"] == ["missing_results_agent"]


def test_cloud_only_run_reports_no_symbolic_agents(client_for):
    client = client_for(["side_effect_agent"])

    body = _post(client)

    assert body["routing_metrics"]["agents_symbolic"] == []


def test_agents_symbolic_resets_between_runs(client_for, monkeypatch):
    symbolic_client = client_for(["missing_results_agent"])
    first = _post(symbolic_client)
    assert first["routing_metrics"]["agents_symbolic"] == ["missing_results_agent"]

    # A second request with another agent list must not see the first list.
    cloud_client = client_for(["side_effect_agent"])
    second = _post(cloud_client, nct_ids=["NCT00000001"])
    assert second["routing_metrics"]["agents_symbolic"] == []


def test_routing_context_resets_after_end():
    token = llm_router.begin_routing_run()
    try:
        llm_router.set_activated_agents(["timeline_agent"])
        assert llm_router.get_routing_metrics()["agents_symbolic"] == ["timeline_agent"]
    finally:
        llm_router.end_routing_run(token)

    # Outside a run there is no leftover state.
    metrics = llm_router.get_routing_metrics()
    assert metrics["agents_symbolic"] == []
    assert metrics["agents_activated"] == []
