import json

from autonomous_ia import status
from autonomous_ia.backends.base import Action


def test_update_and_read_status(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    doc = status.update("working", "Taking a screenshot of topology", step=2, total=5,
                        report="tps/tp3")
    assert doc["state"] == "working"
    assert status.read()["phrase"] == "Taking a screenshot of topology"
    assert status.read()["step"] == 2
    done = status.update("done", "Finished", step=None, total=None)
    assert done["rev"] == doc["rev"] + 1
    assert status.read()["step"] is None


def test_update_is_disabled_when_overlay_is_off(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "0")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    assert status.update("working", "hello") == {}
    assert not status.status_path().exists()


def test_action_phrases_are_plain():
    assert "screenshot" in status.action_phrase(Action("capture", value="topology")).lower()
    assert "typing" in status.action_phrase(Action("type", value="x")).lower()
    assert "waiting" in status.action_phrase(Action("wait")).lower()


def test_hide_for_capture_without_overlay(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "overlay_pid", lambda: None)
    with status.hide_for_capture():
        pass
    assert not status.status_path().exists()


def test_overlay_available_is_boolean():
    assert isinstance(status.overlay_available(), bool)


def test_status_file_is_valid_json(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    status.update("thinking", "Checking the plan")
    data = json.loads(status.status_path().read_text(encoding="utf-8"))
    assert data["phrase"] == "Checking the plan"
