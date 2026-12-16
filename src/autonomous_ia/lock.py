"""One automation run owns the desktop at a time."""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import time
from pathlib import Path

from .errors import ToolError
from .status import state_dir


class DesktopBusy(ToolError):
    """Another automation run holds the desktop lock."""


def lock_path() -> Path:
    raw = os.environ.get("AUTONOMOUS_IA_LOCK_FILE")
    return Path(raw) if raw else state_dir() / "desktop.lock"


@contextlib.contextmanager
def desktop_lock(reason: str = ""):
    if os.environ.get("AUTONOMOUS_IA_LOCK_HELD") == "1":
        yield
        return
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")  # noqa: SIM115 - held for the whole context
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            handle.seek(0)
            detail = handle.read().strip() or "another run"
            raise DesktopBusy(
                f"the desktop is busy: {detail}. Stop that run first."
            ) from exc
        info = {"pid": os.getpid(), "reason": reason, "started_at": time.time()}
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps(info))
        handle.flush()
        previous = os.environ.get("AUTONOMOUS_IA_LOCK_HELD")
        os.environ["AUTONOMOUS_IA_LOCK_HELD"] = "1"
        try:
            yield
        finally:
            if previous is None:
                os.environ.pop("AUTONOMOUS_IA_LOCK_HELD", None)
            else:
                os.environ["AUTONOMOUS_IA_LOCK_HELD"] = previous
            handle.seek(0)
            handle.truncate()
            handle.flush()
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()
