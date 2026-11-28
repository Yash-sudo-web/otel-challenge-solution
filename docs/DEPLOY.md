# Deploying to Vercel

Three pieces have to be up: the database (Neon Postgres), the agent backend and the chat
page. The backend and the page are one FastAPI app that Vercel runs as a Python function
(`api/index.py`). Vercel functions don't sleep, and Neon wakes in about a second.

## 1. Load the database

From a machine that can reach Neon on port 5432:

```bash
DATABASE_URL='<Neon connection string>' python -m etl.run_etl
```

This is the real ETL (scrape, transform, load, reconcile) and it rewrites
`etl/SCRAPE_MANIFEST.json` and `etl/LOAD_PROOF.json`. Commit both, so `/health` reports
`"matches_load_proof": true`.

## 2. Create the Vercel project

1. vercel.com, then **Add New → Project**, then import `otel-challenge-solution` from GitHub.
2. Framework preset: **Other**. Leave build and output settings empty.
3. **Environment Variables** (Production):

| Name | Value |
|---|---|
| `DATABASE_URL` | Neon connection string (the pooled one is fine) |
| `OPENROUTER_API_KEY` | OpenRouter key |
| `MODEL` | `anthropic/claude-sonnet-5.5` |
| `BASIC_AUTH_USERNAME` | login name |
| `BASIC_AUTH_PASSWORD` | login password |

4. **Deploy**.

If `BASIC_AUTH_USERNAME` / `BASIC_AUTH_PASSWORD` are missing, every page answers 401
(fails closed).

## 3. Check it

```bash
curl https://<app>.vercel.app/health     # no login needed
```

It should show the same `db_fingerprint`, `dataset_revision`, `row_hash` and
`financial_status_posted_only_rows` as `etl/LOAD_PROOF.json`, and
`"matches_load_proof": true`.

Then open `https://<app>.vercel.app/`, log in, and ask a question. The steps list shows
each tool, skill, subagent and plan as it runs. "How did January 2027 look on 15 October
2026?" shows the approval card.

On the first request the app creates its own checkpoint and store tables in the same
database. They are separate from the challenge tables and don't change the fingerprint.

## Limits

- A request can run for at most 300 s (`maxDuration` in `vercel.json`). Typical answers
  take 10 to 40 s.
- Credentials go only through the private submission intake, never in the repo.
