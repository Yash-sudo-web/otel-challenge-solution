"""A scripted chat model for agent tests: no API calls, deterministic tool calls."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedModel(BaseChatModel):
    """Returns the scripted AIMessages in order and records every prompt it was sent."""

    script: list[AIMessage]
    seen: list[list[Any]] = []
    position: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.__dict__["bound_tools"] = [getattr(t, "name", None) or t.get("name") if isinstance(t, dict)
                                        else getattr(t, "name", None) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(list(messages))
        if self.position < len(self.script):
            msg = self.script[self.position]
            self.position += 1
        else:
            msg = AIMessage(content="Done.")
        return ChatResult(generations=[ChatGeneration(message=msg)])


def call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])
