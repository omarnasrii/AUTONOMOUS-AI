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


def test_doctor_reports_a_stale_stop_file(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    stop = tmp_path / "STOP"
    stop.write_text("x", encoding="utf-8")
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(stop))
    data = doctor.doctor()
    check = next(c for c in data["checks"] if c["name"] == "stop_file")
    assert check["ok"] is False
