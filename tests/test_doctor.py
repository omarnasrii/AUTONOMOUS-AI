import json

from autonomous_ia import doctor


def test_doctor_returns_a_report(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    data = doctor.doctor()
    assert isinstance(data, dict)
    names = {check["name"] for check in data["checks"]}
    assert {"wayland", "desktop_tools", "report_tools", "desktop_lock"} <= names
    assert isinstance(data["problems"], list)
    assert "apps" in data
    assert "input_files" in data


def test_doctor_reports_missing_app_facts(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(doctor, "load_cheatsheet", lambda: {"mystery": {}})
    sheet = tmp_path / "cheatsheet.yaml"
    sheet.write_text("mystery: {}\n", encoding="utf-8")
    monkeypatch.setattr(doctor, "cheatsheet_path", lambda: sheet)
    from autonomous_ia import lifecycle
    from autonomous_ia.backends import atspi
    monkeypatch.setattr(atspi, "list_windows", list)
    monkeypatch.setattr(lifecycle, "app_is_open", lambda config: False)
    monkeypatch.setattr(lifecycle.shutil, "which", lambda name: None)
    data = doctor.doctor()
    check = next(c for c in data["checks"] if c["name"] == "app_facts")
    assert check["ok"] is False
    assert "mystery: window_match" in check["detail"]
    assert "launch config" in check["detail"]


def test_doctor_with_plan_reports_missing_fact(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(doctor, "load_cheatsheet", dict)
    monkeypatch.setattr(doctor, "cheatsheet_path", lambda: tmp_path / "missing.yaml")
    from autonomous_ia import lifecycle, tp
    from autonomous_ia.backends import atspi
    monkeypatch.setattr(atspi, "list_windows", list)
    monkeypatch.setattr(tp, "get_app_config", lambda name: {})
    monkeypatch.setattr(lifecycle, "app_is_open", lambda config: False)
    monkeypatch.setattr(lifecycle.shutil, "which", lambda name: None)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps({
        "version": 1,
        "tp": {"title": "TP Test"},
        "apps": [{"name": "mystery"}],
        "consignes": [{
            "id": "1", "title": "Capture",
            "steps": [
                {"action": "focus", "target": {"window": "Mystery"}},
                {"action": "capture", "name": "fig",
                 "expect": [{"kind": "not_blank"}]},
            ],
            "evidence": ["fig"],
        }],
    }), encoding="utf-8")
    data = doctor.doctor(str(plan_path))
    assert data["plan"] == str(plan_path)
    check = next(c for c in data["checks"] if c["name"] == "plan_facts")
    assert check["ok"] is False
    assert "mystery: window_match" in check["detail"]
    assert any("structural checks" in hint for hint in data["plan_hints"])


def test_doctor_with_plan_reports_window_title_mismatch(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(doctor, "load_cheatsheet", dict)
    monkeypatch.setattr(doctor, "cheatsheet_path", lambda: tmp_path / "missing.yaml")
    from autonomous_ia import lifecycle, tp
    from autonomous_ia.backends import atspi
    config = {"window_match": "Wrong Title", "binary": "/bin/true", "app_name": "app"}
    monkeypatch.setattr(tp, "get_app_config", lambda name: config)
    monkeypatch.setattr(atspi, "list_windows", lambda: [{"app": "Other", "title": "Dashboard"}])
    monkeypatch.setattr(lifecycle, "app_is_open", lambda config: True)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps({
        "version": 1,
        "tp": {"title": "TP Test"},
        "apps": [{"name": "app"}],
        "consignes": [{
            "id": "1", "title": "Capture",
            "steps": [
                {"action": "focus", "target": {"window": "app"}},
                {"action": "capture", "name": "fig",
                 "expect": [{"kind": "no_error_phrase"}]},
            ],
            "evidence": ["fig"],
        }],
    }), encoding="utf-8")
    data = doctor.doctor(str(plan_path))
    check = next(c for c in data["checks"] if c["name"] == "plan_facts")
    assert check["ok"] is False
    assert "does not match an open window" in check["detail"]
    assert "Other: Dashboard" in check["detail"]


def test_doctor_reports_a_stale_stop_file(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    stop = tmp_path / "STOP"
    stop.write_text("x", encoding="utf-8")
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(stop))
    data = doctor.doctor()
    check = next(c for c in data["checks"] if c["name"] == "stop_file")
    assert check["ok"] is False
