"""Vercel entry point: every request is rewritten to this function (see vercel.json)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.app import app  # noqa: E402,F401
