"""Agent-facing wrappers around tools/rm_tools.py.

The model sees exactly these five tools (plus Deep Agents' built-ins for files,
planning and subagents). Each wrapper:
  - keeps the brief's exact tool name and typed arguments (no SQL),
  - reuses the tool's docstring, which states the grain of every number,
  - turns bad input (ToolInputError) into an error dict the model can read and fix,
    instead of crashing the run.
"""

from __future__ import annotations

import functools

from langchain_core.tools import StructuredTool

from tools import rm_tools
from tools.db import ToolInputError

TOOL_NAMES = ["get_otb_summary", "get_segment_mix", "get_pickup_delta",
              "get_as_of_otb", "get_block_vs_transient_mix"]

# Tools the mix-analyst subagent may use (segment / block work only).
MIX_TOOL_NAMES = ["get_segment_mix", "get_block_vs_transient_mix"]


def _safe(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolInputError as exc:
            return {"error": str(exc), "hint": "fix the argument and call the tool again"}
    return wrapper


def _pickup(booking_window_days: int, future_stay_from: str) -> dict:
    # Same as rm_tools.get_pickup_delta but without the test-only `now` argument.
    return rm_tools.get_pickup_delta(booking_window_days, future_stay_from)


_pickup.__doc__ = rm_tools.get_pickup_delta.__doc__.replace(
    "\n    `now` is for tests only; the agent always uses the current time.", "")

_IMPL = {
    "get_otb_summary": rm_tools.get_otb_summary,
    "get_segment_mix": rm_tools.get_segment_mix,
    "get_pickup_delta": _pickup,
    "get_as_of_otb": rm_tools.get_as_of_otb,
    "get_block_vs_transient_mix": rm_tools.get_block_vs_transient_mix,
}


def build_tools(names: list[str] = TOOL_NAMES) -> list[StructuredTool]:
    return [StructuredTool.from_function(_safe(_IMPL[n]), name=n,
                                         description=_IMPL[n].__doc__.strip())
            for n in names]
