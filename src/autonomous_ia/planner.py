"""Light planning loop: a model picks commands, the runner checks and runs them.

The loop observes the screen, asks the model for one command per line, and
runs the lines through the same Controller. The stop guard, the destructive
check, and the stale-state guard stay in force. Set PLANNER_API_URL,
PLANNER_API_KEY, and PLANNER_MODEL to use an OpenAI-compatible model.
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from dataclasses import dataclass, field

from . import providers, status
from .backends.base import Action, Capability, Observation
from .cheatsheet import get_app_config
from .controller import Budget, Controller
from .errors import StopError, ToolError
from .lock import desktop_lock
from .session import Session
from .stop import install_signal_handlers, restore_signal_handlers
from .tp import build_backends

PROMPT = (
    "You control a desktop application through a small command language.\n"
    "Reply with one command per line. Do not add prose or code fences.\n"
    "Commands:\n"
    '  focus "window"     focus a window by name\n'
    "  click X Y          click at screenshot pixels\n"
    '  click "element"    click an accessible element by name\n'
    '  type "text"        type text\n'
    "  key Return         press a key\n"
    "  wait 1000          wait milliseconds\n"
    '  capture "name"     save a validated figure\n'
    '  done "summary"     finish the task\n'
)
STOP_PREFIXES = ("stopped: ", "needs confirmation")


@dataclass
class PlanResult:
    success: bool = False
    summary: str = ""
    reason: str = ""
    turns: int = 0
    figures: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "summary": self.summary,
            "reason": self.reason,
            "turns": self.turns,
            "figures": self.figures,
            "steps": self.steps,
        }


def provider_from_env(prefix: str = "PLANNER"):
    """Return ask(prompt, image) from the environment, or None."""
    config = providers.config_from_env(prefix)
    if config is None:
        return None
    return lambda prompt, image: providers.chat(config, prompt, image)


def build_prompt(goal: str, observation: Observation,
                 last_error: str | None = None) -> str:
    parts = [PROMPT, f"Task: {goal}"]
    if observation.app:
        parts.append(f"App: {observation.app}")
    if observation.window:
        parts.append(f"Window: {observation.window}")
    text = (observation.text or "").strip()
    if text:
        parts.append("Accessible text:\n" + text[:2000])
    if last_error:
        parts.append(f"The last turn failed: {last_error}")
    return "\n".join(parts)


def parse_lines(text: str) -> list[str]:
    """Return the non-empty command lines from a model reply."""
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("```"):
            continue
        lines.append(line)
    return lines


def parse_line(line: str) -> tuple[str, Action | None, str | None]:
    """Return (kind, action, summary). Raise ValueError on a bad line."""
    try:
        parts = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"bad quoting: {exc}") from exc
    if not parts:
        raise ValueError("empty command")
    verb = parts[0].casefold()
    if verb == "done":
        return "done", None, " ".join(parts[1:])
    if verb == "focus":
        return "action", Action("focus", target=parts[1] if len(parts) > 1 else None), None
    if verb == "click":
        if len(parts) == 3:
            try:
                return "action", Action("click", x=int(parts[1]), y=int(parts[2])), None
            except ValueError as exc:
                raise ValueError(f"click needs numbers: {line!r}") from exc
        if len(parts) == 2:
            return "action", Action("click", target=parts[1]), None
        raise ValueError(f"click needs X Y or an element name: {line!r}")
    if verb == "type":
        if len(parts) < 2:
            raise ValueError(f"type needs text: {line!r}")
        return "action", Action("type", value=" ".join(parts[1:])), None
    if verb == "key":
        if len(parts) != 2:
            raise ValueError(f"key needs one key: {line!r}")
        return "action", Action("key", value=parts[1]), None
    if verb == "wait":
        if len(parts) != 2:
            raise ValueError(f"wait needs milliseconds: {line!r}")
        try:
            return "action", Action("wait", timeout_s=int(parts[1]) / 1000), None
        except ValueError as exc:
            raise ValueError(f"wait needs milliseconds: {line!r}") from exc
    if verb == "capture":
        if len(parts) != 2:
            raise ValueError(f"capture needs a name: {line!r}")
        return "action", Action("capture", value=parts[1]), None
    raise ValueError(f"unknown command: {line!r}")


def run_goal(goal: str, session: Session, ask, out_dir: str = "figures",
             max_turns: int = 8, budget: Budget | None = None,
             allow_destructive: bool | None = None, log=print) -> PlanResult:
    """Run or re-plan until done, blocked, or the turn limit is reached."""
    result = PlanResult()
    controller = Controller(session, budget, out_dir=out_dir, log=log,
                            allow_destructive=allow_destructive)
    last_error = None
    status.ensure_overlay()
    status.finish_on_exit("The task stopped before it finished")
    status.update("thinking", "Thinking about what to do next")

    for turn in range(1, max_turns + 1):
        result.turns = turn
        status.update("thinking", "Thinking about what to do next")
        try:
            session.guard.check()
            status.update("working", "Looking at the screen")
            observation = session.observe({Capability.SCREENSHOT})
        except StopError as exc:
            status.update("waiting", "Stopping as you asked", step=None, total=None)
            result.reason = f"stopped: {exc}"
            return result
        image = observation.screenshot.read_bytes() if observation.screenshot else None
        prompt = build_prompt(goal, observation, last_error)
        try:
            reply = ask(prompt, image)
        except Exception as exc:  # noqa: BLE001 - report a model error
            status.update("error", "I could not reach the model", step=None, total=None)
            result.reason = f"model error: {exc}"
            return result

        actions: list[Action] = []
        summary = None
        try:
            for line in parse_lines(reply):
                kind, action, done_summary = parse_line(line)
                if kind == "done":
                    summary = done_summary
                    break
                if action is not None:
                    actions.append(action)
        except ValueError as exc:
            last_error = str(exc)
            continue

        if summary is not None:
            status.update("done", "Finished — the task is done", step=None, total=None)
            result.success = True
            result.summary = summary
            result.reason = ""
            return result
        if not actions:
            last_error = "the reply had no command"
            continue

        turn_result = controller.run(actions)
        result.steps.extend(step.__dict__ for step in turn_result.steps)
        result.figures.extend(turn_result.figures)
        if turn_result.success:
            last_error = None
            continue
        if turn_result.reason.startswith(STOP_PREFIXES):
            result.reason = turn_result.reason
            return result
        last_error = turn_result.reason

    status.update("error", "I could not finish the task in time", step=None, total=None)
    result.reason = f"no done after {max_turns} turns"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="autonomous-plan", description="Plan and run actions with a model"
    )
    parser.add_argument("--goal", required=True)
    parser.add_argument("--app", required=True, help="app name from the cheatsheet")
    parser.add_argument("--out", default="figures")
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument("--allow-destructive", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    ask = provider_from_env("PLANNER")
    if ask is None:
        sys.exit("planner: set PLANNER_API_URL, PLANNER_API_KEY, and PLANNER_MODEL")

    config = get_app_config(args.app)
    config.setdefault("app_name", args.app)
    session = Session(build_backends(config, args.out))
    session.guard.reset()
    previous_handlers = install_signal_handlers(session.guard)
    try:
        with desktop_lock("planner"):
            result = run_goal(
                args.goal, session, ask, out_dir=args.out,
                max_turns=args.max_turns,
                allow_destructive=True if args.allow_destructive else None,
            )
    except ToolError as exc:
        sys.exit(str(exc))
    finally:
        session.cleanup()
        restore_signal_handlers(previous_handlers)
    print(json.dumps(result.to_dict(), ensure_ascii=False))
    if not result.success:
        sys.exit(1)


if __name__ == "__main__":
    main()
