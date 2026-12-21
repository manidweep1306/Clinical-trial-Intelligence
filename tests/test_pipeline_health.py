"""Tests for the PIPELINE HEALTH / WARNINGS block in the brief.

A run with agent errors must never look like a clean run.
"""

import asyncio

from langchain_core.messages import AIMessage

from agents import supervisor


def _state(**overrides):
    state = {
        "task": "Find missing results",
        "jurisdiction": "US_FDAAA_801",
        "agents_activated": ["side_effect_agent"],
        "signals": [],
        "literature_notes": [],
        "error_log": [],
        "warnings": [],
    }
    state.update(overrides)
    return state


def test_no_signal_run_with_agent_error_is_marked_partial():
    state = _state(
        error_log=["side_effect_agent: 503 UNAVAILABLE high demand"],
        signals=[],
    )

    result = asyncio.run(supervisor.supervisor_compile(state))

    brief = result["final_brief"]
    assert "PIPELINE HEALTH / WARNINGS" in brief
    assert "Analysis incomplete" in brief
    assert "503 UNAVAILABLE" in brief
    # The clean-run sentence must not appear.
    assert "No significant research integrity signals were detected" not in brief
    assert result["agent_errors"] == ["side_effect_agent: 503 UNAVAILABLE high demand"]


def test_clean_no_signal_run_stays_clean():
    result = asyncio.run(supervisor.supervisor_compile(_state()))

    brief = result["final_brief"]
    assert "No significant research integrity signals were detected" in brief
    assert "PIPELINE HEALTH" not in brief
    assert result["agent_errors"] == []


def test_agent_errors_are_deduplicated_and_returned():
    state = _state(
        error_log=["side_effect_agent: 401 UNAUTHENTICATED", "side_effect_agent: 401 UNAUTHENTICATED"],
        warnings=["PubMed has no indexed article for this trial."],
    )

    result = asyncio.run(supervisor.supervisor_compile(state))

    assert result["agent_errors"] == ["side_effect_agent: 401 UNAUTHENTICATED"]
    assert result["warnings"] == ["PubMed has no indexed article for this trial."]
    assert "PIPELINE HEALTH / WARNINGS" in result["final_brief"]


def test_signal_run_adds_health_block_when_model_omits_it(monkeypatch):
    async def fake_invoke(*args, **kwargs):
        return AIMessage(content="**EXECUTIVE SUMMARY:** One safety gap found.")

    monkeypatch.setattr(supervisor, "invoke_llm", fake_invoke)

    state = _state(
        signals=[
            {
                "agent": "side_effect_agent",
                "signal_type": "safety_gap",
                "nct_id": "NCT00018252",
                "summary": "Filing says no SAEs; paper reports two hospitalisations.",
                "evidence": [],
                "confidence": 0.9,
            }
        ],
        error_log=["side_effect_agent: 503 UNAVAILABLE"],
    )

    result = asyncio.run(supervisor.supervisor_compile(state))

    brief = result["final_brief"]
    assert "One safety gap found" in brief
    assert "PIPELINE HEALTH / WARNINGS" in brief
    assert "503 UNAVAILABLE" in brief
