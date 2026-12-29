import json

import pytest


def _sig(value, shape=(9, 16)):
    np = pytest.importorskip("numpy")
    return np.full(shape, value, dtype=np.int16)


def test_shot_maps_local_point_to_screen_with_offset_and_scale():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.capture import Shot

    shot = Shot("s1", b"", 100.0, 50.0, 400, 300, 2.0, _sig(0))
    assert shot.to_screen(20, 40) == (110.0, 70.0)
    assert shot.to_screen(0, 0) == (100.0, 50.0)


def test_shot_rejects_points_outside_the_image():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.capture import Shot

    shot = Shot("s1", b"", 0.0, 0.0, 100, 100, 1.0, _sig(0))
    with pytest.raises(ValueError, match="outside screenshot"):
        shot.to_screen(100, 10)
    with pytest.raises(ValueError, match="outside screenshot"):
        shot.to_screen(-1, 10)


def test_changed_fraction_handles_equal_small_and_shape_changes():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.capture import changed_fraction

    base = _sig(100, shape=(90, 160))
    assert changed_fraction(base, base) == 0.0
    same = base.copy()
    same[0, 0] = 250
    assert changed_fraction(base, same) < 0.002
    assert changed_fraction(base, _sig(250, shape=(90, 160))) == 1.0
    assert changed_fraction(base, _sig(100, shape=(4, 4))) == 1.0


def test_has_significant_change_detects_a_small_block_but_not_a_thin_line():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.capture import has_significant_change

    base = _sig(100, shape=(180, 320))
    block = base.copy()
    block[40:43, 40:43] = 220
    assert has_significant_change(base, block) is True
    line = base.copy()
    line[30:80, 50] = 220
    assert has_significant_change(base, line) is False


def test_store_returns_shots_by_id_and_evicts_oldest():
    pytest.importorskip("numpy")
    from PIL import Image

    from desktop_mcp.capture import ScreenshotStore

    store = ScreenshotStore(max_items=2)
    img = Image.new("RGB", (8, 8), (10, 20, 30))
    first = store._store_image(img)
    second = store._store_image(img, offset_x=5, offset_y=7)
    assert store.get(first.id).id == first.id
    assert store.latest().id == second.id
    store._store_image(img)
    with pytest.raises(ValueError, match="Unknown screenshot_id"):
        store.get(first.id)


def test_loop_detector_raises_after_three_no_effect_actions():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.safety import LoopDetector, LoopError

    detector = LoopDetector(limit=3)
    base = _sig(50)
    detector.record(("click", 1), base, base)
    detector.record(("click", 1), base, base)
    with pytest.raises(LoopError, match="no visible effect 3 times"):
        detector.record(("click", 1), base, base)


def test_loop_detector_resets_on_a_change_or_a_different_action():
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.safety import LoopDetector, LoopError

    detector = LoopDetector(limit=3)
    base = _sig(50)
    other = _sig(200)
    detector.record(("click", 1), base, base)
    detector.record(("click", 1), base, other)
    detector.record(("click", 1), base, base)
    detector.record(("click", 2), base, base)
    detector.record(("click", 2), base, base)
    with pytest.raises(LoopError):
        detector.record(("click", 2), base, base)


def test_stop_file_stops_the_run(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.safety import StopError, check_stop

    path = tmp_path / "stop"
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(path))
    check_stop()
    path.write_text("user asked", encoding="utf-8")
    with pytest.raises(StopError, match="user asked"):
        check_stop()


def test_desktop_lock_rejects_a_second_holder(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.safety import LockError, desktop_lock

    monkeypatch.setenv("DESKTOP_MCP_LOCK_FILE", str(tmp_path / "desktop.lock"))
    with desktop_lock(), pytest.raises(LockError), desktop_lock():
        pass


def test_call_log_appends_json(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from desktop_mcp.safety import log_call

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    log_call("click", {"x": 1}, 12.34, True)
    log_call("type", {"text": "é"}, 5.0, False, "boom")
    log_file = tmp_path / "desktop-mcp" / "calls.jsonl"
    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["tool"] == "click"
    assert first["ok"] is True
    assert first["duration_ms"] == 12.3
    second = json.loads(lines[1])
    assert second["error"] == "boom"
    assert "é" in lines[1]


def test_portal_key_tables():
    pytest.importorskip("dbus")
    pytest.importorskip("gi")
    from desktop_mcp.portal import EVDEV_KEYCODES, char_to_keysym, key_name_to_keysym

    assert char_to_keysym("\n") == 0xFF0D
    assert char_to_keysym("é") == 0xE9
    assert char_to_keysym("€") == 0x010020AC
    assert key_name_to_keysym("ctrl") == 0xFFE3
    assert key_name_to_keysym("A") == 0x41
    assert EVDEV_KEYCODES["return"] == 28
    assert EVDEV_KEYCODES["shift"] == 42
    with pytest.raises(ValueError):
        key_name_to_keysym("not-a-real-key")


def test_windows_helpers_reject_bad_input():
    pytest.importorskip("dbus")
    pytest.importorskip("gi")
    from desktop_mcp import windows

    info = windows.WindowInfo("{1}", "Title", "org.example", 1, 2, 3, 4, True, False)
    assert info.to_dict()["class"] == "org.example"
    with pytest.raises(windows.WindowError):
        windows.find_window("  ")
    with pytest.raises(windows.WindowError):
        windows.launch_app("   ")


def test_launch_app_does_not_return_an_existing_window(monkeypatch):
    pytest.importorskip("dbus")
    pytest.importorskip("gi")
    from desktop_mcp import windows

    existing = windows.WindowInfo(
        "{old}", "dmcp_note.txt — KWrite", "org.kde.kwrite", 0, 0, 800, 600, False, False
    )
    monkeypatch.setattr(windows, "list_windows", lambda: [existing])
    monkeypatch.setattr(windows.subprocess, "Popen", lambda *a, **k: None)
    monkeypatch.setattr(windows, "focus_window", lambda wid: existing)
    with pytest.raises(windows.WindowError, match="no new window matched"):
        windows.launch_app("kwrite", wait_pattern="dmcp_note", timeout_s=0.2)


def test_server_reports_stop_and_unknown_tool(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    pytest.importorskip("dbus")
    pytest.importorskip("gi")
    from desktop_mcp.server import DesktopApp

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    stop = tmp_path / "halt"
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(stop))
    app = DesktopApp()
    stop.write_text("halt now", encoding="utf-8")
    content, is_error = app.call_tool("screenshot", {})
    assert is_error is True
    assert "Stopped: halt now" in content[0]["text"]
    content, is_error = app.call_tool("nope", {})
    assert is_error is True
    assert "Unknown tool" in content[0]["text"]
