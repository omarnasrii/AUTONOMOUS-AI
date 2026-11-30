from autonomous_ia import screenshot


def test_shot_full_uses_spectacle(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(screenshot.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    out = screenshot.shot("fig1", "full", out_dir=tmp_path)
    assert out == tmp_path / "fig1.png"
    assert calls[0][0] == "spectacle"
    assert str(out) in calls[0]


def test_shot_interactive_uses_flameshot(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(screenshot.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    screenshot.shot("fig2", "interactive", out_dir=tmp_path)
    assert calls[0][:2] == ["flameshot", "gui"]


def test_shot_defaults_to_timestamp_name(tmp_path, monkeypatch):
    monkeypatch.setattr(screenshot.subprocess, "run", lambda cmd, **kw: None)
    out = screenshot.shot(None, "full", out_dir=tmp_path)
    assert out.parent == tmp_path
    assert out.name.startswith("fig-") and out.suffix == ".png"


def test_shot_auto_dispatches_to_window_crop(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        screenshot, "find_window_and_crop",
        lambda app, out: seen.update(app=app, out=out),
    )
    screenshot.shot(None, "auto", app_name="konsole", out_dir=tmp_path)
    assert seen["app"] == "konsole"
    assert seen["out"].endswith(".png")


def test_main_parses_auto_and_positional(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        screenshot, "shot",
        lambda name, mode, app_name, out_dir: seen.update(
            name=name, mode=mode, app_name=app_name, out_dir=out_dir),
    )
    screenshot.main(["--auto", "konsole", "fig9", "--dir", str(tmp_path)])
    assert seen == {"name": "fig9", "mode": "auto",
                    "app_name": "konsole", "out_dir": str(tmp_path)}


def test_main_defaults_to_interactive(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        screenshot, "shot",
        lambda name, mode, app_name, out_dir: seen.update(mode=mode),
    )
    screenshot.main([])
    assert seen["mode"] == "interactive"


def test_main_uses_config_figures_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg = tmp_path / "autonomous-ia" / "config.yaml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("figures_dir: shots\n", encoding="utf-8")

    seen = {}
    monkeypatch.setattr(
        screenshot, "shot",
        lambda name, mode, app_name, out_dir: seen.update(out_dir=out_dir),
    )
    screenshot.main([])
    assert seen["out_dir"] == "shots"


def test_find_window_without_backends(monkeypatch):
    monkeypatch.setattr(screenshot, "DOGTAIL", False)
    monkeypatch.setattr(screenshot, "PYATSPI", False)
    assert screenshot.find_window("anything") is None


def test_find_window_and_crop_reports_missing_window(tmp_path, monkeypatch):
    monkeypatch.setattr(screenshot, "find_window", lambda app: None)
    try:
        screenshot.find_window_and_crop("ghost", str(tmp_path / "x.png"))
    except RuntimeError as exc:
        assert "Window not found" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")
