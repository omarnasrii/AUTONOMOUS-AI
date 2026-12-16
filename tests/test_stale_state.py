from pathlib import Path

import pytest

from autonomous_ia.backends import pixel
from autonomous_ia.backends.base import Action


def test_rect_changed_detects_movement():
    assert pixel.rect_changed((0, 0, 800, 600), (10, 0, 800, 600)) is True
    assert pixel.rect_changed((0, 0, 800, 600), (2, 1, 800, 600)) is False


def _patch_pixel(monkeypatch, rects, calls):
    rect_values = iter(rects)

    def fake_find(name):
        return (None, *next(rect_values))

    monkeypatch.setattr(pixel.atspi, "find_window", fake_find)
    monkeypatch.setattr(pixel, "focus_window", lambda *a, **k: True)
    monkeypatch.setattr(pixel, "_ydotool_active", lambda: True)
    monkeypatch.setattr(pixel, "capture_active",
                        lambda path: Path(path).write_bytes(b"x"))

    def goto(x, y):
        calls.append(("goto", x, y))
        return (x, y), True

    monkeypatch.setattr(pixel.control, "goto", goto)
    monkeypatch.setattr(pixel.control, "click", lambda: calls.append("click"))


def test_pixel_click_refuses_after_the_window_moved(monkeypatch, tmp_path):
    calls = []
    _patch_pixel(monkeypatch, [(140, 100, 800, 600)], calls)
    backend = pixel.PixelBackend("cls", capture_dir=tmp_path, app_name="App")
    backend.rect = (100, 100, 800, 600)
    with pytest.raises(pixel.BackendError, match="moved"):
        backend.act(Action("click", x=10, y=20))
    assert calls == []


def test_pixel_click_runs_when_the_window_did_not_move(monkeypatch, tmp_path):
    calls = []
    rect = (100, 100, 800, 600)
    _patch_pixel(monkeypatch, [rect, rect], calls)
    backend = pixel.PixelBackend("cls", capture_dir=tmp_path, app_name="App")
    backend.rect = rect
    result = backend.act(Action("click", x=10, y=20))
    assert result.ok is True
    assert calls == [("goto", 10, 20), "click"]
