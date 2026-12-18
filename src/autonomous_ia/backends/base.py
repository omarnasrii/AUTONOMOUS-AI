"""Backend protocol, observations, and actions.

A backend is one way to see and touch an app. The controller chooses the
backend. A backend never retries: it reports the failure.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import ClassVar, NamedTuple, Protocol


class Capability(str, Enum):
    SCREENSHOT = "screenshot"
    POINTER = "pointer"
    KEYBOARD = "keyboard"
    WINDOWS = "windows"
    TEXT = "text"
    NATIVE = "native"
    GESTURE = "gesture"


class BackendError(RuntimeError):
    """The backend cannot do the action now."""


class ProbeResult(NamedTuple):
    ok: bool
    reason: str = ""


@dataclass
class Observation:
    app: str | None = None
    window: str | None = None
    screenshot: Path | None = None
    text: str = ""
    timestamp: float = 0.0
    meta: dict = field(default_factory=dict)

    @property
    def state_hash(self) -> str:
        basis = (
            f"{self.app}|{self.window}|{self.text}|"
            f"{self.meta.get('image_hash', '')}|{self.meta.get('state_digest', '')}"
        )
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


@dataclass
class Action:
    kind: str
    target: str | None = None
    value: str | None = None
    x: int | None = None
    y: int | None = None
    timeout_s: float = 10.0
    expect: list = field(default_factory=list)
    app: str | None = None
    x2: int | None = None
    y2: int | None = None


@dataclass
class ActionResult:
    ok: bool
    observation: Observation
    error: str | None = None


class Backend(Protocol):
    name: str
    capabilities: ClassVar[set[Capability]]

    def probe(self) -> ProbeResult: ...
    def observe(self, target: str | None = None) -> Observation: ...
    def act(self, action: Action) -> ActionResult: ...
    def close(self) -> None: ...
