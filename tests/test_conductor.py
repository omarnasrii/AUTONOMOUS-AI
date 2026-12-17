import json

from autonomous_ia import conductor

PLAN = {
    "version": 1,
    "tp": {"title": "TP Test", "module": "M", "group": "G", "author": "A"},
    "apps": [{"name": "packet-tracer"}],
    "consignes": [{
        "id": "1",
        "title": "Verifier",
        "steps": [
            {"action": "type", "value": "show vlan"},
            {"action": "capture", "name": "fig",
             "expect": [{"kind": "not_blank"}]},
        ],
        "evidence": ["fig"],
    }],
}


def _plan(tmp_path, value="show vlan"):
    data = json.loads(json.dumps(PLAN))
    data["consignes"][0]["steps"][0]["value"] = value
    path = tmp_path / "report" / "plan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_task_asks_for_a_plan(tmp_path, monkeypatch):
    monkeypatch.setattr("autonomous_ia.tp.get_app_config", lambda name: {})
    report = tmp_path / "report"
    result = conductor.task(report, log=lambda message: None)
    assert result["success"] is False
    assert result["stage"] == "needs_plan"
    assert result["apps"]
    assert "packet-tracer" in result["templates"]
    assert (report / "task.json").is_file()


def test_task_stops_for_approval(tmp_path, monkeypatch):
    monkeypatch.setattr("autonomous_ia.tp.get_app_config", lambda name: {})
    report = tmp_path / "report"
    _plan(tmp_path, value="DROP TABLE users")
    result = conductor.task(report, log=lambda message: None)
    assert result["success"] is False
    assert result["stage"] == "needs_approval"
    assert result["needs_approval"][0]["value"] == "DROP TABLE users"


def _fake_run(monkeypatch, calls, report_text='---\ntitle: "T"\nauthor: "A"\ndate: 2026-01-01\n'
             'group: "G"\nmodule: "M"\n---\n\n## Objectif\n\nx\n\n![Fig](figures/fig.png)\n'):
    def fake_run_plan(plan, out_dir="figures", report_dir=None, log=print,
                      allow_destructive=None, finish=True):
        calls.append("run")
        target = conductor.Path(report_dir)
        (target / "figures").mkdir(parents=True, exist_ok=True)
        (target / "figures" / "fig.png").write_bytes(b"png")
        (target / "rapport.md").write_text(report_text, encoding="utf-8")
        (target / "run.json").write_text(json.dumps({
            "version": 1, "title": "T", "started_at": "x", "duration_s": 1,
            "actions": [{"kind": "capture"}], "figures": [],
        }), encoding="utf-8")
        (target / "evidence.jsonl").write_text("", encoding="utf-8")
        return {
            "success": True, "reason": "",
            "figures": [str(target / "figures" / "fig.png")],
            "evidence": str(target / "evidence.jsonl"),
            "manifest": str(target / "run.json"),
            "report": str(target / "rapport.md"),
        }
    return fake_run_plan


def _fake_build(monkeypatch, calls):
    def fake_build(directory, **kwargs):
        calls.append("build")
        out = conductor.Path(kwargs["output_dir"])
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{kwargs['name']}.pdf").write_bytes(b"%PDF")
        (out / f"{kwargs['name']}.docx").write_bytes(b"docx")
    return fake_build


def test_task_stops_on_a_window_title_mismatch(tmp_path, monkeypatch):
    monkeypatch.setattr("autonomous_ia.tp.get_app_config", lambda name: {})
    _plan(tmp_path)
    report = tmp_path / "report"
    calls = []
    monkeypatch.setattr(conductor, "ensure_open", lambda config, out, log=None: (None, None))
    monkeypatch.setattr(
        conductor, "preflight_window_titles",
        lambda configs: "packet-tracer: window_match 'PT' does not match an open window",
    )
    monkeypatch.setattr(conductor.tp, "run_plan", lambda *a, **k: calls.append("run"))
    result = conductor.task(report, log=lambda message: None)
    assert result["stage"] == "app_error"
    assert "does not match an open window" in result["reason"]
    assert calls == []


def test_task_runs_the_whole_flow(tmp_path, monkeypatch):
    monkeypatch.setattr("autonomous_ia.tp.get_app_config", lambda name: {})
    calls = []
    _plan(tmp_path)
    report = tmp_path / "report"
    monkeypatch.setattr(conductor, "ensure_open", lambda config, out, log=None: (None, None))
    monkeypatch.setattr(conductor.tp, "run_plan", _fake_run(monkeypatch, calls))
    monkeypatch.setattr(conductor.build_report, "build", _fake_build(monkeypatch, calls))
    monkeypatch.setattr(conductor, "verify_manifest", lambda run, report: [])

    result = conductor.task(report, log=lambda message: None,
                            output_dir=str(tmp_path / "out"))
    assert result["success"] is True
    assert result["stage"] == "done"
    assert calls == ["run", "build"]
    assert conductor.Path(result["pdf"]).is_file()
    saved = json.loads((report / "task.json").read_text(encoding="utf-8"))
    assert saved["stage"] == "done"


def test_task_resumes_after_a_lint_fix(tmp_path, monkeypatch):
    monkeypatch.setattr("autonomous_ia.tp.get_app_config", lambda name: {})
    calls = []
    _plan(tmp_path)
    report = tmp_path / "report"
    bad = ('---\ntitle: "T"\nauthor: "A"\ndate: 2026-01-01\ngroup: "G"\nmodule: "M"\n---\n\n'
           '## Objectif\n\nCe script agent a tout fait.\n')
    monkeypatch.setattr(conductor, "ensure_open", lambda config, out, log=None: (None, None))
    monkeypatch.setattr(conductor.tp, "run_plan", _fake_run(monkeypatch, calls, report_text=bad))
    monkeypatch.setattr(conductor.build_report, "build", _fake_build(monkeypatch, calls))
    monkeypatch.setattr(conductor, "verify_manifest", lambda run, report: [])

    first = conductor.task(report, log=lambda message: None,
                           output_dir=str(tmp_path / "out"))
    assert first["success"] is False
    assert first["stage"] == "lint_failed"
    assert calls == ["run"]

    rapport = report / "rapport.md"
    rapport.write_text(rapport.read_text(encoding="utf-8").replace("Ce script agent a tout fait.", "Fait."),
                       encoding="utf-8")
    second = conductor.task(report, log=lambda message: None,
                            output_dir=str(tmp_path / "out"))
    assert second["success"] is True
    assert second["stage"] == "done"
    assert calls == ["run", "build"]
