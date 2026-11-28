"""The five revenue-manager tools (contract: REQUIRED_TOOLS.md in the brief).

Every tool:
  - reads only the semantic views in db/views.sql, never reservations_hackathon,
  - takes typed arguments (no SQL strings),
  - states the grain of every number it returns.

Grain vocabulary used throughout:
  row_count         = stay-date rows (one per reservation per night)
  reservation_count = count(distinct reservation_id)
  room_nights       = sum(number_of_spaces) over stay-date rows (rooms x nights)
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from tools.db import ToolInputError, connect, month_bounds, num


def get_otb_summary(stay_month: str, exclude_cancelled: bool = True,
                    include_provisional: bool = False) -> dict:
    """On-the-books summary for one calendar month of STAY dates (YYYY-MM).

    Universe: vw_stay_night_base (Posted and not cancelled) by default.
    The two flags opt out of the defaults, one each, read from vw_stay_night_all:
      exclude_cancelled=False   adds cancelled rows back
      include_provisional=True  adds Provisional (tentative, unposted) rows
    Use them only when the GM asks for cancelled or tentative business, and label
    the figure as non-default. The month filter is on stay_date, never
    property_date or create_datetime.

    Returns (grain in brackets):
      stay_month, exclude_cancelled (echo)
      row_count          [stay-date rows; NOT reservations]
      reservation_count  [distinct reservation_id]
      room_nights        [sum of number_of_spaces]
      room_revenue       [sum daily_room_revenue_before_tax: room only]
      total_revenue      [sum daily_total_revenue_before_tax: room + packages/breakfast]
      adr                [room_revenue / room_nights]
      by_room_type       [same measures per space_type, with ADR]
    """
    start, end = month_bounds(stay_month)
    if exclude_cancelled and not include_provisional:
        source, extra = "vw_stay_night_base", ""
    else:
        source = "vw_stay_night_all"
        extra = ("and not is_cancelled " if exclude_cancelled else "") + \
                ("" if include_provisional else "and not is_provisional")

    totals_sql = f"""
        select count(*)                            as row_count,
               count(distinct reservation_id)      as reservation_count,
               coalesce(sum(number_of_spaces), 0)  as room_nights,
               sum(daily_room_revenue_before_tax)  as room_revenue,
               sum(daily_total_revenue_before_tax) as total_revenue
        from public.{source}
        where stay_date >= %(start)s and stay_date < %(end)s {extra}"""
    by_room_sql = f"""
        select space_type,
               count(distinct reservation_id)      as reservation_count,
               sum(number_of_spaces)               as room_nights,
               sum(daily_room_revenue_before_tax)  as room_revenue
        from public.{source}
        where stay_date >= %(start)s and stay_date < %(end)s {extra}
        group by space_type order by space_type"""

    with connect() as conn, conn.cursor() as cur:
        cur.execute(totals_sql, {"start": start, "end": end})
        t = cur.fetchone()
        cur.execute(by_room_sql, {"start": start, "end": end})
        rooms = cur.fetchall()

    room_nights = int(t["room_nights"])
    return {
        "stay_month": stay_month,
        "exclude_cancelled": exclude_cancelled,
        "include_provisional": include_provisional,
        "row_count": t["row_count"],
        "reservation_count": t["reservation_count"],
        "room_nights": room_nights,
        "room_revenue": num(t["room_revenue"]),
        "total_revenue": num(t["total_revenue"]),
        "adr": round(num(t["room_revenue"]) / room_nights, 2) if room_nights else None,
        "by_room_type": [
            {"space_type": r["space_type"], "reservation_count": r["reservation_count"],
             "room_nights": int(r["room_nights"]), "room_revenue": num(r["room_revenue"]),
             "adr": round(num(r["room_revenue"]) / int(r["room_nights"]), 2)}
            for r in rooms
        ],
        "universe": ("Posted" + (" and Provisional" if include_provisional else "")
                     + (", not cancelled" if exclude_cancelled else ", including cancelled")),
        "grain": "row_count = stay-date rows; reservation_count = distinct reservations; "
                 "room_nights = rooms x nights",
    }


def get_segment_mix(stay_month: str, macro_group: str | None = None) -> dict:
    """Segment (market code) mix for one stay month, from vw_segment_stay_night.

    Universe: Posted, not cancelled, stay_date in the month. macro_group is the
    EFFECTIVE macro group on each stay date (market_macro_group_history), not the
    static one on market_code_lookup (e.g. PROM is Leisure Group from 2025-06-01).
    If macro_group is given, only that effective group is kept.

    Denominator: shares use ONE denominator, the total of all rows in scope (after the
    optional macro_group filter), so share_of_room_nights and share_of_revenue each sum to 1.

    Returns per segment (grain in brackets):
      market_code, market_name, macro_group
      reservation_count     [distinct reservation_id]
      room_nights           [sum of number_of_spaces]
      total_revenue         [sum daily_total_revenue_before_tax]
      share_of_room_nights  [0-1 of denominator room nights]
      share_of_revenue      [0-1 of denominator total revenue]
    plus denominator {room_nights, total_revenue, scope}.
    """
    start, end = month_bounds(stay_month)
    with connect() as conn, conn.cursor() as cur:
        if macro_group is not None:
            cur.execute("select distinct effective_macro_group as g from public.vw_segment_stay_night "
                        "union select macro_group from public.market_code_lookup")
            groups = sorted(r["g"] for r in cur.fetchall())
            if macro_group not in groups:
                raise ToolInputError(f"macro_group must be one of {groups}, got {macro_group!r}")
        cur.execute(
            """
            select market_code, market_name, effective_macro_group as macro_group,
                   count(distinct reservation_id)      as reservation_count,
                   sum(number_of_spaces)               as room_nights,
                   sum(daily_total_revenue_before_tax) as total_revenue
            from public.vw_segment_stay_night
            where stay_date >= %(start)s and stay_date < %(end)s
              and (%(group)s::text is null or effective_macro_group = %(group)s)
            group by 1, 2, 3
            order by total_revenue desc
            """,
            {"start": start, "end": end, "group": macro_group},
        )
        rows = cur.fetchall()

    total_rn = sum(int(r["room_nights"]) for r in rows)
    total_rev = sum(num(r["total_revenue"]) for r in rows)
    segments = [
        {"market_code": r["market_code"], "market_name": r["market_name"],
         "macro_group": r["macro_group"], "reservation_count": r["reservation_count"],
         "room_nights": int(r["room_nights"]), "total_revenue": num(r["total_revenue"]),
         "share_of_room_nights": int(r["room_nights"]) / total_rn if total_rn else 0.0,
         "share_of_revenue": num(r["total_revenue"]) / total_rev if total_rev else 0.0}
        for r in rows
    ]
    return {
        "stay_month": stay_month,
        "macro_group": macro_group,
        "segments": segments,
        "denominator": {"room_nights": total_rn, "total_revenue": round(total_rev, 2),
                        "scope": f"all segments in {stay_month}"
                                 + (f" with effective macro_group = {macro_group}" if macro_group else "")
                                 + " (Posted, not cancelled)"},
        "grain": "room_nights = rooms x nights; revenue = total revenue before tax",
    }


LONDON = ZoneInfo("Europe/London")


def pickup_window(booking_window_days: int, now: datetime | None = None) -> tuple[datetime, datetime]:
    """[London midnight of (today - N days), now], both returned in UTC.

    The hotel works on London time, so "the last 7 days" starts at 00:00 London on
    the day 7 days ago. Converting that instant to UTC handles GMT/BST correctly
    (00:00 London is 00:00 UTC in winter but 23:00 UTC the day before in summer).
    """
    if not isinstance(booking_window_days, int) or booking_window_days < 0:
        raise ToolInputError("booking_window_days must be a non-negative integer")
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    london_day = (now_utc.astimezone(LONDON) - timedelta(days=booking_window_days)).date()
    start_london = datetime.combine(london_day, time.min, tzinfo=LONDON)
    return start_london.astimezone(timezone.utc), now_utc


def get_pickup_delta(booking_window_days: int, future_stay_from: str, *,
                     now: datetime | None = None) -> dict:
    """Booking pace / pickup: business CREATED in the last N days for stays from a date.

    Booking window: create_datetime in [London midnight of (today - N days), now],
    compared in UTC (create_datetime is stored in UTC). The window is on BOOKING date,
    not stay date. future_stay_from (YYYY-MM-DD) keeps only stay_date >= that date.
    Universe: vw_segment_stay_night (Posted, not cancelled), so a booking made and
    cancelled inside the window is not counted as pickup.
    `now` is for tests only; the agent always uses the current time.

    Returns (grain in brackets):
      booking_window_days, future_stay_from, window_start_utc, window_end_utc
      new_reservations   [distinct reservation_id created in the window]
      new_room_nights    [sum of number_of_spaces on their stay rows >= future_stay_from]
      new_total_revenue  [sum daily_total_revenue_before_tax on those rows]
      by_segment         [top segments by new_total_revenue, same definitions]
    """
    try:
        stay_from = date.fromisoformat(future_stay_from)
    except (TypeError, ValueError):
        raise ToolInputError(f"future_stay_from must be YYYY-MM-DD, got {future_stay_from!r}") from None
    start, end = pickup_window(booking_window_days, now)
    params = {"start": start, "end": end, "stay_from": stay_from}
    where = ("create_datetime >= %(start)s and create_datetime <= %(end)s "
             "and stay_date >= %(stay_from)s")

    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"""
            select count(distinct reservation_id)      as new_reservations,
                   coalesce(sum(number_of_spaces), 0)  as new_room_nights,
                   sum(daily_total_revenue_before_tax) as new_total_revenue
            from public.vw_segment_stay_night where {where}""", params)
        t = cur.fetchone()
        cur.execute(f"""
            select market_code, market_name, effective_macro_group as macro_group,
                   count(distinct reservation_id)      as new_reservations,
                   sum(number_of_spaces)               as new_room_nights,
                   sum(daily_total_revenue_before_tax) as new_total_revenue
            from public.vw_segment_stay_night where {where}
            group by 1, 2, 3 order by new_total_revenue desc limit 5""", params)
        segs = cur.fetchall()

    return {
        "booking_window_days": booking_window_days,
        "future_stay_from": future_stay_from,
        "window_start_utc": start.isoformat(),
        "window_end_utc": end.isoformat(),
        "new_reservations": t["new_reservations"],
        "new_room_nights": int(t["new_room_nights"]),
        "new_total_revenue": num(t["new_total_revenue"]),
        "by_segment": [
            {"market_code": s["market_code"], "market_name": s["market_name"],
             "macro_group": s["macro_group"], "new_reservations": s["new_reservations"],
             "new_room_nights": int(s["new_room_nights"]),
             "new_total_revenue": num(s["new_total_revenue"])}
            for s in segs
        ],
        "grain": "window on create_datetime (booking date); counts on stay_date >= future_stay_from; "
                 "Posted, not cancelled",
    }


def get_as_of_otb(stay_month: str, as_of_utc: str) -> dict:
    """Point-in-time on-the-books: the stay month as it looked at the instant as_of_utc.

    Rebuilds the past book from vw_stay_night_all. A stay row counts when:
      - create_datetime <= as_of_utc                    (it had been booked by then)
      - and it was not yet cancelled at that instant:
        reservation_status <> 'Cancelled' OR cancellation_datetime > as_of_utc
      - and financial_status = 'Posted'                 (provisional excluded)
    So a booking cancelled LAST WEEK still counts in a snapshot from last month.

    Expensive and easy to confuse with today's OTB, so the agent must get human
    approval before calling it.

    Returns the same fields as get_otb_summary (row_count [stay rows],
    reservation_count [distinct reservations], room_nights, room_revenue,
    total_revenue, adr) plus as_of_utc.
    """
    start, end = month_bounds(stay_month)
    try:
        as_of = datetime.fromisoformat(as_of_utc.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ToolInputError(f"as_of_utc must be an ISO timestamp, got {as_of_utc!r}") from None
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)  # documented: treated as UTC

    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            select count(*)                            as row_count,
                   count(distinct reservation_id)      as reservation_count,
                   coalesce(sum(number_of_spaces), 0)  as room_nights,
                   sum(daily_room_revenue_before_tax)  as room_revenue,
                   sum(daily_total_revenue_before_tax) as total_revenue
            from public.vw_stay_night_all
            where stay_date >= %(start)s and stay_date < %(end)s
              and create_datetime <= %(as_of)s
              and (not is_cancelled or cancellation_datetime > %(as_of)s)
              and financial_status = 'Posted'
            """,
            {"start": start, "end": end, "as_of": as_of},
        )
        t = cur.fetchone()

    room_nights = int(t["room_nights"])
    return {
        "stay_month": stay_month,
        "as_of_utc": as_of.astimezone(timezone.utc).isoformat(),
        "row_count": t["row_count"],
        "reservation_count": t["reservation_count"],
        "room_nights": room_nights,
        "room_revenue": num(t["room_revenue"]),
        "total_revenue": num(t["total_revenue"]),
        "adr": round(num(t["room_revenue"]) / room_nights, 2) if room_nights else None,
        "universe": "Posted; booked by as_of_utc and not yet cancelled at as_of_utc",
        "grain": "row_count = stay-date rows; reservation_count = distinct reservations; "
                 "room_nights = rooms x nights",
    }


def get_block_vs_transient_mix(stay_month: str) -> dict:
    """Group (block) vs transient mix for one stay month, from vw_stay_night_base.

    Block = rows with is_block = true (group / conference / event blocks); everything
    else is transient. The split uses the is_block flag, not market codes.

    Returns (grain in brackets):
      block_room_nights, transient_room_nights          [sum of number_of_spaces]
      block_total_revenue, transient_total_revenue      [sum daily_total_revenue_before_tax]
      block_share_of_room_nights, block_share_of_revenue [0-1 of the month total]
      top_companies             [top 3 by total revenue, company_name NULL -> 'Transient' (brief's definition)]
      top3_company_revenue_share [0-1: revenue of those 3 / month total revenue]
      top_named_companies       [top 3 real company names only, NULL excluded]
      top3_named_company_revenue_share [0-1 of month total: concentration in real accounts]
    """
    start, end = month_bounds(stay_month)
    params = {"start": start, "end": end}
    month = "stay_date >= %(start)s and stay_date < %(end)s"
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"""
            select coalesce(sum(number_of_spaces) filter (where is_block), 0)       as block_rn,
                   coalesce(sum(number_of_spaces) filter (where not is_block), 0)   as transient_rn,
                   coalesce(sum(daily_total_revenue_before_tax) filter (where is_block), 0)     as block_rev,
                   coalesce(sum(daily_total_revenue_before_tax) filter (where not is_block), 0) as transient_rev
            from public.vw_stay_night_base where {month}""", params)
        t = cur.fetchone()
        company_sql = f"""
            select coalesce(company_name, 'Transient') as company_name,
                   count(distinct reservation_id)      as reservation_count,
                   sum(number_of_spaces)               as room_nights,
                   sum(daily_total_revenue_before_tax) as total_revenue
            from public.vw_stay_night_base where {month} {{extra}}
            group by 1 order by total_revenue desc, company_name limit 3"""
        cur.execute(company_sql.format(extra=""), params)
        top = cur.fetchall()
        cur.execute(company_sql.format(extra="and company_name is not null"), params)
        named = cur.fetchall()

    block_rn, transient_rn = int(t["block_rn"]), int(t["transient_rn"])
    block_rev, transient_rev = num(t["block_rev"]), num(t["transient_rev"])
    total_rn, total_rev = block_rn + transient_rn, block_rev + transient_rev

    def companies(rows):
        return [{"company_name": r["company_name"], "reservation_count": r["reservation_count"],
                 "room_nights": int(r["room_nights"]), "total_revenue": num(r["total_revenue"])}
                for r in rows]

    def share(rows):
        return sum(num(r["total_revenue"]) for r in rows) / total_rev if total_rev else 0.0

    return {
        "stay_month": stay_month,
        "block_room_nights": block_rn,
        "transient_room_nights": transient_rn,
        "block_total_revenue": block_rev,
        "transient_total_revenue": transient_rev,
        "block_share_of_room_nights": block_rn / total_rn if total_rn else 0.0,
        "block_share_of_revenue": block_rev / total_rev if total_rev else 0.0,
        "top_companies": companies(top),
        "top3_company_revenue_share": share(top),
        "top_named_companies": companies(named),
        "top3_named_company_revenue_share": share(named),
        "universe": "Posted, not cancelled",
        "grain": "room_nights = rooms x nights; revenue = total revenue before tax",
    }
