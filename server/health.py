"""GET /health: the live database's fingerprint, computed on every call.

Reuses the brief's own scripts/compute_load_fingerprint.py functions, so /health and
etl/LOAD_PROOF.json are produced by exactly the same SQL. `matches_load_proof` compares
the live values with the committed proof file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg

from scripts.compute_load_fingerprint import (fetch_aggregates, fetch_latest_manifest,
                                              fetch_pair_hash)
from tools.db import DEFAULT_DATABASE_URL

LOAD_PROOF = Path(__file__).resolve().parents[1] / "etl" / "LOAD_PROOF.json"


def live_fingerprint() -> dict:
    with psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
                         prepare_threshold=None) as conn:
        manifest = fetch_latest_manifest(conn)
        return {
            "db_fingerprint": fetch_pair_hash(conn),
            "dataset_revision": manifest["dataset_revision"],
            "row_hash": manifest["row_hash"],
            "financial_status_posted_only_rows": fetch_aggregates(conn)["posted_stay_rows"],
        }


def proof_values() -> dict | None:
    if not LOAD_PROOF.exists():
        return None
    proof = json.loads(LOAD_PROOF.read_text())
    return {
        "db_fingerprint": proof["reservation_stay_status_sha256"],
        "dataset_revision": proof["dataset_revision"],
        "row_hash": proof["load_manifest_row_hash"],
        "financial_status_posted_only_rows": proof["aggregates"]["posted_stay_rows"],
    }


def health() -> tuple[int, dict]:
    try:
        body = live_fingerprint()
    except Exception as exc:  # DB down: say so instead of a stack trace
        return 503, {"status": "db_unreachable", "error": type(exc).__name__}
    proof = proof_values()
    body["matches_load_proof"] = proof is not None and all(body[k] == v for k, v in proof.items())
    body["status"] = "ok"
    return 200, body
