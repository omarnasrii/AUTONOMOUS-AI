"""Run actions with a budget, loop detection, and recovery.

The controller never repeats a state-action pair. It stops on a repeated pair,
on two actions with no progress, on the action budget, or on the deadline.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from . import status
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
    "drag": {Capability.GESTURE},
}
CHANGES_STATE = {"click", "type", "key", "focus", "drag"}


def expand_actions(actions: list[Action]) -> list[Action]:
    """Turn a scroll action into PageDown or PageUp key presses."""
    expanded: list[Action] = []
    for action in actions:
        if action.kind != "scroll":
            expanded.append(action)
            continue
        direction = (action.target or "down").casefold()
        key = "PageUp" if direction == "up" else "PageDown"
        try:
            count = max(1, int(action.value or 1))
        except ValueError:
            count = 1
        expanded.extend(Action("key", value=key, app=action.app) for _ in range(count))
    return expanded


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
        actions = expand_actions(actions)
        seen: set[tuple] = set()
        previous = None
        no_progress = 0

        for number, action in enumerate(actions, 1):
            try:
                self.session.guard.check()
            except StopError as exc:
                status.update("waiting", "Stopping as you asked", step=None, total=None)
                result.reason = f"stopped: {exc}"
                return result
            if is_destructive(action) and not self.allow_destructive:
                status.update("waiting", "Waiting for your OK before doing something destructive", step=None, total=None)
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
            status.update("working", status.action_phrase(action), step=number, total=len(actions))
            if action.kind in ("open", "run", "verify"):
                started_special = time.monotonic()
                try:
                    if action.kind == "open":
                        self.session.open_app(action)
                    elif action.kind == "run":
                        self.session.run_command(action)
                    else:
                        use_app = getattr(self.session, "use_app", None)
                        if use_app is not None and getattr(self.session, "configs", None):
                            use_app(action.app)
                        text = self.session.visible_text()
                        if (action.value or "").casefold() not in text.casefold():
                            raise ValidationError(f"text not found: {action.value!r}")
                    special_error = None
                except StopError as exc:
                    status.update("waiting", "Stopping as you asked", step=None, total=None)
                    result.reason = f"stopped: {exc}"
                    return result
                except (BackendError, ValidationError, TimeoutError, OSError, RuntimeError) as exc:
                    special_error = str(exc)
                duration_ms = round((time.monotonic() - started_special) * 1000, 1)
                if special_error is not None:
                    status.update("error", "The plan stopped before it finished", step=None, total=None)
                    result.steps.append(StepResult(action.kind, False, special_error, duration_ms=duration_ms))
                    result.reason = f"{action.kind} failed: {special_error}"
                    return result
                result.steps.append(StepResult(action.kind, True, duration_ms=duration_ms))
                self.log(f"[ok] {action.kind}")
                continue
            use_app = getattr(self.session, "use_app", None)
            if use_app is not None and getattr(self.session, "configs", None) and action.kind != "wait":
                try:
                    use_app(action.app)
                except BackendError as exc:
                    status.update("error", "The plan stopped before it finished", step=None, total=None)
                    result.steps.append(StepResult(action.kind, False, str(exc)))
                    result.reason = f"{action.kind} failed: {exc}"
                    return result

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
                    status.update("waiting", "Stopping as you asked", step=None, total=None)
                    result.reason = f"stopped: {exc}"
                    return result
                except (BackendError, ValidationError, TimeoutError) as exc:
                    error = str(exc)
                    result.retries += 1
                    if attempt < self.budget.max_retries_per_action:
                        delay = min(2 ** attempt, 5)
                        self.log(f"[retry] {action.kind}: {error} (wait {delay}s)")
                        status.update("working", "Trying again")
                        time.sleep(delay)

            duration_ms = round((time.monotonic() - action_started) * 1000, 1)
            if error is not None:
                status.update("error", "The plan stopped before it finished", step=None, total=None)
                result.steps.append(StepResult(action.kind, False, error, duration_ms=duration_ms))
                result.reason = f"{action.kind} failed: {error}"
                return result

            result.steps.append(StepResult(action.kind, True, duration_ms=duration_ms))
            self.log(f"[ok] {action.kind}")

            if action.kind in CHANGES_STATE and previous is not None and observation is not None:
                if observation.state_hash == previous.state_hash:
                    if observation.meta.get("state_limited"):
                        no_progress = 0
                    else:
                        no_progress += 1
                        if no_progress >= 2:
                            result.reason = "no progress after two actions"
                            return result
                else:
                    no_progress = 0
            previous = observation or previous

        result.success = True
        return result
