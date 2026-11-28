"""Step 4: Load. Write a Transformed result into Postgres in ONE transaction.

Idempotency: truncate-and-reload. Every run empties the lookup and fact tables
(and resets the identity column), then inserts the full dataset, so running it
twice gives the same database. load_manifest is NOT truncated: one row is
appended per run, as the brief asks.

If anything fails, the transaction rolls back and the previous load stays intact.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg

from etl.transform import FACT_COLUMNS, Transformed

DB_DIR = Path(__file__).resolve().parents[1] / "db"
DEFAULT_DATABASE_URL = "postgresql://hackathon:hackathon@localhost:5432/hotel_hackathon"

LOOKUP_ORDER = [  # parents before children (macro history references market codes)
    "room_type_lookup", "rate_plan_lookup", "market_code_lookup",
    "market_macro_group_history", "channel_code_lookup",
]


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def apply_schema(cur) -> None:
    cur.execute((DB_DIR / "schema.sql").read_text())
    cur.execute((DB_DIR / "migrations.sql").read_text())
    cur.execute((DB_DIR / "views.sql").read_text())


def insert_rows(cur, table: str, rows: list[dict], columns: list[str]) -> None:
    cols = ", ".join(columns)
    with cur.copy(f"COPY public.{table} ({cols}) FROM STDIN") as copy:
        for r in rows:
            copy.write_row([r[c] for c in columns])


def load(t: Transformed, url: str | None = None) -> int:
    with psycopg.connect(url or database_url()) as conn, conn.cursor() as cur:
        apply_schema(cur)
        cur.execute(
            "truncate public.reservations_hackathon, public.market_macro_group_history, "
            "public.room_type_lookup, public.rate_plan_lookup, public.market_code_lookup, "
            "public.channel_code_lookup restart identity"
        )
        for table in LOOKUP_ORDER:
            rows = t.lookups[table]
            insert_rows(cur, table, rows, list(rows[0].keys()))
        insert_rows(cur, "reservations_hackathon", t.facts, FACT_COLUMNS)
        cur.execute(
            "insert into public.load_manifest (dataset_revision, scraped_at, source_url, row_hash) "
            "values (%s, %s, %s, %s) returning load_id",
            (t.dataset_revision, t.scraped_at, t.source_url, t.row_hash),
        )
        load_id = cur.fetchone()[0]
    # leaving the `with` block commits; an exception rolls everything back
    return load_id
