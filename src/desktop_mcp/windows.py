"""KWin D-Bus window listing, focusing, and launching with verified results."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

KWIN_BUS = "org.kde.KWin"
KWIN_SCRIPT_PATH = "/Scripting"
KWIN_SCRIPT_IFACE = "org.kde.kwin.Scripting"
RESULT_PATH = "/DesktopMcpResult"
RESULT_IFACE = "dev.autonomous.DesktopMcpResult"


@dataclass
class WindowInfo:
    id: str
    title: str
    window_class: str
    x: int
    y: int
    width: int
    height: int
    active: bool
    minimized: bool

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "class": self.window_class,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "active": self.active,
            "minimized": self.minimized,
        }


class WindowError(RuntimeError):
    """Raised when a KWin window query, focus, or launch fails."""


def _run_kwin_query(script_body: str, timeout_s: float = 5.0) -> str:
    import dbus
    import dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    unique_name = bus.get_unique_name()
    loop = GLib.MainLoop()
    received: dict[str, str] = {}

    class _Receiver(dbus.service.Object):
        @dbus.service.method(RESULT_IFACE, in_signature="s", out_signature="")
        def Report(self, payload: str):
            received["payload"] = str(payload)
            loop.quit()

    receiver = _Receiver(bus, RESULT_PATH)
    wrapper = (
        script_body
        .replace("__SERVICE__", json.dumps(unique_name))
        .replace("__PATH__", json.dumps(RESULT_PATH))
        .replace("__IFACE__", json.dumps(RESULT_IFACE))
    )

    kwin_obj = bus.get_object(KWIN_BUS, KWIN_SCRIPT_PATH)
    kwin = dbus.Interface(kwin_obj, KWIN_SCRIPT_IFACE)
    script_id = None
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(wrapper)
        script_path = f.name

    def on_timeout():
        loop.quit()
        return False

    tid = GLib.timeout_add(int(timeout_s * 1000), on_timeout)
    try:
        script_id = int(kwin.loadScript(script_path))
        kwin.start()
        loop.run()
    finally:
        GLib.source_remove(tid)
        if script_id is not None:
            try:
                kwin.unloadScript(script_path)
            except dbus.DBusException:
                pass
        Path(script_path).unlink(missing_ok=True)
        receiver.remove_from_connection()

    if "payload" not in received:
        raise WindowError("KWin script did not report a result before timeout")
    return received["payload"]


def list_windows() -> list[WindowInfo]:
    js = """
var out = [];
var wins = workspace.windowList();
for (var i = 0; i < wins.length; i++) {
    var w = wins[i];
    if (!w.normalWindow) continue;
    var g = w.frameGeometry;
    out.push({
        id: String(w.internalId),
        title: String(w.caption || ""),
        window_class: String(w.resourceClass || ""),
        x: Math.round(g.x),
        y: Math.round(g.y),
        width: Math.round(g.width),
        height: Math.round(g.height),
        active: w === workspace.activeWindow,
        minimized: Boolean(w.minimized)
    });
}
callDBus(__SERVICE__, __PATH__, __IFACE__, "Report", JSON.stringify(out));
"""
    raw = _run_kwin_query(js)
    items = json.loads(raw)
    return [
        WindowInfo(
            id=item["id"],
            title=item["title"],
            window_class=item["window_class"],
            x=int(item["x"]),
            y=int(item["y"]),
            width=int(item["width"]),
            height=int(item["height"]),
            active=bool(item["active"]),
            minimized=bool(item["minimized"]),
        )
        for item in items
    ]


def find_window(pattern: str) -> WindowInfo:
    needle = pattern.strip().casefold()
    if not needle:
        raise WindowError("Window pattern must not be empty")
    wins = list_windows()
    for w in wins:
        if w.id == pattern.strip():
            return w
    matches = [
        w for w in wins
        if needle in w.window_class.casefold() or needle in w.title.casefold()
    ]
    if not matches:
        raise WindowError(f"No window matched {pattern!r}")
    for w in matches:
        if w.active:
            return w
    return matches[0]


def focus_window(pattern: str) -> WindowInfo:
    needle = pattern.strip()
    if not needle:
        raise WindowError("Window pattern must not be empty")
    js = f"""
var needle = {json.dumps(needle.casefold())};
var rawId = {json.dumps(needle)};
var wins = workspace.windowList();
var target = null;
for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    if (!w.normalWindow) continue;
    if (String(w.internalId) === rawId) {{
        target = w;
        break;
    }}
}}
if (!target) {{
    for (var i = 0; i < wins.length; i++) {{
        var w = wins[i];
        if (!w.normalWindow) continue;
        var cls = String(w.resourceClass || "").toLowerCase();
        var cap = String(w.caption || "").toLowerCase();
        if (cls.indexOf(needle) !== -1 || cap.indexOf(needle) !== -1) {{
            target = w;
            break;
        }}
    }}
}}
var result = {{ok: false}};
if (target) {{
    target.minimized = false;
    workspace.activeWindow = target;
    var g = target.frameGeometry;
    result = {{
        ok: true,
        window: {{
            id: String(target.internalId),
            title: String(target.caption || ""),
            window_class: String(target.resourceClass || ""),
            x: Math.round(g.x),
            y: Math.round(g.y),
            width: Math.round(g.width),
            height: Math.round(g.height),
            active: true,
            minimized: false
        }}
    }};
}}
callDBus(__SERVICE__, __PATH__, __IFACE__, "Report", JSON.stringify(result));
"""
    raw = _run_kwin_query(js)
    data = json.loads(raw)
    if not data.get("ok"):
        raise WindowError(f"No window matched {pattern!r}")
    item = data["window"]
    return WindowInfo(
        id=item["id"],
        title=item["title"],
        window_class=item["window_class"],
        x=int(item["x"]),
        y=int(item["y"]),
        width=int(item["width"]),
        height=int(item["height"]),
        active=bool(item["active"]),
        minimized=bool(item["minimized"]),
    )


def launch_app(command: str, wait_pattern: str | None = None, timeout_s: float = 10.0) -> WindowInfo | None:
    parts = shlex.split(command)
    if not parts:
        raise WindowError("Launch command must not be empty")
    exe = shutil.which(parts[0])
    if exe is None:
        raise WindowError(f"Executable not found: {parts[0]!r}")
    before_ids = {w.id for w in list_windows()}
    subprocess.Popen(
        [exe, *parts[1:]],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=dict(os.environ),
    )
    deadline = time.monotonic() + timeout_s
    needle = (wait_pattern or "").strip().casefold()
    while time.monotonic() < deadline:
        time.sleep(0.25)
        wins = list_windows()
        new_wins = [w for w in wins if w.id not in before_ids]
        if needle:
            for w in new_wins:
                if needle in w.window_class.casefold() or needle in w.title.casefold():
                    return focus_window(w.id)
        elif new_wins:
            return focus_window(new_wins[0].id)
    if needle:
        raise WindowError(
            f"Launched {command!r} but no new window matched {wait_pattern!r} within {timeout_s}s"
        )
    raise WindowError(f"Launched {command!r} but no new window appeared within {timeout_s}s")
