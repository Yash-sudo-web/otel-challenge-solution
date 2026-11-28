"""Agent tests (brief: tests/AGENT_TEST_SCENARIOS.md).

Uses a scripted fake chat model (tests/fake_model.py), so no LLM API calls. Graph and
middleware introspection plus scripted traces.
"""

from __future__ import annotations

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from agent import graph
from agent.tools import TOOL_NAMES, build_tools
from tests.fake_model import ScriptedModel, call

BUILT_INS = {"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep",
             "task", "write_todos", "execute"}


def run(script, prompt, thread="t1", store=None):
    model = ScriptedModel(script=script, seen=[])
    store = store or InMemoryStore()
    agent = graph.build_agent(model=model, checkpointer=InMemorySaver(), store=store)
    cfg = {"configurable": {"thread_id": thread}}
    out = agent.invoke({"messages": [{"role": "user", "content": prompt}]}, cfg)
    return agent, model, out, cfg, store


def tool_messages(out):
    return [m for m in out["messages"] if isinstance(m, ToolMessage)]


# Scenario 1: tool surface is fixed
def test_domain_tools_are_exactly_the_five():
    assert [t.name for t in build_tools()] == TOOL_NAMES
    _, model, _, _, _ = run([AIMessage("ok")], "hi")
    domain = set(model.__dict__["bound_tools"]) - BUILT_INS
    assert domain == set(TOOL_NAMES)
    assert not any("sql" in name for name in model.__dict__["bound_tools"])


# Scenario 2: get_as_of_otb is human-gated
def test_as_of_otb_requires_approval():
    assert "get_as_of_otb" in graph.INTERRUPT_ON
    script = [call("get_as_of_otb", {"stay_month": "2027-01", "as_of_utc": "2026-10-15T00:00:00Z"}, "a1"),
              AIMessage("Snapshot done.")]
    agent, _, out, cfg, _ = run(script, "What did January look like on 15 October?")
    assert "__interrupt__" in out  # paused before running the tool
    action = out["__interrupt__"][0].value["action_requests"][0]
    assert action["name"] == "get_as_of_otb"
    assert not tool_messages(out)  # nothing executed yet
    resumed = agent.invoke(Command(resume={"decisions": [{"type": "approve"}]}), cfg)
    assert any(m.name == "get_as_of_otb" and "row_count" in m.content for m in tool_messages(resumed))


def test_rejected_snapshot_does_not_run():
    script = [call("get_as_of_otb", {"stay_month": "2027-01", "as_of_utc": "2026-10-15T00:00:00Z"}, "a1"),
              AIMessage("No snapshot taken.")]
    agent, _, out, cfg, _ = run(script, "January on 15 October?")
    resumed = agent.invoke(Command(resume={"decisions": [{"type": "reject", "message": "not now"}]}), cfg)
    assert not any("row_count" in str(m.content) for m in tool_messages(resumed))


# Scenario 3: segment work is isolated (pattern: SUBAGENT via the task tool)
def test_mix_work_routes_to_mix_analyst_subagent():
    sub = graph.MIX_ANALYST
    assert sub["name"] == "mix-analyst"
    assert sorted(t.name for t in sub["tools"]) == ["get_block_vs_transient_mix", "get_segment_mix"]
    script = [call("task", {"description": "Segment mix and block concentration for 2027-03",
                            "subagent_type": "mix-analyst"}, "t1"),
              # the subagent shares the scripted model: it calls its tool, then answers
              call("get_segment_mix", {"stay_month": "2027-03"}, "s1"),
              AIMessage("OTA 20% of revenue; block 60%."),
              AIMessage("March is group-driven.")]
    _, _, out, _, _ = run(script, "What's driving March?")
    task_results = [m for m in tool_messages(out) if m.name == "task"]
    assert task_results and "block 60%" in task_results[0].content


# Scenario 4: multi-tool decomposition
def test_composite_question_uses_plan_and_two_tools():
    script = [call("write_todos", {"todos": [
                  {"content": "Size July with get_otb_summary", "status": "in_progress"},
                  {"content": "Recent bookings with get_pickup_delta", "status": "pending"}]}, "p1"),
              call("get_otb_summary", {"stay_month": "2027-01"}, "c1"),
              call("get_pickup_delta", {"booking_window_days": 7, "future_stay_from": "2027-01-01"}, "c2"),
              AIMessage("January is ...")]
    _, _, out, _, _ = run(script, "What's driving January and how did we book lately?")
    used = {m.name for m in tool_messages(out)}
    assert {"get_otb_summary", "get_pickup_delta"} <= used
    assert out.get("todos")


# Scenario 5: skills are loaded on demand from the filesystem
def test_skills_are_filesystem_backed_and_listed_not_inlined():
    _, model, out, _, _ = run(
        [call("read_file", {"file_path": "/skills/segment-mix-ota-dependency/SKILL.md"}, "r1"),
         AIMessage("OTA verdict ...")], "Are we too dependent on OTA?")
    system = str(model.seen[0][0].content)
    assert "segment-mix-ota-dependency" in system           # listed by name + description
    assert "Commission typically costs" not in system       # body not in the prompt up front
    assert "Commission typically costs" in tool_messages(out)[0].content  # read on demand
    assert graph.SKILLS_PATH == "/skills/"


def test_skills_are_read_only():
    _, _, out, _, _ = run([call("write_file", {"file_path": "/skills/otb-briefing/SKILL.md",
                                               "content": "x"}, "w1"), AIMessage("ok")], "edit a skill")
    assert "permission denied" in tool_messages(out)[0].content.lower()


# Scenario 6: memory / filesystem for multi-turn context
def test_preferences_persist_in_store_across_threads():
    store = InMemoryStore()
    run([call("write_file", {"file_path": "/memories/gm_preferences.md",
                             "content": "GM wants room nights in every answer."}, "m1"),
         AIMessage("Noted.")], "Always show room nights.", thread="day1", store=store)
    _, _, out, _, _ = run([call("read_file", {"file_path": "/memories/gm_preferences.md"}, "m2"),
                           AIMessage("...")], "Brief me on March.", thread="day2", store=store)
    assert "room nights in every answer" in tool_messages(out)[0].content


def test_conversation_state_is_checkpointed():
    model = ScriptedModel(script=[AIMessage("First answer."), AIMessage("Second answer.")], seen=[])
    agent = graph.build_agent(model=model, checkpointer=InMemorySaver(), store=InMemoryStore())
    cfg = {"configurable": {"thread_id": "gm"}}
    agent.invoke({"messages": [{"role": "user", "content": "Q1"}]}, cfg)
    agent.invoke({"messages": [{"role": "user", "content": "Q2"}]}, cfg)
    contents = [m.content for m in model.seen[-1]]
    assert "Q1" in contents and "First answer." in contents  # turn 2 sees turn 1


# Scenario 7 (bonus): refusal on a bad instruction is encoded in the guardrail skill
def test_guardrail_skill_covers_cancelled_provisional_instruction():
    text = (graph.SKILLS_DIR / "metric-guardrails" / "SKILL.md").read_text()
    assert "do not silently comply" in text.lower()


# Today's date and data coverage are appended to the system prompt on every model call
def test_system_prompt_carries_today_and_data_coverage():
    _, model, _, _, _ = run([AIMessage("ok")], "hi")
    content = model.seen[0][0].content
    system = content if isinstance(content, str) else "".join(b.get("text", "") for b in content)
    assert "Today is" in system and "Stay months with on-the-books business" in system
    assert "otb-briefing" in system  # Deep Agents' skill list is still there (appended, not replaced)
