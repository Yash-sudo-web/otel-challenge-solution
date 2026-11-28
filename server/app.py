"""Web server for the Revenue Manager agent.

  GET  /             chat page (static/index.html)
  POST /api/chat     {thread_id, message}           -> Server-Sent Events
  POST /api/resume   {thread_id, decision, message} -> Server-Sent Events (approve/reject)
  GET  /health       live DB fingerprint (no auth, so reviewers can check before logging in)

Everything except /health sits behind HTTP basic auth (BASIC_AUTH_USERNAME /
BASIC_AUTH_PASSWORD). If those are not set the server refuses to serve the app,
unless AUTH_DISABLED=1 for local development.

The agent is built once per process. Conversation state lives in the checkpointer, keyed
by thread_id, so a follow-up question or an approval can land on any instance.
"""

from __future__ import annotations

import base64
import os
import secrets
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from agent.graph import build_agent, make_model
from server.events import sse, translate
from server.health import health
from server.persistence import checkpointer_and_store

STATIC = Path(__file__).parent / "static"
OPEN_PATHS = {"/health"}
RECURSION_LIMIT = 80
MAX_MESSAGE_CHARS = 4000

app = FastAPI(title="Revenue Manager agent", docs_url=None, redoc_url=None, openapi_url=None)


# ---------- auth ----------

def _authorized(header: str | None) -> bool:
    user, pw = os.environ.get("BASIC_AUTH_USERNAME"), os.environ.get("BASIC_AUTH_PASSWORD")
    if not (user and pw):
        return os.environ.get("AUTH_DISABLED") == "1"
    if not header or not header.lower().startswith("basic "):
        return False
    try:
        given_user, _, given_pw = base64.b64decode(header[6:]).decode().partition(":")
    except Exception:
        return False
    return secrets.compare_digest(given_user, user) & secrets.compare_digest(given_pw, pw)


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    if request.url.path in OPEN_PATHS or _authorized(request.headers.get("authorization")):
        return await call_next(request)
    return Response("Authentication required", status_code=401,
                    headers={"WWW-Authenticate": 'Basic realm="Revenue Manager", charset="UTF-8"'})


# ---------- agent ----------

# TEMPORARY model picker for cheap testing (remove before submission): the page sends
# "haiku" or "sonnet"; anything else falls back to the MODEL env var.
MODEL_CHOICES = {"haiku": "anthropic/claude-haiku-5.5", "sonnet": "anthropic/claude-sonnet-5.5"}


@lru_cache(maxsize=4)
def get_agent(model_key: str | None = None):
    saver, store = checkpointer_and_store()
    return build_agent(model=make_model(MODEL_CHOICES.get(model_key)), checkpointer=saver, store=store)


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}


def _run(graph_input, thread_id: str, model_key: str | None = None):
    """Sync generator of SSE strings; Starlette runs it in a worker thread."""
    agent = get_agent(model_key)
    try:
        stream = agent.stream(graph_input, _config(thread_id),
                              stream_mode=["updates", "messages"], subgraphs=True)
        for event in translate(stream):
            yield sse(event)
        yield sse({"type": "done"})
    except Exception as exc:
        yield sse({"type": "error", "message": f"{type(exc).__name__}: {str(exc)[:300]}"})


def _pending_interrupt(thread_id: str) -> bool:
    state = get_agent().get_state(_config(thread_id))
    return bool(getattr(state, "interrupts", ()))


def _stream(gen) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class ChatIn(BaseModel):
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    model: str | None = Field(default=None, pattern=r"^(haiku|sonnet)$")


class ResumeIn(BaseModel):
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    decision: str = Field(pattern=r"^(approve|reject)$")
    message: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, pattern=r"^(haiku|sonnet)$")


@app.post("/api/chat")
def chat(body: ChatIn):
    if _pending_interrupt(body.thread_id):
        return JSONResponse({"error": "waiting for approve/reject on the last step"}, status_code=409)
    return _stream(_run({"messages": [{"role": "user", "content": body.message}]}, body.thread_id, body.model))


@app.post("/api/resume")
def resume(body: ResumeIn):
    if not _pending_interrupt(body.thread_id):
        return JSONResponse({"error": "nothing is waiting for approval"}, status_code=409)
    decision = {"type": body.decision}
    if body.decision == "reject":
        decision["message"] = body.message or "The GM declined this step."
    return _stream(_run(Command(resume={"decisions": [decision]}), body.thread_id, body.model))


# ---------- pages ----------

@app.get("/health")
def get_health():
    status, body = health()
    return JSONResponse(body, status_code=status)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
