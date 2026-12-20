"""Cost-aware model selection, request throttling, and routing telemetry."""

import asyncio
import re
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from config.settings import settings

# Agents that run on the local qwen3.5:4b model.
# Only the track-record agent is local here: on this CPU-only machine
# the heavier agents (missing results, timeline) take several minutes
# per run, which is too slow for a live demo. They stay on Gemini.
LOCAL_TIER_AGENTS = {
    "track_record_agent",
}
CLOUD_TIER_AGENTS = {
    "side_effect_agent",
    "broken_promises_agent",
    "pattern_finder_agent",
    "supervisor",
}
ALL_SPECIALIST_AGENTS = (
    "missing_results_agent",
    "broken_promises_agent",
    "track_record_agent",
    "pattern_finder_agent",
    "side_effect_agent",
    "timeline_agent",
)

# Agents replaced by the deterministic Symbolic Compliance Layer when
# USE_NEURO_SYMBOLIC=true. These three checks are exact arithmetic and SQL,
# so they need no LLM at all.
SYMBOLIC_TIER_AGENTS = {
    "missing_results_agent",
    "timeline_agent",
    "track_record_agent",
}

# Gemini 2.5 Flash list price, paid tier, USD per 1M tokens (2025).
GEMINI_INPUT_USD_PER_1M = 0.30
GEMINI_OUTPUT_USD_PER_1M = 2.50

# Mean cloud calls one specialist used in the all-cloud benchmark runs
# (222 cloud calls / 30 specialist runs in eval/benchmark_results.csv).
# Used to estimate what selective routing avoids for each skipped agent.
ESTIMATED_CLOUD_CALLS_PER_AGENT = 7

LOCAL_SEMAPHORE = asyncio.Semaphore(1)
CLOUD_SEMAPHORE = asyncio.Semaphore(2)

_MAX_CLOUD_ATTEMPTS = 4
_INITIAL_RETRY_DELAY_SEC = 1.0
_MAX_RETRY_DELAY_SEC = 8.0


@dataclass
class _RunMetrics:
    agents_activated: list[str] = field(default_factory=list)
    local_calls: int = 0
    cloud_calls: int = 0
    symbolic_calls: int = 0
    estimated_cloud_calls_saved: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


_run_metrics: ContextVar[_RunMetrics | None] = ContextVar(
    "mosaic_routing_metrics",
    default=None,
)


def should_use_symbolic(agent_name: str) -> bool:
    """True when this agent runs on the deterministic symbolic tier."""
    return settings.use_neuro_symbolic and agent_name in SYMBOLIC_TIER_AGENTS


def record_symbolic_call(count: int = 1) -> None:
    """Count one deterministic rule run for routing telemetry."""
    metrics = _run_metrics.get()
    if metrics is not None:
        metrics.symbolic_calls += count


def get_llm_for_agent(agent_name: str):
    """Create the configured local or Gemini model for an agent.

    Symbolic-tier agents still build this object at import time, but the
    neuro-symbolic branch in each node returns before any model call.
    """
    if settings.use_local_workers and agent_name in LOCAL_TIER_AGENTS:
        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=0,
            num_ctx=settings.ollama_num_ctx,
            num_gpu=settings.ollama_num_gpu,
            num_predict=settings.ollama_num_predict,
            reasoning=False,
        )

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        temperature=0.1,
        google_api_key=settings.google_api_key,
    )


def route_agents(task: str) -> list[str]:
    """Select specialist agents from task intent, defaulting to all for broad asks."""
    text = re.sub(r"\s+", " ", (task or "").lower()).strip()
    selected: list[str] = []

    def add(agent_name: str) -> None:
        if agent_name not in selected:
            selected.append(agent_name)

    missing_results = re.search(
        r"\b(missing results?|results? (?:not|never) (?:posted|reported)|"
        r"no results?|non[- ]reporting)\b",
        text,
    )
    completed_trials = re.search(
        r"\b(completed?|finished|past completion|completion date)\b",
        text,
    )
    if missing_results:
        add("missing_results_agent")
        if completed_trials:
            add("timeline_agent")

    if re.search(
        r"\b(timeline|delay(?:ed|s)?|overdue|late completion|silent delay|"
        r"behind schedule|completion date)\b",
        text,
    ):
        add("timeline_agent")

    if re.search(
        r"\b(safety|side effects?|adverse events?|saes?|harm|"
        r"filing(?:s)? vs? papers?)\b",
        text,
    ):
        add("side_effect_agent")

    if re.search(
        r"\b(outcome switching|switch(?:ed|ing)? outcomes?|"
        r"protocol amendments?|primary outcome|broken promises?)\b",
        text,
    ):
        add("broken_promises_agent")

    if re.search(
        r"\b(patterns?|trends?|cross[- ]study|across studies|"
        r"systemic|multiple sponsors)\b",
        text,
    ):
        add("pattern_finder_agent")

    if re.search(
        r"\b(sponsor(?:s)?|credibility|track record|reputation|"
        r"compliance history)\b",
        text,
    ):
        add("track_record_agent")

    return selected or list(ALL_SPECIALIST_AGENTS)


def begin_routing_run() -> Token:
    """Start request-local routing counters and return the context token."""
    return _run_metrics.set(_RunMetrics())


def end_routing_run(token: Token) -> None:
    """Restore the prior routing context after a request completes."""
    _run_metrics.reset(token)


def set_activated_agents(agent_names: list[str]) -> None:
    metrics = _run_metrics.get()
    if metrics is not None:
        metrics.agents_activated = list(dict.fromkeys(agent_names))


def _usage_tokens(response: Any) -> tuple[int, int]:
    """Read input/output token counts from a LangChain response, if present."""
    usage = getattr(response, "usage_metadata", None) or {}
    if not isinstance(usage, dict):
        return 0, 0
    return int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)


def _estimated_usd(input_tokens: int, output_tokens: int) -> float:
    """Convert token counts to USD with the published Gemini 2.5 Flash price."""
    return round(
        input_tokens / 1_000_000 * GEMINI_INPUT_USD_PER_1M
        + output_tokens / 1_000_000 * GEMINI_OUTPUT_USD_PER_1M,
        6,
    )


def get_routing_metrics(duration_sec: float = 0.0) -> dict[str, Any]:
    """Return routing counters, including savings from skipped agents."""
    metrics = _run_metrics.get() or _RunMetrics()
    activated = list(dict.fromkeys(metrics.agents_activated))
    skipped = (
        [name for name in ALL_SPECIALIST_AGENTS if name not in activated]
        if activated
        else []
    )
    # Local-tier calls already avoided cloud calls; each skipped specialist
    # would also have used an estimated number of cloud calls.
    estimated_saved = (
        metrics.estimated_cloud_calls_saved
        + len(skipped) * ESTIMATED_CLOUD_CALLS_PER_AGENT
    )
    return {
        "agents_activated": activated,
        "agents_skipped": skipped,
        "local_calls": metrics.local_calls,
        "cloud_calls": metrics.cloud_calls,
        "symbolic_calls": metrics.symbolic_calls,
        "input_tokens": metrics.input_tokens,
        "output_tokens": metrics.output_tokens,
        "estimated_usd": _estimated_usd(
            metrics.input_tokens, metrics.output_tokens
        ),
        "estimated_cloud_calls_saved": estimated_saved,
        "duration_sec": round(duration_sec, 2),
        "neuro_symbolic": settings.use_neuro_symbolic,
    }


def _is_rate_limit_error(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    if status_code is None and response is not None:
        status_code = getattr(response, "status_code", None)
    message = str(error).upper()
    return status_code == 429 or "RESOURCE_EXHAUSTED" in message or "429" in message


async def invoke_llm(agent_name: str, llm: Any, messages: Any, **kwargs: Any) -> Any:
    """Invoke an agent model under its tier semaphore with cloud rate-limit retries."""
    is_local = settings.use_local_workers and agent_name in LOCAL_TIER_AGENTS
    semaphore = LOCAL_SEMAPHORE if is_local else CLOUD_SEMAPHORE

    for attempt in range(_MAX_CLOUD_ATTEMPTS):
        try:
            async with semaphore:
                metrics = _run_metrics.get()
                if metrics is not None:
                    if is_local:
                        metrics.local_calls += 1
                    else:
                        metrics.cloud_calls += 1
                response = await llm.ainvoke(messages, **kwargs)
                if metrics is not None:
                    input_tokens, output_tokens = _usage_tokens(response)
                    metrics.input_tokens += input_tokens
                    metrics.output_tokens += output_tokens
                    if is_local:
                        metrics.estimated_cloud_calls_saved += 1
                return response
        except Exception as error:
            if (
                not _is_rate_limit_error(error)
                or attempt + 1 >= _MAX_CLOUD_ATTEMPTS
            ):
                raise
            delay = min(
                _INITIAL_RETRY_DELAY_SEC * (2 ** attempt),
                _MAX_RETRY_DELAY_SEC,
            )
            await asyncio.sleep(delay)

    raise RuntimeError("LLM invocation exhausted retries without a result")
