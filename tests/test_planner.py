import pytest

from autonomous_ia import planner
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.session import Session


def test_parse_line_covers_the_grammar():
    assert planner.parse_line('done "all set"') == ("done", None, "all set")
    kind, action, _ = planner.parse_line("click 10 20")
    assert kind == "action" and (action.kind, action.x, action.y) == ("click", 10, 20)
    kind, action, _ = planner.parse_line('click "Apply"')
    assert action.kind == "click" and action.target == "Apply"
    kind, action, _ = planner.parse_line('type "show vlan"')
    assert action.kind == "type" and action.value == "show vlan"
    kind, action, _ = planner.parse_line("key Return")
    assert action.kind == "key" and action.value == "Return"
    kind, action, _ = planner.parse_line("wait 1000")
    assert action.kind == "wait" and action.timeout_s == 1.0
    kind, action, _ = planner.parse_line('capture "topology"')
    assert action.kind == "capture" and action.value == "topology"


def test_parse_line_rejects_an_unknown_command():
    with pytest.raises(ValueError, match="unknown command"):
        planner.parse_line("bogus thing")


def test_run_goal_replans_and_finishes():
    replies = iter(["bogus", 'focus "PT"', 'done "all set"'])
    backend = FakeBackend(["a", "b", "c"])
    session = Session([backend])
    result = planner.run_goal(
        "open a window", session, lambda prompt, image: next(replies),
        max_turns=3, log=lambda message: None,
    )
    assert result.success is True
    assert result.summary == "all set"
    assert result.turns == 3
    assert [action.kind for action in backend.actions] == ["focus"]


def test_run_goal_stops_on_a_destructive_action():
    backend = FakeBackend(["a"])
    session = Session([backend])
    result = planner.run_goal(
        "drop the table",
        session,
        lambda prompt, image: 'type "DROP TABLE users"',
        max_turns=2, log=lambda message: None,
    )
    assert result.success is False
    assert "confirmation" in result.reason
    assert backend.actions == []


def test_provider_from_env_is_none_without_config(monkeypatch):
    for key in ("PLANNER_API_URL", "PLANNER_API_KEY", "PLANNER_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert planner.provider_from_env() is None
