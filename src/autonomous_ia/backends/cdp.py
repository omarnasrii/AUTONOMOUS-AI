"""Chrome DevTools Protocol backend via Playwright.

Use it only when the running app opens a CDP port. The probe reads
``/json/version``. The backend disconnects without closing the user's app.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from pathlib import Path
from typing import ClassVar

from .base import (
    Action,
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)


def _version(port: int) -> dict | None:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json/version", timeout=1.5
        ) as response:
            return json.load(response)
    except Exception:  # noqa: BLE001 - a closed port is the normal case
        return None


def _first_page(browser):
    for context in browser.contexts:
        if context.pages:
            return context.pages[0]
    raise BackendError("CDP is open but the app has no page")


async def _observe(port: int, capture: Path) -> Observation:
    from playwright.async_api import async_playwright

    playwright = await async_playwright().start()
    try:
        browser = await playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        page = _first_page(browser)
        text = await page.evaluate("document.body ? document.body.innerText : ''")
        title = await page.title()
        capture.parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(capture))
        return Observation(
            app=title, window=title, screenshot=capture,
            text=text or "", timestamp=time.time(),
        )
    finally:
        await playwright.stop()


async def _act(port: int, action: Action, capture: Path) -> Observation:
    from playwright.async_api import async_playwright

    playwright = await async_playwright().start()
    try:
        browser = await playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        page = _first_page(browser)
        if action.kind == "click":
            await page.click(action.target or "")
        elif action.kind == "type":
            await page.keyboard.type(action.value or "")
        elif action.kind == "key":
            await page.keyboard.press(action.value or "Enter")
        elif action.kind == "focus":
            await page.bring_to_front()
        else:
            raise BackendError(f"CDP cannot do {action.kind!r}")
        await asyncio.sleep(0.5)
        text = await page.evaluate("document.body ? document.body.innerText : ''")
        title = await page.title()
        capture.parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(capture))
        return Observation(
            app=title, window=title, screenshot=capture,
            text=text or "", timestamp=time.time(),
        )
    finally:
        await playwright.stop()


class CdpBackend:
    name = "cdp"
    capabilities: ClassVar[set[Capability]] = {
        Capability.TEXT, Capability.SCREENSHOT,
        Capability.POINTER, Capability.KEYBOARD,
    }

    def __init__(self, port: int, capture_dir: str | Path = "."):
        self.port = port
        self.capture = Path(capture_dir) / "cdp.png"

    def probe(self) -> ProbeResult:
        info = _version(self.port)
        if info is None:
            return ProbeResult(False, f"no CDP endpoint on port {self.port}")
        return ProbeResult(True)

    def observe(self, target: str | None = None) -> Observation:
        return asyncio.run(_observe(self.port, self.capture))

    def act(self, action: Action) -> ActionResult:
        return ActionResult(True, asyncio.run(_act(self.port, action, self.capture)))

    def close(self) -> None:
        pass
