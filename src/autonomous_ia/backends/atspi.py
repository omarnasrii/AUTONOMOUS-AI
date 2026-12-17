"""Accessibility backend (AT-SPI via pyatspi).

Packet Tracer exposes its frame and toolbars here, not the canvas. The backend
can focus a window, read widget text, and press named buttons. Proof of the
canvas comes from a screenshot.
"""
from __future__ import annotations

import contextlib
import time
from typing import Any, ClassVar

from .base import (
    Action,
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)

try:
    import pyatspi
except ImportError:  # pragma: no cover - depends on the system
    pyatspi = None

ROLES = ("frame", "window", "dialog")
DIALOG_ROLES = {"dialog", "alert", "alert dialog", "file chooser"}
PREFERRED_ACTIONS = ("click", "press", "activate", "toggle", "check", "uncheck")


def available() -> bool:
    return pyatspi is not None


def _children(accessible, depth: int):
    for index in range(accessible.childCount):
        child = accessible[index]
        yield child, depth


def _role(node) -> str | None:
    try:
        return node.getRoleName()
    except Exception:  # noqa: BLE001 - a broken node is skipped
        return None


def _extents(node):
    try:
        return node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    except Exception:  # noqa: BLE001 - a broken node is skipped
        return None


def _child_count(node) -> int | None:
    try:
        return node.childCount
    except Exception:  # noqa: BLE001 - a broken node is skipped
        return None


def _child_at(node, index: int):
    try:
        return node[index]
    except Exception:  # noqa: BLE001 - a broken node is skipped
        return None


def list_windows(min_width: int = 100) -> list[dict]:
    """Return open top-level windows as {app, title}."""
    if pyatspi is None:
        return []
    try:
        desktop = pyatspi.Registry.getDesktop(0)
    except Exception:  # noqa: BLE001 - no accessibility bus
        return []
    windows = []
    for app in desktop:
        app_label = app.name or ""
        for child in app:
            if _role(child) not in ROLES:
                continue
            extents = _extents(child)
            if extents is None:
                continue
            _, _, width, height = extents
            if width < min_width or height < min_width:
                continue
            windows.append({"app": app_label, "title": child.name or ""})
    return windows


def find_window(app_name: str, min_width: int = 100):
    """Return (window, x, y, width, height) for the first match."""
    if pyatspi is None:
        return None
    desktop = pyatspi.Registry.getDesktop(0)
    needle = app_name.casefold()
    for app in desktop:
        if needle not in (app.name or "").casefold():
            continue
        for child in app:
            if _role(child) not in ROLES:
                continue
            extents = _extents(child)
            if extents is None:
                continue
            x, y, width, height = extents
            if width >= min_width and height >= min_width:
                return child, int(x), int(y), int(width), int(height)
    return None


def tree_text(accessible, depth: int = 3) -> str:
    """Flatten the names and roles of the tree."""
    lines = []

    def walk(node, level):
        name = node.name or ""
        role = node.getRoleName()
        if name and role not in ("filler", "panel"):
            lines.append(f"{'  ' * level}{role}: {name}")
        if level >= depth:
            return
        for child in node:
            walk(child, level + 1)

    walk(accessible, 0)
    return "\n".join(lines)


def find_by_name(accessible, name: str, depth: int = 8):
    needle = name.casefold()
    if (accessible.name or "").casefold() == needle:
        return accessible
    if depth <= 0:
        return None
    for child in accessible:
        found = find_by_name(child, name, depth - 1)
        if found is not None:
            return found
    return None


def iter_nodes(node, max_depth: int = 12):
    """Yield every accessible node under ``node``, including ``node``."""
    stack = [(node, 0)]
    while stack:
        current, level = stack.pop()
        yield current
        if level >= max_depth:
            continue
        count = _child_count(current)
        if count is None:
            continue
        for index in range(count - 1, -1, -1):
            child = _child_at(current, index)
            if child is not None:
                stack.append((child, level + 1))


def find_button(accessible, allowed: set[str], max_depth: int = 12):
    """Return the first button node whose name is in ``allowed``."""
    for node in iter_nodes(accessible, max_depth):
        role = _role(node)
        if role is None or "button" not in role.casefold():
            continue
        name = (node.name or "").strip().casefold()
        if name in allowed:
            return node
    return None


def find_dialog_button(accessible, allowed: set[str], max_depth: int = 12):
    """Return a button inside a dialog or alert node, never a plain window button."""
    for node in iter_nodes(accessible, max_depth):
        role = _role(node)
        if role is None or role.casefold() not in DIALOG_ROLES:
            continue
        button = find_button(node, allowed, max_depth)
        if button is not None:
            return button
    return None


def find_app_dialog_button(app_name: str, allowed: set[str]):
    """Search every top-level window of ``app_name`` for an allowed dialog button."""
    if pyatspi is None:
        return None
    desktop = pyatspi.Registry.getDesktop(0)
    needle = app_name.casefold()
    for app in desktop:
        if needle not in (app.name or "").casefold():
            continue
        for child in app:
            button = find_dialog_button(child, allowed)
            if button is not None:
                return button
    return None


def _action_name(action, index: int) -> str | None:
    try:
        return action.getName(index)
    except Exception:  # noqa: BLE001 - a broken action name is skipped
        return None


def _action_names(node) -> list[str]:
    try:
        action = node.queryAction()
    except Exception:  # noqa: BLE001 - an unsupported action interface is empty
        return []
    names = []
    for index in range(action.nActions):
        name = _action_name(action, index)
        if name is not None:
            names.append(name)
    return names


def _click_node(node) -> str:
    """Click using the first preferred AT-SPI action, else action 0."""
    action = node.queryAction()
    names = _action_names(node)
    index = 0
    lowered = [name.casefold() for name in names]
    for wanted in PREFERRED_ACTIONS:
        if wanted in lowered:
            index = lowered.index(wanted)
            break
    action.doAction(index)
    return names[index] if names else "action0"


def _text_of(node) -> str | None:
    try:
        return node.queryText().getText(0, -1)
    except Exception:  # noqa: BLE001 - a node without text returns None
        return None


def _set_text(node, text: str) -> str:
    """Write text through AT-SPI and read it back. Return the method used."""
    editable = node.queryEditableText()
    with contextlib.suppress(Exception):
        editable.setTextContents(text)
    if _text_of(node) == text:
        return "set_text_contents"
    current = _text_of(node) or ""
    try:
        editable.deleteText(0, len(current))
        editable.insertText(0, text, len(text))
    except Exception as exc:  # report a clear backend error
        raise BackendError(f"AT-SPI type failed: {exc}") from exc
    if _text_of(node) == text:
        return "insert_text"
    raise BackendError("AT-SPI type read-back does not match")


def _is_focused(node) -> bool:
    try:
        return bool(node.getState().contains(pyatspi.STATE_FOCUSED))
    except Exception:  # noqa: BLE001 - a broken node is skipped
        return False


def _has_editable_text(node) -> bool:
    try:
        node.queryEditableText()
    except Exception:  # noqa: BLE001 - not an editable node
        return False
    return True


def find_focused_editable(window):
    """Return the focused node when it accepts editable text."""
    for node in iter_nodes(window):
        if _is_focused(node) and _has_editable_text(node):
            return node
    return None


class AtspiBackend:
    name = "atspi"
    capabilities: ClassVar[set[Capability]] = {
        Capability.WINDOWS, Capability.TEXT, Capability.POINTER, Capability.KEYBOARD,
    }

    def __init__(self, app_name: str):
        self.app_name = app_name
        self.window: Any = None
        self.rect: tuple[int, int, int, int] | None = None

    def probe(self) -> ProbeResult:
        if pyatspi is None:
            return ProbeResult(False, "pyatspi is not installed")
        found = find_window(self.app_name)
        if found is None:
            return ProbeResult(False, f"no window for {self.app_name!r} in the tree")
        return ProbeResult(True)

    def observe(self, target: str | None = None) -> Observation:
        found = find_window(self.app_name)
        if found is None:
            raise BackendError(f"window {self.app_name!r} is gone")
        window, x, y, width, height = found
        self.window, self.rect = window, (x, y, width, height)
        return Observation(
            app=self.app_name,
            window=window.name or self.app_name,
            text=tree_text(window),
            timestamp=time.time(),
            meta={"rect": self.rect},
        )

    def act(self, action: Action) -> ActionResult:
        found = find_window(self.app_name)
        if found is None:
            raise BackendError(f"window {self.app_name!r} is gone")
        window = found[0]
        if action.kind == "focus":
            window.queryComponent().grabFocus()
        elif action.kind == "click":
            node = find_by_name(window, action.target or "")
            if node is None:
                raise BackendError(f"no widget named {action.target!r}")
            try:
                _click_node(node)
            except Exception as exc:  # report a clear backend error
                raise BackendError(f"AT-SPI click failed: {exc}") from exc
        elif action.kind == "type":
            text = action.value or ""
            node = find_by_name(window, action.target) if action.target else None
            if node is None:
                node = find_focused_editable(window)
            if node is not None:
                try:
                    _set_text(node, text)
                    return ActionResult(True, self.observe())
                except BackendError:
                    pass
            # No editable widget: fall back to keyboard injection.
            from . import pixel

            window.queryComponent().grabFocus()
            pixel.type_text(text)
        elif action.kind == "key":
            from . import pixel

            window.queryComponent().grabFocus()
            pixel.press_key(action.value or "Return")
        else:
            raise BackendError(f"AT-SPI cannot do {action.kind!r}")
        return ActionResult(True, self.observe())

    def close(self) -> None:
        pass
