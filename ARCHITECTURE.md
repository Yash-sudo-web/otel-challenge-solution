# Architecture

## 1. ETL boundary
- **Extract** (`etl/extract.py`): Playwright reads `/verify` (before and after, to catch an anchor roll-over), clicks the 5 `/reference` tabs, walks the client-rendered list (100/page) with the Next button until "Page N of M" says N = M (Next disabled), asserts no duplicate ids and count = header, then opens every `/reservations/<id>` page (6 in parallel) and checks stay rows = `nights`. Raw snapshot: `etl/raw/<anchor>.json`.
- **Transform** (`etl/transform.py`): one record per detail-page stay row (reservation x stay_date); strict parsing ("—" = NULL, UTC timestamps, Decimal money); stay_date within [arrival, departure). The sha256 of `reservation_id|stay_date|financial_status` must equal `/verify` or nothing is loaded.
- **Load** (`etl/load.py`): one transaction: schema, migration, views, truncate + reload (identity reset), COPY, append `load_manifest`. Re-running yields the same database.
- **Verify** (`etl/run_etl.py`): recomputes 18 `/verify` values from the DB (counts, posted OTB with stay_date >= anchor, OTB incl. provisional, STLY, per-market room nights, revision, sha256), then writes `SCRAPE_MANIFEST.json` and `LOAD_PROOF.json` (brief's script). Anchor date is recorded in both.
- **Rate-plan FK**: reservations use 16 rate plan codes, the site publishes 8. `db/migrations.sql` drops that FK rather than inventing lookup rows (which would break the 8-row reconciliation).

## 2. Database and views
Postgres (UTF8; hosted Neon for deploy). `db/views.sql` sits between tools and raw tables: `vw_stay_night_base` (Posted, not cancelled), `vw_segment_stay_night` (base + `effective_macro_group` from `market_macro_group_history` on stay_date), `vw_stay_night_all` (all rows + `is_cancelled` / `is_provisional`, only for opt-in cancelled and point-in-time queries).

## 3. Tool layer (`tools/rm_tools.py`, wrapped in `agent/tools.py`)
| Tool | View | Notes |
|---|---|---|
| get_otb_summary | base; all (exclude_cancelled=False, still Posted only) | + ADR, by_room_type |
| get_segment_mix | vw_segment_stay_night | one denominator (returned), shares sum to 1 |
| get_pickup_delta | vw_segment_stay_night | window on create_datetime from 00:00 Europe/London, net of cancellations |
| get_as_of_otb | all | created <= as_of and not cancelled at as_of, Posted; HITL |
| get_block_vs_transient_mix | base | is_block split; brief's top_companies + top_named_companies |
No tool takes SQL; inputs are validated (YYYY-MM, macro-group enum, ISO dates) and errors return to the model as readable messages. Every docstring states the grain. Definitions: [tools/METRIC_DEFINITIONS.md](tools/METRIC_DEFINITIONS.md).

## 4. Deep Agents wiring (`agent/graph.py`)
| Building block | Use and why |
|---|---|
| Tools | The five tools only; correctness lives in tested code, not model-written SQL |
| Skills | `/skills/` -> FilesystemBackend on `./skills`, read-only (permission rule). Only names + descriptions are in the prompt; bodies load on demand (progressive disclosure) |
| Subagents | `mix-analyst`: only get_segment_mix + get_block_vs_transient_mix, own prompt; keeps mix tool output out of the main context in composite briefings |
| Planning | `TodoListMiddleware` (write_todos); prompt and `whats-driving-month` require a plan for multi-part questions |
| Memory / filesystem | Checkpointer = multi-turn thread state. `/memories/` -> StoreBackend: GM preferences persist across conversations. Other paths = per-thread scratch (StateBackend) |
| Human-in-the-loop | `interrupt_on={"get_as_of_otb": approve/reject}`: snapshots look like today's OTB and are expensive, so the GM confirms the date first |
| Model & prompt | Claude Sonnet through OpenRouter (`MODEL` env, OpenAI-compatible API); revenue-manager persona; answer shape: headline, drivers, risk (with threshold), action, basis. `agent/context.py` appends today's date and the stay months on the books to the system prompt on every call, so "July" resolves to a real month and past dates read as history |

## 5. Skill -> tool routing
| Skill | Primary tool(s) | Judgment |
|---|---|---|
| otb-briefing | get_otb_summary (month + STLY) | Y: pace vs STLY +-10%, ADR -5% vs STLY |
| pickup-pace | get_pickup_delta, get_otb_summary | Y: pickup >20% / <5% of month OTB, one segment >50% |
| segment-mix-ota-dependency | get_segment_mix | Y: OTA share_of_revenue >35% (25-35% watch) |
| group-block-concentration | get_block_vs_transient_mix | Y: block share >40%, top-3 named accounts >30% |
| cancellation-risk | get_otb_summary x2 | Y: cancellation rate >25% / >40% (sourced: docs/THRESHOLDS.md) |
| point-in-time-otb | get_as_of_otb (HITL), get_otb_summary | Y: pickup since snapshot <10% / >30% |
| metric-guardrails | all five | guardrail: grain, dates, cancelled/provisional, no SQL |
| whats-driving-month | all five, mix via subagent | Y: risk ranking, one primary action |
OTB questions load otb-briefing; pickup -> pickup-pace; mix -> segment-mix-ota-dependency; block -> group-block-concentration. Pack manifest: `skills/CHALLENGE_SKILL.md` (otel-rm-v2).

## 6. Tests (`pytest`)
`test_etl.py` (14), `test_tools.py` (15, months chosen from loaded data because the book regenerates daily), `test_skills.py` (22: frontmatter, judgment thresholds + actions, routing, no SQL, guardrails), `test_agent.py` (11: scripted fake model, no API calls; asserts the five-tool surface, HITL interrupt/approve/reject on get_as_of_otb, subagent tool set and delegation, multi-tool plan, on-demand skill reads, read-only skills, cross-thread memory, checkpointed turns, date/coverage context), `test_server.py` (9: basic auth fails closed, /health matches LOAD_PROOF and reports a down DB, SSE event labels, approve/reject over HTTP, a new message while paused is refused with 409).

## 7. Deployment
One FastAPI app (`server/`) on Vercel (`api/index.py`, `vercel.json`), Neon Postgres loaded by `python -m etl.run_etl`. The agent streams with `stream_mode=["updates","messages"], subgraphs=True`; `server/events.py` labels each call as tool, skill (read of `/skills/<name>/SKILL.md`), subagent (`task`), plan (`write_todos`) or memory, and the page shows them live above the answer. `get_as_of_otb` pauses the graph; the page shows Approve/Reject and `POST /api/resume` sends `Command(resume=...)`. Checkpointer and store are Postgres (same DB, separate tables), so threads, pauses and `/memories/` survive across serverless instances. Basic auth on everything except `GET /health`, which computes the fingerprint live with the brief's own script functions and compares it with `etl/LOAD_PROOF.json`. Keys and credentials only in host env vars. Steps: [docs/DEPLOY.md](docs/DEPLOY.md).

## 8. Out of scope
No MCP server. Occupancy is not reported (the synthetic book is small relative to inventory).
