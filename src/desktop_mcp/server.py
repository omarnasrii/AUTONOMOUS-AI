"""Stdio MCP server exposing screenshot, click, type, scroll, windows, and wait."""
from __future__ import annotations

import json
import signal
import sys
import time
from typing import Any, TextIO

from . import windows
from .capture import ScreenshotStore, Shot
from .portal import PortalSession
from .safety import (
    LoopDetector,
    LoopError,
    StopError,
    check_stop,
    desktop_lock,
    log_call,
)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "desktop-mcp", "version": "0.2.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "screenshot",
        "description": "Capture the full screen or a single window. Returns PNG image and metadata with screenshot_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window": {"type": "string", "description": "Optional window class, title substring, or ID."},
            },
        },
    },
    {
        "name": "click",
        "description": "Click (left, right, double) or drag using coordinates from a previous screenshot_id. Returns a new screenshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screenshot_id": {"type": "string"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
                "clicks": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1},
                "to_x": {"type": "number", "description": "If set with to_y, performs a drag."},
                "to_y": {"type": "number", "description": "If set with to_x, performs a drag."},
            },
            "required": ["screenshot_id", "x", "y"],
        },
    },
    {
        "name": "type",
        "description": "Type Unicode text (including French accents) or press a key combination such as ctrl+c or Return. Returns a new screenshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "keys": {"type": "string", "description": "Key or chord like Return, ctrl+c, alt+Tab."},
            },
        },
    },
    {
        "name": "scroll",
        "description": "Scroll vertically or horizontally at coordinates from a previous screenshot_id. Returns a new screenshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screenshot_id": {"type": "string"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "dx": {"type": "integer", "default": 0},
                "dy": {"type": "integer", "default": 0},
            },
            "required": ["screenshot_id", "x", "y"],
        },
    },
    {
        "name": "windows",
        "description": "List, focus, or launch desktop windows. Fails clearly when nothing matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "focus", "launch"]},
                "target": {"type": "string", "description": "Window pattern/ID for focus, or command for launch."},
                "wait_pattern": {"type": "string", "description": "Optional title/class substring to wait for after launch."},
                "timeout_s": {"type": "number", "default": 10.0},
            },
            "required": ["action"],
        },
    },
    {
        "name": "wait",
        "description": "Wait until the screen settles or changes, with a time limit. Returns a new screenshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["settle", "change"], "default": "settle"},
                "timeout_s": {"type": "number", "default": 3.0},
                "screenshot_id": {"type": "string", "description": "Base screenshot_id for mode=change."},
            },
        },
    },
]


def _shot_content(shot: Shot, extra: dict | None = None) -> list[dict[str, Any]]:
    payload = shot.meta()
    if extra:
        payload.update(extra)
    return [
        {"type": "text", "text": json.dumps(payload, ensure_ascii=False)},
        {"type": "image", "data": shot.image_b64(), "mimeType": "image/png"},
    ]


def _action_key(name: str, args: dict) -> tuple:
    if name == "click":
        return (
            name,
            round(float(args["x"]) / 8),
            round(float(args["y"]) / 8),
            args.get("button", "left"),
            int(args.get("clicks", 1)),
            args.get("to_x"),
            args.get("to_y"),
        )
    if name == "type":
        return (name, args.get("text"), args.get("keys"))
    if name == "scroll":
        return (
            name,
            round(float(args["x"]) / 16),
            round(float(args["y"]) / 16),
            int(args.get("dx", 0)),
            int(args.get("dy", 0)),
        )
    return (name, json.dumps(args, sort_keys=True))


class DesktopApp:
    def __init__(self, portal: PortalSession | None = None, store: ScreenshotStore | None = None):
        self.portal = portal or PortalSession()
        self.store = store or ScreenshotStore()
        self.loops = LoopDetector(limit=3)

    def _logical_size(self) -> tuple[int, int] | None:
        if self.portal.connected and self.portal.streams:
            s = self.portal.streams[0]
            return (s.width, s.height)
        return None

    def call_tool(self, name: str, args: dict) -> tuple[list[dict[str, Any]], bool]:
        started = time.monotonic()
        ok = False
        err_msg: str | None = None
        try:
            content = self._dispatch(name, args)
            ok = True
            return content, False
        except StopError as exc:
            self.portal.release_all()
            err_msg = f"Stopped: {exc}"
            return [{"type": "text", "text": err_msg}], True
        except LoopError as exc:
            self.portal.release_all()
            err_msg = str(exc)
            return [{"type": "text", "text": err_msg}], True
        except Exception as exc:
            self.portal.release_all()
            err_msg = f"{type(exc).__name__}: {exc}"
            return [{"type": "text", "text": err_msg}], True
        finally:
            log_call(name, args, (time.monotonic() - started) * 1000, ok, err_msg)

    def _dispatch(self, name: str, args: dict) -> list[dict[str, Any]]:
        if name == "screenshot":
            check_stop()
            shot = self.store.capture(
                window=args.get("window"),
                logical_size=self._logical_size(),
            )
            return _shot_content(shot)

        if name == "windows":
            check_stop()
            action = str(args.get("action") or "")
            if action == "list":
                items = [w.to_dict() for w in windows.list_windows()]
                return [{"type": "text", "text": json.dumps({"windows": items}, ensure_ascii=False)}]
            target = str(args.get("target") or "")
            with desktop_lock():
                info: windows.WindowInfo | None
                if action == "focus":
                    info = windows.focus_window(target)
                elif action == "launch":
                    info = windows.launch_app(
                        target,
                        wait_pattern=args.get("wait_pattern"),
                        timeout_s=float(args.get("timeout_s", 10.0)),
                    )
                else:
                    raise ValueError(f"Unknown windows action: {action!r}")
                shot, settled = self.store.wait_settled(max_wait_s=2.0, logical_size=self._logical_size())
            return _shot_content(shot, {"window": info.to_dict() if info else None, "settled": settled})

        if name == "wait":
            check_stop()
            mode = str(args.get("mode") or "settle")
            timeout_s = max(0.1, min(30.0, float(args.get("timeout_s", 3.0))))
            if mode == "settle":
                shot, done = self.store.wait_settled(max_wait_s=timeout_s, logical_size=self._logical_size())
                return _shot_content(shot, {"settled": done})
            if mode == "change":
                base_id = args.get("screenshot_id")
                base_shot = self.store.get(str(base_id)) if base_id else self.store.latest()
                if base_shot is None:
                    base_shot = self.store.capture(logical_size=self._logical_size())
                shot, changed = self.store.wait_changed(
                    base_shot.signature, max_wait_s=timeout_s, logical_size=self._logical_size()
                )
                return _shot_content(shot, {"changed": changed})
            raise ValueError(f"Unknown wait mode: {mode!r}")

        if name == "click":
            check_stop()
            shot = self.store.get(str(args["screenshot_id"]))
            sx, sy = shot.to_screen(float(args["x"]), float(args["y"]))
            to_x, to_y = args.get("to_x"), args.get("to_y")
            button = str(args.get("button") or "left")
            clicks = int(args.get("clicks", 1))
            with desktop_lock():
                before_sig = self.store.capture_signature(logical_size=self._logical_size())
                if to_x is not None and to_y is not None:
                    ex, ey = shot.to_screen(float(to_x), float(to_y))
                    self.portal.drag(sx, sy, ex, ey, button=button)
                else:
                    self.portal.click(sx, sy, button=button, clicks=clicks)
                after, settled = self.store.wait_settled(max_wait_s=3.0, logical_size=self._logical_size())
            self.loops.record(_action_key(name, args), before_sig, after.detail if after.detail is not None else after.signature)
            return _shot_content(after, {"settled": settled, "screen_xy": [round(sx, 1), round(sy, 1)]})

        if name == "type":
            check_stop()
            text = args.get("text")
            keys = args.get("keys")
            if not text and not keys:
                raise ValueError("type requires either 'text' or 'keys'")
            with desktop_lock():
                before_sig = self.store.capture_signature(logical_size=self._logical_size())
                if keys:
                    self.portal.press_keys(str(keys))
                if text:
                    self.portal.type_text(str(text))
                after, settled = self.store.wait_settled(max_wait_s=3.0, logical_size=self._logical_size())
            self.loops.record(_action_key(name, args), before_sig, after.detail if after.detail is not None else after.signature)
            return _shot_content(after, {"settled": settled})

        if name == "scroll":
            check_stop()
            shot = self.store.get(str(args["screenshot_id"]))
            sx, sy = shot.to_screen(float(args["x"]), float(args["y"]))
            dx = int(args.get("dx", 0))
            dy = int(args.get("dy", 0))
            with desktop_lock():
                before_sig = self.store.capture_signature(logical_size=self._logical_size())
                self.portal.scroll(sx, sy, dx=dx, dy=dy)
                after, settled = self.store.wait_settled(max_wait_s=3.0, logical_size=self._logical_size())
            self.loops.record(_action_key(name, args), before_sig, after.detail if after.detail is not None else after.signature)
            return _shot_content(after, {"settled": settled})

        raise ValueError(f"Unknown tool: {name!r}")

    def close(self) -> None:
        self.portal.close()


def _reply(out: TextIO, req_id: Any, result: dict | None = None, error: dict | None = None) -> None:
    msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    out.write(json.dumps(msg, ensure_ascii=False) + "\n")
    out.flush()


def serve(inp: TextIO | None = None, out: TextIO | None = None) -> None:
    inp = inp or sys.stdin
    out = out or sys.stdout
    app = DesktopApp()

    def _on_signal(_signum, _frame):
        app.close()
        sys.exit(0)

    previous_int = signal.signal(signal.SIGINT, _on_signal)
    previous_term = signal.signal(signal.SIGTERM, _on_signal)
    try:
        for raw in inp:
            line = raw.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except ValueError as exc:
                _reply(out, None, error={"code": -32700, "message": f"Parse error: {exc}"})
                continue
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params") or {}
            if method == "initialize":
                _reply(out, req_id, {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                })
            elif method == "notifications/initialized":
                continue
            elif method == "tools/list":
                _reply(out, req_id, {"tools": TOOLS})
            elif method == "tools/call":
                tool_name = str(params.get("name") or "")
                tool_args = params.get("arguments") or {}
                content, is_error = app.call_tool(tool_name, tool_args)
                _reply(out, req_id, {"content": content, "isError": is_error})
            elif req_id is not None:
                _reply(out, req_id, error={"code": -32601, "message": f"Unknown method: {method}"})
    finally:
        app.close()
        signal.signal(signal.SIGINT, previous_int)
        signal.signal(signal.SIGTERM, previous_term)


def main() -> None:
    serve()


if __name__ == "__main__":
    main()
