"""Minimal MCP stdio server for the toolkit.

Expose observe, run_goal, status, stop, and save_plan as MCP tools. The
transport is newline-delimited JSON-RPC 2.0 over stdin and stdout. It uses
only the standard library.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any, TextIO

from . import planner, status
from .backends.base import Capability
from .cheatsheet import get_app_config
from .errors import ToolError
from .lock import desktop_lock
from .session import Session
from .stop import default_stop_file
from .tp import build_backends

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "autonomous-ia", "version": "0.1.0"}
_LAST: dict[str, Any] = {}


def _observe(arguments: dict) -> dict:
    app = str(arguments.get("app") or "")
    if not app:
        raise ValueError("observe needs an app")
    config = get_app_config(app)
    config.setdefault("app_name", app)
    out = str(arguments.get("out") or "figures")
    session = Session(build_backends(config, out), out_dir=out)
    try:
        observation = session.observe({Capability.SCREENSHOT})
    finally:
        session.cleanup()
    return {
        "app": observation.app,
        "window": observation.window,
        "text": (observation.text or "")[:2000],
        "screenshot": str(observation.screenshot) if observation.screenshot else None,
    }


def _run_goal(arguments: dict) -> dict:
    goal = str(arguments.get("goal") or "")
    app = str(arguments.get("app") or "")
    if not goal:
        raise ValueError("run_goal needs a goal")
    if not app:
        raise ValueError("run_goal needs an app")
    ask = planner.provider_from_env("PLANNER")
    if ask is None:
        raise ToolError("set PLANNER_API_URL, PLANNER_API_KEY, and PLANNER_MODEL")
    config = get_app_config(app)
    config.setdefault("app_name", app)
    out = str(arguments.get("out") or "figures")
    session = Session(build_backends(config, out), out_dir=out)
    session.guard.reset()
    try:
        with desktop_lock("mcp"):
            result = planner.run_goal(
                goal, session, ask, out_dir=out,
                max_turns=int(arguments.get("max_turns", 8)),
                allow_destructive=True if arguments.get("allow_destructive") else None,
            )
    finally:
        session.cleanup()
    _LAST.update({"goal": goal, "app": app, "result": result})
    return result.to_dict()


def _status(arguments: dict) -> dict:
    return status.read()


def _stop(arguments: dict) -> dict:
    reason = str(arguments.get("reason") or "stop requested")
    path = default_stop_file()
    path.write_text(reason, encoding="utf-8")
    return {"stopped": True, "stop_file": str(path), "reason": reason}


def _save_plan(arguments: dict) -> dict:
    path = str(arguments.get("path") or "")
    if not path:
        raise ValueError("save_plan needs a path")
    result = _LAST.get("result")
    if result is None:
        raise ValueError("save_plan needs a successful run_goal first")
    if not result.success:
        raise ValueError("save_plan needs a successful run_goal")
    plan_path, run_path = planner.save_plan(
        _LAST["goal"], _LAST["app"], result, path
    )
    return {"plan": str(plan_path), "run": str(run_path)}


TOOLS: list[dict] = [
    {
        "name": "observe",
        "description": "Read the app window title, text, and screenshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app": {"type": "string"},
                "out": {"type": "string"},
            },
            "required": ["app"],
        },
    },
    {
        "name": "run_goal",
        "description": "Run a goal with the model planner loop.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "app": {"type": "string"},
                "max_turns": {"type": "integer"},
                "out": {"type": "string"},
                "allow_destructive": {"type": "boolean"},
            },
            "required": ["goal", "app"],
        },
    },
    {
        "name": "status",
        "description": "Read the current work status.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "stop",
        "description": "Write the stop file to stop the next action.",
        "inputSchema": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
        },
    },
    {
        "name": "save_plan",
        "description": "Save the last successful run as a replayable plan.json.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
]

TOOL_FUNCTIONS: dict[str, Callable[[dict], dict]] = {
    "observe": _observe,
    "run_goal": _run_goal,
    "status": _status,
    "stop": _stop,
    "save_plan": _save_plan,
}


def _error(ident: Any, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": ident,
        "error": {"code": code, "message": message},
    }


def handle(message: dict) -> dict | None:
    """Handle one JSON-RPC message. Return the response or None."""
    method = message.get("method")
    ident = message.get("id")
    if method is None:
        return _error(ident, -32600, "invalid request")
    if ident is None and str(method).startswith("notifications/"):
        return None
    if method == "initialize":
        result: dict = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        function = TOOL_FUNCTIONS.get(str(name))
        if function is None:
            return _error(ident, -32602, f"unknown tool: {name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(ident, -32602, "tool arguments must be an object")
        try:
            data = function(arguments)
        except Exception as exc:
            result = {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }
        else:
            result = {
                "content": [{
                    "type": "text",
                    "text": json.dumps(data, ensure_ascii=False),
                }],
                "isError": False,
            }
    else:
        return _error(ident, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve(source: TextIO | None = None, target: TextIO | None = None) -> None:
    """Read JSON-RPC messages line by line until the input closes."""
    source = source or sys.stdin
    target = target or sys.stdout
    for raw in source:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response: dict | None = _error(None, -32700, "parse error")
        else:
            if not isinstance(message, dict):
                response = _error(None, -32600, "invalid request")
            else:
                response = handle(message)
        if response is None:
            continue
        target.write(json.dumps(response, ensure_ascii=False) + "\n")
        target.flush()


def main() -> None:
    serve()


if __name__ == "__main__":
    main()
