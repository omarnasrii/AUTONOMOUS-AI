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


def test_ensure_phrase_sets_a_fallback_only_when_needed(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "ensure_overlay", lambda: True)
    status.ensure_phrase("Taking a screenshot")
    assert status.read()["phrase"] == "Taking a screenshot"
    status.update("working", "Running the plan", step=2, total=5)
    status.ensure_phrase("Typing")
    assert status.read()["phrase"] == "Running the plan"
    status.update("done", "Finished")
    status.ensure_phrase("Moving the pointer")
    assert status.read()["phrase"] == "Moving the pointer"


def test_finish_on_exit_marks_an_active_run_as_error(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "src"
    env = dict(
        os.environ,
        AUTONOMOUS_IA_OVERLAY="1",
        AUTONOMOUS_IA_STATE_DIR=str(tmp_path),
        PYTHONPATH=str(source) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )
    script = (
        "from autonomous_ia import status\n"
        "status.update('working', 'Doing a thing')\n"
        "status.finish_on_exit('The test stopped before it finished')\n"
    )
    subprocess.run(  # nosemgrep - local subprocess for the status test
        [sys.executable, "-c", script], env=env, check=True
    )
    doc = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert doc["state"] == "error"
    assert "stopped" in doc["phrase"]


def test_finish_on_exit_keeps_a_done_state(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "src"
    env = dict(
        os.environ,
        AUTONOMOUS_IA_OVERLAY="1",
        AUTONOMOUS_IA_STATE_DIR=str(tmp_path),
        PYTHONPATH=str(source) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )
    script = (
        "from autonomous_ia import status\n"
        "status.update('working', 'Doing a thing')\n"
        "status.finish_on_exit()\n"
        "status.update('done', 'Finished')\n"
    )
    subprocess.run(  # nosemgrep - local subprocess for the status test
        [sys.executable, "-c", script], env=env, check=True
    )
    doc = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert doc["state"] == "done"


def test_overlay_cli_updates_status(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "ensure_overlay", lambda: True)
    status.main(["--phrase", "Building the report", "--step", "2", "--total", "5"])
    out = json.loads(capsys.readouterr().out)
    assert out["phrase"] == "Building the report"
    assert out["step"] == 2
    status.main(["--done"])
    assert status.read()["state"] == "done"
