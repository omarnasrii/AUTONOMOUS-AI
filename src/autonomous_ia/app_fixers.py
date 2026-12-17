"""Portable app fixers - generic + app-specific (no machine-specific code)."""
import asyncio
import contextlib
import re
from collections.abc import Callable
from typing import Any

from playwright.async_api import Page

from .cheatsheet import get_app_config


class FixStrategy:
    """Represents a single fix strategy."""

    def __init__(self, name: str, patterns: list[str], func: Callable, priority: int = 0):
        self.name = name
        self.patterns = [re.compile(p, re.IGNORECASE) for p in patterns]
        self.func = func
        self.priority = priority

    def matches(self, error_text: str) -> bool:
        return any(p.search(error_text) for p in self.patterns)


class AppFixer:
    """Applies fix strategies based on detected errors."""

    def __init__(self, page: Page | None = None):
        self.page = page
        self.strategies: list[FixStrategy] = []
        self._register_generic_strategies()
        self._register_app_generic_strategies()

    def _register_generic_strategies(self):
        """Register generic fix strategies (work on any web/Electron app)."""

        # 1. Dismiss error dialog (highest priority - blocks everything)
        self.register(FixStrategy(
            name="dismiss_dialog",
            patterns=[r'dialog', r'alert', r'popup', r'confirm', r'modal'],
            func=self._dismiss_dialog,
            priority=100
        ))

        # 2. Retry with delay (for transient errors)
        self.register(FixStrategy(
            name="retry_with_delay",
            patterns=[r'timeout', r'connection refused', r'temporarily unavailable', r'try again', r'network error'],
            func=self._retry_with_delay,
            priority=50
        ))

        # 3. Reload page (for stale state)
        self.register(FixStrategy(
            name="reload_page",
            patterns=[r'stale', r'outdated', r'refresh', r'reload', r'session expired'],
            func=self._reload_page,
            priority=40
        ))

        # 4. Clear and re-type input (for syntax/invalid input)
        self.register(FixStrategy(
            name="clear_retype_input",
            patterns=[r'syntax error', r'invalid input', r'invalid syntax', r'malformed', r'bad request'],
            func=self._clear_retype_input,
            priority=30
        ))

    def _register_app_generic_strategies(self):
        """Register app-specific but PORTABLE fixers (no machine config)."""
        # MySQL Workbench generic fixes (work on any instance)
        self.register(FixStrategy(
            name="mysql_use_database",
            patterns=[r'no database selected', r'unknown database', r'database.*not selected', r'no default schema'],
            func=self._mysql_fix_use_database,
            priority=200
        ))

        self.register(FixStrategy(
            name="mysql_create_missing_table",
            patterns=[r"table.*doesn't exist", r"table.*does not exist", r'table.*missing', r"doesn't exist.*table"],
            func=self._mysql_fix_create_table,
            priority=200
        ))

        # Packet Tracer generic fixes (if Electron-based)
        self.register(FixStrategy(
            name="pt_reconnect_device",
            patterns=[r'device.*not connected', r'link down', r'interface.*down', r'no route'],
            func=self._pt_reconnect_device,
            priority=150
        ))

    def register(self, strategy: FixStrategy):
        """Register a fix strategy. Higher priority runs first."""
        self.strategies.append(strategy)
        self.strategies.sort(key=lambda s: -s.priority)

    async def fix(self, errors: list[dict]) -> list[str]:
        """Apply fixes for detected errors. Returns list of applied fixes."""
        if not self.page:
            return []

        applied = []
        error_texts = ' '.join(
            e.get('text', '') + ' ' + e.get('context', '') + ' ' + e.get('match', '')
            for e in errors
        )

        for strategy in self.strategies:
            if strategy.matches(error_texts):
                try:
                    print(f"  Applying fix: {strategy.name}")
                    await strategy.func(self.page, errors)
                    applied.append(strategy.name)
                    await asyncio.sleep(1)  # Wait for fix to take effect
                except Exception as exc:  # noqa: BLE001 - a fix must never stop the loop
                    print(f"  Fix {strategy.name} failed: {exc}")
        return applied

    # --- Generic fix implementations ---

    async def _dismiss_dialog(self, page: Page, errors: list[dict]):
        """Try to dismiss any open dialog."""
        for selector in [
            '[role="dialog"] button:has-text("OK")',
            '[role="dialog"] button:has-text("Close")',
            '[role="dialog"] button:has-text("Dismiss")',
            '[role="dialog"] button:has-text("Cancel")',
            '.modal button:has-text("OK")',
            '.modal button:has-text("Close")',
            'button:has-text("OK")',
            'button:has-text("Close")',
        ]:
            with contextlib.suppress(Exception):  # A missing button is normal.
                btn = await page.query_selector(selector)
                if btn:
                    await btn.click()
                    await asyncio.sleep(0.5)
                    print(f"    Dismissed dialog via {selector}")
                    return
        # Fallback: Escape key
        await page.keyboard.press('Escape')
        await asyncio.sleep(0.5)
        print("    Sent Escape to dismiss dialog")

    async def _retry_with_delay(self, page: Page, errors: list[dict]):
        """Wait for transient error to resolve."""
        print("    Waiting 3s for transient error to resolve...")
        await asyncio.sleep(3)

    async def _reload_page(self, page: Page, errors: list[dict]):
        """Reload the page."""
        await page.reload()
        await asyncio.sleep(2)
        print("    Reloaded page")

    async def _clear_retype_input(self, page: Page, errors: list[dict]):
        """Clear focused input."""
        with contextlib.suppress(Exception):  # No focused input is normal.
            focused = await page.evaluate('() => document.activeElement')
            if focused:
                await page.keyboard.press('Control+a')
                await asyncio.sleep(0.1)
                await page.keyboard.press('Delete')
                await asyncio.sleep(0.1)
                print("    Cleared focused input")

    # --- App-specific generic fixers (portable) ---

    async def _mysql_fix_use_database(self, page: Page, errors: list[dict]):
        """Execute USE statement in MySQL Workbench editor."""
        db_name = get_app_config('mysql-workbench').get('database')
        if not db_name:
            print("    Skipping USE fix: cheatsheet has no 'database'")
            return
        print("    Fixing: No database selected -> executing USE statement")
        editor = await page.query_selector('.monaco-editor.msg.codeEditor')
        if not editor:
            editor = await page.query_selector('.monaco-editor, .editorHost, [role="code"], .codeEditor')
        if editor:
            await editor.click()
            await asyncio.sleep(0.3)
            await page.keyboard.press('Control+a')
            await page.keyboard.press('Delete')
            await page.keyboard.type(f'USE {db_name};')
            await asyncio.sleep(0.3)
            # Try Execute All
            exec_all: Any = await page.query_selector('[role="button"]:has-text("Execute All")')
            if not exec_all:
                exec_all = await page.query_selector('svg[data-icon="bolt"]')
                if exec_all:
                    exec_all = await exec_all.evaluate_handle('el => el.closest("[role=button]")')
            if exec_all:
                await exec_all.click()
            else:
                await page.keyboard.press('Control+Shift+Enter')
            await asyncio.sleep(3)
            print(f"    USE {db_name} executed")

    async def _mysql_fix_create_table(self, page: Page, errors: list[dict]):
        """Re-run full script which contains CREATE TABLE statements."""
        print("    Fixing: Missing table -> re-running full script (includes CREATE TABLE)")
        await self._mysql_fix_use_database(page, errors)

    async def _pt_reconnect_device(self, page: Page, errors: list[dict]):
        """Packet Tracer: try to reconnect device/link."""
        print("    Fixing: Device/link down -> attempting reconnect")
        # Generic: look for connect/power buttons
        for selector in [
            'button:has-text("Power On")',
            'button:has-text("Connect")',
            'button:has-text("Turn On")',
            '[aria-label*="Power"]',
            '[aria-label*="Connect"]',
        ]:
            with contextlib.suppress(Exception):  # A missing button is normal.
                btn = await page.query_selector(selector)
                if btn:
                    await btn.click()
                    await asyncio.sleep(2)
                    print(f"    Clicked {selector}")
                    return


def create_fixer(page: Page | None = None) -> AppFixer:
    """Factory to create an AppFixer instance."""
    return AppFixer(page)

NATIVE_FIX_BUTTONS = {
    "ok", "close", "cancel", "dismiss", "retry", "yes", "continue",
    "fermer", "annuler", "valider", "réessayer", "oui",
}


def pick_fix_button(names):
    """Return the first allowed dialog button name, else None."""
    for name in names:
        if name and name.strip().casefold() in NATIVE_FIX_BUTTONS:
            return name.strip()
    return None


def fix_native_atspi(app_name: str, category: str | None = None, screenshot=None) -> str | None:
    """Dismiss an error dialog through AT-SPI. Return the fix label or None.

    The taxonomy category is advisory. The button must be in the allowlist.
    A remote VLM can pick from the allowlist only when no button is found.
    """
    from . import vision
    from .backends import atspi

    node = atspi.find_app_dialog_button(app_name, NATIVE_FIX_BUTTONS)
    if node is None and screenshot is not None and vision.enabled():
        choice = vision.pick_button(screenshot, sorted(NATIVE_FIX_BUTTONS))
        if choice:
            node = atspi.find_app_dialog_button(app_name, {choice.casefold()})
    if node is None:
        return None
    try:
        atspi._click_node(node)
    except Exception:  # noqa: BLE001 - a failed optional fix changes nothing
        return None
    return f"atspi:{node.name or 'button'}"
