"""One CLI and capability catalog for the agent-facing tools."""
from __future__ import annotations

import json
import sys

TOOLS = [
    {"name": "doctor", "summary": "Check desktop tools, backends, cheatsheet, and input before a run."},
    {"name": "task", "summary": "Run or resume the whole TP workflow for a report folder."},
    {"name": "status", "summary": "Show the workflow state and next action for a report folder."},
    {"name": "overlay", "summary": "Update the desktop automation status overlay."},
    {"name": "validate", "summary": "Check a plan.json before any app starts."},
    {"name": "template", "summary": "Write a starter plan.json for an app."},
    {"name": "run", "summary": "Run a plan and collect figures and evidence."},
    {"name": "author", "summary": "Write rapport.md from verified evidence."},
    {"name": "lint", "summary": "Lint a report folder."},
    {"name": "build", "summary": "Build PDF and DOCX from a report folder."},
    {"name": "replay", "summary": "Re-check the figures of a past run."},
    {"name": "plan", "summary": "Run a goal with the model planner loop."},
    {"name": "mcp", "summary": "Serve the planner tools over MCP on stdio."},
    {"name": "shot", "summary": "Capture a screenshot, with optional validation."},
    {"name": "control", "summary": "Move the pointer and click."},
    {"name": "run-tp", "summary": "Legacy one-command pipeline."},
    {"name": "new-report", "summary": "Create a report template."},
    {"name": "md2pdf", "summary": "Convert Markdown to PDF."},
]


def _module_main(module_name: str, prefix: list[str] | None = None):
    def run(args: list[str]):
        module = __import__(f"autonomous_ia.{module_name}", fromlist=["main"])
        module.main([*(prefix or []), *args])
    return run


def _dispatch():
    return {
        "doctor": lambda args: __import__("autonomous_ia.doctor", fromlist=["main"]).main(args),
        "task": lambda args: __import__("autonomous_ia.conductor", fromlist=["main"]).main(args),
        "status": lambda args: __import__("autonomous_ia.conductor", fromlist=["status_main"]).status_main(args),
        "overlay": lambda args: __import__("autonomous_ia.status", fromlist=["main"]).main(args),
        "validate": _module_main("tp", ["validate"]),
        "template": _module_main("tp", ["template"]),
        "run": _module_main("tp", ["run"]),
        "author": _module_main("tp", ["author"]),
        "lint": _module_main("tp", ["lint"]),
        "replay": _module_main("tp", ["replay"]),
        "build": _module_main("build_report"),
        "plan": _module_main("planner"),
        "mcp": _module_main("mcp_server"),
        "shot": _module_main("screenshot"),
        "control": _module_main("control"),
        "run-tp": _module_main("run_tp"),
        "new-report": _module_main("new_report"),
        "md2pdf": _module_main("report"),
    }


def _print_help() -> None:
    print("Usage: autonomous <tool> [options]\n")
    for tool in TOOLS:
        print(f"  {tool['name']:11s} {tool['summary']}")
    print("\n  autonomous tools   Print the tool list as JSON.")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        _print_help()
        return
    if argv[0] == "tools":
        print(json.dumps(TOOLS, ensure_ascii=False))
        return
    name, rest = argv[0], argv[1:]
    handlers = _dispatch()
    handler = handlers.get(name)
    if handler is None:
        raise SystemExit(f"autonomous: unknown tool {name!r}. Use 'autonomous tools'.")
    handler(rest)
