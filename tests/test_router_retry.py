"""Retry and failover tests for 503 and 401 provider answers.

The models are small fakes, so the tests check the router logic only.
The backoff delay is set to 0, so the suite stays fast.
"""

import asyncio

import pytest

from agents import router as llm_router
from agents.router import LLMUnavailableError


class Unavailable(Exception):
    """Stand-in for a 503 UNAVAILABLE / high demand answer."""

    status_code = 503


class Unauthenticated(Exception):
    """Stand-in for a 401 UNAUTHENTICATED answer."""

    status_code = 401


class TokenTypeUnsupported(Exception):
    """Stand-in for the ACCESS_TOKEN_TYPE_UNSUPPORTED error."""

    def __init__(self):
        super().__init__("ACCESS_TOKEN_TYPE_UNSUPPORTED: unsupported credential type")


class SequenceModel:
    """Return each outcome in turn, then repeat the last one."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def ainvoke(self, messages, **kwargs):
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def provider(monkeypatch):
    """Configure two Gemini keys plus Groq, and log every key that is built."""

    monkeypatch.setattr(llm_router.settings, "gemini_api_keys", "key-1,key-2")
    monkeypatch.setattr(llm_router.settings, "google_api_key", "")
    monkeypatch.setattr(llm_router.settings, "groq_api_key", "groq-test-key")
    monkeypatch.setattr(llm_router.settings, "use_local_workers", False)
    monkeypatch.setattr(llm_router, "_next_pool_position", lambda size: 0)
    # No real waiting in the test suite.
    monkeypatch.setattr(llm_router, "_RETRY_BASE_DELAY_SEC", 0)

    def apply(key1, key2=None, groq="unused"):
        built = []

        def build_gemini(api_key):
            index = 0 if api_key == "key-1" else 1
            built.append(f"gemini_key_{index + 1}")
            outcomes = key1 if index == 0 else (key2 or [])
            return SequenceModel(outcomes)

        def build_groq():
            built.append("groq")
            return SequenceModel([groq])

        monkeypatch.setattr(llm_router, "_build_gemini", build_gemini)
        monkeypatch.setattr(llm_router, "_build_groq", build_groq)
        return built

    return apply


def _run(logic):
    """Run one async scenario and return (result, metrics)."""
    token = llm_router.begin_routing_run()
    try:
        result = asyncio.run(logic())
        metrics = llm_router.get_routing_metrics()
    finally:
        llm_router.end_routing_run(token)
    return result, metrics


def _invoke():
    return llm_router.invoke_llm("supervisor", object(), [])


def test_503_is_retried_on_the_same_key(provider):
    built = provider([Unavailable("503 UNAVAILABLE high demand"), "answer from key 1"])

    result, metrics = _run(_invoke)

    assert result == "answer from key 1"
    assert built == ["gemini_key_1"]
    assert metrics["provider_used"] == "gemini_key_1"
    # One failed attempt plus one retry.
    assert metrics["cloud_calls"] == 2


def test_503_retries_exhausted_rotate_to_next_key(provider):
    built = provider([Unavailable("503 UNAVAILABLE")] * 5, ["answer from key 2"])

    result, metrics = _run(_invoke)

    assert result == "answer from key 2"
    assert built == ["gemini_key_1", "gemini_key_2"]
    assert metrics["provider_used"] == "gemini_key_2"
    # Three attempts on key 1, then one on key 2.
    assert metrics["cloud_calls"] == 4


def test_all_keys_unavailable_falls_over_to_groq(provider):
    built = provider(
        [Unavailable("503 UNAVAILABLE")] * 5,
        [Unavailable("503 UNAVAILABLE")] * 5,
        groq="answer from groq",
    )

    result, metrics = _run(_invoke)

    assert result == "answer from groq"
    assert built == ["gemini_key_1", "gemini_key_2", "groq"]
    assert metrics["provider_used"] == "groq"
    assert metrics["used_fallback"] is False


def test_all_providers_unavailable_raises_and_marks_fallback(provider):
    provider(
        [Unavailable("503 UNAVAILABLE")] * 5,
        [Unavailable("503 UNAVAILABLE")] * 5,
        groq=Unavailable("503 UNAVAILABLE"),
    )

    token = llm_router.begin_routing_run()
    try:
        with pytest.raises(LLMUnavailableError):
            asyncio.run(_invoke())
        metrics = llm_router.get_routing_metrics()
    finally:
        llm_router.end_routing_run(token)

    assert metrics["provider_used"] == "deterministic_fallback"
    assert metrics["used_fallback"] is True


def test_401_rotates_to_next_key_without_retry(provider):
    built = provider([Unauthenticated("401 UNAUTHENTICATED")], ["answer from key 2"])

    result, metrics = _run(_invoke)

    assert result == "answer from key 2"
    assert built == ["gemini_key_1", "gemini_key_2"]
    assert metrics["provider_used"] == "gemini_key_2"
    assert metrics["cloud_calls"] == 2


def test_access_token_type_unsupported_rotates_to_next_key(provider):
    built = provider([TokenTypeUnsupported()], ["answer from key 2"])

    result, metrics = _run(_invoke)

    assert result == "answer from key 2"
    assert built == ["gemini_key_1", "gemini_key_2"]
    assert metrics["provider_used"] == "gemini_key_2"


def test_401_on_all_gemini_keys_falls_over_to_groq(provider):
    provider(
        [Unauthenticated("401 UNAUTHENTICATED")],
        [Unauthenticated("401 UNAUTHENTICATED")],
        groq="answer from groq",
    )

    result, metrics = _run(_invoke)

    assert result == "answer from groq"
    assert metrics["provider_used"] == "groq"


def test_routing_metrics_reset_between_runs(provider):
    provider(
        [Unavailable("503 UNAVAILABLE")] * 5,
        ["answer from key 2"],
    )

    _, first = _run(_invoke)
    assert first["provider_used"] == "gemini_key_2"
    assert first["cloud_calls"] > 0

    # Outside a run there is no leftover telemetry.
    fresh = llm_router.get_routing_metrics()
    assert fresh["provider_used"] == "none"
    assert fresh["cloud_calls"] == 0
    assert fresh["agents_activated"] == []
    assert fresh["agents_symbolic"] == []
