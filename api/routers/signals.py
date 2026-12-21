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

# Cached answer to "does signals have a run_id column?". None = not checked.
_HAS_RUN_ID_COLUMN: bool | None = None


async def _get_signal_pool():
    """Returns the one shared asyncpg pool for signal queries."""
    return await get_pool()


async def _has_run_id_column(conn) -> bool:
    """True when the optional signals.run_id column exists.

    The column lets the registry group repeated runs on the same study.
    An older database without the column still works; run_id is null.
    """
    global _HAS_RUN_ID_COLUMN
    if _HAS_RUN_ID_COLUMN is None:
        _HAS_RUN_ID_COLUMN = bool(
            await conn.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'signals' AND column_name = 'run_id'
                )
                """
            )
        )
    return _HAS_RUN_ID_COLUMN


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

        run_id_select = "run_id" if await _has_run_id_column(conn) else "NULL::text AS run_id"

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
                   summary, confidence, status, {run_id_select},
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
        run_id_select = "run_id" if await _has_run_id_column(conn) else "NULL::text AS run_id"
        row = await conn.fetchrow(
            f"""
            SELECT signal_id, nct_id, agent, signal_type,
                   summary, evidence, confidence, status, {run_id_select},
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
