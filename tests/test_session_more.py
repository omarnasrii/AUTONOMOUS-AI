import json
import os
from typing import ClassVar

import pytest
from PIL import Image

from autonomous_ia import session as session_module
from autonomous_ia.backends.base import (
    ActionResult,
    BackendError,
    Capability,
    Observation,
    ProbeResult,
)
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.errors import ToolError, ValidationError
from autonomous_ia.launcher import LaunchRecord


def test_open_app_tracks_the_launcher_and_options(tmp_path, monkeypatch):
    from autonomous_ia import cheatsheet, lifecycle

    class Launcher:
        def cleanup(self, record):
            pass

    launcher = Launcher()
    record = LaunchRecord(argv=["x"], pid=None, started=True)
    seen = {}

    def fake_ensure_open(config, out, log=None):
        seen["config"] = config
        return launcher, record

    monkeypatch.setattr(cheatsheet, "get_app_config", lambda name: {"name": name})
    monkeypatch.setattr(lifecycle, "ensure_open", fake_ensure_open)
    session = session_module.Session([], out_dir=str(tmp_path))
    session.open_app(
        session_module.Action(
            "open", target="demo", value=json.dumps({"file": "/tmp/p", "cd": "/tmp/w"})
        )
    )
    assert seen["config"]["project_path"] == "/tmp/p"
    assert seen["config"]["working_dir"] == "/tmp/w"
    assert session.current_app == "demo"
    assert session.owned == [(launcher, record)]


def test_open_app_maps_tool_error_to_backend_error(tmp_path, monkeypatch):
    from autonomous_ia import cheatsheet, lifecycle

    def fail(config, out, log=None):
        raise ToolError("missing binary")

    monkeypatch.setattr(cheatsheet, "get_app_config", lambda name: {"name": name})
    monkeypatch.setattr(lifecycle, "ensure_open", fail)
    session = session_module.Session([], out_dir=str(tmp_path))
    with pytest.raises(BackendError, match="missing binary"):
        session.open_app(session_module.Action("open", target="demo"))


def test_use_app_rejects_an_unknown_app():
    session = session_module.Session([], configs={"one": {"name": "one"}})
    with pytest.raises(BackendError, match="not in apps"):
        session.use_app("two")


def test_backend_failures_drop_the_cached_backend(tmp_path):
    class Broken:
        name = "broken"
        capabilities: ClassVar[set[Capability]] = {
            Capability.TEXT, Capability.SCREENSHOT
        }

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            raise BackendError("observe failed")

        def act(self, action):
            raise BackendError("act failed")

        def close(self):
            pass

    session = session_module.Session([Broken()], out_dir=str(tmp_path))
    with pytest.raises(BackendError):
        session.observe({Capability.TEXT})
    assert session.selected_backends == {}
    with pytest.raises(BackendError):
        session.act(session_module.Action("click"), {Capability.TEXT})
    assert session.selected_backends == {}
    with pytest.raises(BackendError):
        session.capture("fig", [], tmp_path)
    assert session.selected_backends == {}


def test_capture_requires_a_screenshot(tmp_path):
    class NoShot:
        name = "noshot"
        capabilities: ClassVar[set[Capability]] = {Capability.SCREENSHOT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(app="app", window="W", screenshot=None)

        def close(self):
            pass

    session = session_module.Session([NoShot()], out_dir=str(tmp_path))
    with pytest.raises(ValidationError, match="no screenshot"):
        session.capture("fig", [], tmp_path)


def test_capture_raises_when_verify_fails(tmp_path, monkeypatch):
    from autonomous_ia.evidence import Verdict

    shot = tmp_path / "working.png"
    Image.new("RGB", (320, 200), (210, 210, 210)).save(shot)

    class OneShot:
        name = "oneshot"
        capabilities: ClassVar[set[Capability]] = {Capability.SCREENSHOT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(app="app", window="W", screenshot=shot, text="hello")

        def close(self):
            pass

    monkeypatch.setattr(
        session_module, "verify",
        lambda *args, **kwargs: Verdict("fail", [], ["bad figure"]),
    )
    session = session_module.Session([OneShot()], out_dir=str(tmp_path))
    with pytest.raises(ValidationError, match="bad figure"):
        session.capture("fig", [], tmp_path)


def test_run_command_times_out(tmp_path):
    session = session_module.Session([], out_dir=str(tmp_path / "figures"))
    with pytest.raises(BackendError, match="timed out"):
        session.run_command(session_module.Action("run", value="sleep 5", timeout_s=0.1))


def test_run_command_runs_shell_commands(tmp_path):
    session = session_module.Session([], out_dir=str(tmp_path / "figures"))
    with pytest.raises(BackendError, match="command failed"):
        session.run_command(session_module.Action("run", value="echo ok && false"))


def test_cleanup_survives_errors_and_reports_orphans(tmp_path):
    class BadClose:
        name = "bad-close"
        capabilities: ClassVar[set[Capability]] = {Capability.TEXT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(text="x")

        def act(self, action):
            return ActionResult(True, Observation(text="x"))

        def close(self):
            raise RuntimeError("close failed")

    class BadLauncher:
        def cleanup(self, record):
            raise RuntimeError("cleanup failed")

    session = session_module.Session([BadClose()], out_dir=str(tmp_path))
    session.track(
        BadLauncher(),
        LaunchRecord(argv=["x"], pid=os.getpid(), started=True),
    )
    session.cleanup()
    assert session.owned == []
    assert os.getpid() in session.orphans


def test_use_app_without_configs_keeps_an_app_name():
    session = session_module.Session([])
    session.use_app("demo")
    assert session.current_app == "demo"


def test_session_act_uses_a_fake_backend():
    backend = FakeBackend(["a"])
    session = session_module.Session([backend], out_dir=".")
    observation = session.act(
        session_module.Action("click", x=1, y=2), {Capability.POINTER}
    )
    assert observation.text == "a"
