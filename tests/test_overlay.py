import sys
import types
from typing import ClassVar

from autonomous_ia import overlay


class FakeSignal:
    def __init__(self, *args, **kwargs):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in self.slots:
            slot(*args)


def _fake_property(*args, **kwargs):
    def decorator(func):
        return func

    return decorator


class FakeObject:
    pass


class FakeTimer:
    instances: ClassVar[list] = []

    def __init__(self):
        self.interval = None
        self.timeout = FakeSignal()
        self.started = False
        FakeTimer.instances.append(self)

    def setInterval(self, value):
        self.interval = value

    def start(self):
        self.started = True

    def stop(self):
        self.started = False


class FakeApplication:
    last = None
    driver = None

    def __init__(self, argv):
        self.argv = argv
        self.aboutToQuit = FakeSignal()
        self.quit_called = False
        FakeApplication.last = self

    def exec(self):
        if FakeApplication.driver is not None:
            FakeApplication.driver(self)
        return 0

    def quit(self):
        self.quit_called = True
        self.aboutToQuit.emit()


class FakeContext:
    def __init__(self):
        self.props = {}

    def setContextProperty(self, name, value):
        self.props[name] = value


class FakeEngine:
    instances: ClassVar[list] = []
    roots: ClassVar[list | None] = None

    def __init__(self):
        self.context = FakeContext()
        self.import_paths = []
        FakeEngine.instances.append(self)

    def addImportPath(self, path):
        self.import_paths.append(path)

    def rootContext(self):
        return self.context

    def load(self, path):
        pass

    def rootObjects(self):
        return [object()] if FakeEngine.roots is None else FakeEngine.roots


class FakeLibraryInfo:
    class LibraryPath:
        QmlImportsPath = 0

    @staticmethod
    def path(value):
        return "/tmp/qml"


def _install_fake_qt(monkeypatch):
    pyside = types.ModuleType("PySide6")
    qtcore = types.ModuleType("PySide6.QtCore")
    qtgui = types.ModuleType("PySide6.QtGui")
    qtqml = types.ModuleType("PySide6.QtQml")
    qtcore.Property = _fake_property
    qtcore.QLibraryInfo = FakeLibraryInfo
    qtcore.QObject = FakeObject
    qtcore.QTimer = FakeTimer
    qtcore.Signal = FakeSignal
    qtgui.QGuiApplication = FakeApplication
    qtqml.QQmlApplicationEngine = FakeEngine
    pyside.QtCore = qtcore
    pyside.QtGui = qtgui
    pyside.QtQml = qtqml
    for name, module in {
        "PySide6": pyside,
        "PySide6.QtCore": qtcore,
        "PySide6.QtGui": qtgui,
        "PySide6.QtQml": qtqml,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    FakeEngine.instances = []
    FakeTimer.instances = []
    FakeEngine.roots = None
    FakeApplication.last = None
    FakeApplication.driver = None
    monkeypatch.setattr(overlay.status, "overlay_available", lambda: True)


def _exercise_bridge(app, ticks=2):
    timer = FakeTimer.instances[-1]
    assert timer.started is True
    for _ in range(ticks):
        timer.timeout.emit()
        if app.quit_called:
            break


def test_overlay_unavailable_returns_one(monkeypatch, capsys):
    monkeypatch.setattr(overlay.status, "overlay_available", lambda: False)
    assert overlay.main([]) == 1
    assert "unavailable" in capsys.readouterr().err


def test_overlay_bridge_handles_status_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    _install_fake_qt(monkeypatch)
    docs = [
        {},
        {"rev": 1, "state": "working", "phrase": "A", "step": 2, "total": 5},
        {"rev": 2, "state": "working", "phrase": "A", "hidden": True},
        {"rev": 3, "state": "working", "phrase": "B", "step": 3},
        {"rev": 3, "state": "working", "phrase": "B", "hidden": True},
        {"rev": 4, "state": "done", "phrase": "Done"},
        {"rev": 4, "state": "done", "phrase": "Done"},
    ]
    ack = []
    ticks = iter(range(0, 200, 10))
    monkeypatch.setattr(overlay.status, "read", lambda: docs.pop(0) if docs else {})
    monkeypatch.setattr(overlay.status, "write_ack", lambda rev, hidden: ack.append((rev, hidden)))
    monkeypatch.setattr(overlay.time, "monotonic", lambda: next(ticks))

    def driver(app):
        _exercise_bridge(app, ticks=10)

    FakeApplication.driver = driver
    assert overlay.main([]) == 0
    app = FakeApplication.last
    assert app.quit_called is True
    assert (2, True) in ack
    assert (3, True) in ack
    assert not (tmp_path / "overlay.pid").exists()


def test_overlay_exits_when_status_goes_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    _install_fake_qt(monkeypatch)
    ticks = iter(range(0, 200, 10))
    monkeypatch.setattr(overlay.status, "read", dict)
    monkeypatch.setattr(overlay.time, "monotonic", lambda: next(ticks))

    def driver(app):
        bridge = FakeEngine.instances[-1].context.props["bridge"]
        bridge.tick()
        bridge.tick()

    FakeApplication.driver = driver
    assert overlay.main([]) == 0
    assert FakeApplication.last.quit_called is True


def test_overlay_load_failure_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    _install_fake_qt(monkeypatch)
    FakeEngine.roots = []
    assert overlay.main([]) == 1
    assert not (tmp_path / "overlay.pid").exists()
