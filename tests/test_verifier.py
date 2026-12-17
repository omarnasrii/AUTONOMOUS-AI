"""Deterministic verification, with a small labeled fixture set.

Images are generated in code, so the repository stays small.
"""
import shutil
from pathlib import Path
from typing import ClassVar

import pytest
from PIL import Image, ImageDraw, ImageFont

from autonomous_ia import verifier
from autonomous_ia.patterns import COMPILED_PATTERNS

GOOD = 15
BAD = 15
HAS_OCR = verifier.ocr_problem() is None
FONT_CANDIDATES = (
    "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    "/usr/share/fonts/google-noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
FONT_PATH = next((path for path in FONT_CANDIDATES if Path(path).is_file()), None)
HAS_FONT = FONT_PATH is not None


def _font(size: int):
    if FONT_PATH is None:
        return ImageFont.load_default()
    return ImageFont.truetype(FONT_PATH, size)


def _good_image(path: Path, number: int):
    """A plausible screenshot: light background, dark bar, readable text."""
    image = Image.new("RGB", (640, 400), (244, 244, 244))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 640, 60), fill=(40, 60, 90))
    draw.text((20, 15), f"Configuration {number}", fill=(255, 255, 255), font=_font(24))
    draw.text((20, 90), "RESULTAT OK", fill=(20, 20, 20), font=_font(30))
    draw.rectangle((20, 150, 620, 380), outline=(120, 120, 120), width=2)
    image.save(path)


def _error_image(path: Path, text: str):
    image = Image.new("RGB", (640, 400), (250, 250, 250))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 640, 60), fill=(90, 30, 30))
    draw.text((20, 15), "Cisco Packet Tracer", fill=(255, 255, 255), font=_font(22))
    draw.text((40, 180), text, fill=(180, 0, 0), font=_font(34))
    image.save(path)


def _bad_image(path: Path, number: int):
    """Each bad image breaks one rule. None may pass."""
    image = Image.new("RGB", (640, 400), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    if number == 1:
        pass  # blank white
    elif number == 2:
        image = Image.new("RGB", (640, 400), (128, 128, 128))  # solid gray
    elif number == 3:
        image = Image.new("RGB", (10, 10), (0, 0, 0))  # tiny
    elif number == 4:
        image = Image.new("RGB", (100, 400), (0, 0, 0))  # too narrow
    elif number == 5:
        image = Image.new("RGB", (640, 80), (255, 255, 255))  # cropped, too short
    elif number == 6:
        image = Image.new("RGB", (640, 400), (235, 235, 235))
        draw.point((320, 200), fill=(240, 240, 240))  # nearly blank
    elif number == 7:
        image = Image.new("RGB", (640, 400), (245, 245, 245))
        draw.rectangle((0, 0, 640, 30), fill=(200, 200, 200))  # low contrast
    elif number == 8:
        image = Image.new("RGB", (640, 400), (250, 250, 250))
        draw.text((20, 20), "Chargement...", fill=(150, 150, 150), font=_font(28))
    elif number == 9:
        image = Image.new("RGB", (640, 400), (30, 30, 30))  # black screen
    else:
        _error_image(path, ["Erreur: acces refuse", "Echec de la connexion",
                            "Impossible de joindre le serveur",
                            "Error: connection refused",
                            "Failed: timeout", "Exception: null"][number - 10])
        return
    image.save(path)


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    root = tmp_path_factory.mktemp("validation")
    good, bad = [], []
    for number in range(1, GOOD + 1):
        path = root / f"good-{number:02d}.png"
        _good_image(path, number)
        good.append(path)
    for number in range(1, BAD + 1):
        path = root / f"bad-{number:02d}.png"
        _bad_image(path, number)
        bad.append(path)
    error_text = list(bad[9:])
    # Two files that are not images at all.
    empty = root / "bad-empty.png"
    empty.write_bytes(b"")
    broken = root / "bad-broken.png"
    broken.write_bytes(b"not a png at all")
    bad.extend([empty, broken])
    return good, bad, error_text


def test_good_images_pass(fixtures):
    good, _, _ = fixtures
    for path in good:
        verdict = verifier.verify(path)
        assert verdict.passed, (path.name, verdict.reasons)


def test_structurally_bad_images_are_rejected(fixtures):
    _, bad, error_text = fixtures
    structural = [path for path in bad if path not in error_text]
    accepted = [path.name for path in structural if verifier.verify(path).passed]
    assert accepted == []


@pytest.mark.skipif(not (HAS_OCR and HAS_FONT), reason="OCR or a TrueType font is missing")
def test_bad_images_have_zero_false_accepts(fixtures):
    """The full check set, including OCR, must accept no bad image."""
    _, bad, _ = fixtures
    accepted = [path.name for path in bad if verifier.verify(path, [{"kind": "no_error_phrase"}]).passed]
    assert accepted == []


def test_blank_image_fails_with_a_reason(tmp_path):
    path = tmp_path / "blank.png"
    Image.new("RGB", (640, 400), (255, 255, 255)).save(path)
    verdict = verifier.verify(path)
    assert verdict.status == "fail"
    assert any("blank" in reason for reason in verdict.reasons)


def test_small_image_fails_size_check(tmp_path):
    path = tmp_path / "small.png"
    Image.new("RGB", (120, 80), (10, 10, 10)).save(path)
    kinds = {check.kind: check for check in verifier.verify(path).checks}
    assert kinds["min_size"].passed is False


def test_invalid_file_fails(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"nope")
    assert verifier.verify(path).status == "fail"


def test_window_title_check(tmp_path):
    path = tmp_path / "shot.png"
    _good_image(path, 1)
    ok = verifier.verify(path, [{"kind": "window_title", "value": "MLS1"}], window="MLS1")
    wrong = verifier.verify(path, [{"kind": "window_title", "value": "MLS1"}], window="R1")
    assert ok.passed
    assert not wrong.passed


@pytest.mark.skipif(not (HAS_OCR and HAS_FONT), reason="OCR or a TrueType font is missing")
def test_ocr_reads_small_text_on_a_dark_screenshot(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_OCR_CACHE", str(tmp_path / "ocr"))
    monkeypatch.setattr(verifier, "_OCR_ENSEMBLE", None)
    path = tmp_path / "dark.png"
    image = Image.new("RGB", (558, 387), (20, 20, 20))
    draw = ImageDraw.Draw(image)
    draw.text((180, 95), "RESULT OK", fill=(240, 240, 240), font=_font(18))
    draw.rectangle((60, 120, 330, 160), outline=(120, 120, 120), width=1)
    draw.text((140, 130), "Show result", fill=(235, 235, 235), font=_font(16))
    image.save(path)
    verdict = verifier.verify(
        path,
        [
            {"kind": "text_present", "value": "RESULT OK"},
            {"kind": "text_present", "value": "Show result"},
        ],
    )
    assert verdict.passed, verdict.reasons


@pytest.mark.skipif(not (HAS_OCR and HAS_FONT), reason="OCR or a TrueType font is missing")
def test_ocr_reads_the_expected_text(tmp_path):
    path = tmp_path / "text.png"
    _good_image(path, 3)
    verdict = verifier.verify(path, [{"kind": "text_present", "value": "RESULTAT"}])
    assert verdict.passed, verdict.reasons


@pytest.mark.skipif(not (HAS_OCR and HAS_FONT), reason="OCR or a TrueType font is missing")
def test_ocr_rejects_french_error_text(tmp_path):
    path = tmp_path / "error.png"
    _error_image(path, "Erreur: acces refuse")
    verdict = verifier.verify(path, [{"kind": "no_error_phrase"}])
    assert not verdict.passed
    assert any("error phrase" in reason for reason in verdict.reasons)


@pytest.mark.skipif(not (HAS_OCR and HAS_FONT), reason="OCR or a TrueType font is missing")
def test_ocr_rejects_english_error_text(tmp_path):
    path = tmp_path / "error-en.png"
    _error_image(path, "Error: connection refused")
    assert not verifier.verify(path, [{"kind": "no_error_phrase"}]).passed


def test_french_error_patterns_cover_common_words():
    for phrase in ("Erreur", "Échec", "Echec", "Accès refusé", "acces refuse",
                   "Impossible", "introuvable"):
        assert any(pattern.search(phrase) for pattern in COMPILED_PATTERNS), phrase


def test_text_checks_use_app_text_without_ocr(tmp_path, monkeypatch):
    path = tmp_path / "shot.png"
    _good_image(path, 1)

    def boom(*args, **kwargs):
        raise AssertionError("OCR must not run when the app text is present")

    monkeypatch.setattr(verifier, "ocr_text", boom)
    verdict = verifier.verify(
        path,
        [
            {"kind": "text_present", "value": "Somme = 1010"},
            {"kind": "no_error_phrase"},
        ],
        text="code line\nSomme = 1010\n",
    )
    assert verdict.passed, verdict.reasons


def test_text_checks_use_app_text_for_error_phrases(tmp_path, monkeypatch):
    path = tmp_path / "shot.png"
    _good_image(path, 1)

    def boom(*args, **kwargs):
        raise AssertionError("OCR must not run when the app text is present")

    monkeypatch.setattr(verifier, "ocr_text", boom)
    verdict = verifier.verify(
        path,
        [{"kind": "no_error_phrase"}],
        text="Error: connection refused",
    )
    assert not verdict.passed
    assert any("error phrase" in reason for reason in verdict.reasons)


def test_invalid_roi_ocr_fails_instead_of_skipping(tmp_path):
    path = tmp_path / "shot.png"
    _good_image(path, 1)
    verdict = verifier.verify(path, [{"kind": "roi_ocr", "value": "bad"}])
    assert not verdict.passed
    assert any("needs a dict" in reason for reason in verdict.reasons)


def test_roi_ocr_outside_the_image_fails(tmp_path):
    path = tmp_path / "shot.png"
    _good_image(path, 1)
    verdict = verifier.verify(
        path,
        [{"kind": "roi_ocr", "value": {"roi": [1000, 1000, 100, 100]}}],
    )
    assert not verdict.passed
    assert any("outside the image" in reason for reason in verdict.reasons)


def test_missing_ocr_is_a_failure(tmp_path, monkeypatch):
    path = tmp_path / "shot.png"
    _good_image(path, 1)
    monkeypatch.setattr(verifier, "ocr_problem", lambda cmd="tesseract": "tesseract not found")
    # Also mock the ensemble to have no available engines
    monkeypatch.setattr(verifier, "_get_ensemble", lambda: type('MockEnsemble', (), {'available_engines': {}})())
    verdict = verifier.verify(path, [{"kind": "text_present", "value": "OK"}])
    assert verdict.status == "fail"
    assert any("tesseract" in reason for reason in verdict.reasons)


def test_ocr_problem_reports_missing_tool(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda cmd: None)
    assert "not found" in verifier.ocr_problem()


def test_visual_regression_writes_a_diff_on_failure(tmp_path, monkeypatch):
    pytest.importorskip("skimage")
    from PIL import Image

    monkeypatch.setattr(verifier, "_VISUAL_BASELINE_DIR", tmp_path / "baselines")
    baseline = Image.new("RGB", (20, 20), "white")
    baseline.save(tmp_path / "current.png")
    _score, reason = _check_regression_with_images(tmp_path, baseline)
    assert reason and "diff:" in reason
    assert list((tmp_path / "baselines" / "diffs").glob("*.png"))


def _check_regression_with_images(tmp_path, baseline):
    from PIL import Image

    monkeypatch_dir = tmp_path / "baselines"
    monkeypatch_dir.mkdir(parents=True, exist_ok=True)
    baseline.save(monkeypatch_dir / "base.png")
    current = Image.new("RGB", (20, 20), "white")
    current.putpixel((5, 5), (0, 0, 0))
    current_path = tmp_path / "current.png"
    current.save(current_path)
    passed, _, reason = verifier.check_visual_regression(
        current_path, "base", threshold=1.0
    )
    assert passed is False
    return passed, reason


def test_ocr_text_appends_low_confidence_vlm_text(monkeypatch):
    class Result:
        text = "base text"
        confidence = 0.1

    class Ensemble:
        available_engines: ClassVar[dict] = {"fake": object()}

        def run(self, path):
            return Result()

    monkeypatch.setattr(verifier, "_get_ensemble", lambda: Ensemble())
    monkeypatch.setattr(verifier, "_vlm_ocr", lambda path: "extra text")
    assert "extra text" in verifier.ocr_text("dummy.png")


def test_visual_regression_fails_without_scikit_image(tmp_path, monkeypatch):
    import sys

    from PIL import Image

    monkeypatch.setattr(verifier, "_VISUAL_BASELINE_DIR", tmp_path / "baselines")
    img = tmp_path / "a.png"
    Image.new("RGB", (10, 10), "white").save(img)
    verifier.check_visual_regression(img, "base")
    monkeypatch.setitem(sys.modules, "skimage", None)
    monkeypatch.setitem(sys.modules, "skimage.metrics", None)
    passed, _score, reason = verifier.check_visual_regression(img, "base")
    assert passed is False
    assert "scikit-image" in reason


def test_ocr_text_caches_the_fallback(tmp_path, monkeypatch):
    path = tmp_path / "img.png"
    _good_image(path, 3)
    monkeypatch.setenv("AUTONOMOUS_IA_OCR_CACHE", str(tmp_path / "ocr"))
    monkeypatch.setattr(
        verifier, "_get_ensemble",
        lambda: type("MockEnsemble", (), {"available_engines": {}})(),
    )
    monkeypatch.setattr(verifier, "ocr_problem", lambda cmd="tesseract": None)
    calls = []

    class Proc:
        stdout = b"cached text"

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return Proc()

    monkeypatch.setattr(verifier.subprocess, "run", fake_run)
    assert verifier.ocr_text(path) == "cached text"
    assert verifier.ocr_text(path) == "cached text"
    assert len(calls) == 1
    assert list((tmp_path / "ocr" / "text").glob("*.txt"))


def test_ensemble_gets_a_default_cache_dir(monkeypatch, tmp_path):
    seen = {}

    def fake_create(**kwargs):
        seen.update(kwargs)
        return object()

    monkeypatch.setattr(verifier, "_OCR_ENSEMBLE", None)
    monkeypatch.setattr(verifier, "create_ensemble", fake_create)
    monkeypatch.setenv("AUTONOMOUS_IA_OCR_CACHE", str(tmp_path / "ocr"))
    verifier._get_ensemble()
    assert seen["cache_dir"] == tmp_path / "ocr"
