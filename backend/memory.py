"""Conversation-memory checkpointer factory.

Returns a LangGraph checkpointer that the agent uses to persist per-thread history:
  * Postgres-backed (survives restarts, safe across processes) when DATABASE_URL is set.
  * In-process MemorySaver otherwise (fine for local dev; lost on restart).

The Postgres pool is created once and reused; call `close_checkpointer()` on shutdown.
"""

from __future__ import annotations

import logging

from langgraph.checkpoint.memory import MemorySaver
from psycopg_pool import ConnectionPool

from config import Settings

logger = logging.getLogger("amsterdam_advisor.memory")

_pool: ConnectionPool | None = None


def build_checkpointer(settings: Settings):
    """Build the appropriate checkpointer for the configured backend.

    Args:
        settings: Application settings; uses `database_url` to decide backend.

    Returns:
        A LangGraph checkpointer (PostgresSaver or MemorySaver).
    """
    global _pool
    if not settings.database_url:
        logger.info("No DATABASE_URL set — using in-process MemorySaver.")
        return MemorySaver()

    # Imported here so the dependency is only needed when Postgres is actually used.
    from langgraph.checkpoint.postgres import PostgresSaver

    _pool = ConnectionPool(
        conninfo=settings.database_url,
        max_size=10,
        # PostgresSaver requires autocommit connections.
        kwargs={"autocommit": True, "prepare_threshold": 0},
    )
    checkpointer = PostgresSaver(_pool)
    checkpointer.setup()  # idempotent: creates checkpoint tables if absent
    logger.info("Using Postgres-backed conversation memory.")
    return checkpointer


def close_checkpointer() -> None:
    """Close the Postgres connection pool, if one was opened."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
