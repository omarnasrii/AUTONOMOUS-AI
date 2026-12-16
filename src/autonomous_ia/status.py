"""Work status file and optional overlay process.

A run writes a small JSON file with a plain-language phrase. The optional
overlay reads it and draws a status glow. Captures hide the overlay first.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_UNSET = object()


def state_dir() -> Path:
    raw = os.environ.get("AUTONOMOUS_IA_STATE_DIR")
    path = Path(raw) if raw else Path("/tmp/autonomous-ia")
    path.mkdir(parents=True, exist_ok=True)
    return path


def status_path() -> Path:
    return state_dir() / "status.json"


def ack_path() -> Path:
    return state_dir() / "overlay.ack"


def pid_path() -> Path:
    return state_dir() / "overlay.pid"


def enabled() -> bool:
    return os.environ.get("AUTONOMOUS_IA_OVERLAY", "1") != "0"


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read() -> dict:
    try:
        data = json.loads(status_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def update(state: str, phrase: str = "", *, step=_UNSET, total=_UNSET,
           hidden=_UNSET, report=_UNSET) -> dict:
    """Write the current status. No-op when the overlay is disabled."""
    if not enabled():
        return {}
    current = read()
    doc = {
        "rev": int(current.get("rev", 0)) + 1,
        "state": state,
        "phrase": phrase,
        "step": current.get("step") if step is _UNSET else step,
        "total": current.get("total") if total is _UNSET else total,
        "hidden": current.get("hidden", False) if hidden is _UNSET else bool(hidden),
        "report": current.get("report") if report is _UNSET else report,
        "updated_at": time.time(),
    }
    with contextlib.suppress(OSError):
        _write(status_path(), doc)
    return doc


def write_ack(rev: int, hidden: bool) -> None:
    with contextlib.suppress(OSError):
        _write(ack_path(), {"rev": rev, "hidden": bool(hidden)})


def action_phrase(action) -> str:
    kind = getattr(action, "kind", "")
    value = getattr(action, "value", None)
    if kind == "capture":
        return f"Taking a screenshot of {value or 'the screen'}"
    if kind == "open":
        return "Opening the app"
    if kind == "focus":
        return "Bringing the app window to the front"
    if kind == "click":
        return "Clicking where the plan says"
    if kind == "type":
        return "Typing the text from the plan"
    if kind == "key":
        return "Pressing a key"
    if kind == "wait":
        return "Waiting a moment"
    if kind == "run":
        return "Running a command"
    return "Working on the next step"


def overlay_pid() -> int | None:
    try:
        pid = int(pid_path().read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return None
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore")
    except OSError:
        return pid
    return pid if "autonomous_ia.overlay" in cmd else None


def overlay_available() -> bool:
    try:
        import PySide6  # noqa: F401
    except Exception:  # noqa: BLE001 - an optional GUI dependency
        return False
    roots = [Path(p) for p in (os.environ.get("QML_IMPORT_PATH") or "").split(os.pathsep) if p]
    roots += [
        Path("/usr/lib64/qt6/qml"),
        Path("/usr/lib/x86_64-linux-gnu/qt6/qml"),
        Path("/usr/lib/qt6/qml"),
    ]
    return any((root / "org" / "kde" / "layershell").is_dir() for root in roots)


def ensure_overlay() -> bool:
    if not enabled() or not overlay_available():
        return False
    if overlay_pid() is not None:
        return True
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "autonomous_ia.overlay"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True,
        )
        with contextlib.suppress(OSError):
            pid_path().write_text(str(proc.pid), encoding="utf-8")
        return True
    except OSError:
        return False


@contextlib.contextmanager
def hide_for_capture():
    """Hide the overlay and wait for its acknowledgment before a screenshot."""
    if overlay_pid() is None:
        yield
        return
    doc = read()
    state = doc.get("state") or "working"
    phrase = doc.get("phrase") or ""
    written = update(state, phrase, hidden=True)
    rev = written.get("rev", 0)
    deadline = time.monotonic() + 0.35
    while time.monotonic() < deadline:
        try:
            ack = json.loads(ack_path().read_text(encoding="utf-8"))
            if ack.get("rev") == rev and ack.get("hidden") is True:
                break
        except (OSError, ValueError):
            pass
        time.sleep(0.02)
    try:
        yield
    finally:
        current = read()
        update(current.get("state") or state, current.get("phrase") or phrase, hidden=False)
