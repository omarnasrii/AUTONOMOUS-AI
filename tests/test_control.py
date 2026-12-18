from PIL import Image

from autonomous_ia import control


def _fake_pointer(tmp_path, monkeypatch, hotspot=(10, 20), size=3,
                  color=(255, 255, 255)):
    def fake_snap(path, pointer):
        img = Image.new("RGB", (50, 50), "black")
        if pointer:
            x, y = hotspot
            for dx in range(size):
                for dy in range(size):
                    img.putpixel((x + dx, y + dy), color)
        img.save(path)

    monkeypatch.setattr(control, "_snap", fake_snap)


def test_cursor_pos_finds_hotspot(tmp_path, monkeypatch):
    _fake_pointer(tmp_path, monkeypatch)
    assert control.cursor_pos() == (10, 20)


def test_cursor_pos_returns_none_when_pointer_hidden(tmp_path, monkeypatch):
    def fake_snap(path, pointer):
        Image.new("RGB", (50, 50), "black").save(path)

    monkeypatch.setattr(control, "_snap", fake_snap)
    assert control.cursor_pos() is None


def test_cursor_pos_threshold_boundary(tmp_path, monkeypatch):
    _fake_pointer(tmp_path, monkeypatch, color=(20, 20, 20))
    assert control.cursor_pos() is None
    _fake_pointer(tmp_path, monkeypatch, color=(21, 21, 21))
    assert control.cursor_pos() == (10, 20)


def test_cursor_pos_ignores_small_change(tmp_path, monkeypatch):
    _fake_pointer(tmp_path, monkeypatch, size=2)
    assert control.cursor_pos() is None


def test_move_and_click_build_ydotool_commands(monkeypatch):
    calls = []
    monkeypatch.setattr(control, "run", lambda cmd, **kw: calls.append(cmd))
    control.move(10, -4)
    control.click()
    assert calls[0] == ["ydotool", "mousemove", "-x", "10", "-y", "-4"]
    assert calls[1] == ["ydotool", "click", "0xC0"]


def test_move_skips_zero_delta(monkeypatch):
    calls = []
    monkeypatch.setattr(control, "run", lambda cmd, **kw: calls.append(cmd))
    control.move(0, 0)
    assert calls == []


def test_goto_converges_on_target(monkeypatch):
    pos = [0, 0]

    def fake_move(dx, dy):
        pos[0] = max(0, pos[0] + dx)
        pos[1] = max(0, pos[1] + dy)

    monkeypatch.setattr(control, "move", fake_move)
    monkeypatch.setattr(control, "cursor_pos", lambda: tuple(pos))
    monkeypatch.setattr(control.time, "sleep", lambda *_: None)

    result, ok = control.goto(50, 30)
    assert ok is True
    assert result == (50, 30)


def test_drag_presses_moves_and_releases(monkeypatch):
    calls = []
    monkeypatch.setattr(control, "goto", lambda x, y: calls.append(("goto", x, y)))
    monkeypatch.setattr(control, "move", lambda dx, dy: calls.append(("move", dx, dy)))
    monkeypatch.setattr(control, "run", lambda cmd, **kw: calls.append(tuple(cmd)))
    monkeypatch.setattr(control.time, "sleep", lambda *_: None)
    control.drag(10, 20, 50, 60)
    assert calls[0] == ("goto", 10, 20)
    assert calls[1] == ("ydotool", "click", "0x40")
    assert calls[2] == ("move", 40, 40)
    assert calls[3] == ("ydotool", "click", "0x80")


def test_main_requires_two_args(monkeypatch):
    try:
        control.main(["10"])
    except SystemExit as exc:
        assert "usage" in str(exc)
    else:
        raise AssertionError("expected SystemExit")


def test_check_ydotoold_warns_when_inactive(monkeypatch, capsys):
    from types import SimpleNamespace

    monkeypatch.setattr(control, "subprocess_run",
                        lambda *a, **k: SimpleNamespace(returncode=1))
    control.check_ydotoold()
    assert "not active" in capsys.readouterr().err


def test_check_ydotoold_silent_when_active(monkeypatch, capsys):
    from types import SimpleNamespace

    monkeypatch.setattr(control, "subprocess_run",
                        lambda *a, **k: SimpleNamespace(returncode=0))
    control.check_ydotoold()
    assert capsys.readouterr().err == ""


def test_goto_parks_at_the_origin_before_the_target(monkeypatch):
    calls = []
    monkeypatch.setattr(control, "move", lambda dx, dy: calls.append((dx, dy)))
    monkeypatch.setattr(control, "cursor_pos", lambda: None)

    pos, ok = control.goto(50, 30)
    assert calls[:2] == [(-10000, -10000), (-10000, -10000)]
    assert calls[-1] == (50, 30)
    assert (pos, ok) == ((50, 30), True)


def test_goto_uses_wdotool_when_available(monkeypatch):
    calls = []
    monkeypatch.setattr(
        control.shutil, "which",
        lambda name: "/usr/bin/wdotool" if name == "wdotool" else None,
    )
    monkeypatch.setattr(control, "run", lambda cmd, **kw: calls.append(cmd))
    result, ok = control.goto(50, 30)
    assert ok is True
    assert result == (50, 30)
    assert calls[0] == ["wdotool", "mousemove", "50", "30"]
