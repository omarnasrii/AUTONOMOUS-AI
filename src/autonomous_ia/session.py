"""A session owns the backends, the deadline, and the cleanup.

The controller calls the session. The session never decides what to do next.
Cleanup runs in ``finally`` and stops only the apps that this session started.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from .backends.base import Action, Backend, Capability, Observation
from .backends.registry import select
from .errors import ValidationError
from .launcher import HostLauncher, LaunchRecord, is_alive
from .stop import StopGuard
from .verifier import verify


@dataclass
class Session:
    backends: list[Backend]
    deadline_s: float = 1800.0
    started: float = field(default_factory=time.monotonic)
    owned: list[tuple[HostLauncher, LaunchRecord]] = field(default_factory=list)
    orphans: list[int] = field(default_factory=list)
    guard: StopGuard = field(default_factory=StopGuard)

    def remaining(self) -> float:
        return self.deadline_s - (time.monotonic() - self.started)

    def _check(self) -> None:
        self.guard.check()
        if self.remaining() <= 0:
            raise TimeoutError("session deadline reached")

    def backend(self, required: set[Capability]) -> Backend:
        return select(self.backends, required)

    def observe(self, required: set[Capability], target: str | None = None) -> Observation:
        self._check()
        return self.backend(required).observe(target)

    def act(self, action: Action, required: set[Capability]) -> Observation:
        self._check()
        return self.backend(required).act(action).observation

    def capture(self, name: str, assertions: list, out_dir: str | Path,
                window: str | None = None) -> tuple[Path, object]:
        """Capture the active app, verify it, and return (path, verdict)."""
        from . import screenshot

        self._check()
        backend = self.backend({Capability.SCREENSHOT})
        observation = backend.observe()
        path = Path(out_dir) / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        if observation.screenshot is None:
            raise ValidationError(f"{backend.name}: no screenshot was produced")
        if observation.screenshot != path:
            path.write_bytes(observation.screenshot.read_bytes())
            # The observation file is a working copy, not a figure.
            observation.screenshot.unlink(missing_ok=True)
        verdict = verify(path, assertions, window=observation.window or window)
        screenshot.write_evidence(path, observation.app, verdict)
        if not verdict.passed:
            raise ValidationError(f"{name}: " + "; ".join(verdict.reasons))
        return path, verdict

    def track(self, launcher: HostLauncher, record: LaunchRecord | None) -> None:
        if record is not None:
            self.owned.append((launcher, record))

    def cleanup(self) -> None:
        for backend in self.backends:
            try:
                backend.close()
            except Exception:  # noqa: BLE001, S110 - cleanup must reach every backend
                pass
        for launcher, record in reversed(self.owned):
            try:
                launcher.cleanup(record)
            except Exception:  # noqa: BLE001, S110 - cleanup must reach every launcher
                pass
            if record.pid and is_alive(record.pid):
                self.orphans.append(record.pid)
        self.owned.clear()
