"""Checkpointer (conversation threads, HITL pauses) and store (/memories/) for the server.

With DATABASE_URL set they live in Postgres next to the data, so a conversation and an
approve/reject pause survive across requests and serverless instances. Without it
(local dev) they are in memory.
"""

from __future__ import annotations

import os
from functools import lru_cache

from psycopg.rows import dict_row


@lru_cache(maxsize=1)
def checkpointer_and_store():
    url = os.environ.get("DATABASE_URL")
    if not url:
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.store.memory import InMemoryStore
        return InMemorySaver(), InMemoryStore()

    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.store.postgres import PostgresStore
    from psycopg_pool import ConnectionPool

    # prepare_threshold=None: Neon's pooled endpoint (PgBouncer) can't keep prepared statements.
    pool = ConnectionPool(url, min_size=0, max_size=5, open=True, kwargs={
        "autocommit": True, "prepare_threshold": None, "row_factory": dict_row})
    saver, store = PostgresSaver(pool), PostgresStore(pool)
    saver.setup()  # idempotent: creates/migrates the checkpoint tables
    store.setup()
    return saver, store
