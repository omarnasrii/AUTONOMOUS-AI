"""Validate, run, author, and replay a TP plan.

The plan is checked before any app starts. A run collects figures, an evidence
file, and a run manifest. The old ``autonomous-run-tp`` command stays unchanged.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import author, status
from .backends.atspi import AtspiBackend
from .backends.base import Action, Backend
from .backends.cdp import CdpBackend
from .backends.pixel import PixelBackend
from .cheatsheet import get_app_config
from .controller import Budget, Controller, expand_actions
from .errors import ToolError
from .evidence import read_evidence, write_evidence
from .lock import desktop_lock
from .manifest import verify_manifest, write_manifest
from .plan import TpPlan, load_plan, parse_plan, plan_hints
from .safety import is_destructive
from .session import Session
from .stop import StopGuard, install_signal_handlers, restore_signal_handlers


def plan_actions(plan: TpPlan) -> list[Action]:
    """Turn plan steps into controller actions. Raise on an unsupported step."""
    actions = []
    for consigne in plan.consignes:
        for step in consigne.steps:
            where = f"consigne {consigne.id}"
            if step.action == "capture":
                actions.append(Action("capture", value=step.name, expect=step.expect, app=step.app))
            elif step.action == "wait":
                actions.append(Action("wait", timeout_s=float(step.timeout_s), app=step.app))
            elif step.action == "focus":
                actions.append(Action("focus", target=(step.target or {}).get("window"), app=step.app))
            elif step.action == "click":
                target = step.target or {}
                actions.append(
                    Action("click", target=target.get("selector"),
                           x=target.get("x"), y=target.get("y"), app=step.app)
                )
            elif step.action in ("type", "key", "verify"):
                actions.append(Action(step.action, value=step.value, app=step.app))
            elif step.action == "scroll":
                direction = (step.target or {}).get("direction")
                actions.append(Action("scroll", target=direction, value=step.value, app=step.app))
            elif step.action == "drag":
                target = step.target or {}
                actions.append(
                    Action("drag", x=target.get("x"), y=target.get("y"),
                           x2=target.get("x2"), y2=target.get("y2"), app=step.app)
                )
            elif step.action == "run":
                actions.append(Action("run", value=step.cmd, timeout_s=float(step.timeout_s)))
            elif step.action == "open":
                actions.append(Action("open", target=step.app, value=json.dumps(step.target or {})))
            else:
                raise ValueError(f"{where}: action {step.action!r} is not runnable")
    return actions


def app_config(plan: TpPlan) -> dict:
    """Read the first app and its cheatsheet values. One app per run for now."""
    if not plan.apps:
        raise ValueError("plan: an 'apps' entry is required to run")
    if len(plan.apps) > 1:
        raise ValueError(
            "plan: this runner drives one app per run. Split the plan by app."
        )
    app = plan.apps[0]
    config = get_app_config(app.get("name", ""))
    merged = {**config, **{key: value for key, value in app.items() if key != "launcher"}}
    merged.setdefault("app_name", app.get("name", ""))
    return merged


def all_app_configs(plan: TpPlan) -> dict[str, dict]:
    """Read every app entry and merge its cheatsheet values."""
    if not plan.apps:
        raise ValueError("plan: an 'apps' entry is required to run")
    configs: dict[str, dict] = {}
    for index, app in enumerate(plan.apps):
        name = str(app.get("name") or app.get("adapter") or f"app{index + 1}")
        config = get_app_config(name)
        merged = {**config, **{key: value for key, value in app.items() if key != "launcher"}}
        merged.setdefault("app_name", app.get("name") or name)
        merged["name"] = name
        configs[name] = merged
    return configs


def build_backends(config: dict, out_dir: str | Path) -> list[Backend]:
    name = config.get("app_name") or config.get("name", "app")
    backends: list[Backend] = []
    port = config.get("cdp_port")
    if port:
        backends.append(CdpBackend(int(port), out_dir))
    backends.append(AtspiBackend(name))
    window = config.get("window_match") or name
    backends.append(PixelBackend(window, config.get("caption"), out_dir, app_name=name))
    return backends


def _deployment(plan: TpPlan, config: dict) -> dict:
    return {
        "apps": [{
            "name": config.get("app_name"),
            "container": config.get("container"),
            "binary": config.get("binary"),
            "window_match": config.get("window_match"),
        }],
        "display": config.get("display") or "wayland",
    }


def run_plan(plan: TpPlan, out_dir: str = "figures", budget: Budget | None = None,
             report_dir: str | None = None, log=print,
             allow_destructive: bool | None = None, finish: bool = True) -> dict:
    configs = all_app_configs(plan)
    first_name = next(iter(configs))
    config = configs[first_name]
    actions = expand_actions(plan_actions(plan))
    out = Path(out_dir)
    started_at = datetime.now(timezone.utc)
    started = time.monotonic()
    budget = budget or Budget()
    status.ensure_overlay()
    status.finish_on_exit("The plan stopped before it finished")
    if report_dir:
        status.update("working", "Running the plan and taking the screenshots",
                      step=None, total=None, report=str(report_dir))
    else:
        status.update("working", "Running the plan and taking the screenshots",
                      step=None, total=None)

    guard = StopGuard()
    guard.reset()
    previous_handlers = install_signal_handlers(guard)
    first_backends = build_backends(config, out)
    session = Session(first_backends, deadline_s=budget.max_seconds, guard=guard,
                      configs=configs, out_dir=str(out), current_app=first_name)
    session.app_backends[first_name] = first_backends
    controller = Controller(
        session, budget, out_dir=str(out), log=log,
        allow_destructive=allow_destructive,
    )
    try:
        result = controller.run(actions, window=config.get("app_name"))
    finally:
        session.cleanup()
        restore_signal_handlers(previous_handlers)
    duration = time.monotonic() - started

    evidence = []
    for sidecar in sorted(out.glob("*.evidence.json")):
        evidence.extend(read_evidence(sidecar))
    evidence_path = out.parent / "evidence.jsonl"
    if evidence:
        write_evidence(evidence_path, evidence)

    report_path = None
    if report_dir and result.success:
        report_path = author.write_report(plan, evidence, report_dir)

    manifest = {
        "version": 1,
        "title": plan.title,
        "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_s": round(duration, 1),
        "actions": [
            {
                "kind": action.kind,
                "target": action.target,
                "value": action.value,
                "duration_ms": result.steps[i].duration_ms if i < len(result.steps) else None,
            }
            for i, action in enumerate(actions)
        ],
        "retries": result.retries,
        "figures": [
            {"figure": record.figure, "verdict": record.verdict, "sha256": record.sha256}
            for record in evidence
        ],
        "evidence": str(evidence_path) if evidence else None,
        "report": str(report_path) if report_path else None,
        "deployment": _deployment(plan, config),
        "orphans": session.orphans,
    }
    manifest_path = write_manifest(out.parent / "run.json", manifest)
    if finish:
        if result.success:
            status.update("done", "Finished — your report is ready", step=None, total=None)
        elif result.reason.startswith("needs confirmation"):
            status.update("waiting", "Waiting for your OK before doing something destructive", step=None, total=None)
        else:
            status.update("error", "The plan stopped before it finished", step=None, total=None)

    return {
        "success": result.success,
        "reason": result.reason,
        "figures": result.figures,
        "retries": result.retries,
        "evidence": str(evidence_path) if evidence else None,
        "report": str(report_path) if report_path else None,
        "manifest": str(manifest_path),
        "steps": [step.__dict__ for step in result.steps],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="autonomous-tp", description="Validate and run a TP plan"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="check a plan.json")
    validate.add_argument("--plan", required=True)

    template = sub.add_parser("template", help="write a starter plan.json for an app")
    template.add_argument("--app", required=True)
    template.add_argument("--report", required=True)
    template.add_argument("--title", default=None)
    template.add_argument("--force", action="store_true", help="replace an existing plan.json")

    run = sub.add_parser("run", help="run a plan and collect figures")
    run.add_argument("--plan", required=True)
    run.add_argument("--out", default=None, help="figure directory")
    run.add_argument("--report", default=None, help="report folder for rapport.md")
    run.add_argument("--max-seconds", type=float, default=1800)
    run.add_argument("--dry-run", action="store_true", help="print the actions, run nothing")
    run.add_argument("--allow-destructive", action="store_true",
                     help="allow actions that send, delete, or change credentials")

    write = sub.add_parser("author", help="write rapport.md from verified evidence")
    write.add_argument("--plan", required=True)
    write.add_argument("--report", required=True)

    replay = sub.add_parser("replay", help="re-check a recorded run")
    replay.add_argument("--run", required=True, help="path to run.json")
    replay.add_argument("--report", default=None, help="report folder that holds figures")

    lint = sub.add_parser("lint", help="lint a report folder")
    lint.add_argument("--report", required=True, help="folder that holds rapport.md")

    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if args.command == "lint":
        from .report_lint import lint_file

        source = Path(args.report) / "rapport.md"
        if not source.is_file():
            sys.exit(f"autonomous-tp: {source} not found")
        problems = lint_file(source)
        print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False))
        if problems:
            sys.exit(1)
        return

    try:
        if args.command == "replay":
            problems = verify_manifest(args.run, args.report)
            print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False))
            if problems:
                sys.exit(1)
            return

        if args.command == "template":
            from .plan import dump_plan
            from .plan_templates import build_template

            template_plan = parse_plan(build_template(args.app, args.title))
            report = Path(args.report)
            report.mkdir(parents=True, exist_ok=True)
            path = report / "plan.json"
            if path.exists() and not args.force:
                raise ValueError(f"{path} already exists; pass --force to replace it")
            path.write_text(dump_plan(template_plan), encoding="utf-8")
            print(json.dumps({
                "ok": True,
                "plan": str(path),
                "apps": [app.get("name") for app in template_plan.apps],
                "hints": plan_hints(template_plan),
            }, ensure_ascii=False))
            return

        plan = load_plan(args.plan)

        if args.command == "validate":
            actions = plan_actions(plan)
            destructive = [action.value for action in actions if is_destructive(action)]
            print(json.dumps({
                "ok": True,
                "title": plan.title,
                "consignes": len(plan.consignes),
                "actions": len(actions),
                "destructive": destructive,
                "hints": plan_hints(plan),
            }, ensure_ascii=False))
            return

        if args.command == "author":
            records = read_evidence(Path(args.report) / "evidence.jsonl")
            path = author.write_report(plan, records, args.report)
            print(json.dumps({"ok": True, "report": str(path)}, ensure_ascii=False))
            return

        actions = plan_actions(plan)
        if args.dry_run:
            print(json.dumps({
                "dry_run": True,
                "title": plan.title,
                "actions": [
                    {"kind": action.kind, "target": action.target, "value": action.value}
                    for action in actions
                ],
            }, ensure_ascii=False))
            return

        out = args.out or (str(Path(args.report) / "figures") if args.report else "figures")
        with desktop_lock(f"plan {plan.title}"):
            result = run_plan(plan, out, Budget(max_seconds=args.max_seconds),
                              report_dir=args.report,
                              allow_destructive=True if args.allow_destructive else None)
        print(json.dumps(result, ensure_ascii=False))
        if not result["success"]:
            sys.exit(1)
    except (ToolError, ValueError, TypeError) as exc:
        sys.exit(f"autonomous-tp: {exc}")


if __name__ == "__main__":
    main()
