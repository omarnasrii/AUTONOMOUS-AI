"""Light planning loop: a model picks commands, the runner checks and runs them.

The loop observes the screen, asks the model for one command per line, and
runs the lines through the same Controller. The stop guard, the destructive
check, and the stale-state guard stay in force. Set PLANNER_API_URL,
PLANNER_API_KEY, and PLANNER_MODEL to use an OpenAI-compatible model.
"""
from __future__ import annotations

import argparse
import io
import json
import shlex
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import providers, status
from .backends.base import Action, Capability, Observation
from .cheatsheet import get_app_config
from .controller import Budget, Controller
from .errors import StopError, ToolError
from .lock import desktop_lock
from .plan import dump_plan, parse_plan
from .safety import is_destructive
from .session import Session
from .stop import install_signal_handlers, restore_signal_handlers
from .tp import build_backends

PROMPT = (
    "You control a desktop application through a small command language.\n"
    "Reply with one command per line. Do not add prose or code fences.\n"
    "Commands:\n"
    '  focus "window"        focus a window by name\n'
    '  open "app"            open an app from the cheatsheet\n'
    "  click X Y             click at screenshot pixels\n"
    '  click "element"       click an accessible element by name\n'
    '  type "text"           type text\n'
    "  key Return            press a key\n"
    "  scroll down 3         scroll with PageDown or PageUp\n"
    "  drag X1 Y1 X2 Y2      drag from one point to another\n"
    '  run "cmd"             run a shell command\n'
    "  wait 1000             wait milliseconds\n"
    '  verify "text"         check that the text is visible\n'
    '  capture "name"        save a validated figure\n'
    '  done "summary"        finish the task\n'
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
    proofs: list[str] = field(default_factory=list)
    timings: list[dict] = field(default_factory=list)
    planned: list[dict] = field(default_factory=list)
    recorded: list[Action] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "summary": self.summary,
            "reason": self.reason,
            "turns": self.turns,
            "figures": self.figures,
            "steps": self.steps,
            "proofs": self.proofs,
            "timings": self.timings,
            "planned": self.planned,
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
        if len(parts) < 2:
            raise ValueError(f"focus needs a window name: {line!r}")
        return "action", Action("focus", target=parts[1]), None
    if verb == "open":
        if len(parts) != 2:
            raise ValueError(f"open needs an app name: {line!r}")
        return "action", Action("open", target=parts[1]), None
    if verb == "run":
        if len(parts) < 2:
            raise ValueError(f"run needs a command: {line!r}")
        return "action", Action("run", value=" ".join(parts[1:])), None
    if verb == "verify":
        if len(parts) < 2:
            raise ValueError(f"verify needs text: {line!r}")
        return "action", Action("verify", value=" ".join(parts[1:])), None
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
    if verb == "scroll":
        if len(parts) not in (2, 3):
            raise ValueError(f"scroll needs up or down and an optional count: {line!r}")
        direction = parts[1].casefold()
        if direction not in ("up", "down"):
            raise ValueError(f"scroll needs up or down: {line!r}")
        count = parts[2] if len(parts) == 3 else "1"
        if not count.isdigit() or int(count) < 1:
            raise ValueError(f"scroll needs a positive count: {line!r}")
        return "action", Action("scroll", target=direction, value=count), None
    if verb == "drag":
        if len(parts) != 5:
            raise ValueError(f"drag needs X1 Y1 X2 Y2: {line!r}")
        try:
            x1, y1, x2, y2 = (int(part) for part in parts[1:])
        except ValueError as exc:
            raise ValueError(f"drag needs numbers: {line!r}") from exc
        return "action", Action("drag", x=x1, y=y1, x2=x2, y2=y2), None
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


def prepare_image(image: bytes, meta: dict | None = None,
                  window_only: bool = False,
                  masks: list[tuple[int, int, int, int]] | None = None) -> bytes:
    """Crop the prompt image to the window and paint black masks."""
    if not window_only and not masks:
        return image
    from PIL import Image, ImageDraw

    with Image.open(io.BytesIO(image)) as source:
        picture = source.convert("RGB")
    if window_only and meta:
        rect = meta.get("rect")
        if isinstance(rect, (list, tuple)) and len(rect) == 4:
            x, y, w, h = (int(value) for value in rect)
            inside = (
                w > 0 and h > 0 and x >= 0 and y >= 0
                and x + w <= picture.width and y + h <= picture.height
            )
            if inside and (w, h) != picture.size:
                picture = picture.crop((x, y, x + w, y + h))
    if masks:
        draw = ImageDraw.Draw(picture)
        for region in masks:
            x, y, w, h = (int(value) for value in region)
            draw.rectangle([x, y, x + w, y + h], fill=(0, 0, 0))
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


def run_goal(goal: str, session: Session, ask, out_dir: str = "figures",
             max_turns: int = 8, budget: Budget | None = None,
             allow_destructive: bool | None = None, log=print,
             dry_run: bool = False, window_only: bool = False,
             masks: list[tuple[int, int, int, int]] | None = None) -> PlanResult:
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
        timing: dict = {"turn": turn}
        status.update("thinking", "Thinking about what to do next")
        observed_at = time.monotonic()
        try:
            session.guard.check()
            status.update("working", "Looking at the screen")
            observation = session.observe({Capability.SCREENSHOT})
        except StopError as exc:
            status.update("waiting", "Stopping as you asked", step=None, total=None)
            result.reason = f"stopped: {exc}"
            return result
        timing["observe_ms"] = round((time.monotonic() - observed_at) * 1000, 1)
        image = observation.screenshot.read_bytes() if observation.screenshot else None
        if image is not None:
            image = prepare_image(image, observation.meta, window_only, masks)
        prompt = build_prompt(goal, observation, last_error)
        asked_at = time.monotonic()
        try:
            reply = ask(prompt, image)
        except Exception as exc:
            status.update("error", "I could not reach the model", step=None, total=None)
            result.reason = f"model error: {exc}"
            return result
        timing["model_ms"] = round((time.monotonic() - asked_at) * 1000, 1)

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
            result.timings.append(timing)
            last_error = str(exc)
            continue

        if dry_run:
            result.planned = [
                {
                    "kind": action.kind,
                    "target": action.target,
                    "value": action.value,
                    "destructive": is_destructive(action),
                }
                for action in actions
            ]
            result.summary = summary or ""
            result.reason = "dry run: nothing was run"
            result.timings.append(timing)
            return result

        turn_error = None
        if actions:
            actions_at = time.monotonic()
            turn_result = controller.run(actions)
            timing["actions_ms"] = round((time.monotonic() - actions_at) * 1000, 1)
            timing["verify_ms"] = round(
                sum(
                    step.duration_ms for step in turn_result.steps
                    if step.kind in ("capture", "verify")
                ),
                1,
            )
            result.steps.extend(step.__dict__ for step in turn_result.steps)
            result.figures.extend(turn_result.figures)
            if turn_result.success:
                result.recorded.extend(actions)
                result.proofs.extend(
                    f"capture:{Path(path).stem}" for path in turn_result.figures
                )
                result.proofs.extend(
                    f"verify:{action.value}" for action in actions
                    if action.kind == "verify"
                )
            elif turn_result.reason.startswith(STOP_PREFIXES):
                result.timings.append(timing)
                result.reason = turn_result.reason
                return result
            else:
                turn_error = turn_result.reason
        result.timings.append(timing)

        if summary is not None:
            if turn_error is not None:
                last_error = turn_error
                continue
            if not actions and last_error is not None:
                continue
            if not result.proofs:
                last_error = "done needs proof: capture a figure or run verify first"
                continue
            status.update("done", "Finished — the task is done", step=None, total=None)
            result.success = True
            result.summary = summary
            result.reason = ""
            return result
        if not actions:
            last_error = "the reply had no command"
            continue
        last_error = turn_error

    status.update("error", "I could not finish the task in time", step=None, total=None)
    result.reason = f"no done after {max_turns} turns"
    return result


def step_from_action(action: Action) -> dict | None:
    """Turn one planner action into a plan.json step."""
    if action.kind == "focus":
        return {"action": "focus", "target": {"window": action.target}}
    if action.kind == "click":
        if action.x is not None and action.y is not None:
            return {"action": "click", "target": {"x": action.x, "y": action.y}}
        return {"action": "click", "target": {"selector": action.target}}
    if action.kind in ("type", "key", "verify"):
        return {"action": action.kind, "value": action.value}
    if action.kind == "scroll":
        return {
            "action": "scroll",
            "target": {"direction": action.target or "down"},
            "value": action.value or "1",
        }
    if action.kind == "drag":
        return {
            "action": "drag",
            "target": {"x": action.x, "y": action.y, "x2": action.x2, "y2": action.y2},
        }
    if action.kind == "wait":
        return {"action": "wait", "timeout_s": action.timeout_s}
    if action.kind == "run":
        return {"action": "run", "cmd": action.value}
    if action.kind == "open":
        return {"action": "open", "app": action.target}
    if action.kind == "capture":
        return {
            "action": "capture",
            "name": action.value,
            "expect": [{"kind": "not_blank"}],
        }
    return None


def plan_from_result(goal: str, app: str, result: PlanResult) -> dict:
    """Build a replayable plan from the actions of a successful run."""
    steps: list[dict] = []
    evidence: list[str] = []
    seen: set[str] = set()
    for action in result.recorded:
        step = step_from_action(action)
        if step is None:
            continue
        if step["action"] == "capture":
            name = step["name"]
            if name in seen:
                continue
            seen.add(name)
            evidence.append(name)
        steps.append(step)
    if not steps:
        raise ValueError("planner: the run recorded no actions to save")
    return {
        "version": 1,
        "tp": {"title": goal},
        "apps": [{"name": app}],
        "consignes": [{
            "id": "1",
            "title": goal,
            "steps": steps,
            "evidence": evidence,
        }],
    }


def save_plan(goal: str, app: str, result: PlanResult,
              path: str | Path) -> tuple[Path, Path]:
    """Validate and write plan.json and run.json for a successful run."""
    data = plan_from_result(goal, app, result)
    parsed = parse_plan(data)
    target = Path(path)
    if target.suffix != ".json":
        target = target / "plan.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump_plan(parsed), encoding="utf-8")
    run_path = target.parent / "run.json"
    run_path.write_text(
        json.dumps(
            {"goal": goal, "app": app, **result.to_dict()},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    return target, run_path


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="autonomous-plan", description="Plan and run actions with a model"
    )
    parser.add_argument("--goal", required=True)
    parser.add_argument("--app", required=True, help="app name from the cheatsheet")
    parser.add_argument("--out", default="figures")
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument("--allow-destructive", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the parsed actions and run nothing")
    parser.add_argument("--save-plan", default=None, metavar="PATH",
                        help="write a replayable plan.json after a successful run")
    parser.add_argument("--window-only", action="store_true",
                        help="crop the prompt image to the app window")
    parser.add_argument("--mask", nargs=4, type=int, action="append", default=None,
                        metavar=("X", "Y", "W", "H"),
                        help="paint a black box over this region in the prompt image")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    ask = provider_from_env("PLANNER")
    if ask is None:
        sys.exit("planner: set PLANNER_API_URL, PLANNER_API_KEY, and PLANNER_MODEL")

    config = get_app_config(args.app)
    config.setdefault("app_name", args.app)
    session = Session(build_backends(config, args.out))
    session.guard.reset()
    masks = (
        [(region[0], region[1], region[2], region[3]) for region in args.mask]
        if args.mask else None
    )
    previous_handlers = install_signal_handlers(session.guard)
    try:
        with desktop_lock("planner"):
            result = run_goal(
                args.goal, session, ask, out_dir=args.out,
                max_turns=args.max_turns,
                allow_destructive=True if args.allow_destructive else None,
                dry_run=args.dry_run,
                window_only=args.window_only,
                masks=masks,
            )
    except ToolError as exc:
        sys.exit(str(exc))
    finally:
        session.cleanup()
        restore_signal_handlers(previous_handlers)
    data = result.to_dict()
    if args.save_plan and result.success:
        try:
            plan_path, run_path = save_plan(args.goal, args.app, result, args.save_plan)
        except (ValueError, TypeError) as exc:
            sys.exit(f"planner: {exc}")
        data["plan"] = str(plan_path)
        data["run"] = str(run_path)
    print(json.dumps(data, ensure_ascii=False))
    if args.dry_run:
        return
    if not result.success:
        sys.exit(1)


if __name__ == "__main__":
    main()
