"""A session owns the backends, the deadline, and the cleanup.

The controller calls the session. The session never decides what to do next.
Cleanup runs in ``finally`` and stops only the apps that this session started.
"""
from __future__ import annotations

import contextlib
import json
import os
import signal
import time
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired

from . import status
from .backends.base import Action, Backend, BackendError, Capability, Observation
from .backends.registry import select
from .errors import ValidationError
from .launcher import HostLauncher, LaunchRecord, is_alive
from .stop import StopGuard
from .verifier import ocr_text, verify


@dataclass
class Session:
    backends: list[Backend]
    deadline_s: float = 1800.0
    started: float = field(default_factory=time.monotonic)
    owned: list[tuple[HostLauncher, LaunchRecord]] = field(default_factory=list)
    orphans: list[int] = field(default_factory=list)
    guard: StopGuard = field(default_factory=StopGuard)
    configs: dict = field(default_factory=dict)
    out_dir: str | None = None
    current_app: str | None = None
    app_backends: dict = field(default_factory=dict)
    selected_backends: dict = field(default_factory=dict)

    def remaining(self) -> float:
        return self.deadline_s - (time.monotonic() - self.started)

    def _check(self) -> None:
        self.guard.check()
        if self.remaining() <= 0:
            raise TimeoutError("session deadline reached")

    def _backend_key(self, required: set[Capability]) -> tuple:
        return (tuple(id(backend) for backend in self.backends), frozenset(required))

    def backend(self, required: set[Capability]) -> Backend:
        key = self._backend_key(required)
        backend = self.selected_backends.get(key)
        if backend is not None:
            return backend
        backend = select(self.backends, required)
        self.selected_backends[key] = backend
        return backend

    def _drop_backend(self, required: set[Capability]) -> None:
        self.selected_backends.pop(self._backend_key(required), None)

    def observe(self, required: set[Capability], target: str | None = None) -> Observation:
        self._check()
        backend = self.backend(required)
        try:
            return backend.observe(target)
        except Exception:
            self._drop_backend(required)
            raise

    def act(self, action: Action, required: set[Capability]) -> Observation:
        self._check()
        backend = self.backend(required)
        try:
            return backend.act(action).observation
        except Exception:
            self._drop_backend(required)
            raise

    def capture(self, name: str, assertions: list, out_dir: str | Path,
                window: str | None = None) -> tuple[Path, object]:
        """Capture the active app, verify it, and return (path, verdict)."""
        from . import screenshot

        self._check()
        required = {Capability.SCREENSHOT}
        backend = self.backend(required)
        status.update("working", f"Taking a screenshot of {name}")
        try:
            observation = backend.observe()
        except Exception:
            self._drop_backend(required)
            raise
        path = Path(out_dir) / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        if observation.screenshot is None:
            raise ValidationError(f"{backend.name}: no screenshot was produced")
        if observation.screenshot != path:
            path.write_bytes(observation.screenshot.read_bytes())
            observation.screenshot.unlink(missing_ok=True)
        status.update("working", f"Checking the screenshot of {name}")
        verdict = verify(
            path, assertions,
            window=observation.window or window,
            text=observation.text or None,
        )
        screenshot.write_evidence(path, observation.app, verdict)
        if not verdict.passed:
            raise ValidationError(f"{name}: " + "; ".join(verdict.reasons))
        return path, verdict

    def visible_text(self) -> str:
        """Read the app text. Fall back to OCR when no text backend exists."""
        try:
            observation = self.observe({Capability.TEXT})
        except BackendError:
            observation = self.observe({Capability.SCREENSHOT})
        text = (observation.text or "").strip()
        if text:
            return text
        if observation.screenshot is None:
            return ""
        return ocr_text(observation.screenshot)

    def use_app(self, app: str | None) -> None:
        if not self.configs:
            if app:
                self.current_app = app
            return
        key = app or self.current_app or next(iter(self.configs))
        if app:
            self.current_app = app
        elif self.current_app is None:
            self.current_app = key
        if key not in self.configs:
            raise BackendError(f"plan: app {key!r} is not in apps")
        if key not in self.app_backends:
            from .tp import build_backends
            self.app_backends[key] = build_backends(self.configs[key], self.out_dir or "figures")
        self.backends = self.app_backends[key]

    def open_app(self, action: Action) -> None:
        from .cheatsheet import get_app_config
        from .errors import ToolError
        from .lifecycle import ensure_open
        app = action.target
        if not app:
            raise BackendError("open needs an app name")
        options: dict = {}
        if action.value:
            try:
                parsed = json.loads(action.value)
                if isinstance(parsed, dict):
                    options = {k: v for k, v in parsed.items() if k not in ("action", "app")}
            except ValueError:
                options = {}
        base = dict(self.configs.get(app) or get_app_config(app))
        base = {**base, **options}
        base.setdefault("app_name", base.get("app_name") or app)
        base["name"] = app
        if options.get("file"):
            base["project_path"] = options["file"]
        if options.get("cd"):
            base.setdefault("working_dir", options["cd"])
        self.configs[app] = base
        self.current_app = app
        try:
            launcher, record = ensure_open(base, self.out_dir or "figures", log=None)
        except ToolError as exc:
            raise BackendError(str(exc)) from exc
        if launcher is not None:
            self.track(launcher, record)

    def run_command(self, action: Action) -> None:
        cmd = action.value or ""
        if not cmd.strip():
            raise BackendError("run needs a command")
        cwd = Path(self.out_dir).resolve().parent if self.out_dir else Path.cwd()
        timeout = action.timeout_s or 300.0
        proc = Popen(
            cmd, shell=True, cwd=str(cwd), start_new_session=True,
            stdout=PIPE, stderr=PIPE, text=True,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except TimeoutExpired:
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                out, err = proc.communicate(timeout=2)
            except TimeoutExpired:
                with contextlib.suppress(OSError):
                    os.killpg(proc.pid, signal.SIGKILL)
                out, err = proc.communicate()
            raise BackendError(f"command timed out after {timeout:.0f}s") from None
        if proc.returncode != 0:
            lines = (err or out or "").strip().splitlines()
            tail = lines[-1] if lines else cmd
            raise BackendError(f"command failed ({proc.returncode}): {tail}")

    def track(self, launcher: HostLauncher, record: LaunchRecord | None) -> None:
        if record is not None:
            self.owned.append((launcher, record))

    def cleanup(self) -> None:
        seen: set[int] = set()
        for backends in [self.backends, *self.app_backends.values()]:
            for backend in backends:
                if id(backend) in seen:
                    continue
                seen.add(id(backend))
                with contextlib.suppress(Exception):
                    backend.close()
        for launcher, record in reversed(self.owned):
            with contextlib.suppress(Exception):
                launcher.cleanup(record)
            if record.pid and is_alive(record.pid):
                self.orphans.append(record.pid)
        self.owned.clear()
