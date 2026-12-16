"""Run actions with a budget, loop detection, and recovery.

The controller never repeats a state-action pair. It stops on a repeated pair,
on two actions with no progress, on the action budget, or on the deadline.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from .backends.base import Action, BackendError, Capability
from .errors import StopError, ValidationError
from .safety import is_destructive
from .session import Session

REQUIRED = {
    "focus": {Capability.WINDOWS},
    "click": {Capability.POINTER},
    "type": {Capability.KEYBOARD},
    "key": {Capability.KEYBOARD},
    "capture": {Capability.SCREENSHOT},
}
CHANGES_STATE = {"click", "type", "key", "focus"}


@dataclass
class Budget:
    max_actions: int = 200
    max_retries_per_action: int = 3
    max_seconds: float = 1800


@dataclass
class StepResult:
    kind: str
    ok: bool
    error: str | None = None
    figure: str | None = None
    duration_ms: float = 0.0


@dataclass
class RunResult:
    success: bool
    reason: str = ""
    steps: list[StepResult] = field(default_factory=list)
    figures: list[str] = field(default_factory=list)
    retries: int = 0


class Controller:
    def __init__(self, session: Session, budget: Budget | None = None,
                 out_dir: str = "figures", log=print,
                 allow_destructive: bool | None = None):
        self.session = session
        self.budget = budget or Budget()
        self.out_dir = out_dir
        self.log = log
        if allow_destructive is None:
            allow_destructive = os.environ.get("AUTONOMOUS_IA_ALLOW_DESTRUCTIVE") == "1"
        self.allow_destructive = allow_destructive

    def run(self, actions: list[Action], window: str | None = None) -> RunResult:
        result = RunResult(success=False)
        seen: set[tuple] = set()
        previous = None
        no_progress = 0

        for number, action in enumerate(actions, 1):
            try:
                self.session.guard.check()
            except StopError as exc:
                result.reason = f"stopped: {exc}"
                return result
            if is_destructive(action) and not self.allow_destructive:
                result.steps.append(StepResult(action.kind, False, "needs confirmation"))
                result.reason = (
                    f"needs confirmation: destructive action {action.kind} "
                    f"{action.value!r}. Pass --allow-destructive or set "
                    "AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1 to allow it."
                )
                return result
            if number > self.budget.max_actions:
                result.reason = f"action budget reached ({self.budget.max_actions})"
                return result
            if self.session.remaining() <= 0:
                result.reason = "deadline reached"
                return result

            key = (previous.state_hash if previous else "", action.kind,
                   action.target, action.value)
            if key in seen:
                result.reason = f"repeated action {action.kind} on the same state"
                return result
            seen.add(key)

            observation = None
            error = None
            action_started = time.monotonic()
            for attempt in range(self.budget.max_retries_per_action + 1):
                try:
                    self.session.guard.check()
                    if action.kind == "wait":
                        time.sleep(action.timeout_s)
                        observation = previous or self.session.observe({Capability.WINDOWS})
                    elif action.kind == "capture":
                        path, _ = self.session.capture(
                            action.value or "figure", action.expect, self.out_dir, window
                        )
                        result.figures.append(str(path))
                        self.log(f"[capture] {path}")
                        observation = previous
                    else:
                        observation = self.session.act(action, REQUIRED[action.kind])
                    error = None
                    break
                except StopError as exc:
                    result.reason = f"stopped: {exc}"
                    return result
                except (BackendError, ValidationError, TimeoutError) as exc:
                    error = str(exc)
                    result.retries += 1
                    if attempt < self.budget.max_retries_per_action:
                        delay = min(2 ** attempt, 5)
                        self.log(f"[retry] {action.kind}: {error} (wait {delay}s)")
                        time.sleep(delay)

            duration_ms = round((time.monotonic() - action_started) * 1000, 1)
            if error is not None:
                result.steps.append(StepResult(action.kind, False, error, duration_ms=duration_ms))
                result.reason = f"{action.kind} failed: {error}"
                return result

            result.steps.append(StepResult(action.kind, True, duration_ms=duration_ms))
            self.log(f"[ok] {action.kind}")

            if action.kind in CHANGES_STATE and previous is not None and observation is not None:
                if observation.state_hash == previous.state_hash:
                    no_progress += 1
                    if no_progress >= 2:
                        result.reason = "no progress after two actions"
                        return result
                else:
                    no_progress = 0
            previous = observation or previous

        result.success = True
        return result
