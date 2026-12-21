##############################################################################
# api/routers/analysis.py
#
# PURPOSE:
#   Handles POST /api/v1/analyze — the most important endpoint.
#   This is the endpoint that triggers a full TrialGuard analysis run.
#
# WHAT HAPPENS WHEN THIS ENDPOINT IS CALLED:
#   1. Receives the analysis task and parameters
#   2. Invokes the compiled LangGraph graph with the task
#   3. The graph runs the specialists selected for the task in parallel
#   4. Signals are processed through the HITL gate
#   5. Supervisor compiles the final intelligence brief
#   6. Returns the complete analysis result to the caller
#
# THIS IS THE ENTRY POINT FOR EVERYTHING:
#   All the infrastructure we built — ingestion, processing,
#   memory, agents, tools — is exercised by this one endpoint.
##############################################################################


import hashlib
import json
import time
import uuid
from collections import OrderedDict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from api.schemas import AnalysisRequest, AnalysisResponse
from api.dependencies import get_hitl_gate, get_graph
from api.dependencies.auth import require_api_token
from api.rate_limit import limiter
from agents.symbolic_rules import jurisdiction_label
from graph.hitl import HITLGate
from agents.router import (
    begin_routing_run,
    end_routing_run,
    get_routing_metrics,
    set_activated_agents,
)
from config.logging_config import setup_logging

logger = setup_logging(__name__)

router = APIRouter()

# ── DEMO QUERY CACHE ──────────────────────────────────────────────────────
# Repeated demo queries return the last result instantly, with 0 LLM calls.
# Key: SHA-256 of the normalised request body. Value: (stored_at, response).
# The cache is in-process, so a restart clears it.
#
# The key is built from model_dump(), so every request field takes part in
# the key. A new optional filter added to AnalysisRequest is covered without
# a change here.
#
# Degraded runs are never stored: a temporary quota failure must not pin the
# demo to a fallback brief for the whole TTL.
_ANALYSIS_CACHE_TTL_SEC = 15 * 60
_ANALYSIS_CACHE_MAX_ENTRIES = 100
_analysis_cache: OrderedDict[str, tuple[float, AnalysisResponse]] = OrderedDict()


def _cache_key(payload: AnalysisRequest) -> str:
    """Return a stable hash over every field that can change the output."""
    data = payload.model_dump(mode="json")

    # Normalise the fields where a different spelling means the same run.
    data["task"] = " ".join(str(data.get("task") or "").lower().split())
    data["nct_ids"] = sorted(
        {
            str(nct).strip().upper()
            for nct in (data.get("nct_ids") or [])
            if str(nct).strip()
        }
    )
    if isinstance(data.get("jurisdiction"), str):
        data["jurisdiction"] = data["jurisdiction"].strip().upper()

    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> AnalysisResponse | None:
    entry = _analysis_cache.get(key)
    if entry is None:
        return None
    stored_at, response = entry
    if time.time() - stored_at > _ANALYSIS_CACHE_TTL_SEC:
        _analysis_cache.pop(key, None)
        return None
    _analysis_cache.move_to_end(key)
    return response


def _cache_put(key: str, response: AnalysisResponse) -> None:
    """Store one good response, evicting the oldest entry when full."""
    if response.used_fallback or response.provider_used == "deterministic_fallback":
        # Never cache a degraded brief.
        return
    if response.agent_errors:
        # A partial run must not pin the demo to an incomplete brief.
        return
    _analysis_cache[key] = (time.time(), response)
    _analysis_cache.move_to_end(key)
    while len(_analysis_cache) > _ANALYSIS_CACHE_MAX_ENTRIES:
        _analysis_cache.popitem(last=False)


def clear_analysis_cache() -> None:
    """Drop every cached response. Used by the tests."""
    _analysis_cache.clear()

# APIRouter is FastAPI's way of grouping related endpoints.
# This router handles all analysis-related endpoints.
# It is mounted at /api/v1 prefix in main.py.


@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    # response_model tells FastAPI to validate and serialise
    # the response using AnalysisResponse schema.
    # FastAPI will reject any response that does not match.

    summary="Trigger a full TrialGuard analysis run",
    description="Selects relevant specialist agents and runs them in parallel; "
                "broad tasks activate all six. Returns "
                "a compiled intelligence brief with all signals found.",
    tags=["Analysis"],
    # tags group endpoints in the Swagger UI at /docs.
)
@limiter.limit("5/minute")
async def run_analysis(
    request: Request,
    # The raw Starlette request — slowapi reads the client IP from it.

    payload: AnalysisRequest,
    # FastAPI automatically reads and validates the request body
    # against AnalysisRequest schema. Invalid requests are rejected
    # with a 422 error before this function even runs.

    _: None = Depends(require_api_token),
    # Rejects the call unless the configured Bearer token is sent.

    hitl_gate: HITLGate = Depends(get_hitl_gate),
    # Depends(get_hitl_gate) tells FastAPI to call get_hitl_gate()
    # and inject the result as "hitl_gate" parameter.
    # We use HITLGate to process each signal after agents finish.

    graph = Depends(get_graph),
    # The compiled LangGraph graph — ready to invoke.
):
    """
    Triggers a complete TrialGuard analysis run.

    Runs relevant specialist agents in parallel (all six for broad tasks):
    - Missing Results Agent
    - Broken Promises Agent
    - Track Record Agent
    - Pattern Finder Agent
    - Side Effect Checker
    - Timeline Analyst

    Returns a compiled intelligence brief with all signals found.
    """

    cache_key = _cache_key(payload)
    cached = _cache_get(cache_key)
    if cached is not None:
        logger.info(f"Analysis cache hit | task='{payload.task[:80]}'")
        return cached

    run_id     = str(uuid.uuid4())
    start_time = time.time()
    routing_token = begin_routing_run()
    # Record start time — we report duration in the response.

    logger.info(
        f"Analysis run started | "
        f"run_id={run_id} | "
        f"task='{payload.task[:80]}'"
    )

    try:
        # ── INVOKE THE LANGGRAPH GRAPH ──────────────────────────────────
        initial_state = {
            "task":        payload.task,
            "nct_ids":     payload.nct_ids,
            "max_studies": payload.max_studies,
            "jurisdiction": payload.jurisdiction,
            "messages":    [],
            "signals":     [],
            "agents_activated": [],
            "agents_to_run": [],
            "final_brief": "",
            "run_complete": False,
            "run_id":      run_id,
            "error_log":   [],
            "literature_notes": [],
            "agent_errors": [],
            "warnings":    [],
        }
        # Build the initial state dict that gets passed to the first node.
        # Every field in MosaicState must have an initial value here.
        # LangGraph agents read from and write to this state as they run.

        result = await graph.ainvoke(initial_state)
        # ainvoke() is the async version of invoke().
        # This runs the entire graph — all agents — and waits for completion.
        # The graph routes to selected specialists in parallel
        # → supervisor_compile → returns final state.
        # This is the line where all the intelligence happens.

        # ── PROCESS SIGNALS THROUGH HITL ───────────────────────────────
        signals          = result.get("signals", [])
        processed_signals = []

        for signal in signals:
            # Tag every signal with the run that produced it. Repeated runs
            # on the same study then show as separate batches, not as
            # accidental duplicates in the Signals Registry.
            signal = {**signal, "run_id": run_id}
            # Route each signal through the HITL gate.
            # High confidence → saved directly to signals table.
            # Low confidence → sent to review queue.
            hitl_result = await hitl_gate.process_signal(signal)
            processed_signals.append({
                **signal,
                # ** unpacks the signal dict into the new dict.
                # This copies all existing signal fields.
                "hitl_action": hitl_result.get("action"),
                # Add the HITL routing decision to the signal.
            })

            logger.info(
                f"Signal saved directly | "
                f"agent={signal.get('agent')} | "
                f"confidence={signal.get('confidence', 0):.2f}"
            )

        duration = round(time.time() - start_time, 2)
        # Calculate total run duration in seconds.
        # round(..., 2) gives 2 decimal places: 15.24 seconds.

        signals_requiring_review = sum(
            1 for s in processed_signals
            if s.get("hitl_action") == "sent_to_review"
        )
        agents_activated = list(dict.fromkeys(result.get("agents_activated", [])))
        set_activated_agents(agents_activated)
        routing_metrics = get_routing_metrics(duration)
        # Count how many signals went to the review queue.
        # sum() with a generator expression counts matching items.
        # 1 for each item where hitl_action == "sent_to_review".

        logger.info(
            f"Analysis run complete | "
            f"run_id={run_id} | "
            f"signals={len(signals)} | "
            f"duration={duration}s"
        )

        response_signals = [
            {
                "nct_id": signal.get("nct_id", "N/A"),
                "agent": signal.get("agent", ""),
                "signal_type": signal.get("signal_type", ""),
                "summary": signal.get("summary", ""),
                "confidence": signal.get("confidence", 0.0),
                "evidence": signal.get("evidence", []),
                "jurisdiction": signal.get("jurisdiction", payload.jurisdiction),
                "statutory_citation": signal.get("statutory_citation", ""),
                "hitl_action": signal.get("hitl_action"),
            }
            for signal in processed_signals
        ]

        response = AnalysisResponse(
            run_id=run_id,
            task=payload.task,
            jurisdiction=payload.jurisdiction,
            statutory_framework=jurisdiction_label(payload.jurisdiction),
            final_brief=result.get("final_brief", "No brief generated."),
            total_signals=len(signals),
            signals_requiring_review=signals_requiring_review,
            agents_activated=agents_activated,
            duration_seconds=duration,
            routing_metrics=routing_metrics,
            signals=response_signals,
            agent_errors=list(result.get("agent_errors") or result.get("error_log") or []),
            warnings=list(result.get("warnings") or []),
            provider_used=routing_metrics.get("provider_used", "none"),
            used_fallback=bool(routing_metrics.get("used_fallback", False)),
        )
        if not response.used_fallback:
            # Only a healthy run is worth replaying to the next caller.
            _cache_put(cache_key, response)
        return response

    except Exception as e:
        logger.error(f"Analysis run failed | run_id={run_id} | error={e}")
        raise HTTPException(
            status_code=500,
            detail=f"Analysis run failed: {str(e)}",
            # HTTPException tells FastAPI to return an error response.
            # status_code=500 = Internal Server Error.
            # detail contains the error message the caller sees.
        )
    finally:
        end_routing_run(routing_token)