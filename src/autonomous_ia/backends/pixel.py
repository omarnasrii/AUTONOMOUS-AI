"""Pixel and active-window backend.

Focus comes from KWin scripting. A window capture uses ``spectacle -a``, so no
geometry math is needed. Pointer and keys come from ydotool and wtype.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import ClassVar

from .. import control, status
from ..errors import ToolError
from . import atspi
from .base import (
    Action,
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)


def rect_changed(a, b, tol: int = 4) -> bool:
    """Return True when a window rectangle moved or resized by more than tol."""
    return any(abs(int(x) - int(y)) > tol for x, y in zip(a, b))

KWIN = ["gdbus", "call", "--session", "--dest", "org.kde.KWin",
        "--object-path", "/Scripting"]


def focus_window(pattern: str, caption_pattern: str | None = None) -> bool:
    """Focus a window by resource class substring. Return True on a call."""
    status.ensure_phrase("Bringing the app window to the front")
    script = f"""
function main() {{
    var cls = {json.dumps(pattern.casefold())};
    var cap = {json.dumps((caption_pattern or "").casefold())};
    var wins = workspace.windowList();
    for (var i = 0; i < wins.length; i++) {{
        var w = wins[i];
        var c = (w.resourceClass || "").toLowerCase();
        var t = (w.caption || "").toLowerCase();
        var cap_ok = cap === "" || t.indexOf(cap) !== -1;
        if (c.indexOf(cls) !== -1 && cap_ok && w.width > 100) {{
            workspace.activeWindow = w;
        }}
    }}
}}
main();
"""
    for tool in ("gdbus",):
        if shutil.which(tool) is None:
            raise ToolError(f"{tool}: command not found")
    return _run_kwin(script)


def _run_kwin(script: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as handle:
        handle.write(script)
        path = handle.name
    try:
        loaded = subprocess.run(  # nosemgrep - fixed KWin D-Bus arguments
            [*KWIN, "--method", "org.kde.kwin.Scripting.loadScript", path],
            capture_output=True, text=True, timeout=10, check=False,
        )
        started = subprocess.run(  # nosemgrep - fixed KWin D-Bus arguments
            [*KWIN, "--method", "org.kde.kwin.Scripting.start"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    finally:
        Path(path).unlink(missing_ok=True)
    return loaded.returncode == 0 and started.returncode == 0


def capture_active(path: str) -> None:
    status.ensure_phrase("Taking a screenshot")
    with status.hide_for_capture():
        proc = subprocess.run(  # nosemgrep - fixed spectacle arguments
            ["spectacle", "-a", "-b", "-n", "-o", path],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if proc.returncode != 0 or not Path(path).is_file():
            raise BackendError(f"active window capture failed: {proc.stderr.strip()[:200]}")
        time.sleep(0.2)


# wtype needs the Wayland virtual-keyboard protocol, which KWin does not offer.
# ydotool writes to uinput, so it works on this session.
KEYCODES = {
    "return": 28, "enter": 28, "tab": 15, "escape": 1, "backspace": 14,
    "space": 57, "up": 103, "down": 108, "left": 105, "right": 106,
    "=": 13, "+": 13, "-": 12, ".": 52, "/": 53, ";": 39, "'": 40,
    "ctrl": 29, "shift": 42, "alt": 56,
    "a": 30, "b": 48, "c": 46, "d": 32, "e": 18, "f": 33, "g": 34, "h": 35,
    "i": 23, "j": 36, "k": 37, "l": 38, "m": 50, "n": 49, "o": 24, "p": 25,
    "q": 16, "r": 19, "s": 31, "t": 20, "u": 22, "v": 47, "w": 17, "x": 45,
    "y": 21, "z": 44,
}


def type_text(text: str) -> None:
    status.ensure_phrase("Typing the text")
    if shutil.which("ydotool") is None:
        raise ToolError("ydotool: command not found")
    proc = subprocess.run(  # nosemgrep - fixed ydotool arguments
        ["ydotool", "type", text], capture_output=True, text=True,
        timeout=30, check=False,
    )
    if proc.returncode != 0:
        raise BackendError(f"ydotool type failed: {proc.stderr.strip()[:200]}")


def press_key(keys: str) -> None:
    """Press one key, or a chord such as ctrl+c."""
    status.ensure_phrase("Pressing a key")
    codes = []
    for part in keys.split("+"):
        code = KEYCODES.get(part.strip().casefold())
        if code is None:
            raise BackendError(f"unknown key {part!r}")
        codes.append(str(code))
    argv = ["ydotool", "key"]
    argv.extend(f"{code}:1" for code in codes)
    argv.extend(f"{code}:0" for code in reversed(codes))
    proc = subprocess.run(  # nosemgrep - fixed ydotool arguments
        argv, capture_output=True, text=True, timeout=10, check=False
    )
    if proc.returncode != 0:
        raise BackendError(f"ydotool key failed: {proc.stderr.strip()[:200]}")


class PixelBackend:
    name = "pixel"
    capabilities: ClassVar[set[Capability]] = {
        Capability.SCREENSHOT, Capability.POINTER,
        Capability.KEYBOARD, Capability.WINDOWS,
    }

    def __init__(self, window_class: str, caption: str | None = None,
                 capture_dir: str | Path = ".", app_name: str | None = None):
        self.window_class = window_class
        self.caption = caption
        self.capture_dir = Path(capture_dir)
        self.app_name = app_name
        self.rect = None

    def _window_rect(self):
        """Read the window rectangle through AT-SPI, or None when unavailable."""
        if not self.app_name:
            return None
        found = atspi.find_window(self.app_name)
        return tuple(int(value) for value in found[1:]) if found else None

    def probe(self) -> ProbeResult:
        for tool in ("spectacle", "ydotool", "gdbus"):
            if shutil.which(tool) is None:
                return ProbeResult(False, f"{tool}: command not found")
        return ProbeResult(True)

    def _require_input(self) -> None:
        if not _ydotool_active():
            raise BackendError("ydotoold is not active")

    def focus(self) -> None:
        if not focus_window(self.window_class, self.caption):
            raise BackendError(f"cannot focus class {self.window_class!r}")
        time.sleep(0.4)

    def observe(self, target: str | None = None) -> Observation:
        return self._observe(focus=True)

    def _observe(self, focus: bool) -> Observation:
        if focus:
            self.focus()
        self.capture_dir.mkdir(parents=True, exist_ok=True)
        path = self.capture_dir / "active.png"
        capture_active(str(path))
        self.rect = self._window_rect()
        return Observation(
            app=self.window_class,
            window=self.caption or self.window_class,
            screenshot=path,
            timestamp=time.time(),
            meta={
                "image_hash": hashlib.sha256(path.read_bytes()).hexdigest()[:16],
                "rect": self.rect,
            },
        )

    def act(self, action: Action) -> ActionResult:
        if action.kind in ("click", "type", "key"):
            self._require_input()
        if action.kind == "focus":
            self.focus()
        elif action.kind == "click":
            if action.x is None or action.y is None:
                raise BackendError("click needs x and y")
            self.focus()
            current = self._window_rect()
            if self.rect is not None and current is not None and rect_changed(self.rect, current):
                raise BackendError(
                    f"window moved since the last observation: {self.rect} -> {current}"
                )
            pos, ok = control.goto(action.x, action.y)
            if not ok:
                raise BackendError(f"pointer did not reach the target, stopped at {pos}")
            control.click()
        elif action.kind == "type":
            self.focus()
            try:
                type_text(action.value or "")
            except ToolError as exc:
                raise BackendError(str(exc)) from exc
        elif action.kind == "key":
            self.focus()
            try:
                press_key(action.value or "Return")
            except ToolError as exc:
                raise BackendError(str(exc)) from exc
        elif action.kind == "wait":
            time.sleep(action.timeout_s)
            return ActionResult(True, self._observe(focus=True))
        else:
            raise BackendError(f"pixel cannot do {action.kind!r}")
        return ActionResult(True, self._observe(focus=False))

    def close(self) -> None:
        pass


def _ydotool_active() -> bool:
    proc = subprocess.run(  # nosemgrep - fixed systemctl arguments
        ["systemctl", "--user", "is-active", "--quiet", "ydotool"],
        capture_output=True, check=False,
    )
    return proc.returncode == 0
