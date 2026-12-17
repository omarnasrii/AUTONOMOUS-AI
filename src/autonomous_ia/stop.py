"""Stop guard: one flag checked before each action.

The user or another process stops a run by creating the stop file. SIGINT and
SIGTERM also stop the run. The pattern is from Freefall's KillSwitch.
"""
from __future__ import annotations

import os
import signal
import tempfile
from pathlib import Path
from typing import Any

from .errors import StopError


def default_stop_file() -> Path:
    raw = os.environ.get("AUTONOMOUS_IA_STOP_FILE")
    return Path(raw) if raw else Path(tempfile.gettempdir()) / "autonomous-ia.stop"


class StopGuard:
    def __init__(self, stop_file: str | Path | None = None):
        self.stop_file = Path(stop_file) if stop_file is not None else default_stop_file()
        self.reason: str | None = None

    def trigger(self, reason: str) -> None:
        if self.reason is None:
            self.reason = reason

    @property
    def stopped(self) -> bool:
        if self.reason is not None:
            return True
        if self.stop_file.exists():
            self.reason = f"stop file present: {self.stop_file}"
            return True
        return False

    def check(self) -> None:
        if self.stopped:
            raise StopError(self.reason or "stopped")

    def reset(self) -> None:
        """Clear the flag and remove an old stop file before a new run."""
        self.reason = None
        try:
            self.stop_file.unlink()
        except FileNotFoundError:
            pass


def install_signal_handlers(guard: StopGuard) -> dict[int, Any]:
    """Turn SIGINT and SIGTERM into a stop. Return the old handlers."""
    previous: dict[int, Any] = {}

    def handler(signum, _frame):
        guard.trigger(f"signal {signum}")

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, handler)
        except ValueError:  # not the main thread
            pass
    return previous


def restore_signal_handlers(previous: dict[int, Any]) -> None:
    for sig, handler in previous.items():
        try:
            signal.signal(sig, handler)
        except ValueError:  # not the main thread
            pass
