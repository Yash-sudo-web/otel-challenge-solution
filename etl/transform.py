"""Step 3: Transform. Raw snapshot -> clean, typed records shaped like db/schema.sql.

Grain rule: one fact row per (reservation_id, stay_date), built from the detail
page's stay-rows table. Reservation-level fields (arrival, market, company...)
are copied onto every night of that reservation.

Parsing is strict: anything unexpected raises instead of being silently guessed.
  "—" (em dash) -> NULL
  "true"/"false" -> bool
  dates, UTC timestamps, numerics are parsed explicitly.

Before anything is loaded, the sha256 of sorted "reservation_id|stay_date|financial_status"
lines must equal reservation_stay_status_sha256 on /verify.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

NULL = "—"


class TransformError(ValueError):
    pass


# ---------- small strict parsers ----------

def nullable(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return None if v in (NULL, "") else v


def parse_bool(v: str) -> bool:
    if v == "true":
        return True
    if v == "false":
        return False
    raise TransformError(f"not a boolean: {v!r}")


def parse_date(v: str) -> date:
    return date.fromisoformat(v)


def parse_ts(v: str | None) -> datetime | None:
    v = nullable(v)
    if v is None:
        return None
    ts = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        raise TransformError(f"timestamp without timezone: {v!r}")
    return ts


def parse_money(v: str) -> Decimal:
    return Decimal(v.replace(",", ""))


# ---------- lookups ----------

def transform_reference(ref: dict[str, list[dict]]) -> dict[str, list[dict]]:
    return {
        "room_type_lookup": [
            {"space_type": r["space_type"], "room_class": r["room_class"],
             "display_name": r["display_name"], "number_of_rooms": int(r["number_of_rooms"])}
            for r in ref["Room types"]
        ],
        "market_code_lookup": [
            {"market_code": r["market_code"], "market_name": r["market_name"],
             "macro_group": r["macro_group"], "description": nullable(r.get("description"))}
            for r in ref["Markets"]
        ],
        "channel_code_lookup": [
            {"channel_code": r["channel_code"], "channel_name": r["channel_name"],
             "channel_group": r["channel_group"]}
            for r in ref["Channels"]
        ],
        "rate_plan_lookup": [
            {"rate_plan_code": r["rate_plan_code"], "plan_family": r["plan_family"],
             "is_commissionable": parse_bool(r["is_commissionable"])}
            for r in ref["Rate plans"]
        ],
        "market_macro_group_history": [
            {"market_code": r["market_code"], "valid_from": parse_date(r["valid_from"]),
             "valid_to": parse_date(r["valid_to"]) if nullable(r["valid_to"]) else None,
             "macro_group": r["macro_group"]}
            for r in ref["Macro history"]
        ],
    }


# ---------- fact table ----------

FACT_COLUMNS = [
    "reservation_id", "arrival_date", "departure_date", "stay_date", "property_date",
    "reservation_status", "financial_status", "create_datetime", "cancellation_datetime",
    "guest_country", "is_block", "is_walk_in", "number_of_spaces", "space_type",
    "market_code", "channel_code", "source_name", "rate_plan_code",
    "daily_room_revenue_before_tax", "daily_total_revenue_before_tax",
    "nights", "adr_room", "lead_time", "company_name", "travel_agent_name",
]


def transform_reservation(detail: dict) -> list[dict]:
    rid = detail["reservation_id"]
    f = detail["fields"]
    arrival, departure = parse_date(f["arrival_date"]), parse_date(f["departure_date"])
    nights = int(f["nights"])

    # The site shows the rate plan under two labels; they must agree.
    if f.get("commercial_rate_code") not in (None, f["rate_plan_code"]):
        raise TransformError(f"{rid}: rate_plan_code != commercial_rate_code")

    base = {
        "reservation_id": rid,
        "arrival_date": arrival,
        "departure_date": departure,
        "reservation_status": f["reservation_status"],
        "create_datetime": parse_ts(f["create_datetime"]),
        "cancellation_datetime": parse_ts(f["cancellation_datetime"]),
        "guest_country": nullable(f["guest_country"]),
        "is_block": parse_bool(f["is_block"]),
        "is_walk_in": parse_bool(f["is_walk_in"]),
        "number_of_spaces": int(f["number_of_spaces"]),
        "space_type": f["space_type"],
        "market_code": f["market_code"],
        "channel_code": f["channel_code"],
        "source_name": f["source_name"],
        "rate_plan_code": f["rate_plan_code"],
        "nights": nights,
        "adr_room": parse_money(f["adr_room"]),
        "lead_time": int(f["lead_time"]),
        "company_name": nullable(f["company_name"]),
        "travel_agent_name": nullable(f["travel_agent_name"]),
    }

    rows = []
    for s in detail["stay_rows"]:
        stay = parse_date(s["stay_date"])
        if not (arrival <= stay < departure):  # departure night is not stayed
            raise TransformError(f"{rid}: stay_date {stay} outside [{arrival}, {departure})")
        if s["financial_status"] not in ("Posted", "Provisional"):
            raise TransformError(f"{rid}: bad financial_status {s['financial_status']!r}")
        rows.append({
            **base,
            "stay_date": stay,
            "property_date": parse_date(s["property_date"]),
            "financial_status": s["financial_status"],
            "daily_room_revenue_before_tax": parse_money(s["daily_room_revenue_before_tax"]),
            "daily_total_revenue_before_tax": parse_money(s["daily_total_revenue_before_tax"]),
        })

    # Grain checks: one row per night, no repeated nights.
    if len(rows) != nights:
        raise TransformError(f"{rid}: {len(rows)} stay rows but nights={nights}")
    expected_nights = {arrival + timedelta(days=i) for i in range(nights)}
    if {r["stay_date"] for r in rows} != expected_nights:
        raise TransformError(f"{rid}: stay dates do not cover arrival..departure")
    return rows


def stay_status_sha256(facts: list[dict]) -> str:
    """Same recipe as the brief's compute_load_fingerprint.py and /verify."""
    lines = sorted(f"{r['reservation_id']}|{r['stay_date'].isoformat()}|{r['financial_status']}"
                   for r in facts)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def reservation_ids_sha256(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


@dataclass
class Transformed:
    anchor_date: str
    dataset_revision: str
    scraped_at: str
    source_url: str
    lookups: dict[str, list[dict]]
    facts: list[dict]
    row_hash: str
    reservation_ids: list[str] = field(default_factory=list)


def transform(snapshot: dict) -> Transformed:
    facts = [row for d in snapshot["details"] for row in transform_reservation(d)]

    keys = [(r["reservation_id"], r["stay_date"]) for r in facts]
    if len(keys) != len(set(keys)):
        raise TransformError("duplicate (reservation_id, stay_date) pairs")

    verify = snapshot["verify"]
    row_hash = stay_status_sha256(facts)
    if row_hash != verify["reservation_stay_status_sha256"]:
        raise TransformError("stay/status sha256 does not match /verify; refusing to load")

    ids = sorted({r["reservation_id"] for r in facts})
    return Transformed(
        anchor_date=snapshot["anchor_date"],
        dataset_revision=verify["dataset_revision"],
        scraped_at=snapshot["scraped_at"],
        source_url=snapshot["source_url"],
        lookups=transform_reference(snapshot["reference"]),
        facts=facts,
        row_hash=row_hash,
        reservation_ids=ids,
    )
