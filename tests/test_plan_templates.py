import pytest

from autonomous_ia import plan_templates
from autonomous_ia.plan import parse_plan


def test_build_template_fills_window_from_cheatsheet(monkeypatch):
    monkeypatch.setattr(
        plan_templates, "get_app_config",
        lambda name: {"window_match": "PacketTracer"},
    )
    data = plan_templates.build_template("packet-tracer", title="TP Test")
    assert data["tp"]["title"] == "TP Test"
    assert data["apps"] == [{"name": "packet-tracer"}]
    steps = data["consignes"][0]["steps"]
    assert [step["action"] for step in steps] == ["open", "focus", "wait", "capture"]
    assert steps[1]["target"]["window"] == "PacketTracer"
    assert steps[-1]["expect"] == [{"kind": "no_error_phrase"}]
    assert data["consignes"][0]["evidence"] == [steps[-1]["name"]]
    parse_plan(data)


def test_terminal_alias_maps_to_konsole(monkeypatch):
    monkeypatch.setattr(plan_templates, "get_app_config", lambda name: {"window_match": "konsole"})
    data = plan_templates.build_template("terminal")
    assert data["apps"] == [{"name": "konsole"}]
    assert data["consignes"][0]["steps"][1]["target"]["window"] == "konsole"


def test_unknown_template_lists_choices():
    with pytest.raises(ValueError, match="browser"):
        plan_templates.build_template("notepad")
