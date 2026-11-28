"""Server tests: auth, /health, SSE event stream, approve/reject over HTTP.

The agent runs on the scripted fake model (no LLM calls) against the local database.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from agent import graph
from server import app as server_app
from server.events import classify
from tests.fake_model import ScriptedModel, call

AUTH = ("gm", "s3cret")
SNAPSHOT_ARGS = {"stay_month": "2027-01", "as_of_utc": "2026-10-15T00:00:00Z"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", AUTH[0])
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", AUTH[1])
    monkeypatch.delenv("AUTH_DISABLED", raising=False)
    return TestClient(server_app.app)


def use_script(monkeypatch, script):
    agent = graph.build_agent(model=ScriptedModel(script=script, seen=[]),
                              checkpointer=InMemorySaver(), store=InMemoryStore())
    monkeypatch.setattr(server_app, "get_agent", lambda model_key=None: agent)


def events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


# ---------- auth ----------

def test_app_requires_basic_auth(client):
    r = client.get("/")
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Basic")
    assert client.get("/", auth=("gm", "wrong")).status_code == 401
    assert client.post("/api/chat", json={"thread_id": "abcdefgh", "message": "hi"}).status_code == 401
    assert client.get("/", auth=AUTH).status_code == 200


def test_missing_credentials_config_fails_closed(monkeypatch):
    monkeypatch.delenv("BASIC_AUTH_USERNAME", raising=False)
    monkeypatch.delenv("BASIC_AUTH_PASSWORD", raising=False)
    monkeypatch.delenv("AUTH_DISABLED", raising=False)
    assert TestClient(server_app.app).get("/").status_code == 401


# ---------- health ----------

def test_health_is_open_and_matches_load_proof(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    for key in ("db_fingerprint", "dataset_revision", "row_hash", "financial_status_posted_only_rows"):
        assert body[key] not in (None, "")
    assert body["matches_load_proof"] is True


def test_health_reports_db_down(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:x@127.0.0.1:1/none")
    r = client.get("/health")
    assert r.status_code == 503 and r.json()["status"] == "db_unreachable"


# ---------- streaming ----------

def test_chat_streams_skill_and_tool_calls_then_answer(client, monkeypatch):
    use_script(monkeypatch, [
        call("read_file", {"file_path": "/skills/otb-briefing/SKILL.md"}, "r1"),
        call("get_otb_summary", {"stay_month": "2027-02"}, "g1"),
        AIMessage("February has business on the books."),
    ])
    r = client.post("/api/chat", auth=AUTH, json={"thread_id": "stream-test-1", "message": "Feb?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    evs = events(r)
    calls = [e for e in evs if e["type"] == "tool_call"]
    assert [(c["kind"], c["label"]) for c in calls] == [("skill", "otb-briefing"), ("tool", "get_otb_summary")]
    results = {e["id"]: e for e in evs if e["type"] == "tool_result"}
    assert '"row_count"' in results["g1"]["preview"]
    assert "February has business" in "".join(e["text"] for e in evs if e["type"] == "token")
    assert evs[-1]["type"] == "done"


def test_approval_flow_over_http(client, monkeypatch):
    use_script(monkeypatch, [call("get_as_of_otb", SNAPSHOT_ARGS, "a1"), AIMessage("Snapshot done.")])
    body = {"thread_id": "hitl-test-1", "message": "January on 15 October?"}
    evs = events(client.post("/api/chat", auth=AUTH, json=body))
    interrupt = next(e for e in evs if e["type"] == "interrupt")
    assert interrupt["requests"][0]["name"] == "get_as_of_otb"
    assert not any(e["type"] == "tool_result" for e in evs)  # nothing ran yet
    # a new message while paused is refused, so the pending call can't be orphaned
    assert client.post("/api/chat", auth=AUTH, json=body).status_code == 409
    evs = events(client.post("/api/resume", auth=AUTH, json={"thread_id": "hitl-test-1", "decision": "approve"}))
    assert any(e["type"] == "tool_result" and e["name"] == "get_as_of_otb" and "row_count" in e["preview"]
               for e in evs)
    assert client.post("/api/resume", auth=AUTH,
                       json={"thread_id": "hitl-test-1", "decision": "approve"}).status_code == 409


def test_reject_does_not_run_snapshot(client, monkeypatch):
    use_script(monkeypatch, [call("get_as_of_otb", SNAPSHOT_ARGS, "a1"), AIMessage("Skipped.")])
    client.post("/api/chat", auth=AUTH, json={"thread_id": "hitl-test-2", "message": "Jan then?"})
    evs = events(client.post("/api/resume", auth=AUTH, json={"thread_id": "hitl-test-2", "decision": "reject"}))
    assert not any(e["type"] == "tool_result" and "row_count" in e.get("preview", "") for e in evs)


def test_input_validation(client):
    assert client.post("/api/chat", auth=AUTH, json={"thread_id": "bad id!", "message": "x"}).status_code == 422
    assert client.post("/api/chat", auth=AUTH, json={"thread_id": "abcdefgh", "message": ""}).status_code == 422
    assert client.post("/api/resume", auth=AUTH,
                       json={"thread_id": "abcdefgh", "decision": "maybe"}).status_code == 422


def test_classify_labels_skills_subagents_plan_memory():
    assert classify("read_file", {"file_path": "/skills/pickup-pace/SKILL.md"}) == ("skill", "pickup-pace")
    assert classify("task", {"subagent_type": "mix-analyst"}) == ("subagent", "mix-analyst")
    assert classify("write_todos", {"todos": []}) == ("plan", "plan")
    assert classify("write_file", {"file_path": "/memories/gm_preferences.md"})[0] == "memory"
    assert classify("get_segment_mix", {}) == ("tool", "get_segment_mix")


def test_model_picker_accepts_only_known_models(client, monkeypatch):
    use_script(monkeypatch, [AIMessage("ok")])
    ok = client.post("/api/chat", auth=AUTH, json={"thread_id": "model-test-1", "message": "hi", "model": "haiku"})
    assert ok.status_code == 200
    bad = client.post("/api/chat", auth=AUTH, json={"thread_id": "model-test-2", "message": "hi", "model": "gpt-9"})
    assert bad.status_code == 422
