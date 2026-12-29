"""XDG RemoteDesktop + ScreenCast portal session with restore token support."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
REQUEST_IFACE = "org.freedesktop.portal.Request"
RD_IFACE = "org.freedesktop.portal.RemoteDesktop"
SC_IFACE = "org.freedesktop.portal.ScreenCast"
SESSION_IFACE = "org.freedesktop.portal.Session"

BUTTON_CODES = {
    "left": 272,
    "right": 273,
    "middle": 274,
}

SPECIAL_KEYSYMS = {
    "return": 0xFF0D,
    "enter": 0xFF0D,
    "tab": 0xFF09,
    "escape": 0xFF1B,
    "esc": 0xFF1B,
    "backspace": 0xFF08,
    "delete": 0xFFFF,
    "del": 0xFFFF,
    "insert": 0xFF63,
    "home": 0xFF50,
    "end": 0xFF57,
    "pageup": 0xFF55,
    "page_up": 0xFF55,
    "pagedown": 0xFF56,
    "page_down": 0xFF56,
    "left": 0xFF51,
    "up": 0xFF52,
    "right": 0xFF53,
    "down": 0xFF54,
    "space": 0x0020,
    "ctrl": 0xFFE3,
    "control": 0xFFE3,
    "shift": 0xFFE1,
    "alt": 0xFFE9,
    "super": 0xFFEB,
    "meta": 0xFFEB,
    "f1": 0xFFBE,
    "f2": 0xFFBF,
    "f3": 0xFFC0,
    "f4": 0xFFC1,
    "f5": 0xFFC2,
    "f6": 0xFFC3,
    "f7": 0xFFC4,
    "f8": 0xFFC5,
    "f9": 0xFFC6,
    "f10": 0xFFC7,
    "f11": 0xFFC8,
    "f12": 0xFFC9,
}

EVDEV_KEYCODES = {
    "escape": 1, "esc": 1,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "-": 12, "=": 13, "backspace": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "return": 28, "enter": 28, "ctrl": 29, "control": 29,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    "shift": 42,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    ",": 51, ".": 52, "/": 53, "alt": 56, "space": 57,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64,
    "f7": 65, "f8": 66, "f9": 67, "f10": 68, "f11": 87, "f12": 88,
    "home": 102, "up": 103, "pageup": 104, "page_up": 104,
    "left": 105, "right": 106, "end": 107, "down": 108,
    "pagedown": 109, "page_down": 109, "insert": 110, "delete": 111, "del": 111,
    "super": 125, "meta": 125,
}


def default_token_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "desktop-mcp" / "restore_token.json"


def char_to_keysym(ch: str) -> int:
    code = ord(ch)
    if ch == "\n":
        return SPECIAL_KEYSYMS["return"]
    if ch == "\t":
        return SPECIAL_KEYSYMS["tab"]
    if 0x20 <= code <= 0xFF:
        return code
    return 0x01000000 | code


def key_name_to_keysym(name: str) -> int:
    key = name.strip().casefold()
    if key in SPECIAL_KEYSYMS:
        return SPECIAL_KEYSYMS[key]
    if len(name.strip()) == 1:
        return char_to_keysym(name.strip())
    raise ValueError(f"Unknown key name: {name!r}")


@dataclass
class StreamInfo:
    node_id: int
    x: int
    y: int
    width: int
    height: int
    mapping_id: str = ""


class PortalError(RuntimeError):
    """Raised when XDG portal session setup or input fails."""


class PortalSession:
    """Single RemoteDesktop + ScreenCast session with automatic restore."""

    def __init__(self, token_path: Path | None = None):
        self.token_path = token_path or default_token_path()
        self._bus: dbus.SessionBus | None = None
        self._rd: dbus.Interface | None = None
        self._sc: dbus.Interface | None = None
        self._session_handle: str | None = None
        self.streams: list[StreamInfo] = []
        self._held_buttons: set[int] = set()
        self._held_keys: set[int] = set()
        self._held_keycodes: set[int] = set()
        self._seq = 0

    @property
    def connected(self) -> bool:
        return self._session_handle is not None and bool(self.streams)

    def _next_token(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{os.getpid()}_{int(time.time() * 1000)}_{self._seq}"

    def _load_restore_token(self) -> str | None:
        if not self.token_path.is_file():
            return None
        try:
            data = json.loads(self.token_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        token = data.get("restore_token")
        return str(token) if token else None

    def _save_restore_token(self, token: str) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(
            json.dumps({"restore_token": token}), encoding="utf-8"
        )

    def _call_request(self, fn, deadline: float) -> dict:
        assert self._bus is not None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise PortalError(
                "Desktop portal did not answer in time. "
                "Approve the portal dialog if one is open, then retry."
            )
        loop = GLib.MainLoop()
        outcome: dict = {}

        req_path = fn()

        def on_response(code, results):
            outcome["code"] = int(code)
            outcome["results"] = dict(results)
            loop.quit()

        def on_timeout():
            outcome["timeout"] = True
            loop.quit()
            return False

        sig = self._bus.add_signal_receiver(
            on_response,
            dbus_interface=REQUEST_IFACE,
            signal_name="Response",
            path=req_path,
        )
        tid = GLib.timeout_add(max(1, int(remaining * 1000)), on_timeout)
        try:
            loop.run()
        finally:
            GLib.source_remove(tid)
            sig.remove()

        if outcome.get("timeout"):
            raise PortalError(
                "Desktop portal did not answer in time. "
                "Approve the portal dialog if one is open, then retry."
            )
        code = outcome.get("code", -1)
        if code != 0:
            raise PortalError(f"Portal request failed with response code {code}")
        return outcome["results"]

    def _close_session_quietly(self) -> None:
        if self._bus and self._session_handle:
            try:
                obj = self._bus.get_object(PORTAL_BUS, self._session_handle)
                dbus.Interface(obj, SESSION_IFACE).Close()
            except dbus.DBusException:
                pass
        self._session_handle = None
        self.streams = []

    def _do_connect(self, restore_token: str | None, deadline: float) -> None:
        assert self._rd is not None and self._sc is not None
        created = self._call_request(
            lambda: self._rd.CreateSession({
                "handle_token": self._next_token("req_c"),
                "session_handle_token": self._next_token("sess"),
            }),
            deadline,
        )
        self._session_handle = str(created["session_handle"])

        dev_opts = {
            "handle_token": self._next_token("req_d"),
            "types": dbus.UInt32(7),
            "persist_mode": dbus.UInt32(2),
        }
        if restore_token:
            dev_opts["restore_token"] = restore_token
        self._call_request(
            lambda: self._rd.SelectDevices(self._session_handle, dev_opts), deadline
        )

        src_opts = {
            "handle_token": self._next_token("req_s"),
            "types": dbus.UInt32(1),
            "multiple": False,
            "cursor_mode": dbus.UInt32(1),
        }
        self._call_request(
            lambda: self._sc.SelectSources(self._session_handle, src_opts), deadline
        )

        started = self._call_request(
            lambda: self._rd.Start(
                self._session_handle,
                "",
                {"handle_token": self._next_token("req_go")},
            ),
            deadline,
        )
        new_token = started.get("restore_token")
        if new_token:
            self._save_restore_token(str(new_token))

        parsed: list[StreamInfo] = []
        for entry in started.get("streams", []):
            node_id = int(entry[0])
            props = dict(entry[1])
            pos = props.get("position", (0, 0))
            size = props.get("size", (0, 0))
            parsed.append(
                StreamInfo(
                    node_id=node_id,
                    x=int(pos[0]),
                    y=int(pos[1]),
                    width=int(size[0]),
                    height=int(size[1]),
                    mapping_id=str(props.get("mapping_id", "")),
                )
            )
        if not parsed:
            raise PortalError("Portal started with no screen streams")
        self.streams = parsed

    def ensure_connected(self, timeout_s: float = 30.0) -> None:
        if self.connected:
            return
        DBusGMainLoop(set_as_default=True)
        self._bus = dbus.SessionBus()
        portal = self._bus.get_object(PORTAL_BUS, PORTAL_PATH)
        self._rd = dbus.Interface(portal, RD_IFACE)
        self._sc = dbus.Interface(portal, SC_IFACE)

        deadline = time.monotonic() + timeout_s
        restore_token = self._load_restore_token()
        try:
            self._do_connect(restore_token, deadline)
        except (PortalError, dbus.DBusException):
            if restore_token is None or time.monotonic() >= deadline:
                self._close_session_quietly()
                raise
            self._close_session_quietly()
            self.token_path.unlink(missing_ok=True)
            self._do_connect(None, deadline)

    def _stream_for_point(self, sx: float, sy: float) -> tuple[StreamInfo, float, float]:
        self.ensure_connected()
        for stream in self.streams:
            if (
                stream.x <= sx < stream.x + stream.width
                and stream.y <= sy < stream.y + stream.height
            ):
                return stream, sx - stream.x, sy - stream.y
        stream = self.streams[0]
        local_x = max(0.0, min(float(stream.width - 1), sx - stream.x))
        local_y = max(0.0, min(float(stream.height - 1), sy - stream.y))
        return stream, local_x, local_y

    def move_to(self, screen_x: float, screen_y: float) -> None:
        stream, lx, ly = self._stream_for_point(screen_x, screen_y)
        assert self._rd is not None and self._session_handle is not None
        self._rd.NotifyPointerMotionAbsolute(
            self._session_handle,
            {},
            dbus.UInt32(stream.node_id),
            dbus.Double(lx),
            dbus.Double(ly),
        )

    def button_state(self, button: str, pressed: bool) -> None:
        code = BUTTON_CODES.get(button.casefold())
        if code is None:
            raise ValueError(f"Unknown mouse button: {button!r}")
        self.ensure_connected()
        assert self._rd is not None and self._session_handle is not None
        self._rd.NotifyPointerButton(
            self._session_handle,
            {},
            dbus.Int32(code),
            dbus.UInt32(1 if pressed else 0),
        )
        if pressed:
            self._held_buttons.add(code)
        else:
            self._held_buttons.discard(code)

    def click(self, screen_x: float, screen_y: float, button: str = "left", clicks: int = 1) -> None:
        self.move_to(screen_x, screen_y)
        time.sleep(0.02)
        for i in range(max(1, clicks)):
            self.button_state(button, True)
            time.sleep(0.03)
            self.button_state(button, False)
            if i + 1 < clicks:
                time.sleep(0.06)

    def drag(self, x1: float, y1: float, x2: float, y2: float, button: str = "left", steps: int = 12) -> None:
        self.move_to(x1, y1)
        time.sleep(0.03)
        self.button_state(button, True)
        try:
            time.sleep(0.05)
            total = max(1, steps)
            for idx in range(1, total + 1):
                t = idx / total
                self.move_to(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
                time.sleep(0.015)
            time.sleep(0.05)
        finally:
            self.button_state(button, False)

    def scroll(self, screen_x: float, screen_y: float, dx: int = 0, dy: int = 0) -> None:
        self.move_to(screen_x, screen_y)
        time.sleep(0.02)
        assert self._rd is not None and self._session_handle is not None
        if dy:
            self._rd.NotifyPointerAxisDiscrete(
                self._session_handle,
                {},
                dbus.UInt32(0),
                dbus.Int32(int(dy)),
            )
        if dx:
            self._rd.NotifyPointerAxisDiscrete(
                self._session_handle,
                {},
                dbus.UInt32(1),
                dbus.Int32(int(dx)),
            )

    def keysym_state(self, keysym: int, pressed: bool) -> None:
        self.ensure_connected()
        assert self._rd is not None and self._session_handle is not None
        self._rd.NotifyKeyboardKeysym(
            self._session_handle,
            {},
            dbus.Int32(keysym),
            dbus.UInt32(1 if pressed else 0),
        )
        if pressed:
            self._held_keys.add(keysym)
        else:
            self._held_keys.discard(keysym)

    def keycode_state(self, keycode: int, pressed: bool) -> None:
        self.ensure_connected()
        assert self._rd is not None and self._session_handle is not None
        self._rd.NotifyKeyboardKeycode(
            self._session_handle,
            {},
            dbus.Int32(keycode),
            dbus.UInt32(1 if pressed else 0),
        )
        if pressed:
            self._held_keycodes.add(keycode)
        else:
            self._held_keycodes.discard(keycode)

    def type_text(self, text: str, delay_s: float = 0.008) -> None:
        self.ensure_connected()
        if not text:
            return
        if shutil.which("wl-copy") is not None:
            previous: bytes | None = None
            if shutil.which("wl-paste") is not None:
                prev_proc = subprocess.run(
                    ["wl-paste", "--no-newline"],
                    capture_output=True,
                    check=False,
                    timeout=2,
                )
                if prev_proc.returncode == 0:
                    previous = prev_proc.stdout
            subprocess.run(["wl-copy", "--", text], check=True, timeout=5)
            time.sleep(0.06)
            self.press_keys("shift+insert")
            time.sleep(0.12)
            if previous is not None:
                subprocess.run(["wl-copy", "--"], input=previous, check=False, timeout=2)
            return
        for ch in text:
            ks = char_to_keysym(ch)
            self.keysym_state(ks, True)
            time.sleep(delay_s)
            self.keysym_state(ks, False)
            time.sleep(delay_s)

    def press_keys(self, combo: str) -> None:
        parts = [p.strip() for p in combo.split("+") if p.strip()]
        if not parts:
            raise ValueError("Empty key combination")
        lowered = [p.casefold() for p in parts]
        if all(p in EVDEV_KEYCODES for p in lowered):
            codes = [EVDEV_KEYCODES[p] for p in lowered]
            pressed_codes: list[int] = []
            try:
                for kc in codes:
                    self.keycode_state(kc, True)
                    pressed_codes.append(kc)
                    time.sleep(0.02)
                time.sleep(0.03)
            finally:
                for kc in reversed(pressed_codes):
                    self.keycode_state(kc, False)
                    time.sleep(0.01)
            return
        syms = [key_name_to_keysym(part) for part in parts]
        pressed: list[int] = []
        try:
            for ks in syms:
                self.keysym_state(ks, True)
                pressed.append(ks)
                time.sleep(0.02)
            time.sleep(0.03)
        finally:
            for ks in reversed(pressed):
                self.keysym_state(ks, False)
                time.sleep(0.01)

    def release_all(self) -> None:
        if not self._rd or not self._session_handle:
            self._held_buttons.clear()
            self._held_keys.clear()
            self._held_keycodes.clear()
            return
        for code in list(self._held_buttons):
            try:
                self._rd.NotifyPointerButton(
                    self._session_handle, {}, dbus.Int32(code), dbus.UInt32(0)
                )
            except dbus.DBusException:
                pass
            self._held_buttons.discard(code)
        for kc in list(self._held_keycodes):
            try:
                self._rd.NotifyKeyboardKeycode(
                    self._session_handle, {}, dbus.Int32(kc), dbus.UInt32(0)
                )
            except dbus.DBusException:
                pass
            self._held_keycodes.discard(kc)
        for ks in list(self._held_keys):
            try:
                self._rd.NotifyKeyboardKeysym(
                    self._session_handle, {}, dbus.Int32(ks), dbus.UInt32(0)
                )
            except dbus.DBusException:
                pass
            self._held_keys.discard(ks)

    def close(self) -> None:
        self.release_all()
        if self._bus and self._session_handle:
            try:
                obj = self._bus.get_object(PORTAL_BUS, self._session_handle)
                dbus.Interface(obj, SESSION_IFACE).Close()
            except dbus.DBusException:
                pass
        self._session_handle = None
        self.streams = []
