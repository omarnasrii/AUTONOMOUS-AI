from PIL import Image

from autonomous_ia import control


def _fake_pointer(tmp_path, monkeypatch, hotspot=(10, 20), size=3):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    monkeypatch.setattr(control, "_A", str(a))
    monkeypatch.setattr(control, "_B", str(b))

    def fake_snap(path, pointer):
        img = Image.new("RGB", (50, 50), "black")
        if pointer:
            x, y = hotspot
            for dx in range(size):
                for dy in range(size):
                    img.putpixel((x + dx, y + dy), (255, 255, 255))
        img.save(path)

    monkeypatch.setattr(control, "_snap", fake_snap)


def test_cursor_pos_finds_hotspot(tmp_path, monkeypatch):
    _fake_pointer(tmp_path, monkeypatch)
    assert control.cursor_pos() == (10, 20)


def test_cursor_pos_returns_none_when_pointer_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "_A", str(tmp_path / "a.png"))
    monkeypatch.setattr(control, "_B", str(tmp_path / "b.png"))

    def fake_snap(path, pointer):
        Image.new("RGB", (50, 50), "black").save(path)

    monkeypatch.setattr(control, "_snap", fake_snap)
    assert control.cursor_pos() is None


def test_move_and_click_build_ydotool_commands(monkeypatch):
    calls = []
    monkeypatch.setattr(control.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    control.move(10, -4)
    control.click()
    assert calls[0] == ["ydotool", "mousemove", "-x", "10", "-y", "-4"]
    assert calls[1] == ["ydotool", "click", "0xC0"]


def test_move_skips_zero_delta(monkeypatch):
    calls = []
    monkeypatch.setattr(control.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    control.move(0, 0)
    assert calls == []


def test_goto_converges_on_target(monkeypatch):
    pos = [0, 0]

    def fake_move(dx, dy):
        # Clamp at the screen edge, like a real pointer.
        pos[0] = max(0, pos[0] + dx)
        pos[1] = max(0, pos[1] + dy)

    monkeypatch.setattr(control, "move", fake_move)
    monkeypatch.setattr(control, "cursor_pos", lambda: tuple(pos))
    monkeypatch.setattr(control.time, "sleep", lambda *_: None)

    assert control.goto(50, 30) == (50, 30)


def test_main_requires_two_args(monkeypatch):
    try:
        control.main(["10"])
    except SystemExit as exc:
        assert "usage" in str(exc)
    else:
        raise AssertionError("expected SystemExit")
