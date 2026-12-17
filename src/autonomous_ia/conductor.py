"""Conductor: one workflow for plan, manual report, and build stages."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from slugify import slugify

from . import build_report, report_lint, status, tp
from .cheatsheet import load_cheatsheet
from .errors import ToolError
from .lifecycle import close as close_app
from .lifecycle import ensure_open, preflight_window_titles
from .lock import DesktopBusy, desktop_lock
from .manifest import verify_manifest
from .plan import load_plan, plan_hints
from .plan_templates import template_names
from .safety import is_destructive


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_task(report: Path, data: dict) -> dict:
    data = {**data, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    path = report / "task.json"
    tmp = path.with_name("task.json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return data


def _say(report: Path, state: str, phrase: str, log) -> None:
    status.update(state, phrase, step=None, total=None, report=str(report))
    if log is not None:
        log(f"[status] {phrase}")


def _sha(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _input_files() -> list[str]:
    root = Path("input")
    if not root.is_dir():
        return []
    return sorted(
        str(p.relative_to(root)) for p in root.rglob("*")
        if p.is_file() and p.name != ".gitkeep"
    )[:50]


def _available_apps() -> list[str]:
    named = set(load_cheatsheet().keys())
    named.update({"konsole", "packet-tracer", "mysql-workbench", "vscode", "browser"})
    return sorted(named)


def _outputs_exist(task: dict) -> bool:
    return bool(task.get("pdf")) and bool(task.get("docx")) \
        and Path(task["pdf"]).is_file() and Path(task["docx"]).is_file()


def _failed(report: Path, stage: str, reason: str, log, *, extra: dict | None = None,
            state: str = "error", phrase: str | None = None) -> dict:
    if phrase is None:
        phrase = "Something went wrong" if state == "error" else "Waiting for your OK"
    _say(report, state, phrase, log)
    data = {"success": False, "stage": stage, "reason": reason, "report_dir": str(report)}
    if extra:
        data.update(extra)
    return _write_task(report, data)


def _lint_build_replay(report: Path, task: dict, title: str, output_dir, log) -> dict:
    rapport = report / "rapport.md"
    _say(report, "thinking", "Checking the report wording", log)
    problems = report_lint.lint_file(rapport) if rapport.is_file() else ["rapport.md is missing"]
    if problems:
        task = {**task, "success": False, "stage": "lint_failed",
                "reason": "The report has wording or front-matter problems.",
                "lint_problems": problems, "report_dir": str(report)}
        task["stages"] = {**task.get("stages", {}), "last": "lint_failed"}
        _say(report, "waiting", "The report needs a small fix before I can build it", log)
        return _write_task(report, task)

    _say(report, "working", "Building the PDF and Word files", log)
    out_dir = Path(output_dir).resolve() if output_dir else Path.cwd() / "output"
    name = slugify(title) or report.name
    try:
        build_report.build(str(report), quiet=True, output_dir=str(out_dir), name=name)
    except (SystemExit, ToolError, OSError, ValueError) as exc:
        reason = str(exc) or "the build failed"
        task = {**task, "success": False, "stage": "build_failed",
                "reason": reason, "report_dir": str(report)}
        task["stages"] = {**task.get("stages", {}), "last": "build_failed"}
        _say(report, "error", "Something went wrong while building the files", log)
        return _write_task(report, task)

    pdf = out_dir / f"{name}.pdf"
    docx = out_dir / f"{name}.docx"
    if not (pdf.is_file() and docx.is_file()):
        task = {**task, "success": False, "stage": "build_failed",
                "reason": "the build did not produce the PDF and DOCX",
                "report_dir": str(report)}
        task["stages"] = {**task.get("stages", {}), "last": "build_failed"}
        _say(report, "error", "Something went wrong while building the files", log)
        return _write_task(report, task)

    _say(report, "thinking", "Checking the screenshots still match the run", log)
    replay_problems = []
    run_json = report / "run.json"
    if run_json.is_file():
        try:
            replay_problems = verify_manifest(run_json, report)
        except (OSError, ValueError, TypeError) as exc:
            replay_problems = [str(exc)]
    if replay_problems:
        task = {**task, "success": False, "stage": "replay_failed",
                "reason": "the figure check failed", "replay_problems": replay_problems,
                "pdf": str(pdf), "docx": str(docx), "report_dir": str(report)}
        task["stages"] = {**task.get("stages", {}), "last": "replay_failed"}
        _say(report, "error", "The screenshots changed after the run", log)
        return _write_task(report, task)

    task = {**task, "success": True, "stage": "done", "reason": "",
            "message": "Finished — your report is ready", "report_dir": str(report),
            "pdf": str(pdf), "docx": str(docx)}
    task["stages"] = {**task.get("stages", {}), "last": "done", "build": "passed", "replay": "passed"}
    _say(report, "done", "Finished — your report is ready", log)
    return _write_task(report, task)


def task(report_dir, plan_path=None, goal=None, allow_destructive=None,
         output_dir=None, log=print) -> dict:
    """Run or resume the whole workflow for a report folder."""
    report = Path(report_dir).resolve()
    report.mkdir(parents=True, exist_ok=True)
    plan_file = Path(plan_path).resolve() if plan_path else report / "plan.json"
    previous = _read(report / "task.json")
    goal = goal or previous.get("goal") or ""
    if allow_destructive is None:
        allow_destructive = os.environ.get("AUTONOMOUS_IA_ALLOW_DESTRUCTIVE") == "1"
    status.ensure_overlay()
    status.finish_on_exit("The task stopped before it finished")
    try:
        with desktop_lock(f"task {report.name}"):
            return _task_locked(report, plan_file, goal, allow_destructive,
                                output_dir, previous, log)
    except DesktopBusy as exc:
        return _failed(report, "blocked", str(exc), log,
                       state="waiting", phrase="Another run is using the desktop")


def _task_locked(report: Path, plan_file: Path, goal: str, allow_destructive: bool,
                 output_dir, previous: dict, log) -> dict:
    base: dict[str, Any] = {
        "goal": goal, "report_dir": str(report), "plan": str(plan_file),
        "plan_sha256": _sha(plan_file),
    }
    if not plan_file.is_file():
        if (report / "rapport.md").is_file():
            task_data = {**base, "stages": {}}
            return _lint_build_replay(report, task_data, report.name, output_dir, log)
        _say(report, "waiting", "I need a plan before I can start", log)
        return _failed(
            report, "needs_plan", "Write plan.json for this report.",
            log, extra={"input_files": _input_files(), "apps": _available_apps(),
                        "templates": template_names()},
            state="waiting", phrase="I need a plan before I can start",
        )

    try:
        plan = load_plan(plan_file)
    except (ValueError, TypeError) as exc:
        return _failed(report, "plan_invalid", str(exc), log, extra=base,
                       state="waiting", phrase="The plan has a problem")

    base["plan_sha256"] = _sha(plan_file)
    base["hints"] = plan_hints(plan)
    try:
        actions = tp.plan_actions(plan)
        configs = tp.all_app_configs(plan)
    except (ValueError, TypeError) as exc:
        return _failed(report, "plan_invalid", str(exc), log, extra=base,
                       state="waiting", phrase="The plan has a problem")
    config = next(iter(configs.values()))
    has_open = any(
        step.action == "open"
        for consigne in plan.consignes for step in consigne.steps
    )

    blocked = [
        {"kind": action.kind, "value": action.value}
        for action in actions if is_destructive(action)
    ]
    if blocked and not allow_destructive:
        return _failed(
            report, "needs_approval",
            "The plan has actions that need your approval.",
            log, extra={**base, "needs_approval": blocked},
            state="waiting",
            phrase="Waiting for your OK before doing something destructive",
        )

    # Resume after a lint/build fix without overwriting rapport.md.
    if previous.get("plan_sha256") == base["plan_sha256"]:
        last = previous.get("stages", {}).get("last")
        if last == "done" and _outputs_exist(previous):
            return {**previous, "success": True, "stages": previous.get("stages", {}), "resumed": True}
        if last in ("lint_failed", "build_failed") and (report / "rapport.md").is_file() \
                and (report / "run.json").is_file():
            return _lint_build_replay(report, {**previous, **base}, plan.title, output_dir, log)

    _say(report, "thinking", "Checking the plan before I start", log)
    out = report / "figures"
    launcher = None
    record = None
    try:
        app_label = config.get("app_name") or config.get("name") or "the app"
        if not has_open:
            _say(report, "thinking", f"Getting {app_label} ready", log)
            try:
                launcher, record = ensure_open(config, out, log=log)
            except ToolError as exc:
                return _failed(report, "app_error", str(exc), log, extra=base,
                               state="error", phrase=f"Could not open {app_label}")
        window_issue = preflight_window_titles(configs)
        if window_issue:
            return _failed(report, "app_error", window_issue, log, extra=base,
                           state="error",
                           phrase=f"Could not find the window for {app_label}")

        _say(report, "working", "Running the plan and taking the screenshots", log)
        result = tp.run_plan(
            plan, out_dir=str(out), report_dir=str(report),
            log=log, allow_destructive=allow_destructive, finish=False,
        )
        if not result.get("success"):
            reason = result.get("reason", "the plan stopped")
            state = "waiting" if reason.startswith("needs confirmation") else "error"
            phrase = ("Waiting for your OK before doing something destructive"
                      if state == "waiting" else "The plan stopped before it finished")
            return _failed(
                report, "run_failed", reason, log,
                extra={**base, "steps": result.get("steps"), "figures": result.get("figures")},
                state=state, phrase=phrase,
            )
        task_data = {
            **base,
            "stages": {"validate": "passed", "run": "passed", "author": "passed"},
            "figures": result.get("figures"),
            "evidence": result.get("evidence"),
            "manifest": result.get("manifest"),
            "rapport": result.get("report"),
        }
        return _lint_build_replay(report, task_data, plan.title, output_dir, log)
    finally:
        close_app(launcher, record)


def show_status(report_dir) -> dict:
    report = Path(report_dir).resolve()
    return {
        "task": _read(report / "task.json"),
        "live_status": status.read(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="autonomous task",
        description="Run or resume the whole TP workflow for a report folder.",
    )
    parser.add_argument("--report", required=True, help="report folder (for example tps/tp3)")
    parser.add_argument("--plan", default=None, help="plan.json path (default: <report>/plan.json)")
    parser.add_argument("--goal", default=None, help="short plain-language goal")
    parser.add_argument("--output-dir", default=None, help="PDF and DOCX folder (default: ./output)")
    parser.add_argument("--allow-destructive", action="store_true",
                        help="allow destructive actions in the plan")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    result = task(
        args.report, plan_path=args.plan, goal=args.goal,
        allow_destructive=True if args.allow_destructive else None,
        output_dir=args.output_dir,
    )
    print(json.dumps(result, ensure_ascii=False))
    if not result.get("success"):
        raise SystemExit(1)


def status_main(argv=None):
    parser = argparse.ArgumentParser(prog="autonomous status")
    parser.add_argument("--report", required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    print(json.dumps(show_status(args.report), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        status_main(sys.argv[2:])
    else:
        main()
