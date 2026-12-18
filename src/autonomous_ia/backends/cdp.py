"""Chrome DevTools Protocol backend via Playwright.

Use it only when the running app opens a CDP port. The probe reads
``/json/version``. One connection stays open for the session. Actions read the
DOM text without a screenshot. Only an observation takes a screenshot. The
backend disconnects without closing the user's app.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import time
from pathlib import Path
from typing import Any, ClassVar
from urllib.request import urlopen

from .base import (
    Action,
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)

SETTLE_MS = 200
CONNECT_TIMEOUT_MS = 60000
SNAPSHOT_SCRIPT = """() => {
  if (!document.body) return '';
  const parts = [document.body.innerText || ''];
  for (const el of document.querySelectorAll('input, textarea, select')) {
    parts.push(String(el.value ?? ''));
    if (el.type === 'checkbox' || el.type === 'radio') parts.push(String(el.checked));
  }
  return parts.join('\\n');
}"""


def _version(port: int) -> dict | None:
    if not 0 < port < 65536:
        return None
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/json/version", timeout=1.5
        ) as response:
            return json.load(response)
    except Exception:
        return None


def _first_page(browser):
    for context in browser.contexts:
        if context.pages:
            return context.pages[0]
    raise BackendError("CDP is open but the app has no page")


class CdpBackend:
    name = "cdp"
    capabilities: ClassVar[set[Capability]] = {
        Capability.TEXT, Capability.SCREENSHOT,
        Capability.POINTER, Capability.KEYBOARD, Capability.GESTURE,
    }

    def __init__(self, port: int, capture_dir: str | Path = "."):
        self.port = port
        self.capture = Path(capture_dir) / "cdp.png"
        self._playwright: Any = None
        self._browser: Any = None
        self._page: Any = None
        self._last_dom: tuple[str, str] | None = None
        self._last_digest: str | None = None

    def probe(self) -> ProbeResult:
        info = _version(self.port)
        if info is None:
            return ProbeResult(False, f"no CDP endpoint on port {self.port}")
        return ProbeResult(True)

    def _connect(self):
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.connect_over_cdp(
            f"http://127.0.0.1:{self.port}", timeout=CONNECT_TIMEOUT_MS
        )
        return _first_page(self._browser)

    def _ensure_page(self):
        if self._page is not None:
            with contextlib.suppress(Exception):
                if not self._page.is_closed():
                    return self._page
        self._disconnect()
        try:
            self._page = self._connect()
        except Exception as exc:
            self._disconnect()
            raise BackendError(f"CDP connect failed: {exc}") from exc
        return self._page

    def _disconnect(self) -> None:
        self._page = None
        self._browser = None
        playwright, self._playwright = self._playwright, None
        if playwright is not None:
            with contextlib.suppress(Exception):
                playwright.stop()

    def _window_digest(self) -> str:
        try:
            from . import atspi

            if not atspi.available():
                return ""
            windows = atspi.list_windows()
        except Exception:
            return ""
        if not windows:
            return ""
        basis = "|".join(
            f"{window.get('app', '')}:{window.get('title', '')}" for window in windows
        )
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]

    def _snapshot(self, page, screenshot: bool) -> Observation:
        try:
            title = page.title()
            text = page.evaluate(SNAPSHOT_SCRIPT) or ""
            key = (title, text)
            meta: dict = {}
            if screenshot:
                self.capture.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(self.capture))
                self._last_digest = None
            elif key == self._last_dom:
                data = page.screenshot(type="png")
                visual = hashlib.sha256(data or b"").hexdigest()[:16]
                digest = f"{visual}:{self._window_digest()}"
                meta["state_digest"] = digest
                if digest == self._last_digest:
                    meta["state_limited"] = True
                self._last_digest = digest
            else:
                self._last_digest = None
            self._last_dom = key
        except Exception as exc:
            raise BackendError(f"CDP observation failed: {exc}") from exc
        return Observation(
            app=title,
            window=title,
            screenshot=self.capture if screenshot else None,
            text=text,
            timestamp=time.time(),
            meta=meta,
        )

    def observe(self, target: str | None = None) -> Observation:
        page = self._ensure_page()
        return self._snapshot(page, screenshot=True)

    def act(self, action: Action) -> ActionResult:
        page = self._ensure_page()
        try:
            if action.kind == "click":
                if action.x is not None and action.y is not None:
                    page.mouse.click(action.x, action.y)
                elif action.target:
                    page.click(action.target, timeout=action.timeout_s * 1000)
                else:
                    raise BackendError("CDP click needs a selector or x and y")
            elif action.kind == "type":
                page.keyboard.type(action.value or "")
            elif action.kind == "key":
                page.keyboard.press(action.value or "Enter")
            elif action.kind == "focus":
                page.bring_to_front()
            elif action.kind == "drag":
                if None in (action.x, action.y, action.x2, action.y2):
                    raise BackendError("drag needs start and end coordinates")
                page.mouse.move(action.x, action.y)
                page.mouse.down()
                page.mouse.move(action.x2, action.y2)
                page.mouse.up()
            else:
                raise BackendError(f"CDP cannot do {action.kind!r}")
            page.wait_for_timeout(SETTLE_MS)
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(f"CDP {action.kind} failed: {exc}") from exc
        return ActionResult(True, self._snapshot(page, screenshot=False))

    def close(self) -> None:
        self._disconnect()
