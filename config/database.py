##############################################################################
# config/database.py
#
# PURPOSE:
#   One shared asyncpg connection pool for the whole process.
#
# WHY:
#   Before this module, the health endpoint, the routers, the HITL gate, the
#   vector store and the three memory stores each called
#   asyncpg.create_pool(). Every call opened and closed its own connections.
#   On a 512 MB free instance that is churn the process does not need.
#
# HOW IT IS USED:
#   - api/main.py lifespan calls init_pool() at startup and close_pool() at
#     shutdown.
#   - Everything else awaits get_pool() and borrows a connection.
#     get_pool() creates the pool on first use when no lifespan ran, which
#     keeps scripts and the benchmark working.
#
# NOTE:
#   statement_cache_size=0 stays, because Supabase's transaction pooler
#   does not support per-connection prepared statement caches.
##############################################################################

import asyncio
import json

import asyncpg

from config.settings import settings
from config.logging_config import setup_logging

logger = setup_logging(__name__)

_pool: asyncpg.Pool | None = None
_pool_lock = asyncio.Lock()


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Register the pgvector codec on every new connection.

    Without it asyncpg cannot read or write VECTOR columns, so the chunk
    store and episodic memory would fail.
    """
    await conn.set_type_codec(
        "vector",
        encoder=lambda value: json.dumps(value),
        decoder=lambda value: json.loads(value),
    )


def _is_usable(pool: asyncpg.Pool | None) -> bool:
    """True when the pool exists and has not started closing."""
    return pool is not None and not pool.is_closing()


async def init_pool() -> asyncpg.Pool:
    """Create the shared pool once and return it."""
    global _pool
    async with _pool_lock:
        if not _is_usable(_pool):
            _pool = await asyncpg.create_pool(
                **settings.database_pool_settings,
                init=_init_connection,
            )
            logger.info("Shared asyncpg pool created")
    return _pool


async def get_pool() -> asyncpg.Pool:
    """Return the shared pool, creating it lazily when needed.

    A pool that was closed by a shutdown, or dropped by a transient
    connection fault, is rebuilt here instead of failing the request.
    """
    if not _is_usable(_pool):
        return await init_pool()
    return _pool


async def close_pool() -> None:
    """Close the shared pool at shutdown."""
    global _pool
    async with _pool_lock:
        pool, _pool = _pool, None
        if pool is not None and not pool.is_closing():
            await pool.close()
        logger.info("Shared asyncpg pool closed")
