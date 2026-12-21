"""Cache tests for POST /api/v1/analyze.

The compiled graph and the HITL gate are replaced by fakes, so one test
counts pipeline runs without a database or an LLM.
"""

import pytest
from fastapi.testclient import TestClient

from agents import router as llm_router
from api.dependencies import get_graph, get_hitl_gate
from api.main import app
from api.routers import analysis
from config.settings import settings

BASE_BODY = {
    "task": "Find completed trials with missing results",
    "nct_ids": [],
    "max_studies": 10,
    "jurisdiction": "US_FDAAA_801",
}


class FakeGraph:
    """Counts invocations and can mark the run as a fallback run."""

    def __init__(self, provider_used: str | None = None):
        self.calls = 0
        self.provider_used = provider_used

    async def ainvoke(self, state):
        self.calls += 1
        if self.provider_used:
            metrics = llm_router._run_metrics.get()
            if metrics is not None:
                metrics.provider_used = self.provider_used
        return {
            "signals": [],
            "agents_activated": ["missing_results_agent"],
            "final_brief": f"brief number {self.calls}",
        }


class FakeGate:
    async def process_signal(self, signal):
        return {"action": "saved"}


@pytest.fixture
def harness(monkeypatch):
    """Return (client, graph) with a clean cache and no auth."""
    monkeypatch.setattr(settings, "trialguard_api_token", "")
    analysis.clear_analysis_cache()

    graph = FakeGraph()
    app.dependency_overrides[get_graph] = lambda: graph
    app.dependency_overrides[get_hitl_gate] = lambda: FakeGate()
    try:
        yield TestClient(app), graph
    finally:
        app.dependency_overrides.clear()
        analysis.clear_analysis_cache()


def _post(client, **overrides):
    body = {**BASE_BODY, **overrides}
    response = client.post("/api/v1/analyze", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_identical_request_hits_cache(harness):
    client, graph = harness

    first = _post(client)
    second = _post(client)

    assert graph.calls == 1
    assert first["run_id"] == second["run_id"]


def test_task_case_and_nct_order_are_normalised(harness):
    client, graph = harness

    _post(client, task="Find missing results", nct_ids=["NCT00000002", "NCT00000001"])
    _post(client, task="  FIND   missing RESULTS ", nct_ids=["nct00000001", "NCT00000002"])

    assert graph.calls == 1


def test_jurisdiction_change_misses_cache(harness):
    client, graph = harness

    _post(client)
    _post(client, jurisdiction="IN_NDCTR_2019")

    assert graph.calls == 2


def test_max_studies_change_misses_cache(harness):
    client, graph = harness

    _post(client)
    _post(client, max_studies=25)

    assert graph.calls == 2


def test_nct_ids_change_misses_cache(harness):
    client, graph = harness

    _post(client)
    _post(client, nct_ids=["NCT00000001"])

    assert graph.calls == 2


def test_fallback_response_is_not_cached(monkeypatch):
    monkeypatch.setattr(settings, "trialguard_api_token", "")
    analysis.clear_analysis_cache()

    graph = FakeGraph(provider_used="deterministic_fallback")
    app.dependency_overrides[get_graph] = lambda: graph
    app.dependency_overrides[get_hitl_gate] = lambda: FakeGate()
    try:
        client = TestClient(app)
        first = _post(client)
        second = _post(client)
    finally:
        app.dependency_overrides.clear()
        analysis.clear_analysis_cache()

    assert graph.calls == 2
    assert first["used_fallback"] is True
    assert second["used_fallback"] is True
