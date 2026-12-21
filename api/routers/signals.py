##############################################################################
# api/routers/signals.py
#
# PURPOSE:
#   Handles signal retrieval endpoints:
#   GET /api/v1/signals          → list all signals
#   GET /api/v1/signals/{id}     → get one specific signal
##############################################################################


from fastapi import APIRouter, HTTPException, Query
from api.schemas import SignalResponse
from config.database import get_pool
from config.logging_config import setup_logging

logger = setup_logging(__name__)
router = APIRouter()


async def _get_signal_pool():
    """Returns the one shared asyncpg pool for signal queries."""
    return await get_pool()


@router.get(
    "/signals",
    summary="List all signals",
    description="Returns all generated signals with optional filters.",
    tags=["Signals"],
)
async def list_signals(
    agent: str = Query(default=None, description="Filter by agent name"),
    signal_type: str = Query(default=None, description="Filter by signal type"),
    status: str = Query(default=None, description="Filter by status: approved, pending, rejected"),
    limit: int = Query(default=50, ge=1, le=200, description="Maximum signals to return"),
):
    """
    Returns all signals from the signals table.

    Supports filtering by agent, signal_type, and status.
    Results ordered newest first.
    """

    # The pool is shared; no per-request close.
    pool = await _get_signal_pool()

    async with pool.acquire() as conn:

        # Build query dynamically based on which filters were provided
        conditions = []
        params     = []
        idx        = 1
        # Only add WHERE conditions for filters that were actually provided.

        if agent:
            conditions.append(f"agent = ${idx}")
            params.append(agent)
            idx += 1

        if signal_type:
            conditions.append(f"signal_type = ${idx}")
            params.append(signal_type)
            idx += 1

        if status:
            conditions.append(f"status = ${idx}")
            params.append(status)
            idx += 1

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        # If no filters provided, where_clause = "" (no filtering).

        params.append(limit)
        query = f"""
            SELECT signal_id, nct_id, agent, signal_type,
                   summary, confidence, status,
                   created_at::text as created_at
            FROM signals
            {where_clause}
            ORDER BY created_at DESC
            LIMIT ${idx}
        """

        rows = await conn.fetch(query, *params)

    return [dict(row) for row in rows]


@router.get(
    "/signals/{signal_id}",
    summary="Get one signal by ID",
    tags=["Signals"],
)
async def get_signal(signal_id: str):
    """Returns the complete details of one specific signal."""

    # The pool is shared; no per-request close.
    pool = await _get_signal_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT signal_id, nct_id, agent, signal_type,
                   summary, evidence, confidence, status,
                   created_at::text as created_at
            FROM signals
            WHERE signal_id = $1
            """,
            signal_id,
        )

    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Signal {signal_id} not found.",
        )

    return dict(row)
