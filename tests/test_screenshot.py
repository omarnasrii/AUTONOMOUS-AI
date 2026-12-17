from pathlib import Path

import pytest

from autonomous_ia import screenshot

MINIMAL_PNG = bytes.fromhex(
    "89504e470d0a1a0a"
    "0000000d49484452"
    "00000001000000010806000000"
    "1f15c489"
    "0000000d49444154"
    "789c6360606060000000050001a5f64540"
    "0000000049454e44ae426082"
)


def test_shot_full_uses_spectacle(tmp_path, monkeypatch):
    calls = []
    def mock_run(cmd, **kw):
        calls.append(cmd)
        for arg in cmd:
            if arg.endswith('.png'):
                Path(arg).write_bytes(MINIMAL_PNG)
    monkeypatch.setattr(screenshot, "run", mock_run)
    out = screenshot.shot("fig1", "full", out_dir=tmp_path, validate=False, max_retries=1, cdp_port=None, force=False)
    assert out == tmp_path / "fig1.png"
    assert calls[0][0] == "spectacle"
    assert str(out) in calls[0]


def test_shot_interactive_uses_flameshot(tmp_path, monkeypatch):
    calls = []
    def mock_run(cmd, **kw):
        calls.append(cmd)
        for arg in cmd:
            if arg.endswith('.png'):
                Path(arg).write_bytes(MINIMAL_PNG)
    monkeypatch.setattr(screenshot, "run", mock_run)
    screenshot.shot("fig2", "interactive", out_dir=tmp_path, validate=False, max_retries=1, cdp_port=None, force=False)
    assert calls[0][:2] == ["flameshot", "gui"]


def test_shot_defaults_to_timestamp_name(tmp_path, monkeypatch):
    def mock_run(cmd, **kw):
        for arg in cmd:
            if arg.endswith('.png'):
                Path(arg).write_bytes(MINIMAL_PNG)
    monkeypatch.setattr(screenshot, "run", mock_run)
    out = screenshot.shot(None, "full", out_dir=tmp_path, validate=False, max_retries=1, cdp_port=None, force=False)
    assert out.parent == tmp_path
    assert out.name.startswith("fig-") and out.suffix == ".png"


def test_shot_auto_dispatches_to_window_crop(tmp_path, monkeypatch):
    seen = {}
    def mock_find_window_and_crop(app, out, caption=None):
        seen.update(app=app, out=out)
        Path(out).write_bytes(MINIMAL_PNG)
    monkeypatch.setattr(
        screenshot, "find_window_and_crop",
        mock_find_window_and_crop,
    )
    screenshot.shot(None, "auto", app_name="konsole", out_dir=tmp_path, validate=False, max_retries=1, cdp_port=None, force=False)
    assert seen["app"] == "konsole"
    assert seen["out"].endswith(".png")


def test_main_parses_auto_and_positional(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        screenshot, "shot",
        lambda name, mode, app_name, out_dir, validate, max_retries, cdp_port, force, strict, caption, visual=None: seen.update(
            name=name, mode=mode, app_name=app_name, out_dir=out_dir),
    )
    screenshot.main(["--auto", "konsole", "fig9", "--dir", str(tmp_path)])
    assert seen == {"name": "fig9", "mode": "auto",
                    "app_name": "konsole", "out_dir": str(tmp_path)}


def test_main_defaults_to_interactive(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        screenshot, "shot",
        lambda name, mode, app_name, out_dir, validate, max_retries, cdp_port, force, strict, caption, visual=None: seen.update(mode=mode),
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
        lambda name, mode, app_name, out_dir, validate, max_retries, cdp_port, force, strict, caption, visual=None: seen.update(out_dir=out_dir),
    )
    screenshot.main([])
    assert seen["out_dir"] == "shots"


def test_find_window_without_backends(monkeypatch):
    monkeypatch.setattr(screenshot, "DOGTAIL", False)
    monkeypatch.setattr(screenshot, "PYATSPI", False)
    assert screenshot.find_window("anything") is None


def test_find_window_and_crop_reports_missing_window(tmp_path, monkeypatch):
    monkeypatch.setattr(screenshot, "find_window", lambda app, caption=None: None)
    try:
        screenshot.find_window_and_crop("ghost", str(tmp_path / "x.png"))
    except RuntimeError as exc:
        assert "Window not found" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def _write_png(cmd, **kw):
    for arg in cmd:
        if arg.endswith(".png"):
            Path(arg).write_bytes(MINIMAL_PNG)


def _verdict(status, reasons=()):
    from autonomous_ia.evidence import Check, Verdict

    checks = [Check("not_blank", status == "pass", reason=reasons[0] if reasons else None)]
    return Verdict(status, checks, list(reasons))


def test_shot_raises_when_validation_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(
        screenshot.verifier, "verify",
        lambda *args, **kwargs: _verdict("fail", ["error phrase found: Erreur"]),
    )
    monkeypatch.setattr(screenshot.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match="failed validation"):
        screenshot.shot(
            "bad", "full", out_dir=tmp_path,
            validate=True, max_retries=2, cdp_port=None, force=True,
        )


def test_best_effort_keeps_the_image_and_marks_it_failed(tmp_path, monkeypatch):
    from autonomous_ia.evidence import read_evidence

    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(
        screenshot.verifier, "verify",
        lambda *args, **kwargs: _verdict("fail", ["blank"]),
    )
    monkeypatch.setattr(screenshot.time, "sleep", lambda seconds: None)
    out = screenshot.shot(
        "soft", "full", out_dir=tmp_path,
        validate=True, max_retries=2, cdp_port=None, force=True, strict=False,
    )
    assert out == tmp_path / "soft.png"
    records = read_evidence(tmp_path / "soft.evidence.json")
    assert records[0].verdict == "fail"


def test_shot_writes_evidence_on_success(tmp_path, monkeypatch):
    from autonomous_ia.evidence import read_evidence

    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(
        screenshot.verifier, "verify",
        lambda *args, **kwargs: _verdict("pass"),
    )
    out = screenshot.shot(
        "ok", "full", out_dir=tmp_path,
        validate=True, max_retries=1, cdp_port=None, force=True,
    )
    record = read_evidence(out.with_suffix(".evidence.json"))[0]
    assert record.figure == "ok"
    assert record.source == "live"
    assert record.verdict == "pass"
    assert record.sha256


def test_evidence_hash_survives_build_recompress(tmp_path):
    import shutil

    if not (shutil.which("magick") or shutil.which("mogrify")):
        pytest.skip("ImageMagick is missing")
    from PIL import Image

    from autonomous_ia import build_report, screenshot
    from autonomous_ia.evidence import Verdict, read_evidence
    from autonomous_ia.verifier import sha256

    figures = tmp_path / "figures"
    figures.mkdir()
    image = figures / "a.png"
    Image.new("RGB", (200, 120), (240, 240, 240)).save(image)
    screenshot.write_evidence(image, "app", Verdict("pass", []))
    record = read_evidence(image.with_suffix(".evidence.json"))[0]
    first = sha256(image)
    assert record.sha256 == first
    build_report.recompress(figures)
    assert sha256(image) == first


def test_shot_raises_when_cdp_validation_cannot_run(tmp_path, monkeypatch):
    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(screenshot.verifier, "verify", lambda *args, **kwargs: _verdict("pass"))

    async def no_validation(*args, **kwargs):
        return False

    monkeypatch.setattr(screenshot, "validate_and_fix_cdp", no_validation)
    with pytest.raises(RuntimeError, match="failed validation"):
        screenshot.shot(
            "cdp", "full", out_dir=tmp_path,
            validate=True, max_retries=2, cdp_port=9222, force=True,
        )


def test_check_screenshot_ocr_reads_french_errors(monkeypatch):
    monkeypatch.setattr(
        screenshot.verifier, "ocr_text",
        lambda *args, **kwargs: "Erreur : acces refuse",
    )
    errors = screenshot.check_screenshot_ocr("shot.png")
    assert any("Erreur" in error["match"] for error in errors)


def test_create_fixer_is_synchronous_and_uses_its_page(monkeypatch):
    import asyncio

    from autonomous_ia import app_fixers
    from autonomous_ia.app_fixers import AppFixer, FixStrategy, create_fixer

    fixer = create_fixer()
    assert isinstance(fixer, AppFixer)
    assert fixer.page is None

    seen = []

    async def strategy(page, errors):
        seen.append(page)

    async def no_sleep(seconds):
        return None

    monkeypatch.setattr(app_fixers.asyncio, "sleep", no_sleep)
    fixer.register(FixStrategy(name="probe", patterns=["Erreur"], func=strategy, priority=1))
    page = object()
    fixer.page = page
    applied = asyncio.run(fixer.fix([{"text": "Erreur"}]))
    assert applied == ["probe"]
    assert seen == [page]


def test_shot_passes_mask_regions_to_visual_regression(tmp_path, monkeypatch):
    seen = {}

    def fake_verify(path, assertions, **kwargs):
        seen["assertions"] = assertions
        return _verdict("pass")

    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(screenshot.verifier, "verify", fake_verify)
    screenshot.shot(
        "masked", "full", out_dir=tmp_path, validate=True, max_retries=1,
        cdp_port=None, force=True,
        visual=screenshot.VisualChecks(
            baseline="base", mask_regions=[(1, 2, 3, 4)]
        ),
    )
    value = seen["assertions"][1]["value"]
    assert value["mask_regions"] == [[1, 2, 3, 4]]


def test_shot_passes_roi_text_to_the_ocr_check(tmp_path, monkeypatch):
    seen = {}

    def fake_verify(path, assertions, **kwargs):
        seen["assertions"] = assertions
        return _verdict("pass")

    monkeypatch.setattr(screenshot, "run", _write_png)
    monkeypatch.setattr(screenshot.verifier, "verify", fake_verify)
    screenshot.shot(
        "roi", "full", out_dir=tmp_path, validate=True, max_retries=1,
        force=True,
        visual=screenshot.VisualChecks(
            roi=(1, 2, 30, 40), expected_text="RESULTAT OK"
        ),
    )
    assert seen["assertions"][1]["value"] == {
        "roi": [1, 2, 30, 40], "expected": "RESULTAT OK"
    }


def test_shot_captures_until_two_frames_match(tmp_path, monkeypatch):
    writes = []

    def counting_run(cmd, **kw):
        for arg in cmd:
            if arg.endswith(".png"):
                writes.append(arg)
                Path(arg).write_bytes(MINIMAL_PNG)

    monkeypatch.setattr(screenshot, "run", counting_run)
    monkeypatch.setattr(
        screenshot.verifier, "verify", lambda *a, **k: _verdict("pass")
    )
    screenshot.shot(
        "stable", "full", out_dir=tmp_path, validate=True, max_retries=1,
        cdp_port=None, force=True,
    )
    assert len(writes) == 2
