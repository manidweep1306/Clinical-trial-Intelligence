"""Failover tests for agents/router.py.

The tests replace the real Gemini and Groq models with small fakes, so they
check the routing order and the telemetry, not the network.
"""

import asyncio

import pytest

from agents import router as llm_router
from agents.router import LLMUnavailableError


class RateLimited(Exception):
    """Stand-in for a 429 / ResourceExhausted answer from a provider."""

    status_code = 429


class BadRequest(Exception):
    """Stand-in for a non-rate-limit error."""

    status_code = 400


class FakeModel:
    """Return a fixed answer, or raise a fixed error, on ainvoke()."""

    def __init__(self, outcome):
        self.outcome = outcome

    async def ainvoke(self, messages, **kwargs):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def provider_setup(monkeypatch):
    """Configure a two-key Gemini pool plus Groq, and log every attempt."""

    def apply(gemini_outcomes, groq_outcome=None, groq_key="groq-test-key"):
        monkeypatch.setattr(llm_router.settings, "gemini_api_keys", "key-1,key-2")
        monkeypatch.setattr(llm_router.settings, "google_api_key", "")
        monkeypatch.setattr(llm_router.settings, "groq_api_key", groq_key)
        monkeypatch.setattr(llm_router.settings, "use_local_workers", False)

        # Always start the rotation at key 1 so the order is predictable.
        monkeypatch.setattr(llm_router, "_next_pool_position", lambda size: 0)

        built = []

        def build_gemini(api_key):
            index = 0 if api_key == "key-1" else 1
            built.append(f"gemini_key_{index + 1}")
            return FakeModel(gemini_outcomes[index])

        def build_groq():
            built.append("groq")
            return FakeModel(groq_outcome)

        monkeypatch.setattr(llm_router, "_build_gemini", build_gemini)
        monkeypatch.setattr(llm_router, "_build_groq", build_groq)
        return built

    return apply


def _run(logic):
    """Run one async failover scenario and return (result, metrics)."""
    token = llm_router.begin_routing_run()
    try:
        result = asyncio.run(logic())
        metrics = llm_router.get_routing_metrics()
    finally:
        llm_router.end_routing_run(token)
    return result, metrics


def test_429_rotates_to_second_gemini_key(provider_setup):
    attempts = provider_setup([RateLimited("429 quota"), "brief from key 2"])

    def logic():
        return llm_router.invoke_llm("supervisor", object(), [])

    result, metrics = _run(logic)

    assert result == "brief from key 2"
    assert attempts == ["gemini_key_1", "gemini_key_2"]
    assert metrics["provider_used"] == "gemini_key_2"
    assert metrics["used_fallback"] is False


def test_all_gemini_keys_rate_limited_falls_over_to_groq(provider_setup):
    attempts = provider_setup(
        [RateLimited("429 quota"), RateLimited("ResourceExhausted")],
        groq_outcome="brief from groq",
    )

    def logic():
        return llm_router.invoke_llm("supervisor", object(), [])

    result, metrics = _run(logic)

    assert result == "brief from groq"
    assert attempts == ["gemini_key_1", "gemini_key_2", "groq"]
    assert metrics["provider_used"] == "groq"
    assert metrics["used_fallback"] is False


def test_all_providers_fail_raises_and_marks_fallback(provider_setup):
    provider_setup(
        [RateLimited("429 quota"), RateLimited("429 quota")],
        groq_outcome=RateLimited("429 quota"),
    )

    def logic():
        return llm_router.invoke_llm("supervisor", object(), [])

    token = llm_router.begin_routing_run()
    try:
        with pytest.raises(LLMUnavailableError):
            asyncio.run(logic())
        metrics = llm_router.get_routing_metrics()
    finally:
        llm_router.end_routing_run(token)

    assert metrics["provider_used"] == "deterministic_fallback"
    assert metrics["used_fallback"] is True


def test_non_rate_limit_error_is_not_retried(provider_setup):
    attempts = provider_setup([BadRequest("400 invalid argument"), "unused"])

    def logic():
        return llm_router.invoke_llm("supervisor", object(), [])

    token = llm_router.begin_routing_run()
    try:
        with pytest.raises(BadRequest):
            asyncio.run(logic())
    finally:
        llm_router.end_routing_run(token)

    # Another key cannot fix a bad request, so the loop stops at key 1.
    assert attempts == ["gemini_key_1"]


def test_unavailable_llm_produces_deterministic_brief(monkeypatch):
    """supervisor_compile returns the template brief when every provider fails."""
    from agents import supervisor

    async def always_fail(*args, **kwargs):
        raise LLMUnavailableError("all providers failed")

    monkeypatch.setattr(supervisor, "invoke_llm", always_fail)

    state = {
        "task": "Find missing results",
        "jurisdiction": "US_FDAAA_801",
        "agents_activated": ["missing_results_agent"],
        "literature_notes": [],
        "signals": [
            {
                "agent": "missing_results_agent",
                "signal_type": "missing_results",
                "nct_id": "NCT00000001",
                "summary": "Results overdue.",
                "evidence": [],
                "confidence": 0.9,
            }
        ],
    }

    result = asyncio.run(supervisor.supervisor_compile(state))

    assert result["run_complete"] is True
    assert "generated without LLM assistance" in result["final_brief"]
