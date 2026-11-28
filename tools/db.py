"""Shared DB helpers for the tool layer. Tools never accept SQL from the model."""

from __future__ import annotations

import os
import re
from datetime import date
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

DEFAULT_DATABASE_URL = "postgresql://hackathon:hackathon@localhost:5432/hotel_hackathon"
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ToolInputError(ValueError):
    """Bad argument from the model. Returned to it as an error message, not raised to the user."""


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL), row_factory=dict_row)


def month_bounds(stay_month: str) -> tuple[date, date]:
    """'2026-12' -> (2026-12-01, 2027-01-01): a half-open range on stay_date."""
    if not isinstance(stay_month, str) or not _MONTH.match(stay_month):
        raise ToolInputError(f"stay_month must be YYYY-MM, got {stay_month!r}")
    y, m = map(int, stay_month.split("-"))
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return start, end


def num(v) -> float:
    """Decimal/None -> float rounded to cents, for JSON-friendly tool output."""
    if v is None:
        return 0.0
    return round(float(v), 2) if isinstance(v, Decimal) else v
