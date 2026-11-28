"""Step 5: run the whole ETL and prove it.

  python -m etl.run_etl                         # scrape live site -> load -> verify -> proofs
  python -m etl.run_etl --snapshot etl/raw/2026-11-28.json   # reload a saved scrape

After loading it recomputes every /verify number FROM THE DATABASE (not from the
scrape) and fails if any differ. Only then does it write:
  etl/SCRAPE_MANIFEST.json  - proof the full reservation list was captured
  etl/LOAD_PROOF.json       - output of the brief's scripts/compute_load_fingerprint.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import psycopg

from etl.extract import extract
from etl.load import database_url, load
from etl.transform import reservation_ids_sha256, transform

ETL_DIR = Path(__file__).parent
ROOT = ETL_DIR.parent

# Each /verify key -> SQL that recomputes it from our database.
# %(anchor)s is the dataset's anchor date ("today" on the data site).
RECONCILE_SQL = {
    "total_reservations": "select count(distinct reservation_id) from reservations_hackathon",
    "total_stay_rows": "select count(*) from reservations_hackathon",
    "cancelled_reservations": "select count(distinct reservation_id) from reservations_hackathon where reservation_status = 'Cancelled'",
    "rate_plan_lookup_rows": "select count(*) from rate_plan_lookup",
    "market_macro_group_history_rows": "select count(*) from market_macro_group_history",
    "provisional_row_count": "select count(*) from reservations_hackathon where financial_status = 'Provisional'",
    "property_date_mismatch_count": "select count(*) from reservations_hackathon where property_date <> stay_date",
    # Posted OTB on /verify = not cancelled, Posted, future stays (stay_date >= anchor)
    "posted_stay_rows": "select count(*) from reservations_hackathon where reservation_status <> 'Cancelled' and financial_status = 'Posted' and stay_date >= %(anchor)s",
    "posted_otb_room_nights": "select sum(number_of_spaces) from reservations_hackathon where reservation_status <> 'Cancelled' and financial_status = 'Posted' and stay_date >= %(anchor)s",
    "posted_room_revenue_before_tax": "select sum(daily_room_revenue_before_tax) from reservations_hackathon where reservation_status <> 'Cancelled' and financial_status = 'Posted' and stay_date >= %(anchor)s",
    "posted_total_revenue_before_tax": "select sum(daily_total_revenue_before_tax) from reservations_hackathon where reservation_status <> 'Cancelled' and financial_status = 'Posted' and stay_date >= %(anchor)s",
    # OTB including provisional (still excluding cancelled)
    "otb_room_nights": "select sum(number_of_spaces) from reservations_hackathon where reservation_status <> 'Cancelled' and stay_date >= %(anchor)s",
    "otb_room_revenue_before_tax": "select sum(daily_room_revenue_before_tax) from reservations_hackathon where reservation_status <> 'Cancelled' and stay_date >= %(anchor)s",
    "otb_total_revenue_before_tax": "select sum(daily_total_revenue_before_tax) from reservations_hackathon where reservation_status <> 'Cancelled' and stay_date >= %(anchor)s",
    # Same time last year: the site's last-year block covers stays from about a month
    # before (anchor - 1 year) to a few months after it.
    "stly_room_nights": "select sum(number_of_spaces) from reservations_hackathon where reservation_status <> 'Cancelled' and stay_date >= %(anchor)s::date - interval '1 year' - interval '30 days' and stay_date < %(anchor)s::date - interval '1 year' + interval '180 days'",
    "stly_total_revenue_before_tax": "select sum(daily_total_revenue_before_tax) from reservations_hackathon where reservation_status <> 'Cancelled' and stay_date >= %(anchor)s::date - interval '1 year' - interval '30 days' and stay_date < %(anchor)s::date - interval '1 year' + interval '180 days'",
}


def reconcile(verify: dict, url: str) -> dict:
    results = {}
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        for key, sql in RECONCILE_SQL.items():
            cur.execute(sql, {"anchor": verify["anchor_date"]})
            ours = cur.fetchone()[0]
            ours = float(ours) if ours is not None and not isinstance(ours, int) else ours
            results[key] = {"db": ours, "verify": verify[key], "ok": ours == verify[key]}
        cur.execute("select dataset_revision, row_hash from load_manifest order by load_id desc limit 1")
        revision, row_hash = cur.fetchone()
        # Per-market posted OTB room nights: checks market_code on every future row,
        # which the sha256 (id|stay_date|financial_status) does not cover.
        cur.execute(
            "select market_code, sum(number_of_spaces) from reservations_hackathon "
            "where reservation_status <> 'Cancelled' and financial_status = 'Posted' "
            "and stay_date >= %(anchor)s group by 1", {"anchor": verify["anchor_date"]})
        by_market = dict(cur.fetchall())
    expected_markets = verify.get("otb_room_nights_by_market", {})
    results["otb_room_nights_by_market"] = {"db": by_market, "verify": expected_markets,
                                            "ok": by_market == expected_markets}
    results["dataset_revision"] = {"db": revision, "verify": verify["dataset_revision"],
                                   "ok": revision == verify["dataset_revision"]}
    results["reservation_stay_status_sha256"] = {
        "db": row_hash, "verify": verify["reservation_stay_status_sha256"],
        "ok": row_hash == verify["reservation_stay_status_sha256"]}
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", help="reload a saved raw snapshot instead of scraping")
    args = ap.parse_args()
    url = database_url()

    snap_path = Path(args.snapshot) if args.snapshot else asyncio.run(extract())
    snapshot = json.loads(snap_path.read_text())
    t = transform(snapshot)          # raises if the sha256 doesn't match /verify
    load_id = load(t, url)
    print(f"loaded {len(t.facts)} stay rows, {len(t.reservation_ids)} reservations (load_id={load_id})")

    results = reconcile(snapshot["verify"], url)
    width = max(map(len, results))
    for key, r in results.items():
        print(f"{'OK  ' if r['ok'] else 'FAIL'} {key:<{width}} db={r['db']} verify={r['verify']}")
    if not all(r["ok"] for r in results.values()):
        print("Reconciliation failed: not writing proofs.")
        return 1

    manifest = {
        "anchor_date": t.anchor_date,
        "pages_scraped": snapshot["list"]["pages_scraped"],
        "reservation_ids_count": len(t.reservation_ids),
        "reservation_ids_sha256": reservation_ids_sha256(t.reservation_ids),
        "dataset_revision": t.dataset_revision,
        "scraped_at": t.scraped_at,
        "source_url": t.source_url,
        "notes": "Generated by python -m etl.run_etl after a full reconciliation with /verify.",
    }
    (ETL_DIR / "SCRAPE_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")

    subprocess.run(
        [sys.executable, "scripts/compute_load_fingerprint.py", "--database-url", url,
         "--manifest", "etl/SCRAPE_MANIFEST.json", "--output", "etl/LOAD_PROOF.json"],
        cwd=ROOT, check=True,
    )
    proof = json.loads((ETL_DIR / "LOAD_PROOF.json").read_text())
    assert proof["reservation_stay_status_sha256"] == snapshot["verify"]["reservation_stay_status_sha256"]
    assert proof["scrape_manifest_check"]["manifest_valid"], proof["scrape_manifest_check"]
    print("SCRAPE_MANIFEST.json and LOAD_PROOF.json written and cross-checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
