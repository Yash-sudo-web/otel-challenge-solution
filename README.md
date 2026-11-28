# Grand Harbour Hotel: Revenue Manager Agent (solution)

Brief: https://github.com/otel-ai/otel-build-challenge (cloned next to this folder, not forked).

## Phase 1: ETL

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && playwright install chromium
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

## Phase 2: tool layer

| File | Role |
|---|---|
| `db/views.sql` | `vw_stay_night_base` (Posted, not cancelled), `vw_segment_stay_night` (+ effective macro group), `vw_stay_night_all` (all rows + is_cancelled / is_provisional) |
| `tools/rm_tools.py` | `get_otb_summary`, `get_segment_mix`, `get_pickup_delta`, `get_as_of_otb`, `get_block_vs_transient_mix` (views only, typed args, grain in every docstring) |
| `tools/METRIC_DEFINITIONS.md` | Rows vs reservations vs room nights, OTB filters, pickup window, effective macro group |
| `tests/test_tools.py` | 15 tests covering the brief's tool scenarios 1-6 and 8-12, plus the include_provisional opt-in |

## Phase 3: skills and agent

| File | Role |
|---|---|
| `skills/` | `CHALLENGE_SKILL.md` (pack otel-rm-v2) + 8 skills, 6 with numeric thresholds and actions |
| `agent/tools.py` | The 5 tools as LangChain tools (exact names, typed args, readable input errors) |
| `agent/prompts.py` | Revenue-manager persona, data rules, memory rules, answer shape; mix-analyst prompt |
| `agent/graph.py` | `create_deep_agent`: skills (read-only FS backend), mix-analyst subagent, write_todos, checkpointer + `/memories/` store, HITL on `get_as_of_otb` |
| `tests/test_skills.py`, `tests/test_agent.py` | 22 + 10 tests, scripted fake model, no API calls |
| `ARCHITECTURE.md` | One-page design, skill -> tool matrix |

`tests/test_agent.py` also checks that today's date and the data coverage are added to the prompt (11 agent tests).

## Phase 4: web app and deploy

| File | Role |
|---|---|
| `server/app.py` | FastAPI: `/` chat page, `POST /api/chat` and `POST /api/resume` (Server-Sent Events), `GET /health`; HTTP basic auth on everything but `/health` |
| `server/events.py` | Turns the LangGraph stream into UI events and labels every call: tool, skill (read of `/skills/<name>/SKILL.md`), subagent (`task`), plan (`write_todos`), memory |
| `server/health.py` | Live fingerprint using the brief's `compute_load_fingerprint.py` functions, plus `matches_load_proof` against `etl/LOAD_PROOF.json` |
| `server/persistence.py` | Postgres checkpointer (threads, approve/reject pauses) and Postgres store (`/memories/`) when `DATABASE_URL` is set |
| `server/static/index.html` | Plain chat page: streamed answer, live step list, Approve/Reject card |
| `agent/context.py` | Adds today's date and the stay months on the books to the system prompt on every model call |
| `api/index.py`, `vercel.json` | Vercel entry point and routing |
| `tests/test_server.py` | 9 tests: auth, health, SSE stream, approve/reject over HTTP, input validation |

Run locally:

```bash
cp .env.example .env    # fill in OPENROUTER_API_KEY
set -a; source .env; set +a
AUTH_DISABLED=1 uvicorn server.app:app --reload    # http://localhost:8000
python -m pytest -q                                # all tests, no LLM calls
```

The model goes through OpenRouter (`MODEL`, default `anthropic/claude-sonnet-5.5`). Deploy steps: [docs/DEPLOY.md](docs/DEPLOY.md).
