from typing import ClassVar

import pytest

from autonomous_ia.backends.base import (
    Action,
    Backend,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.backends.registry import select, usable
from autonomous_ia.controller import Budget, Controller
from autonomous_ia.launcher import LaunchRecord
from autonomous_ia.session import Session
from autonomous_ia.stop import StopGuard


class StubSession(Session):
    """A session double: scripted states, no display."""

    def __init__(self, states, fail_times=0):
        self.states = list(states)
        self.index = 0
        self.fail_times = fail_times
        self.calls = []
        self.captured = []
        self.cleaned = False
        self.guard = StopGuard()

    def remaining(self):
        return 100

    def act(self, action, required):
        self.calls.append(action)
        if self.fail_times:
            self.fail_times -= 1
            raise BackendError("transient")
        state = self.states[min(self.index, len(self.states) - 1)]
        self.index += 1
        return Observation(app="fake", text=state)

    def capture(self, name, assertions, out_dir, window=None):
        from pathlib import Path

        self.captured.append(name)
        return Path(out_dir) / f"{name}.png", None

    def observe(self, required, target=None):
        state = self.states[min(self.index, len(self.states) - 1)]
        return Observation(app="fake", text=state)

    def cleanup(self):
        self.cleaned = True


def test_registry_skips_a_failed_probe():
    good = FakeBackend([""], probe_ok=True)
    bad = FakeBackend([""], probe_ok=False, probe_reason="no display")
    ok, reasons = usable([bad, good], {Capability.TEXT})
    assert ok == [good]
    assert "no display" in reasons[0]


def test_registry_reports_a_missing_capability():
    backend = FakeBackend([""])
    backend.capabilities = {Capability.TEXT}
    with pytest.raises(BackendError, match="missing capability"):
        select([backend], {Capability.POINTER})


def test_controller_runs_a_sequence():
    session = StubSession(["a", "b", "c"])
    result = Controller(session, Budget()).run(
        [Action("focus"), Action("click", x=1, y=2), Action("type", value="x")]
    )
    assert result.success is True
    assert [step.kind for step in result.steps] == ["focus", "click", "type"]


def test_controller_stops_on_a_repeated_pair():
    session = StubSession(["same", "same", "same"])
    result = Controller(session, Budget()).run([
        Action("click", x=1, y=1), Action("click", x=1, y=1), Action("click", x=1, y=1),
    ])
    assert result.success is False
    assert "repeated action" in result.reason


def test_controller_stops_without_progress():
    session = StubSession(["same", "same", "same"])
    result = Controller(session, Budget()).run([
        Action("click", x=1, y=1), Action("type", value="a"), Action("type", value="b"),
    ])
    assert result.success is False
    assert "no progress" in result.reason


def test_controller_stops_on_the_action_budget():
    session = StubSession(["a", "b", "c"])
    result = Controller(session, Budget(max_actions=1)).run(
        [Action("click", x=1, y=1), Action("click", x=2, y=2)]
    )
    assert result.success is False
    assert "action budget" in result.reason


def test_controller_retries_once_then_succeeds():
    session = StubSession(["a", "b"], fail_times=1)
    controller = Controller(session, Budget(max_retries_per_action=2), log=lambda m: None)
    result = controller.run([Action("click", x=1, y=1)])
    assert result.success is True
    assert result.retries == 1


def test_controller_reports_a_persistent_failure():
    session = StubSession(["a"], fail_times=99)
    controller = Controller(session, Budget(max_retries_per_action=1), log=lambda m: None)
    result = controller.run([Action("click", x=1, y=1)])
    assert result.success is False
    assert "failed" in result.reason


def test_controller_collects_a_figure():
    session = StubSession(["a", "b"])
    result = Controller(session, Budget()).run([Action("capture", value="schema")])
    assert result.success is True
    assert result.figures == ["figures/schema.png"]
    assert session.captured == ["schema"]


def test_controller_stops_on_the_deadline():
    session = StubSession(["a"])
    session.remaining = lambda: 0
    result = Controller(session, Budget()).run([Action("click", x=1, y=1)])
    assert result.success is False
    assert "deadline" in result.reason


def test_session_cleanup_closes_and_stops_owned_apps():
    class BackendDouble(Backend):
        name = "double"
        capabilities: ClassVar[set[Capability]] = {Capability.TEXT}

        def __init__(self):
            self.closed = False

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation()

        def act(self, action):
            raise AssertionError

        def close(self):
            self.closed = True

    class LauncherDouble:
        def __init__(self):
            self.records = []

        def cleanup(self, record):
            self.records.append(record)

    backend = BackendDouble()
    launcher = LauncherDouble()
    session = Session([backend])
    session.track(launcher, LaunchRecord(argv=["x"], pid=None, started=True))
    session.cleanup()
    assert backend.closed is True
    assert len(launcher.records) == 1
    assert session.owned == []
    assert session.orphans == []


def test_session_deadline():
    session = Session([FakeBackend([""])], deadline_s=0)
    with pytest.raises(TimeoutError, match="deadline"):
        session.observe({Capability.TEXT})


def test_fake_backend_records_actions():
    backend = FakeBackend(["a", "b"])
    assert backend.probe().ok is True
    backend.act(Action("click"))
    assert backend.actions[0].kind == "click"
    assert backend.observe().text == "b"


def test_the_same_actions_replay_to_the_same_result():
    actions = [Action("focus"), Action("click", x=1, y=1), Action("capture", value="f")]

    def once():
        session = StubSession(["a", "b"])
        return Controller(session, Budget(), log=lambda message: None).run(actions)

    first, second = once(), once()
    assert [(step.kind, step.ok) for step in first.steps] == [
        (step.kind, step.ok) for step in second.steps
    ]
    assert first.figures == second.figures
    assert first.retries == second.retries


def test_capture_checks_the_actual_window_title(tmp_path, monkeypatch):
    from autonomous_ia import session as session_module
    from autonomous_ia.backends.base import (
        Capability,
        Observation,
        ProbeResult,
    )
    from autonomous_ia.evidence import Verdict

    shot = tmp_path / "shot.png"
    shot.write_bytes(b"png")

    class Backend:
        name = "test"
        capabilities: ClassVar[set[Capability]] = {Capability.SCREENSHOT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(app="app", window="Real Window Title", screenshot=shot)

    seen = {}

    def fake_verify(path, assertions, window=None, **kwargs):
        seen["window"] = window
        return Verdict("pass", [])

    monkeypatch.setattr(session_module, "verify", fake_verify)
    session = session_module.Session([Backend()])
    session.capture("fig", [], tmp_path)
    assert seen["window"] == "Real Window Title"


def test_controller_records_step_timing():
    session = StubSession(["a", "b"])
    result = Controller(session, Budget(), log=lambda message: None).run(
        [Action("click", x=1, y=1), Action("type", value="x")]
    )
    assert result.success is True
    assert all(step.duration_ms >= 0 for step in result.steps)


def test_pixel_probe_does_not_need_ydotoold(monkeypatch):
    from autonomous_ia.backends import pixel

    monkeypatch.setattr(pixel.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: False)
    backend = pixel.PixelBackend("konsole")
    assert backend.probe().ok is True
