import json

import pytest

from autonomous_ia import tp
from autonomous_ia.plan import Consigne, Step, TpPlan, load_plan

PLAN = {
    "version": 1,
    "tp": {"title": "TP Reseau", "module": "Reseaux", "group": "INDIA"},
    "apps": [
        {"name": "packet-tracer", "adapter": "packet_tracer"},
    ],
    "consignes": [
        {
            "id": "1",
            "title": "Ouvrir la topologie",
            "steps": [
                {"action": "focus", "target": {"window": "PT"}},
                {"action": "wait", "timeout_s": 2},
                {"action": "click", "target": {"x": 10, "y": 20}},
                {"action": "type", "value": "show vlan"},
                {"action": "key", "value": "Return"},
                {
                    "action": "capture",
                    "name": "topology",
                    "expect": [{"kind": "text_present", "value": "VLAN"}],
                },
            ],
            "evidence": ["topology"],
        }
    ],
}


def _write_plan(tmp_path, data=None):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(data or PLAN), encoding="utf-8")
    return path


def test_plan_actions_map_every_step(tmp_path):
    plan = load_plan(_write_plan(tmp_path))
    actions = tp.plan_actions(plan)
    assert [action.kind for action in actions] == [
        "focus", "wait", "click", "type", "key", "capture",
    ]
    assert actions[0].target == "PT"
    assert actions[2].x == 10
    assert actions[5].value == "topology"
    assert actions[5].expect[0].kind == "text_present"


def test_run_step_maps_to_a_command_action():
    plan = TpPlan(
        title="T",
        consignes=[
            Consigne(
                id="1", title="c",
                steps=[Step(action="run", cmd="show vlan")],
                evidence=["x"],
            )
        ],
    )
    actions = tp.plan_actions(plan)
    assert actions[0].kind == "run"
    assert actions[0].value == "show vlan"


def test_open_step_maps_to_an_open_action():
    plan = TpPlan(
        title="T",
        consignes=[
            Consigne(
                id="1", title="c",
                steps=[Step(action="open", app="konsole", target={"cd": "/tmp"})],
                evidence=["x"],
            )
        ],
    )
    actions = tp.plan_actions(plan)
    assert actions[0].kind == "open"
    assert actions[0].target == "konsole"
    assert "/tmp" in actions[0].value


def test_app_config_rejects_two_apps():
    plan = TpPlan(title="T", apps=[{"name": "a"}, {"name": "b"}])
    with pytest.raises(ValueError, match="one app per run"):
        tp.app_config(plan)


def test_app_config_needs_an_app():
    with pytest.raises(ValueError, match="apps"):
        tp.app_config(TpPlan(title="T"))


def test_validate_command_prints_a_summary(tmp_path, capsys):
    tp.main(["validate", "--plan", str(_write_plan(tmp_path))])
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["actions"] == 6


def test_dry_run_prints_the_actions(tmp_path, capsys):
    tp.main(["run", "--plan", str(_write_plan(tmp_path)), "--dry-run"])
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert [action["kind"] for action in out["actions"]][:2] == ["focus", "wait"]


def test_template_command_writes_a_plan(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("autonomous_ia.plan_templates.get_app_config", lambda name: {})
    report = tmp_path / "report"
    tp.main(["template", "--app", "konsole", "--report", str(report)])
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["apps"] == ["konsole"]
    path = report / "plan.json"
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["consignes"][0]["steps"][1]["target"]["window"] == "konsole"
    with pytest.raises(SystemExit, match="already exists"):
        tp.main(["template", "--app", "konsole", "--report", str(report)])


def test_bad_plan_exits_with_a_message(tmp_path):
    data = dict(PLAN)
    data["version"] = 9
    with pytest.raises(SystemExit, match="unsupported version"):
        tp.main(["validate", "--plan", str(_write_plan(tmp_path, data))])


def test_author_command_writes_a_report(tmp_path, capsys):
    from PIL import Image

    from autonomous_ia.evidence import Check, EvidenceRecord, write_evidence

    report = tmp_path / "report"
    (report / "figures").mkdir(parents=True)
    Image.new("RGB", (200, 120), (200, 200, 200)).save(report / "figures" / "topology.png")
    write_evidence(
        report / "evidence.jsonl",
        [EvidenceRecord(figure="topology", verdict="pass",
                        checks=[Check("text_present", True, "VLAN0010")])],
    )
    tp.main(["author", "--plan", str(_write_plan(tmp_path)), "--report", str(report)])
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert (report / "rapport.md").is_file()


def test_replay_command_checks_the_figures(tmp_path, capsys):
    from PIL import Image

    from autonomous_ia.manifest import write_manifest
    from autonomous_ia.verifier import sha256

    figures = tmp_path / "figures"
    figures.mkdir()
    Image.new("RGB", (100, 100), (200, 200, 200)).save(figures / "a.png")
    write_manifest(tmp_path / "run.json", {
        "version": 1, "title": "TP", "started_at": "2026-12-04T10:00:00Z",
        "duration_s": 1.0, "actions": [{"kind": "capture"}],
        "figures": [{"figure": "a", "verdict": "pass",
                     "sha256": sha256(figures / "a.png")}],
    })
    tp.main(["replay", "--run", str(tmp_path / "run.json"), "--report", str(tmp_path)])
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_replay_command_fails_on_a_changed_figure(tmp_path, capsys):
    from PIL import Image

    from autonomous_ia.manifest import write_manifest
    from autonomous_ia.verifier import sha256

    figures = tmp_path / "figures"
    figures.mkdir()
    Image.new("RGB", (100, 100), (200, 200, 200)).save(figures / "a.png")
    path = write_manifest(tmp_path / "run.json", {
        "version": 1, "title": "TP", "started_at": "2026-12-04T10:00:00Z",
        "duration_s": 1.0, "actions": [{"kind": "capture"}],
        "figures": [{"figure": "a", "verdict": "pass",
                     "sha256": sha256(figures / "a.png")}],
    })
    Image.new("RGB", (100, 100), (1, 1, 1)).save(figures / "a.png")
    with pytest.raises(SystemExit):
        tp.main(["replay", "--run", str(path), "--report", str(tmp_path)])
