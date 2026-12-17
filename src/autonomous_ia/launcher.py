"""Launch an app on the host or inside a distrobox container.

Arguments are passed as a list. No shell string is built. A container app is
started through ``distrobox-enter`` and closed inside the container.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass

from .errors import ToolError


@dataclass
class LaunchRecord:
    argv: list[str]
    pid: int | None = None
    container: str | None = None
    started: bool = False
    process: subprocess.Popen | None = None


class HostLauncher:
    """Base launcher. ``probe`` returns a reason or None."""

    kind = "host"

    def __init__(self, binary: str, args: list[str] | None = None,
                 env: dict[str, str] | None = None):
        self.binary = binary
        self.args = list(args or [])
        self.env = dict(env or {})

    def argv(self) -> list[str]:
        return [self.binary, *self.args]

    def probe(self) -> str | None:
        if shutil.which(self.binary) is None:
            return f"{self.binary}: command not found"
        return None

    def launch(self) -> LaunchRecord:
        reason = self.probe()
        if reason:
            raise ToolError(reason)
        env = dict(os.environ, **self.env)
        proc = subprocess.Popen(  # nosemgrep - argv comes from the app config
            self.argv(), env=env, start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return LaunchRecord(argv=self.argv(), pid=proc.pid, started=True, process=proc)

    def cleanup(self, record: LaunchRecord) -> None:
        if not record.started or record.pid is None:
            return
        _stop_group(record.pid)
        if record.process is not None:
            with contextlib.suppress(subprocess.TimeoutExpired):
                record.process.wait(timeout=5)


class DistroboxLauncher(HostLauncher):
    """Run a binary inside a distrobox container."""

    kind = "distrobox"

    def __init__(self, container: str, binary: str, args: list[str] | None = None,
                 env: dict[str, str] | None = None):
        super().__init__(binary, args, env)
        self.container = container

    def argv(self) -> list[str]:
        argv = ["distrobox-enter", "-n", self.container, "--"]
        if self.env:
            argv.append("env")
            argv.extend(f"{key}={value}" for key, value in self.env.items())
        argv.extend([self.binary, *self.args])
        return argv

    def probe(self) -> str | None:
        if shutil.which("distrobox") is None:
            return "distrobox: command not found"
        listed = _run(["distrobox", "list"], timeout=20)
        if self.container not in listed.stdout.split():
            return f"container {self.container!r} is not running"
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            return "no DISPLAY or WAYLAND_DISPLAY in the environment"
        check = _run(
            ["distrobox-enter", "-n", self.container, "--", "test", "-x", self.binary],
            timeout=20,
        )
        if check.returncode != 0:
            return f"{self.binary} is not executable inside {self.container!r}"
        return None

    def launch(self) -> LaunchRecord:
        record = super().launch()
        record.container = self.container
        return record

    def cleanup(self, record: LaunchRecord) -> None:
        if record.started and record.container:
            name = os.path.basename(record.argv[0]) if record.argv else self.binary
            name = os.path.basename(self.binary)
            with contextlib.suppress(Exception):
                _run(
                    ["distrobox-enter", "-n", record.container, "--", "pkill", "-f", name],
                    timeout=20,
                )
        super().cleanup(record)


def _run(argv: list[str], timeout: float = 20):
    return subprocess.run(  # nosemgrep - fixed distrobox checks
        argv, capture_output=True, text=True, timeout=timeout, check=False
    )


def _stop_group(pid: int) -> None:
    """Stop the process group. Wait, then force."""
    for sig, wait_s in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 0.5)):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, sig)
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if not is_alive(pid):
                return
            time.sleep(0.05)


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True
