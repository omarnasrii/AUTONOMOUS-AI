from autonomous_ia.backends.base import Action
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.controller import Budget, Controller
from autonomous_ia.safety import is_destructive
from autonomous_ia.session import Session


def test_destructive_detection():
    assert is_destructive(Action("type", value="DROP TABLE users")) is True
    assert is_destructive(Action("type", value="drop database users")) is True
    assert is_destructive(Action("type", value="delete vlan 10")) is True
    assert is_destructive(Action("type", value="send mail")) is True
    assert is_destructive(Action("type", value="show vlan")) is False
    assert is_destructive(Action("type", value="send the summary")) is False
    assert is_destructive(Action("type", value="password")) is False
    assert is_destructive(Action("type", value="format the table")) is False
    assert is_destructive(Action("click", x=1, y=1)) is False


def test_controller_refuses_a_destructive_action():
    backend = FakeBackend(["a", "b"])
    session = Session([backend])
    result = Controller(session, Budget(), log=lambda message: None).run(
        [Action("type", value="DROP TABLE users")]
    )
    assert result.success is False
    assert "confirmation" in result.reason
    assert backend.actions == []


def test_controller_runs_a_destructive_action_when_allowed():
    backend = FakeBackend(["a", "b"])
    session = Session([backend])
    result = Controller(
        session, Budget(), log=lambda message: None, allow_destructive=True
    ).run([Action("type", value="DROP TABLE users")])
    assert result.success is True
    assert [action.kind for action in backend.actions] == ["type"]
