"""Per-request context for the system prompt: today's date and what the book covers.

Without this the model has no idea what "today" is, so it can call a past month
"bookable now" or guess the year for "July". The coverage line comes from the
database (cached for 10 minutes) so it stays true after a reload.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from langchain.agents.middleware import ModelRequest, wrap_model_call
from langchain_core.messages import SystemMessage

from tools.db import connect

_CACHE: dict = {"at": 0.0, "text": None}
_TTL_SECONDS = 600

COVERAGE_SQL = """
select to_char(stay_date, 'YYYY-MM') as month, count(*) as stay_rows
from reservations_hackathon
where financial_status = 'Posted' and cancellation_datetime is null
group by 1 order by 1
"""
LOAD_SQL = "select scraped_at, dataset_revision from load_manifest order by load_id desc limit 1"


def data_coverage() -> str:
    if _CACHE["text"] and time.time() - _CACHE["at"] < _TTL_SECONDS:
        return _CACHE["text"]
    try:
        with connect() as conn:
            months = conn.execute(COVERAGE_SQL).fetchall()
            load = conn.execute(LOAD_SQL).fetchone()
        listed = ", ".join(f"{m['month']} ({m['stay_rows']})" for m in months)
        text = (f"Data loaded from the {load['scraped_at']:%d %B %Y} scrape (dataset revision "
                f"{load['dataset_revision']}). Stay months with on-the-books business "
                f"(Posted, not cancelled stay rows): {listed}.")
    except Exception:  # the prompt must still build if the DB blips
        text = "Data coverage unavailable right now; check with get_otb_summary."
    _CACHE.update(at=time.time(), text=text)
    return text


def context_block(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return (
        "\n\nToday and the data\n"
        f"- Today is {now:%A %d %B %Y} (UTC). Stay dates before today are history, not "
        "business still to sell.\n"
        f"- {data_coverage()}\n"
        "- If the GM names a month without a year, use the next one that is today or later; "
        "if it has little or no business, say so and name the nearest months that do."
    )


@wrap_model_call
def DateContextMiddleware(request: ModelRequest, handler):
    """Append today's date and data coverage to whatever system prompt is already built
    (Deep Agents adds its skill list and tool notes before this runs, so we append,
    never replace)."""
    current = request.system_message.content if request.system_message else ""
    if isinstance(current, list):  # content blocks
        current = "".join(b.get("text", "") for b in current if isinstance(b, dict))
    return handler(request.override(system_message=SystemMessage(current + context_block())))
