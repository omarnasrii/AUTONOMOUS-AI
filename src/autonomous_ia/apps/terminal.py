"""Terminal adapter.

The shell writes its exit code to a marker file, so the result is read from
disk instead of guessed from pixels. A screenshot is evidence only.
"""
from __future__ import annotations

import shlex
import time
from dataclasses import dataclass
from pathlib import Path

from ..backends.pixel import capture_active, focus_window, type_text
from ..errors import ToolError
from ..launcher import HostLauncher, LaunchRecord


@dataclass
class Terminal:
    profile: str
    window_class: str = "konsole"
    workdir: str | None = None

    def launch(self) -> LaunchRecord:
        args = ["--profile", self.profile]
        if self.workdir:
            args.extend(["--workdir", self.workdir])
        return HostLauncher("konsole", args).launch()

    def focus(self) -> None:
        if not focus_window(self.window_class):
            raise ToolError("cannot focus the terminal")

    def run(self, command: str, marker: Path, timeout_s: float = 30) -> int:
        """Type a command, then read its exit code from the marker file."""
        marker = Path(marker)
        marker.unlink(missing_ok=True)
        self.focus()
        type_text(f"{command} ; printf '%s' $? > {shlex.quote(str(marker))}\n")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if marker.is_file() and marker.read_text(encoding="utf-8", errors="ignore"):
                return int(marker.read_text(encoding="utf-8").strip())
            time.sleep(0.2)
        raise ToolError(f"terminal command did not finish in {timeout_s}s")

    def capture(self, name: str, out_dir: str | Path = "figures") -> Path:
        out = Path(out_dir) / f"{name}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        capture_active(str(out))
        return out
