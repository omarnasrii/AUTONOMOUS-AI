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


def test_controller_keeps_going_when_state_is_limited():
    class LimitedSession(StubSession):
        def act(self, action, required):
            self.calls.append(action)
            return Observation(app="fake", text="same", meta={"state_limited": True})

        def observe(self, required, target=None):
            return Observation(app="fake", text="same", meta={"state_limited": True})

    session = LimitedSession(["same"])
    result = Controller(session, Budget()).run([
        Action("click", x=1, y=1), Action("type", value="a"), Action("type", value="b"),
    ])
    assert result.success is True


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


def test_cdp_reuses_one_connection_and_checks_visual_state_when_dom_is_static(tmp_path):
    import hashlib

    from autonomous_ia.backends.cdp import CdpBackend

    class Keyboard:
        def __init__(self):
            self.typed = []
            self.pressed = []

        def type(self, text):
            self.typed.append(text)

        def press(self, key):
            self.pressed.append(key)

    class Mouse:
        def __init__(self):
            self.clicks = []

        def click(self, x, y):
            self.clicks.append((x, y))

    class Page:
        def __init__(self):
            self.keyboard = Keyboard()
            self.mouse = Mouse()
            self.shots = []
            self.byte_shots = []
            self.clicks = []
            self.waits = []
            self.front = 0
            self.visual = b"img1"

        def is_closed(self):
            return False

        def title(self):
            return "Demo"

        def evaluate(self, script):
            return "Somme = 1010"

        def screenshot(self, path=None, **kwargs):
            if path is None:
                self.byte_shots.append(kwargs)
                return self.visual
            self.shots.append(path)
            return b""

        def click(self, selector, timeout=None):
            self.clicks.append((selector, timeout))

        def wait_for_timeout(self, ms):
            self.waits.append(ms)

        def bring_to_front(self):
            self.front += 1

    page = Page()
    backend = CdpBackend(9222, tmp_path)
    connects = []

    def connect():
        connects.append(1)
        return page

    backend._connect = connect
    backend._window_digest = lambda: "win"

    result = backend.act(Action("click", target="#run", timeout_s=5))
    assert result.ok is True
    assert result.observation.text == "Somme = 1010"
    assert page.shots == []
    assert page.byte_shots == []
    assert page.clicks == [("#run", 5000)]

    second = backend.act(Action("key", value="Enter"))
    assert connects == [1]
    visual = hashlib.sha256(b"img1").hexdigest()[:16]
    assert second.observation.meta["state_digest"] == f"{visual}:win"
    assert "state_limited" not in second.observation.meta
    assert len(page.byte_shots) == 1

    third = backend.act(Action("click", x=10, y=20))
    assert page.mouse.clicks == [(10, 20)]
    assert third.observation.meta["state_limited"] is True
    assert page.shots == []

    page.visual = b"img2"
    fourth = backend.act(Action("key", value="Space"))
    assert "state_limited" not in fourth.observation.meta
    assert fourth.observation.state_hash != third.observation.state_hash

    observation = backend.observe()
    assert observation.screenshot == backend.capture
    assert observation.text == "Somme = 1010"
    assert page.shots == [str(backend.capture)]


def test_cdp_window_digest_tracks_open_windows(monkeypatch):
    from autonomous_ia.backends import atspi
    from autonomous_ia.backends.cdp import CdpBackend

    monkeypatch.setattr(atspi, "available", lambda: True)
    monkeypatch.setattr(
        atspi, "list_windows", lambda: [{"app": "app", "title": "TP"}]
    )
    backend = CdpBackend(9222)
    first = backend._window_digest()
    monkeypatch.setattr(
        atspi,
        "list_windows",
        lambda: [{"app": "app", "title": "TP"}, {"app": "app", "title": "Open"}],
    )
    second = backend._window_digest()
    assert first and second and first != second


def test_cdp_close_stops_playwright(tmp_path):
    from autonomous_ia.backends.cdp import CdpBackend

    class Playwright:
        stopped = False

        def stop(self):
            self.stopped = True

    backend = CdpBackend(9222, tmp_path)
    playwright = Playwright()
    backend._playwright = playwright
    backend.close()
    assert playwright.stopped is True
    assert backend._playwright is None


def test_pixel_act_focuses_once_per_action(tmp_path, monkeypatch):
    from pathlib import Path

    from autonomous_ia.backends import pixel

    backend = pixel.PixelBackend("konsole", capture_dir=tmp_path)
    focus_calls = []
    backend.focus = lambda: focus_calls.append(1)
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(pixel, "press_key", lambda keys: None)
    monkeypatch.setattr(
        pixel, "capture_active", lambda path: Path(path).write_bytes(b"not-an-image")
    )
    result = backend.act(Action("key", value="Return"))
    assert result.ok is True
    assert len(focus_calls) == 1


def test_session_reuses_a_probed_backend():
    class CountingBackend:
        name = "counting"
        capabilities: ClassVar[set[Capability]] = {Capability.TEXT}

        def __init__(self):
            self.probes = 0

        def probe(self):
            self.probes += 1
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(text="ok")

        def close(self):
            pass

    backend = CountingBackend()
    session = Session([backend])
    session.observe({Capability.TEXT})
    session.observe({Capability.TEXT})
    assert backend.probes == 1


def test_capture_passes_the_app_text_to_verify(tmp_path, monkeypatch):
    from pathlib import Path

    from autonomous_ia import screenshot as screenshot_module
    from autonomous_ia import session as session_module
    from autonomous_ia.backends.base import Capability, Observation, ProbeResult
    from autonomous_ia.evidence import Verdict

    shot = tmp_path / "shot.png"
    shot.write_bytes(b"png")

    class Backend:
        name = "test"
        capabilities: ClassVar[set[Capability]] = {Capability.SCREENSHOT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(
                app="app", window="Window", screenshot=shot, text="Valeur = 1010"
            )

    seen = {}

    def fake_verify(path, assertions, window=None, **kwargs):
        seen["window"] = window
        seen.update(kwargs)
        return Verdict("pass", [])

    monkeypatch.setattr(session_module, "verify", fake_verify)
    monkeypatch.setattr(screenshot_module, "write_evidence", lambda *args, **kwargs: Path("x"))
    session = session_module.Session([Backend()])
    session.capture("fig", [], tmp_path)
    assert seen == {"window": "Window", "text": "Valeur = 1010"}


def test_cdp_version_rejects_a_bad_port(monkeypatch):
    from autonomous_ia.backends import cdp

    def no_call(*args, **kwargs):
        raise AssertionError("urlopen must not run for a bad port")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", no_call)
    assert cdp._version(0) is None
    assert cdp._version(-1) is None
    assert cdp._version(70000) is None
