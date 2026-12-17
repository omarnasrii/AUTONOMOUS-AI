"""AT-SPI backend logic with fake accessibility nodes.

No accessibility bus or display is needed. This covers the tree helpers and
the backend without a real GTK window.
"""
from types import SimpleNamespace

import pytest

from autonomous_ia.backends import atspi
from autonomous_ia.backends.base import Action, BackendError


class FakeAction:
    def __init__(self, names, fail_on_name=False, fail_do=False):
        self.names = names
        self.nActions = len(names)
        self.fail_on_name = fail_on_name
        self.fail_do = fail_do
        self.calls = []

    def getName(self, index):
        if self.fail_on_name:
            raise RuntimeError("broken action name")
        return self.names[index]

    def doAction(self, index):
        if self.fail_do:
            raise RuntimeError("action failed")
        self.calls.append(index)


class FakeComponent:
    def __init__(self, rect, fail=False, owner=None):
        self.rect = rect
        self.fail = fail
        self.owner = owner

    def getExtents(self, coords):
        if self.fail:
            raise RuntimeError("no extents")
        return self.rect

    def grabFocus(self):
        if self.owner is not None:
            self.owner.focus_calls += 1


class FakeText:
    def __init__(self, owner):
        self.owner = owner

    def getText(self, start, end):
        return self.owner.current_text()


class FakeEditable:
    def __init__(self, owner, set_fails=False, insert_fails=False, ignore_insert=False):
        self.owner = owner
        self.set_fails = set_fails
        self.insert_fails = insert_fails
        self.ignore_insert = ignore_insert

    def setTextContents(self, text):
        if self.set_fails:
            raise RuntimeError("set failed")
        self.owner.text_value = text

    def deleteText(self, start, end):
        if self.insert_fails:
            raise RuntimeError("insert failed")
        self.owner.text_value = ""

    def insertText(self, start, text, length):
        if self.insert_fails:
            raise RuntimeError("insert failed")
        if not self.ignore_insert:
            self.owner.text_value = text


class FakeState:
    def __init__(self, focused):
        self.focused = focused

    def contains(self, state):
        assert state == "focused"
        return self.focused


class FakeNode:
    def __init__(
        self,
        name,
        role="panel",
        children=(),
        rect=(10, 20, 300, 200),
        actions=None,
        text=None,
        editable=False,
        focused=False,
        extents_fail=False,
        role_fail=False,
        child_count_fail=False,
        index_fail=False,
        state_fail=False,
        set_fails=False,
        insert_fails=False,
        ignore_insert=False,
    ):
        self.name = name
        self._role = role
        self.children = list(children)
        self.rect = rect
        self.actions = actions
        self.text = text
        self.editable = editable
        self.focused = focused
        self.extents_fail = extents_fail
        self.role_fail = role_fail
        self.child_count_fail = child_count_fail
        self.index_fail = index_fail
        self.state_fail = state_fail
        self.set_fails = set_fails
        self.insert_fails = insert_fails
        self.ignore_insert = ignore_insert
        self.text_value = None
        self.focus_calls = 0

    def current_text(self) -> str:
        if self.text_value is not None:
            return self.text_value
        return self.text or ""

    @property
    def childCount(self):
        if self.child_count_fail:
            raise RuntimeError("broken child count")
        return len(self.children)

    def __getitem__(self, index):
        if self.index_fail:
            raise RuntimeError("broken child")
        return self.children[index]

    def __iter__(self):
        return iter(self.children)

    def getRoleName(self):
        if self.role_fail:
            raise RuntimeError("broken role")
        return self._role

    def queryComponent(self):
        return FakeComponent(self.rect, fail=self.extents_fail, owner=self)

    def queryAction(self):
        if self.actions is None:
            raise RuntimeError("no action interface")
        return self.actions

    def queryText(self):
        if self.text is None:
            raise RuntimeError("no text interface")
        return FakeText(self)

    def queryEditableText(self):
        if not self.editable:
            raise RuntimeError("not editable")
        return FakeEditable(
            self,
            set_fails=self.set_fails,
            insert_fails=self.insert_fails,
            ignore_insert=self.ignore_insert,
        )

    def getState(self):
        if self.state_fail:
            raise RuntimeError("broken state")
        return FakeState(self.focused)


def fake_pyatspi(desktop):
    return SimpleNamespace(
        Registry=SimpleNamespace(getDesktop=lambda index: desktop),
        DESKTOP_COORDS=1,
        STATE_FOCUSED="focused",
    )


def desktop_with(*apps):
    return list(apps)


def test_available_tracks_pyatspi(monkeypatch):
    monkeypatch.setattr(atspi, "pyatspi", SimpleNamespace())
    assert atspi.available() is True
    monkeypatch.setattr(atspi, "pyatspi", None)
    assert atspi.available() is False


def test_children_yields_children_with_depth():
    child = FakeNode("ok", "push button")
    parent = FakeNode("root", "frame", children=[child])
    assert list(atspi._children(parent, 2)) == [(child, 2)]


def test_list_windows_filters_and_survives_broken_nodes(monkeypatch):
    good = FakeNode("Main", "frame")
    small = FakeNode("Tiny", "frame", rect=(0, 0, 10, 10))
    broken_role = FakeNode("Broken", "frame", role_fail=True)
    broken_extents = FakeNode("NoExtents", "frame", extents_fail=True)
    filler = FakeNode("filler", "filler")
    app = FakeNode("App", "application", children=[
        good, small, broken_role, broken_extents, filler,
    ])
    monkeypatch.setattr(atspi, "pyatspi", None)
    assert atspi.list_windows() == []
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(app)))
    assert atspi.list_windows() == [{"app": "App", "title": "Main"}]
    app.name = None
    assert atspi.list_windows() == [{"app": "", "title": "Main"}]


def test_list_windows_handles_no_bus(monkeypatch):
    class BrokenRegistry:
        def getDesktop(self, index):
            raise RuntimeError("no accessibility bus")

    monkeypatch.setattr(
        atspi, "pyatspi", SimpleNamespace(Registry=BrokenRegistry())
    )
    assert atspi.list_windows() == []


def test_find_window_matches_and_skips_broken(monkeypatch):
    smaller = FakeNode("Other", "frame", rect=(0, 0, 20, 20))
    no_extents = FakeNode("Target", "frame", extents_fail=True)
    target = FakeNode("Target", "frame", rect=(1, 2, 400, 300))
    wrong = FakeNode("Elsewhere", "frame")
    app = FakeNode("MyApp", "application", children=[
        smaller, no_extents, FakeNode("x", "filler"), target,
    ])
    other = FakeNode("OtherApp", "application", children=[wrong])
    monkeypatch.setattr(atspi, "pyatspi", None)
    assert atspi.find_window("MyApp") is None
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(other, app)))
    found = atspi.find_window("myapp")
    assert found == (target, 1, 2, 400, 300)
    assert atspi.find_window("Missing") is None


def test_tree_text_skips_containers_and_ties_depth():
    leaf = FakeNode("Save", "push button")
    child = FakeNode("Panel", "panel", children=[leaf])
    root = FakeNode("Main", "frame", children=[child])
    text = atspi.tree_text(root, depth=5)
    assert "frame: Main" in text
    assert "push button: Save" in text
    assert "panel: Panel" not in text
    shallow = atspi.tree_text(root, depth=0)
    assert "Save" not in shallow


def test_find_by_name_walks_the_tree():
    leaf = FakeNode("Show result", "push button")
    root = FakeNode("Main", "frame", children=[FakeNode("Panel", "panel", children=[leaf])])
    assert atspi.find_by_name(root, "show result") is leaf
    assert atspi.find_by_name(root, "absent") is None
    assert atspi.find_by_name(root, "Main", depth=0) is root
    assert atspi.find_by_name(FakeNode("Main", "frame"), "absent", depth=0) is None


def test_iter_nodes_handles_broken_children():
    good = FakeNode("B", "push button")
    broken_count = FakeNode("X", "panel", child_count_fail=True)
    broken_index = FakeNode("Y", "panel", children=[good], index_fail=True)
    root = FakeNode("A", "frame", children=[good, broken_count, broken_index, FakeNode("deep", "panel", children=[FakeNode("Deeper", "push button")])])
    nodes = list(atspi.iter_nodes(root, max_depth=1))
    names = [node.name for node in nodes]
    assert "A" in names and "B" in names and "Deeper" not in names
    shallow = list(atspi.iter_nodes(root, max_depth=0))
    assert shallow == [root]


def test_find_button_skips_broken_and_matches_name():
    target = FakeNode("Save", "push button")
    root = FakeNode("Root", "frame", children=[
        FakeNode("bad", "push button", role_fail=True),
        FakeNode("Label", "label"),
        target,
    ])
    assert atspi.find_button(root, {"save"}) is target
    assert atspi.find_button(root, {"missing"}) is None


def test_find_dialog_button_only_searches_dialogs():
    window_button = FakeNode("OK", "push button")
    dialog_button = FakeNode("OK", "push button")
    dialog = FakeNode("Alert", "alert", children=[dialog_button])
    root = FakeNode("Main", "frame", children=[
        FakeNode("broken", "push button", role_fail=True),
        window_button, dialog,
    ])
    assert atspi.find_dialog_button(root, {"ok"}) is dialog_button
    no_dialog = FakeNode("Main", "frame", children=[window_button])
    assert atspi.find_dialog_button(no_dialog, {"ok"}) is None


def test_find_app_dialog_button_searches_matching_app(monkeypatch):
    button = FakeNode("Close", "push button")
    dialog = FakeNode("Alert", "alert", children=[button])
    app = FakeNode("Target", "application", children=[FakeNode("Main", "frame", children=[dialog])])
    other = FakeNode("Other", "application", children=[FakeNode("Main", "frame")])
    monkeypatch.setattr(atspi, "pyatspi", None)
    assert atspi.find_app_dialog_button("Target", {"close"}) is None
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(other, app)))
    assert atspi.find_app_dialog_button("target", {"close"}) is button
    assert atspi.find_app_dialog_button("target", {"unused"}) is None
    assert atspi.find_app_dialog_button("nothing", {"close"}) is None


def test_action_name_and_click_selection():
    assert atspi._action_names(FakeNode("x", "panel")) == []
    broken_names = FakeNode("x", "panel", actions=FakeAction(["press"], fail_on_name=True))
    assert atspi._action_names(broken_names) == []
    node = FakeNode("k", "panel", actions=FakeAction(["press", "click"]))
    assert atspi._click_node(node) == "click"
    assert node.actions.calls == [1]
    unnamed = FakeNode("k", "panel", actions=FakeAction([]))
    assert atspi._click_node(unnamed) == "action0"
    assert unnamed.actions.calls == [0]


def test_text_helpers_handle_missing_text():
    assert atspi._text_of(FakeNode("x", "panel")) is None
    assert atspi._text_of(FakeNode("x", "panel", text="hello")) == "hello"


def test_set_text_uses_set_contents_first():
    node = FakeNode("x", "panel", text="old", editable=True)
    assert atspi._set_text(node, "new") == "set_text_contents"
    assert node.current_text() == "new"


def test_set_text_falls_back_to_insert():
    node = FakeNode("x", "panel", editable=True, set_fails=True, text="old")
    assert atspi._set_text(node, "new") == "insert_text"
    assert node.text_value == "new"


def test_set_text_raises_on_insert_failure():
    node = FakeNode("x", "panel", editable=True, set_fails=True, insert_fails=True)
    with pytest.raises(BackendError, match="AT-SPI type failed"):
        atspi._set_text(node, "new")


def test_set_text_raises_on_read_back_mismatch():
    node = FakeNode(
        "x", "panel", editable=True, set_fails=True, ignore_insert=True
    )
    with pytest.raises(BackendError, match="read-back"):
        atspi._set_text(node, "new")


def test_find_focused_editable_skips_broken_and_returns_node(monkeypatch):
    monkeypatch.setattr(atspi, "pyatspi", SimpleNamespace(STATE_FOCUSED="focused"))
    editable = FakeNode("Entry", "text", editable=True, focused=True)
    root = FakeNode("Main", "frame", children=[
        FakeNode("broken", "panel", state_fail=True),
        FakeNode("Label", "label", focused=True),
        editable,
    ])
    assert atspi.find_focused_editable(root) is editable
    none_root = FakeNode("Main", "frame", children=[FakeNode("Label", "label")])
    assert atspi.find_focused_editable(none_root) is None


def test_backend_probe_and_observe(monkeypatch):
    monkeypatch.setattr(atspi, "pyatspi", None)
    backend = atspi.AtspiBackend("MyApp")
    assert backend.probe().ok is False

    window = FakeNode("MyApp", "frame", rect=(5, 6, 300, 200), children=[
        FakeNode("Status", "label"),
    ])
    app = FakeNode("MyApp", "application", children=[window])
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(app)))
    assert backend.probe().ok is True
    observation = backend.observe()
    assert observation.app == "MyApp"
    assert "Status" in observation.text
    assert observation.meta["rect"] == (5, 6, 300, 200)
    assert backend.rect == (5, 6, 300, 200)
    backend.close()


def test_backend_observe_raises_when_window_is_gone(monkeypatch):
    empty = FakeNode("Other", "application", children=[])
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(empty)))
    with pytest.raises(BackendError, match="gone"):
        atspi.AtspiBackend("MyApp").observe()


def test_backend_act_window_missing(monkeypatch):
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with()))
    with pytest.raises(BackendError, match="gone"):
        atspi.AtspiBackend("MyApp").act(Action("focus"))


def _backend_with_window(monkeypatch, *children):
    window = FakeNode("MyApp", "frame", children=list(children))
    app = FakeNode("MyApp", "application", children=[window])
    monkeypatch.setattr(atspi, "pyatspi", fake_pyatspi(desktop_with(app)))
    return atspi.AtspiBackend("MyApp"), window


def test_backend_act_focus_and_click(monkeypatch):
    button = FakeNode("Show result", "push button", actions=FakeAction(["click"]))
    backend, window = _backend_with_window(monkeypatch, button)
    assert backend.act(Action("focus")).ok is True
    assert window.focus_calls == 1
    assert backend.act(Action("click", target="Show result")).ok is True
    assert button.actions.calls == [0]

    with pytest.raises(BackendError, match="no widget named"):
        backend.act(Action("click", target="Missing"))

    broken = FakeNode("Fail", "push button", actions=FakeAction(["click"], fail_do=True))
    backend, _ = _backend_with_window(monkeypatch, broken)
    with pytest.raises(BackendError, match="AT-SPI click failed"):
        backend.act(Action("click", target="Fail"))


def test_backend_act_type_writes_a_editable_widget(monkeypatch):
    entry = FakeNode("Name", "text", editable=True, text="")
    backend, _ = _backend_with_window(monkeypatch, entry)
    result = backend.act(Action("type", target="Name", value="hello"))
    assert result.ok is True
    assert entry.current_text() == "hello"


def test_backend_act_type_falls_back_to_focused_editable(monkeypatch):
    entry = FakeNode("Unnamed", "text", editable=True, focused=True, text="")
    backend, _ = _backend_with_window(monkeypatch, entry)
    assert backend.act(Action("type", value="abc")).ok is True
    assert entry.current_text() == "abc"


def test_backend_act_type_falls_back_to_keyboard(monkeypatch):
    from autonomous_ia.backends import pixel

    calls = []
    monkeypatch.setattr(pixel, "type_text", lambda text: calls.append(text))
    backend, window = _backend_with_window(monkeypatch)
    assert backend.act(Action("type", value="raw")).ok is True
    assert calls == ["raw"]
    assert window.focus_calls == 1


def test_backend_act_type_falls_back_when_write_fails(monkeypatch):
    from autonomous_ia.backends import pixel

    calls = []
    monkeypatch.setattr(pixel, "type_text", lambda text: calls.append(text))
    entry = FakeNode("Name", "text", editable=True, set_fails=True, insert_fails=True)
    backend, _ = _backend_with_window(monkeypatch, entry)
    assert backend.act(Action("type", target="Name", value="raw")).ok is True
    assert calls == ["raw"]


def test_backend_act_key_and_unknown(monkeypatch):
    from autonomous_ia.backends import pixel

    keys = []
    monkeypatch.setattr(pixel, "press_key", lambda key: keys.append(key))
    backend, window = _backend_with_window(monkeypatch)
    assert backend.act(Action("key", value="Return")).ok is True
    assert keys == ["Return"]
    assert window.focus_calls == 1
    with pytest.raises(BackendError, match="cannot do"):
        backend.act(Action("scroll"))
