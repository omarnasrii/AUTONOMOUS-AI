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

