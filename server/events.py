"""Turn LangGraph stream output into small UI events.

The UI must show, live, which tools ran and which skills loaded. In Deep Agents a skill
load is a read_file of /skills/<name>/SKILL.md, a subagent is the `task` tool and a plan
is `write_todos`, so every tool call is labelled with a `kind` the page can render.

Event types: token, tool_call, tool_result, interrupt, error, done.
"""

from __future__ import annotations

import json
from typing import Any, Iterator

from langchain_core.messages import AIMessage, ToolMessage

from agent.tools import TOOL_NAMES

PREVIEW_CHARS = 1500


def classify(name: str, args: dict) -> tuple[str, str]:
    """Return (kind, label) for a tool call."""
    path = str(args.get("file_path") or args.get("path") or "")
    if name in TOOL_NAMES:
        return "tool", name
    if name == "task":
        return "subagent", args.get("subagent_type") or "subagent"
    if name == "write_todos":
        return "plan", "plan"
    if path.startswith("/skills/"):
        parts = path.strip("/").split("/")
        return "skill", parts[1] if len(parts) > 2 else path
    if path.startswith("/memories/"):
        return "memory", path
    return "file", f"{name} {path}".strip()


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content
                       if isinstance(b, dict) and b.get("type") in (None, "text"))
    return ""


def _messages(update: Any) -> list:
    if not isinstance(update, dict):
        return []
    msgs = update.get("messages")
    msgs = getattr(msgs, "value", msgs)  # Overwrite(...) wrapper
    return list(msgs) if isinstance(msgs, (list, tuple)) else []


def translate(stream: Iterator) -> Iterator[dict]:
    """`stream` = graph.stream(..., stream_mode=["updates", "messages"], subgraphs=True)."""
    for ns, mode, data in stream:
        in_subagent = bool(ns)
        if mode == "messages":
            chunk, meta = data
            if (not in_subagent and isinstance(chunk, AIMessage)
                    and meta.get("langgraph_node") == "model"):
                text = _text(chunk.content)
                if text:
                    yield {"type": "token", "text": text}
            continue
        for node, update in (data or {}).items():
            if node == "__interrupt__":
                for intr in update:
                    value = intr.value if hasattr(intr, "value") else intr
                    yield {"type": "interrupt", "requests": value.get("action_requests", []),
                           "configs": value.get("review_configs", [])}
                continue
            for m in _messages(update):
                if isinstance(m, AIMessage):
                    for tc in m.tool_calls or []:
                        kind, label = classify(tc["name"], tc.get("args") or {})
                        yield {"type": "tool_call", "id": tc.get("id"), "name": tc["name"],
                               "kind": kind, "label": label, "args": tc.get("args") or {},
                               "subagent": in_subagent}
                elif isinstance(m, ToolMessage):
                    content = m.content if isinstance(m.content, str) else json.dumps(m.content, default=str)
                    yield {"type": "tool_result", "id": m.tool_call_id, "name": m.name,
                           "preview": content[:PREVIEW_CHARS], "truncated": len(content) > PREVIEW_CHARS,
                           "status": getattr(m, "status", "success"), "subagent": in_subagent}


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"
