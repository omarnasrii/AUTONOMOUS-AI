"""Stop file, single-run desktop lock, loop detection, and call logging."""
from __future__ import annotations

import fcntl
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .capture import has_significant_change


def stop_file_path() -> Path:
    return Path(os.environ.get("AUTONOMOUS_IA_STOP_FILE") or "/tmp/autonomous-ia.stop")


def lock_file_path() -> Path:
    return Path(os.environ.get("DESKTOP_MCP_LOCK_FILE") or "/tmp/desktop-mcp.lock")


def call_log_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "desktop-mcp" / "calls.jsonl"


class StopError(RuntimeError):
    """Raised when the stop file is present."""


class LockError(RuntimeError):
    """Raised when another desktop run already holds the lock."""


class LoopError(RuntimeError):
    """Raised when the same action produces no visible effect 3 times."""


def check_stop() -> None:
    path = stop_file_path()
    if path.exists():
        reason = path.read_text(encoding="utf-8", errors="replace").strip()
        raise StopError(reason or f"Stop file present: {path}")


@contextmanager
def desktop_lock():
    path = lock_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise LockError("Another desktop automation run is already active") from exc
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()}\n")
        handle.flush()
        yield
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


class LoopDetector:
    """Detect repeated actions that produce no visible screen change."""

    def __init__(self, limit: int = 3):
        self.limit = limit
        self._last_key: tuple | None = None
        self._no_effect_count = 0

    def record(self, key: tuple, before_sig, after_sig) -> None:
        if has_significant_change(before_sig, after_sig):
            self._last_key = None
            self._no_effect_count = 0
            return
        if key == self._last_key:
            self._no_effect_count += 1
        else:
            self._last_key = key
            self._no_effect_count = 1
        if self._no_effect_count >= self.limit:
            raise LoopError(
                f"Loop detected: the same action had no visible effect "
                f"{self._no_effect_count} times. Try a different approach."
            )


def log_call(tool: str, args: dict, duration_ms: float, ok: bool, error: str | None = None) -> None:
    path = call_log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": time.time(),
            "tool": tool,
            "args": args,
            "duration_ms": round(duration_ms, 1),
            "ok": ok,
        }
        if error:
            record["error"] = error[:300]
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass
