"""ETL tests (brief: tests/ETL_TEST_SCENARIOS.md).

DB tests run against DATABASE_URL after `python -m etl.run_etl` and are skipped if
the database is unreachable. Transform tests need no database.
"""

from __future__ import annotations

import json
from pathlib import Path

import psycopg
import pytest

from etl.load import database_url
from etl.transform import (TransformError, parse_ts, stay_status_sha256, transform,
                           transform_reservation)

ETL_DIR = Path(__file__).resolve().parents[1] / "etl"
MANIFEST = json.loads((ETL_DIR / "SCRAPE_MANIFEST.json").read_text())
SNAPSHOT = json.loads((ETL_DIR / "raw" / f"{MANIFEST['anchor_date']}.json").read_text())
VERIFY = SNAPSHOT["verify"]
PROOF = json.loads((ETL_DIR / "LOAD_PROOF.json").read_text())


@pytest.fixture(scope="module")
def cur():
    try:
        conn = psycopg.connect(database_url(), connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("database not reachable")
    with conn, conn.cursor() as c:
        yield c


def scalar(cur, sql, *params):
    cur.execute(sql, params)
    return cur.fetchone()[0]


# Scenario 1: lookup row counts
@pytest.mark.parametrize("table,expected", [
    ("room_type_lookup", 3), ("rate_plan_lookup", 8), ("market_code_lookup", 10),
    ("market_macro_group_history", 11), ("channel_code_lookup", 4),
])
def test_lookup_row_counts(cur, table, expected):
    assert scalar(cur, f"select count(*) from public.{table}") == expected


# Scenario 2: fact-table grain uniqueness
def test_no_duplicate_reservation_stay_pairs(cur):
    dupes = scalar(cur, """select count(*) from (select reservation_id, stay_date
                           from reservations_hackathon group by 1, 2 having count(*) > 1) d""")
    assert dupes == 0


# Scenario 3: manifest and /verify reconciliation
def test_manifest_matches_db_and_verify(cur):
    db_ids = scalar(cur, "select count(distinct reservation_id) from reservations_hackathon")
    assert MANIFEST["reservation_ids_count"] == db_ids == VERIFY["total_reservations"]
    assert MANIFEST["anchor_date"] == VERIFY["anchor_date"]


def test_stay_rows_and_revision_match_verify(cur):
    assert scalar(cur, "select count(*) from reservations_hackathon") == VERIFY["total_stay_rows"]
    revision = scalar(cur, "select dataset_revision from load_manifest order by load_id desc limit 1")
    assert revision == VERIFY["dataset_revision"]


def test_load_proof_hash_matches_verify(cur):
    assert PROOF["reservation_stay_status_sha256"] == VERIFY["reservation_stay_status_sha256"]
    assert PROOF["load_manifest_row_hash"] == VERIFY["reservation_stay_status_sha256"]


# Scenario 4 (bonus): stay-row expansion
def test_multi_night_reservation_has_one_row_per_night(cur):
    cur.execute("""select reservation_id, max(nights), count(*) from reservations_hackathon
                   group by 1 having max(nights) > 1""")
    rows = cur.fetchall()
    assert rows, "expected at least one multi-night reservation"
    assert all(nights == count for _, nights, count in rows)


def test_last_page_reservation_was_loaded(cur):
    """The final list page must be scraped; the last listed id must be in the DB."""
    last_id = SNAPSHOT["list"]["ids"][-1]
    assert scalar(cur, "select count(*) from reservations_hackathon where reservation_id = %s", last_id) > 0


# Transform unit tests (no database)
def test_transform_reproduces_verify_hash():
    t = transform(SNAPSHOT)
    assert stay_status_sha256(t.facts) == VERIFY["reservation_stay_status_sha256"]
    assert len(t.facts) == VERIFY["total_stay_rows"]


def test_transform_rejects_missing_night():
    detail = json.loads(json.dumps(next(d for d in SNAPSHOT["details"] if len(d["stay_rows"]) > 1)))
    detail["stay_rows"].pop()
    with pytest.raises(TransformError):
        transform_reservation(detail)


def test_em_dash_is_null_and_timestamps_are_utc():
    assert parse_ts("—") is None
    assert parse_ts("2026-09-10T13:44:00Z").utcoffset().total_seconds() == 0
