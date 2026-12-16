from autonomous_ia.backends import atspi


class FakeAction:
    def __init__(self, names):
        self.names = names
        self.calls = []

    @property
    def nActions(self):
        return len(self.names)

    def getName(self, index):
        return self.names[index]

    def doAction(self, index):
        self.calls.append(index)


class FakeText:
    def __init__(self, node):
        self.node = node

    def getText(self, start, end):
        return self.node.value


class FakeEditable:
    def __init__(self, node):
        self.node = node

    def setTextContents(self, text):
        self.node.value = text

    def deleteText(self, start, end):
        self.node.value = self.node.value[:start]

    def insertText(self, pos, text, length):
        self.node.value = self.node.value[:pos] + text + self.node.value[pos:]


class FakeNode:
    def __init__(self, name="", role="button", actions=None, editable=False):
        self.name = name
        self.role = role
        self.action = FakeAction(actions or [])
        self.value = ""
        self.editable = editable
        self.children = []

    def getRoleName(self):
        return self.role

    @property
    def childCount(self):
        return len(self.children)

    def __getitem__(self, index):
        return self.children[index]

    def queryAction(self):
        return self.action

    def queryText(self):
        return FakeText(self)


class FakeEditableNode(FakeNode):
    def __init__(self, **kw):
        super().__init__(**kw)

    def queryEditableText(self):
        if not self.editable:
            raise RuntimeError("not editable")
        return FakeEditable(self)


def test_click_node_prefers_named_action():
    node = FakeNode(actions=["expand", "press"])
    used = atspi._click_node(node)
    assert used == "press"
    assert node.action.calls == [1]


def test_click_node_falls_back_to_action_zero():
    node = FakeNode(actions=["expand"])
    atspi._click_node(node)
    assert node.action.calls == [0]


def test_set_text_writes_and_reads_back():
    node = FakeEditableNode(editable=True)
    assert atspi._set_text(node, "hello") == "set_text_contents"
    assert node.value == "hello"


def test_set_text_reports_a_mismatch():
    class BadEditable(FakeEditableNode):
        def queryEditableText(self):
            return Bad()

    class Bad:
        def setTextContents(self, text):
            pass

        def deleteText(self, *a):
            pass

        def insertText(self, *a):
            pass

    node = FakeNode(editable=True)
    node.__class__ = BadEditable
    node.children = []
    node.value = ""
    try:
        atspi._set_text(node, "x")
    except atspi.BackendError:
        pass
    else:
        raise AssertionError("expected BackendError")


def test_find_button_matches_the_allowlist():
    root = FakeNode(name="dialog", role="dialog")
    ok = FakeNode(name="OK", role="push button")
    root.children = [FakeNode(name="Cancel", role="label"), ok]
    found = atspi.find_button(root, {"ok"})
    assert found is ok
    assert [node.name for node in atspi.iter_nodes(root)] == ["dialog", "Cancel", "OK"]


def test_find_dialog_button_ignores_buttons_in_the_main_window():
    root = FakeNode(name="app", role="frame")
    root.children = [FakeNode(name="OK", role="push button")]
    dialog = FakeNode(name="Alert", role="dialog")
    close = FakeNode(name="Close", role="push button")
    dialog.children = [close]
    root.children.append(dialog)
    assert atspi.find_dialog_button(root, {"ok", "close"}) is close


def test_find_dialog_button_returns_none_without_a_dialog():
    root = FakeNode(name="app", role="frame")
    root.children = [FakeNode(name="OK", role="push button")]
    assert atspi.find_dialog_button(root, {"ok"}) is None
