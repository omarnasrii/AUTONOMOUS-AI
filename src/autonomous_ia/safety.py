"""Confirm irreversible actions before the runner executes them.

The pattern is from Freefall's safety gate: actions that clearly delete, erase,
or send a message wait for explicit approval. The plan runner refuses them
unless the caller passes --allow-destructive or sets
AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1.
"""
from __future__ import annotations

import re

_DESTRUCTIVE = re.compile(
    r"\b(?:"
    r"delete|truncate|destroy|erase|mkfs|shutdown|reboot|"
    r"drop\s+(?:table|database|schema|view|index|user|key)|"
    r"format\s+(?:disk|drive|/dev/\S+)|"
    r"write\s+erase|clear\s+(?:config|startup)|commit\s+replace|"
    r"rm\s+-[a-z]*[rf]|"
    r"send\s+(?:mail|email|message)"
    r")\b",
    re.IGNORECASE,
)


def is_destructive(action) -> bool:
    """Return True when the action is clearly destructive."""
    if action.kind not in ("type", "run"):
        return False
    return bool(_DESTRUCTIVE.search(action.value or ""))
