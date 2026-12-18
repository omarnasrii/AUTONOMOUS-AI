from pathlib import Path
from types import SimpleNamespace

import pytest

from autonomous_ia.backends import pixel
from autonomous_ia.backends.base import Action, BackendError
from autonomous_ia.backends.pixel import (
    PixelBackend,
    capture_active,
    focus_window,
    press_key,
    type_text,
)
from autonomous_ia.errors import ToolError


def _ok(returncode=0, stderr=""):
    return SimpleNamespace(returncode=returncode, stderr=stderr, stdout="")


def test_focus_window_builds_a_kwin_script(monkeypatch):
    scripts = []
    monkeypatch.setattr(pixel.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(pixel, "_run_kwin", lambda script: scripts.append(script) or True)
    assert focus_window("Konsole", "Term") is True
    assert "konsole" in scripts[0]
    assert "term" in scripts[0]


def test_run_kwin_loads_and_starts_the_script(monkeypatch):
    calls = []
    monkeypatch.setattr(
        pixel,
        "subprocess_run",
        lambda argv, **kwargs: calls.append(argv) or _ok(),
    )
    assert pixel._run_kwin("main();") is True
    methods = [argv[argv.index("--method") + 1] for argv in calls]
    assert "org.kde.kwin.Scripting.loadScript" in methods
    assert "org.kde.kwin.Scripting.start" in methods


def test_capture_active_writes_the_file_and_reports_failure(tmp_path, monkeypatch):
    out = tmp_path / "shot.png"

    def fake_run(argv, **kwargs):
        Path(argv[-1]).write_bytes(b"png")
        return _ok()

    monkeypatch.setattr(pixel, "subprocess_run", fake_run)
    capture_active(str(out))
    assert out.is_file()

    monkeypatch.setattr(
        pixel, "subprocess_run",
        lambda argv, **kwargs: _ok(returncode=1, stderr="no active window"),
    )
    with pytest.raises(BackendError, match="active window capture failed"):
        capture_active(str(tmp_path / "bad.png"))


def test_pixel_backend_drag_uses_control_drag(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(pixel.control, "drag", lambda *coords: calls.append(coords))
    monkeypatch.setattr(
        pixel, "capture_active", lambda path: Path(path).write_bytes(b"not-an-image")
    )
    backend = PixelBackend("konsole", capture_dir=tmp_path)
    backend.focus = lambda: None
    result = backend.act(Action("drag", x=1, y=2, x2=3, y2=4))
    assert result.ok is True
    assert calls == [(1, 2, 3, 4)]
    with pytest.raises(BackendError, match="drag needs"):
        backend.act(Action("drag", x=1, y=2))


def test_press_key_supports_page_keys(monkeypatch):
    calls = []
    monkeypatch.setattr(pixel.shutil, "which", lambda name: "/usr/bin/ydotool")
    monkeypatch.setattr(
        pixel, "subprocess_run",
        lambda argv, **kwargs: calls.append(argv) or _ok(),
    )
    press_key("PageDown")
    assert "109:1" in calls[0]
    press_key("PageUp")
    assert "104:1" in calls[1]


def test_type_text_and_press_key(monkeypatch):
    calls = []
    monkeypatch.setattr(pixel.shutil, "which", lambda name: None)
    with pytest.raises(ToolError, match="ydotool"):
        type_text("hello")

    monkeypatch.setattr(pixel.shutil, "which", lambda name: "/usr/bin/ydotool")
    monkeypatch.setattr(
        pixel, "subprocess_run",
        lambda argv, **kwargs: calls.append(argv) or _ok(),
    )
    type_text("hello")
    assert calls[0][:2] == ["ydotool", "type"]
    press_key("ctrl+c")
    assert calls[1][:2] == ["ydotool", "key"]
    with pytest.raises(BackendError, match="unknown key"):
        press_key("bogus")
    monkeypatch.setattr(
        pixel, "subprocess_run",
        lambda argv, **kwargs: _ok(returncode=1, stderr="failed"),
    )
    with pytest.raises(BackendError, match="ydotool type failed"):
        type_text("x")
    with pytest.raises(BackendError, match="ydotool key failed"):
        press_key("return")


def test_pixel_probe_and_window_rect(tmp_path, monkeypatch):
    monkeypatch.setattr(pixel.shutil, "which", lambda name: None)
    assert PixelBackend("konsole").probe().ok is False

    monkeypatch.setattr(pixel.shutil, "which", lambda name: "/usr/bin/" + name)
    assert PixelBackend("konsole").probe().ok is True

    backend = PixelBackend("konsole", capture_dir=tmp_path, app_name="app")
    monkeypatch.setattr(
        pixel.atspi, "find_window", lambda name: ("window", 1, 2, 30, 40)
    )
    assert backend._window_rect() == (1, 2, 30, 40)
    monkeypatch.setattr(pixel.atspi, "find_window", lambda name: None)
    assert backend._window_rect() is None


def test_pixel_act_focus_and_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(pixel.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(pixel, "type_text", lambda text: None)
    monkeypatch.setattr(pixel, "press_key", lambda keys: None)
    monkeypatch.setattr(
        pixel, "capture_active", lambda path: Path(path).write_bytes(b"x")
    )
    backend = PixelBackend("konsole", capture_dir=tmp_path)
    focus_calls = []
    backend.focus = lambda: focus_calls.append(1)
    backend.act(Action("focus"))
    backend.act(Action("type", value="abc"))
    backend.act(Action("key", value="Return"))
    backend.act(Action("wait", timeout_s=0.01))
    assert len(focus_calls) >= 4
    backend.close()


def test_pixel_act_wraps_tool_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(
        pixel, "capture_active", lambda path: Path(path).write_bytes(b"x")
    )
    backend = PixelBackend("konsole", capture_dir=tmp_path)
    backend.focus = lambda: None
    monkeypatch.setattr(pixel, "type_text", lambda text: (_ for _ in ()).throw(ToolError("no ydotool")))
    with pytest.raises(BackendError, match="no ydotool"):
        backend.act(Action("type", value="x"))
    monkeypatch.setattr(pixel, "press_key", lambda keys: (_ for _ in ()).throw(ToolError("no ydotool")))
    with pytest.raises(BackendError, match="no ydotool"):
        backend.act(Action("key", value="Return"))


def test_pixel_click_checks_pointer_and_stale_window(tmp_path, monkeypatch):
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(
        pixel, "capture_active", lambda path: Path(path).write_bytes(b"x")
    )
    monkeypatch.setattr(pixel, "type_text", lambda text: None)
    monkeypatch.setattr(pixel, "press_key", lambda keys: None)
    backend = PixelBackend("konsole", capture_dir=tmp_path)
    backend.focus = lambda: None
    backend.rect = (0, 0, 10, 10)
    backend._window_rect = lambda: (0, 0, 10, 10)

    with pytest.raises(BackendError, match="needs x and y"):
        backend.act(Action("click"))

    clicks = []
    monkeypatch.setattr(pixel.control, "goto", lambda x, y: ((1, 2), True))
    monkeypatch.setattr(pixel.control, "click", lambda: clicks.append(1))
    result = backend.act(Action("click", x=5, y=5))
    assert result.ok is True
    assert clicks == [1]

    backend.rect = (0, 0, 10, 10)
    backend._window_rect = lambda: (5, 0, 10, 10)
    with pytest.raises(BackendError, match="window moved"):
        backend.act(Action("click", x=5, y=5))

    backend.rect = (0, 0, 10, 10)
    backend._window_rect = lambda: (0, 0, 10, 10)
    monkeypatch.setattr(pixel.control, "goto", lambda x, y: ((0, 0), False))
    with pytest.raises(BackendError, match="pointer did not reach"):
        backend.act(Action("click", x=5, y=5))

    with pytest.raises(BackendError, match="pixel cannot do"):
        backend.act(Action("scroll"))


def test_pixel_requires_ydotoold(tmp_path, monkeypatch):
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: False)
    backend = PixelBackend("konsole", capture_dir=tmp_path)
    with pytest.raises(BackendError, match="ydotoold is not active"):
        backend.act(Action("click", x=1, y=2))
