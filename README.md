# Grand Harbour Hotel: Revenue Manager Agent (solution)

Brief: https://github.com/otel-ai/otel-build-challenge (cloned next to this folder, not forked).

## Phase 1: ETL

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && playwright install chromium
docker compose up -d        # local Postgres; or set DATABASE_URL to a hosted DB (UTF8)
python -m etl.run_etl       # scrape -> transform -> load -> reconcile with /verify -> proofs
python -m pytest -q         # ETL tests
```

`python -m etl.run_etl --snapshot etl/raw/<date>.json` reloads a saved scrape.

| File | Role |
|---|---|
| `etl/extract.py` | Playwright: /verify JSON, 5 reference tabs, every list page (Next until "Page N of N"), every detail page |
| `etl/transform.py` | Typed records at reservation x stay_date grain; refuses to load unless sha256 = /verify |
| `etl/load.py` | One transaction, truncate-and-reload, COPY, append load_manifest |
| `etl/run_etl.py` | Orchestrates, reconciles 18 numbers with /verify from the DB, writes proofs |
| `db/schema.sql` | Unchanged from the brief |
| `db/migrations.sql` | Drops the rate_plan_code FK (16 codes used, 8 published) |
| `scripts/compute_load_fingerprint.py` | Brief's script, writes etl/LOAD_PROOF.json |

Step-by-step notes: [docs/PHASE1_WALKTHROUGH.md](docs/PHASE1_WALKTHROUGH.md).
