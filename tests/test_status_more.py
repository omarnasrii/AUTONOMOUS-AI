import json
import os
import sys
import types

from autonomous_ia import status
from autonomous_ia.backends.base import Action


def test_state_dir_defaults_to_the_temp_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTONOMOUS_IA_STATE_DIR", raising=False)
    monkeypatch.setattr(status.tempfile, "gettempdir", lambda: str(tmp_path))
    assert status.state_dir() == tmp_path / "autonomous-ia"
    assert (tmp_path / "autonomous-ia").is_dir()


def test_action_phrases_cover_all_actions():
    assert status.action_phrase(Action("open")) == "Opening the app"
    assert status.action_phrase(Action("focus")) == "Bringing the app window to the front"
    assert status.action_phrase(Action("click")) == "Clicking where the plan says"
    assert status.action_phrase(Action("key", value="Return")) == "Pressing a key"
    assert status.action_phrase(Action("run", value="x")) == "Running a command"
    assert status.action_phrase(Action("other")) == "Working on the next step"


def test_status_read_falls_back_on_broken_file(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    assert status.read() == {}
    status.status_path().write_text("not json", encoding="utf-8")
    assert status.read() == {}
    status.status_path().write_text("[]", encoding="utf-8")
    assert status.read() == {}


def test_overlay_pid_rejects_invalid_and_foreign_pids(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    assert status.overlay_pid() is None
    status.pid_path().write_text("not a pid", encoding="utf-8")
    assert status.overlay_pid() is None
    status.pid_path().write_text(str(os.getpid()), encoding="utf-8")
    assert status.overlay_pid() is None


def test_overlay_available_checks_pyside_and_qml(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "PySide6", None)
    assert status.overlay_available() is False

    monkeypatch.setitem(sys.modules, "PySide6", types.ModuleType("PySide6"))
    root = tmp_path / "qml"
    (root / "org" / "kde" / "layershell").mkdir(parents=True)
    monkeypatch.setenv("QML_IMPORT_PATH", str(root))
    assert status.overlay_available() is True


def test_overlay_available_keeps_asyncio_executor_working():
    import asyncio

    status.overlay_available()

    async def run():
        return await asyncio.get_running_loop().run_in_executor(None, lambda: 42)

    assert asyncio.run(run()) == 42


def test_ensure_overlay_starts_a_process_and_handles_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "overlay_available", lambda: False)
    assert status.ensure_overlay() is False

    monkeypatch.setattr(status, "overlay_available", lambda: True)
    monkeypatch.setattr(status, "overlay_pid", lambda: 123)
    assert status.ensure_overlay() is True

    monkeypatch.setattr(status, "overlay_pid", lambda: None)

    class Proc:
        pid = 456

    monkeypatch.setattr(status, "Popen", lambda *a, **k: Proc())
    assert status.ensure_overlay() is True
    assert status.pid_path().read_text(encoding="utf-8") == "456"

    def fail(*args, **kwargs):
        raise OSError("no display")

    status.pid_path().unlink()
    monkeypatch.setattr(status, "Popen", fail)
    assert status.ensure_overlay() is False


def test_hide_for_capture_waits_for_ack_and_restores(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "overlay_pid", lambda: 123)
    real_update = status.update

    def update_and_ack(state, phrase="", **kwargs):
        doc = real_update(state, phrase, **kwargs)
        if kwargs.get("hidden"):
            status.write_ack(doc["rev"], True)
        return doc

    monkeypatch.setattr(status, "update", update_and_ack)
    with status.hide_for_capture():
        assert status.read()["hidden"] is True
    assert status.read()["hidden"] is False


def test_overlay_cli_hide_and_done(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTONOMOUS_IA_OVERLAY", "1")
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(status, "ensure_overlay", lambda: True)
    status.main(["--phrase", "Hidden", "--hide"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["hidden"] is True
    status.main(["--done", "--phrase", "All done"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["state"] == "done"
    assert doc["hidden"] is False
