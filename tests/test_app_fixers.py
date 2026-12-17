import asyncio

from autonomous_ia import app_fixers, vision


class Button:
    def __init__(self, name="button"):
        self.name = name
        self.clicked = 0

    async def click(self):
        self.clicked += 1

    async def evaluate_handle(self, script):
        return self


class Keyboard:
    def __init__(self):
        self.presses = []
        self.typed = []

    async def press(self, key):
        self.presses.append(key)

    async def type(self, text):
        self.typed.append(text)


class Page:
    def __init__(self, selectors=None):
        self.selectors = selectors or {}
        self.keyboard = Keyboard()
        self.queries = []
        self.reloaded = 0
        self.focused = None

    async def query_selector(self, selector):
        self.queries.append(selector)
        return self.selectors.get(selector)

    async def reload(self):
        self.reloaded += 1

    async def evaluate(self, script):
        return self.focused


def _fast_sleep(monkeypatch):
    async def sleep(seconds):
        return None

    monkeypatch.setattr(app_fixers.asyncio, "sleep", sleep)


def test_fix_strategy_matches_case_insensitively():
    strategy = app_fixers.FixStrategy("x", [r"error"], lambda page, errors: None)
    assert strategy.matches("ERROR happened")
    assert not strategy.matches("all good")


def test_fixer_without_page_applies_nothing():
    fixer = app_fixers.create_fixer()
    assert fixer.page is None
    assert asyncio.run(fixer.fix([{"text": "error"}])) == []


def test_fixer_applies_and_skips_failing_strategies(monkeypatch):
    _fast_sleep(monkeypatch)
    calls = []

    async def good(page, errors):
        calls.append("good")

    async def bad(page, errors):
        raise RuntimeError("no luck")

    fixer = app_fixers.AppFixer(Page())
    fixer.strategies = []
    fixer.register(app_fixers.FixStrategy("bad", [r"bad"], bad, priority=10))
    fixer.register(app_fixers.FixStrategy("good", [r"boom"], good, priority=1))
    applied = asyncio.run(fixer.fix([{"text": "boom bad"}]))
    assert applied == ["good"]
    assert calls == ["good"]


def test_dismiss_dialog_clicks_or_sends_escape(monkeypatch):
    _fast_sleep(monkeypatch)
    button = Button()
    selector = '[role="dialog"] button:has-text("OK")'
    page = Page({selector: button})
    fixer = app_fixers.AppFixer(page)
    asyncio.run(fixer._dismiss_dialog(page, []))
    assert button.clicked == 1

    page = Page()
    asyncio.run(fixer._dismiss_dialog(page, []))
    assert "Escape" in page.keyboard.presses


def test_retry_reload_and_clear_input(monkeypatch):
    _fast_sleep(monkeypatch)
    page = Page()
    fixer = app_fixers.AppFixer(page)
    asyncio.run(fixer._retry_with_delay(page, []))
    asyncio.run(fixer._reload_page(page, []))
    assert page.reloaded == 1
    page.focused = object()
    asyncio.run(fixer._clear_retype_input(page, []))
    assert "Control+a" in page.keyboard.presses
    assert "Delete" in page.keyboard.presses
    page.focused = None
    asyncio.run(fixer._clear_retype_input(page, []))


def test_mysql_use_database_executes_with_shortcut(monkeypatch):
    _fast_sleep(monkeypatch)
    monkeypatch.setattr(app_fixers, "get_app_config", lambda name: {"database": "DEVSOFT"})
    editor = Button()
    page = Page({".monaco-editor.msg.codeEditor": editor})
    fixer = app_fixers.AppFixer(page)
    asyncio.run(fixer._mysql_fix_use_database(page, []))
    assert editor.clicked == 1
    assert "Control+Shift+Enter" in page.keyboard.presses
    assert page.keyboard.typed == ["USE DEVSOFT;"]

    exec_all = Button()
    page = Page({
        ".monaco-editor, .editorHost, [role=\"code\"], .codeEditor": editor,
        '[role="button"]:has-text("Execute All")': exec_all,
    })
    asyncio.run(fixer._mysql_fix_use_database(page, []))
    assert exec_all.clicked == 1

    monkeypatch.setattr(app_fixers, "get_app_config", lambda name: {"database": "OTHER"})
    page = Page({
        ".monaco-editor.msg.codeEditor": editor,
        'svg[data-icon="bolt"]': Button(),
    })
    asyncio.run(fixer._mysql_fix_use_database(page, []))
    assert page.keyboard.typed == ["USE OTHER;"]


def test_mysql_create_table_calls_use_database(monkeypatch):
    _fast_sleep(monkeypatch)
    calls = []

    async def use_database(self, page, errors):
        calls.append(page)

    monkeypatch.setattr(app_fixers.AppFixer, "_mysql_fix_use_database", use_database)
    page = Page()
    asyncio.run(app_fixers.AppFixer(page)._mysql_fix_create_table(page, []))
    assert calls == [page]


def test_pt_reconnect_device_clicks_a_button_or_stops(monkeypatch):
    _fast_sleep(monkeypatch)
    button = Button()
    page = Page({'button:has-text("Connect")': button})
    fixer = app_fixers.AppFixer(page)
    asyncio.run(fixer._pt_reconnect_device(page, []))
    assert button.clicked == 1

    page = Page()
    asyncio.run(fixer._pt_reconnect_device(page, []))
    assert page.queries


def test_fix_native_atspi_clicks_an_allowed_button(monkeypatch):
    from autonomous_ia.backends import atspi

    class Node:
        name = "OK"

    clicked = []
    monkeypatch.setattr(atspi, "find_app_dialog_button", lambda app, allowed: Node())
    monkeypatch.setattr(atspi, "_click_node", lambda node: clicked.append(node.name))
    assert app_fixers.fix_native_atspi("App") == "atspi:OK"
    assert clicked == ["OK"]


def test_fix_native_atspi_uses_vision_only_when_no_button(monkeypatch):
    from autonomous_ia.backends import atspi

    class Node:
        name = "Close"

    choices = []
    monkeypatch.setattr(atspi, "find_app_dialog_button", lambda app, allowed: None)
    monkeypatch.setattr(vision, "enabled", lambda: True)
    monkeypatch.setattr(vision, "pick_button", lambda shot, names: "Close")
    monkeypatch.setattr(atspi, "_click_node", lambda node: choices.append(node.name))

    def find(app, allowed):
        return Node() if allowed == {"close"} else None

    monkeypatch.setattr(atspi, "find_app_dialog_button", find)
    assert app_fixers.fix_native_atspi("App", screenshot="shot") == "atspi:Close"
    assert choices == ["Close"]

    monkeypatch.setattr(vision, "enabled", lambda: False)
    assert app_fixers.fix_native_atspi("App", screenshot="shot") is None


def test_fix_native_atspi_handles_click_failure(monkeypatch):
    from autonomous_ia.backends import atspi

    class Node:
        name = "OK"

    monkeypatch.setattr(atspi, "find_app_dialog_button", lambda app, allowed: Node())

    def fail(node):
        raise RuntimeError("gone")

    monkeypatch.setattr(atspi, "_click_node", fail)
    assert app_fixers.fix_native_atspi("App") is None
