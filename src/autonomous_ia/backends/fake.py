"""A scripted backend for tests. No display and no app."""
from __future__ import annotations

from typing import ClassVar

from .base import (
    Action,
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)


class FakeBackend:
    """Replay a list of states and record every action."""

    name = "fake"
    capabilities: ClassVar[set[Capability]] = {
        Capability.SCREENSHOT,
        Capability.POINTER,
        Capability.KEYBOARD,
        Capability.WINDOWS,
        Capability.TEXT,
        Capability.GESTURE,
    }

    def __init__(self, states: list[str], probe_ok: bool = True, probe_reason: str = ""):
        self.states = list(states) or [""]
        self.probe_ok = probe_ok
        self.probe_reason = probe_reason
        self.actions: list[Action] = []
        self.index = 0
        self.closed = False

    def probe(self) -> ProbeResult:
        return ProbeResult(self.probe_ok, self.probe_reason)

    def observe(self, target: str | None = None) -> Observation:
        state = self.states[min(self.index, len(self.states) - 1)]
        return Observation(app="fake", window=target, text=state)

    def act(self, action: Action) -> ActionResult:
        self.actions.append(action)
        if action.kind == "fail":
            raise BackendError(f"fake failure for {action.kind}")
        self.index += 1
        return ActionResult(True, self.observe())

    def close(self) -> None:
        self.closed = True
