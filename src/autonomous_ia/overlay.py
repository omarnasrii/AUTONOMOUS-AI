"""Optional click-through status overlay for KDE Wayland (PySide6 + LayerShellQt)."""
from __future__ import annotations

import contextlib
import os
import sys
import time
from pathlib import Path

from . import status

POLL_MS = 100
ANIMATE_MS = 50
IDLE_EXIT_S = 6.0


def qml_path() -> Path:
    return Path(__file__).resolve().with_name("overlay.qml")


def main(argv=None) -> int:
    if not status.overlay_available():
        print(
            "overlay: unavailable (needs PySide6 and org.kde.layershell)",
            file=sys.stderr,
        )
        return 1

    from PySide6.QtCore import Property, QLibraryInfo, QObject, QTimer, Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication(sys.argv)
    with contextlib.suppress(OSError):
        status.pid_path().write_text(str(os.getpid()), encoding="utf-8")

    class Bridge(QObject):
        changed = Signal()

        def __init__(self):
            super().__init__()
            self._visible = False
            self._state = "idle"
            self._phrase = ""
            self._step_text = ""
            self._rev = -1
            self._last_seen = time.monotonic()
            self._empty_since = None

        @Property(bool, notify=changed)
        def visible(self):
            return self._visible

        @Property(str, notify=changed)
        def state(self):
            return self._state

        @Property(str, notify=changed)
        def phrase(self):
            return self._phrase

        @Property(str, notify=changed)
        def stepText(self):
            return self._step_text

        def _emit(self):
            self.changed.emit()

        def _finish(self):
            with contextlib.suppress(OSError):
                status.pid_path().unlink()
            with contextlib.suppress(OSError):
                status.status_path().unlink()
            with contextlib.suppress(OSError):
                status.ack_path().unlink()
            app.quit()

        def tick(self):
            doc = status.read()
            now = time.monotonic()
            if not doc:
                if self._empty_since is None:
                    self._empty_since = now
                    if self._visible:
                        self._visible = False
                        self._emit()
                elif now - self._empty_since > IDLE_EXIT_S:
                    self._finish()
                return
            self._empty_since = None
            rev = int(doc.get("rev", 0))
            hidden = bool(doc.get("hidden", False))
            if rev != self._rev:
                self._rev = rev
                self._last_seen = now
                if hidden:
                    status.write_ack(rev, True)
                    if self._visible:
                        self._visible = False
                        self._emit()
                    return
                self._visible = True
                self._state = str(doc.get("state") or "working")
                self._phrase = str(doc.get("phrase") or "")
                step = doc.get("step")
                total = doc.get("total")
                if isinstance(step, int) and isinstance(total, int) and total > 0:
                    self._step_text = f"{step} of {total}"
                elif isinstance(step, int) and step > 0:
                    self._step_text = f"step {step}"
                else:
                    self._step_text = ""
                self._emit()
            elif hidden:
                status.write_ack(rev, True)
            if self._state in ("done", "error", "idle") and now - self._last_seen > IDLE_EXIT_S:
                self._finish()

    bridge = Bridge()
    poll = QTimer()
    poll.setInterval(POLL_MS)
    poll.timeout.connect(bridge.tick)
    poll.start()

    engine = QQmlApplicationEngine()
    for root in (
        os.environ.get("QML_IMPORT_PATH", ""),
        "/usr/lib64/qt6/qml",
        "/usr/lib/x86_64-linux-gnu/qt6/qml",
        "/usr/lib/qt6/qml",
    ):
        for part in filter(None, root.split(os.pathsep)):
            engine.addImportPath(part)
    with contextlib.suppress(Exception):
        engine.addImportPath(QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath))
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(str(qml_path()))
    if not engine.rootObjects():
        poll.stop()
        with contextlib.suppress(OSError):
            status.pid_path().unlink()
        return 1
    app.aboutToQuit.connect(poll.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
