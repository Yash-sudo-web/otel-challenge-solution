"""Assemble the Revenue Manager Deep Agent.

Building blocks (all configured, none hand-rolled):
  Tools          the five revenue tools only (agent/tools.py), no SQL tool
  Skills         /skills/ -> FilesystemBackend on ./skills, read-only, loaded on demand
  Subagent       mix-analyst: get_segment_mix + get_block_vs_transient_mix only
  Planning       TodoListMiddleware -> write_todos (this deepagents version does not add it
                 by default); prompt + composite skill require a plan for multi-part questions
  Memory         checkpointer = multi-turn thread state; /memories/ -> StoreBackend
                 (long-term GM preferences across conversations); other paths = scratch state
  HITL           interrupt_on get_as_of_otb (approve / reject)
"""

from __future__ import annotations

import os
from pathlib import Path

from deepagents import FilesystemPermission, create_deep_agent
from langchain.agents.middleware import TodoListMiddleware
from deepagents.backends.composite import CompositeBackend
from deepagents.backends.filesystem import FilesystemBackend
from deepagents.backends.state import StateBackend
from deepagents.backends.store import StoreBackend

from agent.context import DateContextMiddleware
from agent.prompts import MIX_ANALYST_PROMPT, SYSTEM_PROMPT
from agent.tools import MIX_TOOL_NAMES, build_tools

SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"
SKILLS_PATH = "/skills/"
MEMORIES_PATH = "/memories/"
# Model ids with a "/" (e.g. "anthropic/claude-sonnet-5.5") go through OpenRouter's
# OpenAI-compatible API; "provider:model" strings go to LangChain's init_chat_model.
DEFAULT_MODEL = "anthropic/claude-sonnet-5.5"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

INTERRUPT_ON = {
    "get_as_of_otb": {
        "allowed_decisions": ["approve", "reject"],
        "description": "Rebuild the book as of a past instant. These numbers describe the past, "
                       "not today. Approve to run the snapshot.",
    }
}

MIX_ANALYST = {
    "name": "mix-analyst",
    "description": "Segment mix and group/block concentration for a stay month: OTA share, "
                   "segment shares, block share, top named accounts. Give it the month.",
    "system_prompt": MIX_ANALYST_PROMPT,
    "tools": build_tools(MIX_TOOL_NAMES),
}

PERMISSIONS = [
    # Skills are read-only: the agent may read them but never rewrite its own judgment.
    FilesystemPermission(operations=["write"], paths=[f"{SKILLS_PATH}**"], mode="deny"),
]


def build_backend(store):
    return CompositeBackend(
        default=StateBackend(),
        routes={
            SKILLS_PATH: FilesystemBackend(root_dir=SKILLS_DIR, virtual_mode=True),
            MEMORIES_PATH: StoreBackend(namespace=lambda _rt: ("gm", "memories"), store=store),
        },
    )


def make_model(name: str | None = None):
    name = name or os.environ.get("MODEL", DEFAULT_MODEL)
    if "/" not in name:
        return name
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=name,
        base_url=OPENROUTER_BASE_URL,
        api_key=os.environ["OPENROUTER_API_KEY"],
        temperature=0,
        streaming=True,
        timeout=120,
        max_retries=2,
    )


def build_agent(model=None, checkpointer=None, store=None):
    """Build the agent. Tests pass a fake model and in-memory checkpointer/store."""
    if checkpointer is None or store is None:
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.store.memory import InMemoryStore
        checkpointer = checkpointer or InMemorySaver()
        store = store or InMemoryStore()
    return create_deep_agent(
        model=model or make_model(),
        tools=build_tools(),
        system_prompt=SYSTEM_PROMPT,
        middleware=[TodoListMiddleware(), DateContextMiddleware],
        skills=[SKILLS_PATH],
        subagents=[MIX_ANALYST],
        backend=build_backend(store),
        permissions=PERMISSIONS,
        interrupt_on=INTERRUPT_ON,
        checkpointer=checkpointer,
        store=store,
        name="revenue-manager",
    )
