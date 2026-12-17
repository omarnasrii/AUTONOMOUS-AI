import signal

import pytest

from autonomous_ia.backends.base import Action, Capability
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.controller import Budget, Controller
from autonomous_ia.errors import StopError
from autonomous_ia.session import Session
from autonomous_ia.stop import (
    StopGuard,
    default_stop_file,
    install_signal_handlers,
    restore_signal_handlers,
)


def test_default_stop_file_uses_the_temp_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("AUTONOMOUS_IA_STOP_FILE", raising=False)
    assert default_stop_file().name == "autonomous-ia.stop"
    custom = tmp_path / "STOP"
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(custom))
    assert default_stop_file() == custom


def test_stop_file_stops_the_next_action(tmp_path):
    stop_file = tmp_path / "STOP"
    stop_file.write_text("stop", encoding="utf-8")
    backend = FakeBackend(["a", "b"])
    session = Session([backend], guard=StopGuard(stop_file))
    result = Controller(session, Budget(), log=lambda message: None).run(
        [Action("click", x=1, y=1)]
    )
    assert result.success is False
    assert "stopped" in result.reason
    assert backend.actions == []


def test_stop_after_the_first_action_blocks_the_second(tmp_path):
    stop_file = tmp_path / "STOP"
    guard = StopGuard(stop_file)
    backend = FakeBackend(["a", "b", "c"])
    original = backend.act

    def act(action):
        result = original(action)
        guard.trigger("user stop")
        return result

    backend.act = act
    session = Session([backend], guard=guard)
    result = Controller(session, Budget(), log=lambda message: None).run(
        [Action("click", x=1, y=1), Action("click", x=2, y=2)]
    )
    assert result.success is False
    assert "stopped" in result.reason
    assert [action.x for action in backend.actions] == [1]


def test_guard_reset_removes_the_sentinel(tmp_path):
    stop_file = tmp_path / "STOP"
    stop_file.write_text("x", encoding="utf-8")
    guard = StopGuard(stop_file)
    assert guard.stopped is True
    guard.reset()
    assert guard.stopped is False
    assert not stop_file.exists()


def test_signal_handler_triggers_the_guard(tmp_path):
    guard = StopGuard(tmp_path / "STOP")
    previous = install_signal_handlers(guard)
    try:
        handler = signal.getsignal(signal.SIGINT)
        handler(signal.SIGINT, None)
    finally:
        restore_signal_handlers(previous)
    assert guard.stopped is True
    assert "signal" in guard.reason


def test_session_refuses_to_observe_after_stop(tmp_path):
    guard = StopGuard(tmp_path / "STOP")
    guard.trigger("stop")
    session = Session([FakeBackend(["a"])], guard=guard)
    with pytest.raises(StopError):
        session.observe({Capability.TEXT})
