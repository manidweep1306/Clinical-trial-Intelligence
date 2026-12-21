"""Tests for the optional signals.run_id column.

Two paths are covered:
- HITL insert falls back when the column is missing.
- The signals API selects run_id when it exists, and a null otherwise.
"""

import asyncio

import asyncpg

from api.routers import signals
from graph import hitl


class FakeConnection:
    """Record SQL calls, and fail on run_id when the column is absent."""

    def __init__(self, has_run_id: bool):
        self.has_run_id = has_run_id
        self.queries: list[tuple[str, tuple]] = []
        self.rows: list[dict] = []

    async def execute(self, query: str, *args):
        if "run_id" in query and not self.has_run_id:
            raise asyncpg.exceptions.UndefinedColumnError(
                'column "run_id" does not exist'
            )
        self.queries.append((query, args))

    async def fetchval(self, query: str):
        return self.has_run_id

    async def fetch(self, query: str, *args):
        self.queries.append((query, args))
        return self.rows

    async def fetchrow(self, query: str, *args):
        self.queries.append((query, args))
        return self.rows[0] if self.rows else None


class FakePool:
    def __init__(self, connection: FakeConnection):
        self.connection = connection

    def acquire(self):
        connection = self.connection

        class _Acquire:
            async def __aenter__(self):
                return connection

            async def __aexit__(self, *args):
                return False

        return _Acquire()


def _pool_factory(connection: FakeConnection):
    """Return an async get_pool() stand-in for the signals router."""

    async def get_pool():
        return FakePool(connection)

    return get_pool


def _signal() -> dict:
    return {
        "agent": "side_effect_agent",
        "signal_type": "safety_gap",
        "nct_id": "NCT00018252",
        "summary": "Filing and paper disagree.",
        "evidence": [],
        "confidence": 0.9,
        "run_id": "run-12345678",
    }


# ── HITL insert fallback ──────────────────────────────────────────────────

def test_hitl_insert_without_run_id_column_falls_back(monkeypatch):
    monkeypatch.setattr(hitl, "_SIGNALS_RUN_ID_COLUMN", None)
    connection = FakeConnection(has_run_id=False)
    gate = hitl.HITLGate()

    asyncio.run(gate._insert_signal(connection, _signal(), "signal-1", "approved"))

    assert len(connection.queries) == 1
    query, args = connection.queries[0]
    assert "run_id" not in query
    assert args == (
        "signal-1",
        "NCT00018252",
        "side_effect_agent",
        "safety_gap",
        "Filing and paper disagree.",
        "[]",
        0.9,
        "approved",
    )
    # The missing column is remembered, so later inserts skip the retry.
    assert hitl._SIGNALS_RUN_ID_COLUMN is False


def test_hitl_insert_with_run_id_column_keeps_batch(monkeypatch):
    monkeypatch.setattr(hitl, "_SIGNALS_RUN_ID_COLUMN", None)
    connection = FakeConnection(has_run_id=True)
    gate = hitl.HITLGate()

    asyncio.run(gate._insert_signal(connection, _signal(), "signal-2", "pending"))

    assert len(connection.queries) == 1
    query, args = connection.queries[0]
    assert "run_id" in query
    assert args[-1] == "run-12345678"
    assert args[-2] == "pending"
    assert hitl._SIGNALS_RUN_ID_COLUMN is True


def test_hitl_insert_without_run_id_uses_plain_insert(monkeypatch):
    monkeypatch.setattr(hitl, "_SIGNALS_RUN_ID_COLUMN", False)
    connection = FakeConnection(has_run_id=False)
    gate = hitl.HITLGate()
    signal = {**_signal(), "run_id": None}

    asyncio.run(gate._insert_signal(connection, signal, "signal-3", "approved"))

    query, args = connection.queries[0]
    assert "run_id" not in query
    assert len(args) == 8


# ── Signals API selection ─────────────────────────────────────────────────

def test_signals_api_selects_run_id_when_column_exists(monkeypatch):
    monkeypatch.setattr(signals, "_HAS_RUN_ID_COLUMN", None)
    connection = FakeConnection(has_run_id=True)
    connection.rows = [
        {
            "signal_id": "signal-1",
            "nct_id": "NCT01331421",
            "agent": "missing_results_agent",
            "signal_type": "missing_results",
            "summary": "Results overdue.",
            "confidence": 0.9,
            "status": "approved",
            "run_id": "run-12345678",
            "created_at": "2026-01-01 00:00:00+00",
        }
    ]
    monkeypatch.setattr(signals, "get_pool", _pool_factory(connection))

    rows = asyncio.run(
        signals.list_signals(agent=None, signal_type=None, status=None, limit=50)
    )

    query, _ = connection.queries[-1]
    assert "run_id" in query
    assert "NULL::text AS run_id" not in query
    assert rows[0]["run_id"] == "run-12345678"
    assert signals._HAS_RUN_ID_COLUMN is True


def test_signals_api_uses_null_run_id_when_column_missing(monkeypatch):
    monkeypatch.setattr(signals, "_HAS_RUN_ID_COLUMN", None)
    connection = FakeConnection(has_run_id=False)
    connection.rows = [
        {
            "signal_id": "signal-2",
            "nct_id": "NCT00018252",
            "agent": "side_effect_agent",
            "signal_type": "safety_gap",
            "summary": "Filing and paper disagree.",
            "confidence": 0.7,
            "status": "pending",
            "run_id": None,
            "created_at": "2026-01-01 00:00:00+00",
        }
    ]
    monkeypatch.setattr(signals, "get_pool", _pool_factory(connection))

    rows = asyncio.run(
        signals.list_signals(agent=None, signal_type=None, status=None, limit=50)
    )

    query, _ = connection.queries[-1]
    assert "NULL::text AS run_id" in query
    assert rows[0]["run_id"] is None
    assert signals._HAS_RUN_ID_COLUMN is False


def test_signals_detail_selects_run_id_when_column_exists(monkeypatch):
    monkeypatch.setattr(signals, "_HAS_RUN_ID_COLUMN", None)
    connection = FakeConnection(has_run_id=True)
    connection.rows = [
        {
            "signal_id": "signal-1",
            "nct_id": "NCT01331421",
            "agent": "missing_results_agent",
            "signal_type": "missing_results",
            "summary": "Results overdue.",
            "evidence": "[]",
            "confidence": 0.9,
            "status": "approved",
            "run_id": "run-12345678",
            "created_at": "2026-01-01 00:00:00+00",
        }
    ]
    monkeypatch.setattr(signals, "get_pool", _pool_factory(connection))

    row = asyncio.run(signals.get_signal("signal-1"))

    query, args = connection.queries[-1]
    assert "run_id" in query
    assert args == ("signal-1",)
    assert row["run_id"] == "run-12345678"
