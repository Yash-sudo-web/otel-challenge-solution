# Phase 1 walkthrough (ETL: scrape -> load)

## Step 0: setup
- `otel-build-challenge/` = the brief (read-only, cloned from GitHub).
- `otel-solution/` = our own repo (new git repo, NOT a fork).
- Copied `schema.sql` -> `db/schema.sql` and `docker-compose.yml` (seed.sql line removed).
- Python deps: `playwright`, `psycopg[binary]`, `pytest`.

## Step 1: what the data site looks like (explored 2026-11-28)

| Page | What's there | How it renders |
|---|---|---|
| `/reservations` | 254 reservations, header "254 reservations · book as of <date>", 100 rows per page, "Page 1 of 3", "← Prev" / "Next →" buttons | Client-rendered; the URL does NOT change when you click Next, so you must click, not use `?page=` |
| `/reservations/<id>` | All reservation fields + a "STAY ROWS · ONE ROW PER NIGHT (n)" table | Detail-only fields: create_datetime, cancellation_datetime, guest_country, is_block, is_walk_in, source_name, rate_plan_code, commercial_rate_code, company_name, travel_agent_name, and per night: stay_date, property_date, financial_status, both revenue columns |
| `/reference` | 5 tabs (role="tab" buttons): Room types (3), Markets (10), Channels (4), Rate plans (8), Macro history (11) | Must click each tab |
| `/verify` | Target numbers + a "Raw JSON" toggle with the full JSON (anchor_date, dataset_revision, total_reservations, total_stay_rows, sha256, posted OTB, STLY...) | Use the JSON, it's exact |
| `/changelog` | Footer link only. PROM reclassified Retail -> Leisure Group from 2025-06-01; "Commercial rate code" label = `rate_plan_code`; detail pages show financial_status + property_date | Read once |

Things to remember:
- Missing values show as `—` (em dash) -> NULL.
- Data regenerates daily ("anchor date"). Scrape and verify on the same day.
- 154 current reservations + 100 "same time last year" reservations.
- `ZEPHYR-CORP-25` exists in the rate plans tab (the canary planned in the repo history).
- Today's targets (2026-11-28): 254 reservations, 536 stay rows, 12 cancelled, 5 provisional rows, 3 property_date mismatches.

## Step 2: extract (`etl/extract.py`)
/verify first (and again at the end, to catch an anchor roll-over) -> 5 reference tabs -> list pages
(click Next, wait for "Page N+1 of" and a stable row count; stop at N == M with Next disabled;
assert no duplicate ids and count == header) -> every detail page, 6 in parallel with retries.
Bugs caught by the checks: half-rendered page read (155 ids instead of 254); CSS-uppercased heading.

## Step 3: transform (`etl/transform.py`)
One row per night from the stay-rows table; reservation fields copied to each night. "—" -> NULL,
strict bools/dates/UTC timestamps, Decimal money. Per reservation: stay dates in [arrival, departure),
exactly `nights` rows. sha256 of sorted `reservation_id|stay_date|financial_status` must equal /verify.

## Step 4: load (`etl/load.py`, `db/migrations.sql`)
One transaction: schema + migration, truncate lookups + facts (restart identity), COPY, append
load_manifest. Truncate-reload because the site regenerates the whole book daily. Dropped the
rate_plan_code FK: 16 codes used vs 8 published, and /verify expects 8 lookup rows.

## Step 5: verify + proofs (`etl/run_etl.py`)
Recomputes 18 /verify values from the DB. Posted OTB on /verify = not cancelled, Posted,
stay_date >= anchor (287 rows today); the brief's LOAD_PROOF script counts all posted rows (503).
STLY = stays from (anchor - 1y - 30d) to (anchor - 1y + 180d). DB must be UTF8.

## Step 6: tests (`tests/test_etl.py`)
14 tests: lookup counts, grain uniqueness, manifest/verify/LOAD_PROOF reconciliation, one row per
night, last-page reservation present, transform hash, missing-night rejection, NULL/UTC parsing.

## How the website fits into Postgres

```mermaid
flowchart LR
  subgraph Site["Data site"]
    REF["/reference<br/>5 tabs"]
    LIST["/reservations<br/>3 pages x 100<br/>(ids only)"]
    DET["/reservations/&lt;id&gt;<br/>field list + stay-rows table"]
    VER["/verify<br/>Raw JSON"]
  end
  subgraph DB["Postgres"]
    LK["5 lookup tables<br/>room_type 3 · market 10 · channel 4<br/>rate_plan 8 · macro_history 11"]
    FACT["reservations_hackathon<br/>1 row per reservation x night<br/>254 reservations -> 536 rows"]
    MAN["load_manifest<br/>1 row per ETL run"]
  end
  REF --> LK
  LIST -->|254 ids| DET
  DET -->|fields copied to every night| FACT
  DET -->|1 stay row = 1 fact row| FACT
  VER -->|dataset_revision, sha256| MAN
  VER -.->|targets for reconciliation| FACT
```

```mermaid
erDiagram
  reservations_hackathon }o--|| room_type_lookup : space_type
  reservations_hackathon }o--|| market_code_lookup : market_code
  reservations_hackathon }o--|| channel_code_lookup : channel_code
  reservations_hackathon }o..o| rate_plan_lookup : "rate_plan_code (FK dropped, 16 codes vs 8)"
  market_macro_group_history }o--|| market_code_lookup : market_code
  reservations_hackathon {
    bigint reservation_stay_id PK "generated 1..536"
    text reservation_id "R0001 (repeats per night)"
    date stay_date "the night"
    date property_date
    text financial_status "Posted/Provisional"
    int number_of_spaces "rooms"
    numeric daily_room_revenue_before_tax
    numeric daily_total_revenue_before_tax
  }
  load_manifest {
    bigint load_id PK
    text dataset_revision
    text row_hash
  }
```

Example: R0001 = 9 rooms x 3 nights -> 3 fact rows (number_of_spaces = 9 each) = 1 reservation, 27 room nights.

## What /verify does and does not prove
- sha256 of sorted `reservation_id|stay_date|financial_status`: every (reservation, night) exists exactly once with the right status.
- Counts + posted/OTB/STLY sums: reservation status, number_of_spaces and both revenue columns add up.
- Per-market posted room nights: market_code is right on future rows.
- NOT covered: text fields like company_name, source_name, guest_country, travel_agent_name (the transform's strict parsing is the guard there).
- `adr_by_room_type` on /verify uses a definition we could not reproduce exactly (TB and EX match "average adr_room of current, non-cancelled reservations"; KS is off by 0.05), so it is not part of the automated check.
