"""Tool tests (brief: tests/TOOL_TEST_SCENARIOS.md).

The data site regenerates daily around "today", so the brief's fixed months (2025-07...)
hold only a few edge rows. Each test picks its month FROM THE LOADED DATA (the busiest
month, a month with cancellations, ...) so the property is tested on real volume.
Runs against DATABASE_URL after `python -m etl.run_etl`; skipped if unreachable.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest

from tools import rm_tools
from tools.db import ToolInputError, connect
from tools.rm_tools import (get_as_of_otb, get_block_vs_transient_mix, get_otb_summary,
                            get_pickup_delta, get_segment_mix, pickup_window)

TOOLS = [get_otb_summary, get_segment_mix, get_pickup_delta, get_as_of_otb,
         get_block_vs_transient_mix]
PROOF = json.loads((Path(__file__).resolve().parents[1] / "etl" / "LOAD_PROOF.json").read_text())


@pytest.fixture(scope="module")
def cur():
    try:
        conn = connect()
    except psycopg.OperationalError:
        pytest.skip("database not reachable")
    with conn, conn.cursor() as c:
        yield c


def pick_month(cur, where: str = "true") -> str:
    """Month (YYYY-MM) with the most stay rows matching a condition."""
    cur.execute(f"""select to_char(stay_date, 'YYYY-MM') as m from vw_stay_night_all
                    where {where} group by 1 order by count(*) desc, 1 limit 1""")
    row = cur.fetchone()
    if row is None:
        pytest.skip(f"no month with {where}")
    return row["m"]


# Scenario 1: grain inequality
def test_grain_inequality(cur):
    month = pick_month(cur, "not is_cancelled and not is_provisional and nights > 1")
    r = get_otb_summary(month)
    assert r["reservation_count"] < r["row_count"]
    assert r["room_nights"] >= r["reservation_count"]
    assert r["room_revenue"] <= r["total_revenue"]


# Scenario 2: cancellation filter changes counts
def test_cancellation_filter_changes_counts(cur):
    month = pick_month(cur, "is_cancelled and not is_provisional")
    incl, excl = get_otb_summary(month, exclude_cancelled=False), get_otb_summary(month)
    assert excl["row_count"] < incl["row_count"]
    assert excl["reservation_count"] <= incl["reservation_count"]


# Scenario 3: segment shares sum to one
def test_segment_shares_sum_to_one(cur):
    r = get_segment_mix(pick_month(cur))
    assert sum(s["share_of_room_nights"] for s in r["segments"]) == pytest.approx(1, abs=1e-6)
    assert sum(s["share_of_revenue"] for s in r["segments"]) == pytest.approx(1, abs=1e-6)
    assert all(0 <= s["share_of_revenue"] <= 1 and 0 <= s["share_of_room_nights"] <= 1
               for s in r["segments"])


# Scenario 4: macro group filter narrows the universe
def test_macro_group_filter_narrows(cur):
    month = pick_month(cur, "market_code in ('OTA', 'BAR')")
    all_rn = get_segment_mix(month)["denominator"]["room_nights"]
    retail = get_segment_mix(month, macro_group="Retail")
    assert retail["denominator"]["room_nights"] <= all_rn
    assert retail["segments"] and all(s["macro_group"] == "Retail" for s in retail["segments"])


def test_effective_macro_group_uses_history(cur):
    """PROM is Leisure Group after 2025-06-01 (history), not the static Retail."""
    month = pick_month(cur, "market_code = 'PROM' and stay_date >= '2025-06-01' and not is_cancelled")
    prom = [s for s in get_segment_mix(month)["segments"] if s["market_code"] == "PROM"]
    assert prom and prom[0]["macro_group"] == "Leisure Group"


# Scenario 5: pickup uses booking date, not stay date
def test_pickup_uses_booking_date(cur):
    # create_datetime defines the booking window; stay_date only limits which nights count.
    stay_from = date.today().isoformat()
    wide = get_pickup_delta(365, stay_from)
    narrow = get_pickup_delta(1, stay_from)
    assert narrow["new_reservations"] <= wide["new_reservations"]
    # nothing before future_stay_from may be counted: a far-future cutoff gives zero
    assert get_pickup_delta(365, "2100-01-01")["new_reservations"] == 0


def test_pickup_window_is_london_midnight():
    summer = pickup_window(7, datetime(2026, 7, 15, 12, tzinfo=timezone.utc))[0]
    winter = pickup_window(7, datetime(2026, 12, 15, 12, tzinfo=timezone.utc))[0]
    assert summer == datetime(2026, 7, 7, 23, tzinfo=timezone.utc)   # BST: 00:00 London = 23:00Z
    assert winter == datetime(2026, 12, 8, 0, tzinfo=timezone.utc)   # GMT


# Scenario 6: OTA concentration signal
def test_ota_segment_present(cur):
    month = pick_month(cur, "market_code = 'OTA' and not is_cancelled and not is_provisional")
    ota = [s for s in get_segment_mix(month)["segments"] if s["market_code"] == "OTA"]
    assert ota, f"OTA missing in {month}: broken ETL or wrong month"
    assert 0 < ota[0]["share_of_revenue"] < 1


# Scenario 8: provisional excluded from default OTB
def test_provisional_excluded_by_default(cur):
    month = pick_month(cur, "is_provisional and not is_cancelled")
    cur.execute("""select count(*) as n from vw_stay_night_all where not is_cancelled
                   and to_char(stay_date, 'YYYY-MM') = %s""", (month,))
    only_cancelled_excluded = cur.fetchone()["n"]
    assert get_otb_summary(month)["row_count"] < only_cancelled_excluded
    assert PROOF["aggregates"]["provisional_row_count"] > 0


# Provisional can be opted in, one flag at a time
def test_include_provisional_adds_only_provisional_rows(cur):
    month = pick_month(cur, "is_provisional and not is_cancelled")
    cur.execute("""select count(*) filter (where not is_cancelled) as live,
                          count(*) as everything
                   from vw_stay_night_all where to_char(stay_date, 'YYYY-MM') = %s""", (month,))
    n = cur.fetchone()
    default = get_otb_summary(month)
    with_prov = get_otb_summary(month, include_provisional=True)
    assert with_prov["row_count"] == n["live"] > default["row_count"]
    assert "Provisional" in with_prov["universe"] and "Provisional" not in default["universe"]
    both = get_otb_summary(month, exclude_cancelled=False, include_provisional=True)
    assert both["row_count"] == n["everything"]


# Scenario 9: as-of snapshot differs from current OTB, and converges to it
def test_as_of_respects_create_and_cancel_times(cur):
    cur.execute("""select to_char(stay_date, 'YYYY-MM') as m, min(cancellation_datetime) as c
                   from vw_stay_night_all where is_cancelled and not is_provisional
                   group by 1 order by count(*) desc limit 1""")
    row = cur.fetchone()
    just_before_cancel = (row["c"] - timedelta(minutes=1)).isoformat()
    then, now = get_as_of_otb(row["m"], just_before_cancel), get_otb_summary(row["m"])
    # a booking cancelled after the snapshot was still live then, so the counts differ
    assert then["row_count"] != now["row_count"]
    before_everything = get_as_of_otb(row["m"], "2000-01-01T00:00:00Z")
    assert before_everything["row_count"] == 0  # nothing created yet
    far_future = get_as_of_otb(row["m"], "2100-01-01T00:00:00Z")
    assert far_future["row_count"] == now["row_count"]  # every cancellation has happened


# Scenario 10: property date vs stay date
def test_property_date_mismatch_matches_proof(cur):
    cur.execute("select count(*) as n from vw_stay_night_all where property_date <> stay_date")
    assert cur.fetchone()["n"] == PROOF["aggregates"]["property_date_mismatch_count"]
    # The month filter must be on stay_date: no property_date anywhere in the tool's code
    # (the docstring may mention it, so it is dropped before the check).
    fn = ast.parse(textwrap.dedent(inspect.getsource(rm_tools.get_otb_summary))).body[0]
    fn.body = [n for n in fn.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    assert "property_date" not in ast.unparse(fn)


# Scenario 11: block vs transient
def test_block_vs_transient_reconciles(cur):
    month = pick_month(cur, "is_block and not is_cancelled and not is_provisional")
    r, otb = get_block_vs_transient_mix(month), get_otb_summary(month)
    assert r["block_room_nights"] + r["transient_room_nights"] == otb["room_nights"]
    assert 0 <= r["block_share_of_room_nights"] <= 1 and 0 <= r["block_share_of_revenue"] <= 1
    assert r["top3_company_revenue_share"] <= 1
    revs = [c["total_revenue"] for c in r["top_companies"]]
    assert len(revs) <= 3 and revs == sorted(revs, reverse=True)


# Scenario 12: tool layer isolation
def test_tools_have_no_sql_parameter_and_document_grain():
    for tool in TOOLS:
        params = inspect.signature(tool).parameters
        assert not any(p in params for p in ("sql", "query", "statement"))
        assert "grain" in tool.__doc__.lower() or "row_count" in tool.__doc__
    src = inspect.getsource(rm_tools)
    assert "from public.reservations_hackathon" not in src  # views only


def test_bad_inputs_are_rejected():
    for call in (lambda: get_otb_summary("Dec"), lambda: get_segment_mix("2027-01", "retail"),
                 lambda: get_pickup_delta(-1, "2027-01-01"), lambda: get_as_of_otb("2027-01", "yesterday")):
        with pytest.raises(ToolInputError):
            call()
