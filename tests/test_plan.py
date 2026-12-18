import json

import pytest

from autonomous_ia import plan


def _valid_plan():
    return {
        "version": 1,
        "tp": {"title": "TP Reseau", "module": "Reseaux IPV6", "group": "INDIA"},
        "consignes": [
            {
                "id": "2.2",
                "title": "Configurer les VLAN",
                "steps": [
                    {"action": "focus", "target": {"window": "MLS1"}},
                    {"action": "run", "adapter": "packet_tracer", "cmd": "show vlan brief"},
                    {
                        "action": "capture",
                        "name": "04-mls1-04",
                        "expect": [{"kind": "text_present", "value": "VLAN0010"}],
                    },
                ],
                "evidence": ["04-mls1-04"],
            }
        ],
    }


def test_load_plan_reads_a_valid_plan(tmp_path):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(_valid_plan()), encoding="utf-8")
    result = plan.load_plan(path)
    assert isinstance(result, plan.TpPlan)
    assert result.title == "TP Reseau"
    assert result.consignes[0].id == "2.2"
    assert result.consignes[0].steps[2].expect[0].value == "VLAN0010"


def test_dump_plan_round_trips(tmp_path):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(_valid_plan()), encoding="utf-8")
    first = plan.load_plan(path)
    path.write_text(plan.dump_plan(first), encoding="utf-8")
    again = plan.load_plan(path)
    assert again.to_dict() == first.to_dict()


def test_missing_assertion_fails(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"][2]["expect"] = []
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one expect"):
        plan.load_plan(path)


def test_unknown_action_fails(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"][0]["action"] = "teleport"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown action"):
        plan.load_plan(path)


def test_unknown_assertion_fails(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"][2]["expect"][0]["kind"] = "vibes"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown assertion"):
        plan.load_plan(path)


def test_plan_accepts_roi_ocr_and_visual_regression():
    data = _valid_plan()
    data["consignes"][0]["steps"][2]["expect"] = [
        {"kind": "visual_regression", "value": {"baseline": "b", "threshold": 0.9}},
        {"kind": "roi_ocr", "value": {"roi": [0, 0, 10, 10], "expected": "OK"}},
    ]
    parsed = plan.parse_plan(data)
    kinds = [item.kind for item in parsed.consignes[0].steps[2].expect]
    assert kinds == ["visual_regression", "roi_ocr"]


def test_plan_roi_ocr_needs_a_roi():
    data = _valid_plan()
    data["consignes"][0]["steps"][2]["expect"] = [
        {"kind": "roi_ocr", "value": {"expected": "OK"}}
    ]
    with pytest.raises(ValueError, match="needs value.roi"):
        plan.parse_plan(data)


def test_scroll_drag_and_verify_steps_validate():
    data = _valid_plan()
    steps = data["consignes"][0]["steps"]
    steps.insert(1, {"action": "scroll", "target": {"direction": "down"}, "value": "2"})
    steps.insert(2, {"action": "drag", "target": {"x": 1, "y": 2, "x2": 3, "y2": 4}})
    steps.insert(3, {"action": "verify", "value": "VLAN0010"})
    parsed = plan.parse_plan(data)
    assert [step.action for step in parsed.consignes[0].steps] == [
        "focus", "scroll", "drag", "verify", "run", "capture"
    ]


def test_scroll_needs_a_direction_and_a_count():
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(0, {"action": "scroll", "target": {"direction": "sideways"}})
    with pytest.raises(ValueError, match="scroll needs target.direction"):
        plan.parse_plan(data)
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(0, {"action": "scroll", "target": {"direction": "down"}, "value": "none"})
    with pytest.raises(ValueError, match="positive count"):
        plan.parse_plan(data)


def test_drag_needs_four_coordinates():
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(0, {"action": "drag", "target": {"x": 1, "y": 2}})
    with pytest.raises(ValueError, match="drag needs target.x"):
        plan.parse_plan(data)


def test_a_verify_step_can_replace_evidence():
    data = _valid_plan()
    consigne = data["consignes"][0]
    consigne["steps"] = [{"action": "verify", "value": "VLAN0010"}]
    consigne["evidence"] = []
    parsed = plan.parse_plan(data)
    assert parsed.consignes[0].steps[0].action == "verify"


def test_verify_needs_a_value():
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(0, {"action": "verify", "value": ""})
    with pytest.raises(ValueError, match="verify needs a value"):
        plan.parse_plan(data)


def test_wrong_version_fails(tmp_path):
    data = _valid_plan()
    data["version"] = 2
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported version"):
        plan.load_plan(path)


def test_evidence_must_have_a_capture(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["evidence"] = ["ghost"]
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="no capture step"):
        plan.load_plan(path)


def test_duplicate_consigne_id_fails(tmp_path):
    data = _valid_plan()
    data["consignes"].append(dict(data["consignes"][0]))
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate id"):
        plan.load_plan(path)


def test_capture_name_cannot_escape_the_figure_folder(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"][2]["name"] = "../evil"
    data["consignes"][0]["evidence"] = ["../evil"]
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="simple name"):
        plan.load_plan(path)


def test_missing_title_fails():
    with pytest.raises(ValueError, match="title is required"):
        plan.validate_plan(
            plan.TpPlan(title="", consignes=[plan.Consigne(id="1", title="t")])
        )


def test_focus_needs_a_window(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"][0] = {"action": "focus"}
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="focus needs target.window"):
        plan.load_plan(path)


def test_click_needs_a_selector_or_point(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(1, {"action": "click", "target": {}})
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="click needs target.selector"):
        plan.load_plan(path)


def test_type_needs_a_value(tmp_path):
    data = _valid_plan()
    data["consignes"][0]["steps"].insert(1, {"action": "type"})
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="type needs a value"):
        plan.load_plan(path)


def test_plan_hints_flag_weak_checks():
    weak = _valid_plan()
    weak["consignes"][0]["steps"][2]["expect"] = [{"kind": "not_blank"}]
    parsed = plan.parse_plan(weak)
    hints = plan.plan_hints(parsed)
    assert any("structural checks" in hint for hint in hints)
    assert any("no_error_phrase" in hint for hint in hints)
    assert any("apps" in hint for hint in hints)


def test_plan_hints_accept_a_strong_plan():
    strong = _valid_plan()
    strong["apps"] = [{"name": "packet-tracer"}]
    strong["consignes"][0]["steps"][2]["expect"] = [
        {"kind": "text_present", "value": "VLAN0010"},
        {"kind": "no_error_phrase"},
    ]
    assert plan.plan_hints(plan.parse_plan(strong)) == []

