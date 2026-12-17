"""Cisco Packet Tracer adapter.

Packet Tracer runs in a distrobox container here. The adapter reuses an open
window, focuses it, and captures a validated figure. It never starts a second
instance when one is already active.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..backends import atspi
from ..backends.pixel import focus_window
from ..errors import ToolError
from ..launcher import DistroboxLauncher, LaunchRecord
from ..screenshot import shot


@dataclass
class PacketTracer:
    container: str
    binary: str
    window_class: str = "packettracer"
    app_name: str = "Cisco Packet Tracer"
    project: str | None = None

    @classmethod
    def from_config(cls, config: dict) -> PacketTracer:
        container = config.get("container")
        binary = config.get("binary")
        if not container or not binary:
            raise ToolError(
                "cheatsheet: packet-tracer needs 'container' and 'binary' "
                "(see docs/automation/packet-tracer.md)"
            )
        return cls(
            container=container,
            binary=binary,
            window_class=config.get("window_match", "packettracer").casefold(),
            app_name=config.get("app_name", "Cisco Packet Tracer"),
            project=config.get("project_path"),
        )

    def launcher(self) -> DistroboxLauncher:
        env = {"QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"}
        args = [self.project] if self.project else []
        return DistroboxLauncher(self.container, self.binary, args, env)

    def is_open(self) -> bool:
        return atspi.find_window(self.app_name) is not None

    def probe(self) -> str | None:
        """Return a clear reason when the app cannot be driven."""
        reason = self.launcher().probe()
        if reason:
            return reason
        if not self.is_open():
            return f"{self.app_name!r} is not open"
        return None

    def launch(self) -> LaunchRecord | None:
        """Reuse an open window. Start one only when none exists."""
        if self.is_open():
            return None
        return self.launcher().launch()

    def focus(self) -> None:
        if not focus_window(self.window_class):
            raise ToolError(f"cannot focus the {self.app_name} window")

    def cleanup(self, record: LaunchRecord | None) -> None:
        """Stop only an instance that this adapter started, then prune helpers."""
        if record is not None:
            self.launcher().cleanup(record)
        self.prune_helpers()

    def prune_helpers(self) -> None:
        """Stop the progress-bar helpers that PT spawns every few seconds.

        The bracket pattern keeps the command from matching its own line.
        """
        from subprocess import run as subprocess_run

        subprocess_run(
            ["distrobox-enter", "-n", self.container, "--",
             "pkill", "-f", "progress-bar[-]server"],
            capture_output=True, text=True, timeout=20, check=False,
        )

    def capture(self, name: str, out_dir: str | Path = "figures") -> Path:
        self.focus()
        return shot(
            name, "auto", app_name=self.app_name, out_dir=str(out_dir),
            validate=True, max_retries=2, force=True,
            caption=Path(self.project).name if self.project else None,
        )
