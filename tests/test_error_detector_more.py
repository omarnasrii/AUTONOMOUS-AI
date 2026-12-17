import asyncio
from pathlib import Path

from autonomous_ia import error_detector


class Element:
    def __init__(self, text="", color="rgb(0, 0, 0)"):
        self.text = text
        self.color = color
        self.clicked = 0

    async def text_content(self):
        return self.text

    async def evaluate(self, script):
        return self.color

    async def click(self):
        self.clicked += 1


class Page:
    def __init__(self, mapping=None):
        self.mapping = mapping or {}
        self.shots = []

    async def query_selector_all(self, selector):
        return self.mapping.get(selector, [])

    async def screenshot(self, path=None, full_page=False):
        self.shots.append((path, full_page))


def test_categorize_error_covers_each_category():
    assert error_detector.categorize_error("syntax error") == "syntax"
    assert error_detector.categorize_error("connection refused") == "connection"
    assert error_detector.categorize_error("access denied") == "permission"
    assert error_detector.categorize_error("not found") == "not_found"
    assert error_detector.categorize_error("database table") == "database"
    assert error_detector.categorize_error("validation failed") == "validation"
    assert error_detector.categorize_error("exception") == "runtime"
    assert error_detector.categorize_error("dialog") == "ui"
    assert error_detector.categorize_error("plain words") == "unknown"


def test_check_page_finds_selector_and_red_errors(monkeypatch):
    alert = Element("Error: bad command")
    red = Element("Exception: boom", "rgb(255, 0, 0)")
    page = Page({"[role=\"alert\"]": [alert], "*": [red]})

    async def fake_ocr(self):
        return []

    monkeypatch.setattr(error_detector.ErrorDetector, "_check_ocr", fake_ocr)
    detector = error_detector.ErrorDetector(page)
    errors = asyncio.run(detector.check_page())
    assert {error["source"] for error in errors} == {"selector", "red_color"}
    assert all("category" in error for error in errors)


def test_check_page_ignores_clean_red_text_and_handles_errors(monkeypatch):
    clean = Element("Status ok", "rgb(255, 0, 0)")
    page = Page({"*": [clean]})

    async def bad_ocr(self):
        return []

    monkeypatch.setattr(error_detector.ErrorDetector, "_check_ocr", bad_ocr)
    detector = error_detector.ErrorDetector(page)
    assert asyncio.run(detector.check_page()) == []

    class BrokenPage(Page):
        async def query_selector_all(self, selector):
            raise RuntimeError("page closed")

    detector = error_detector.ErrorDetector(BrokenPage())
    assert asyncio.run(detector._check_selectors()) == []
    assert asyncio.run(detector._check_red_colors()) == []


def test_check_ocr_returns_matches_and_errors(tmp_path, monkeypatch):
    page = Page()

    async def read(self, path):
        return "Run failed: Error: bad command"

    monkeypatch.setattr(error_detector.ErrorDetector, "_ocr_text", read)
    detector = error_detector.ErrorDetector(page)
    errors = asyncio.run(detector._check_ocr())
    assert errors and all(e["source"] == "ocr" for e in errors)
    assert len(page.shots) == 1
    shot_path, full_page = page.shots[0]
    assert shot_path.endswith(".png")
    assert not Path(shot_path).exists()
    assert full_page is True

    async def fail(self, path):
        raise RuntimeError("no OCR")

    monkeypatch.setattr(error_detector.ErrorDetector, "_ocr_text", fail)
    errors = asyncio.run(detector._check_ocr())
    assert errors[0]["source"] == "ocr"
    assert "OCR unavailable" in errors[0]["text"]


def test_check_screenshot_matches_and_failure(tmp_path, monkeypatch):
    detector = error_detector.ErrorDetector(Page())

    async def read(self, path):
        return "failed to save the file"

    monkeypatch.setattr(error_detector.ErrorDetector, "_ocr_text", read)
    errors = asyncio.run(detector.check_screenshot(str(tmp_path / "a.png")))
    assert errors and errors[0]["source"] == "ocr_file"
    assert errors[0]["file"] == str(tmp_path / "a.png")


def test_ocr_text_paths(monkeypatch, tmp_path):
    class High:
        text = "Error: high"
        confidence = 0.9

    class Low:
        text = "low"
        confidence = 0.1

    async def high(path, ensemble=None):
        return High()

    async def low(path, ensemble=None):
        return Low()

    async def fallback(self, path):
        return "fallback"

    detector = error_detector.ErrorDetector(Page())
    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", high)
    assert asyncio.run(detector._ocr_text("x")) == "Error: high"

    monkeypatch.setattr(error_detector.ErrorDetector, "_run_tesseract", fallback)
    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", low)
    assert asyncio.run(detector._ocr_text("x")) == "fallback"

    async def boom(path, ensemble=None):
        raise RuntimeError("ensemble missing")

    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", boom)
    assert asyncio.run(detector._ocr_text("x")) == "fallback"

    detector.use_ensemble = False
    assert asyncio.run(detector._ocr_text("x")) == "fallback"


def test_run_tesseract_success_and_failure(monkeypatch, tmp_path):
    class Proc:
        def __init__(self, code, out=b"", err=b""):
            self.returncode = code
            self.out = out
            self.err = err

        async def communicate(self):
            return self.out, self.err

    async def fake_exec(*args, **kwargs):
        return Proc(0, b"Error: bad\n", b"")

    monkeypatch.setattr(error_detector.asyncio, "create_subprocess_exec", fake_exec)
    detector = error_detector.ErrorDetector(Page(), tesseract_cmd="fake-tess")
    assert asyncio.run(detector._run_tesseract("shot.png")) == "Error: bad\n"

    async def failing_exec(*args, **kwargs):
        return Proc(1, b"", b"cannot read image")

    monkeypatch.setattr(error_detector.asyncio, "create_subprocess_exec", failing_exec)
    try:
        asyncio.run(detector._run_tesseract("shot.png"))
    except RuntimeError as exc:
        assert "tesseract failed" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_check_for_errors_runs_both_checks(tmp_path, monkeypatch):
    async def page(self):
        return [{"source": "selector", "text": "Error"}]

    async def shot(self, path):
        return [{"source": "ocr_file", "text": "failed"}]

    monkeypatch.setattr(error_detector.ErrorDetector, "check_page", page)
    monkeypatch.setattr(error_detector.ErrorDetector, "check_screenshot", shot)
    errors = asyncio.run(error_detector.check_for_errors(Page(), "a.png"))
    assert [error["source"] for error in errors] == ["selector", "ocr_file"]

    async def empty_page(self):
        return []

    async def empty_shot(self, path):
        return []

    monkeypatch.setattr(error_detector.ErrorDetector, "check_page", empty_page)
    monkeypatch.setattr(error_detector.ErrorDetector, "check_screenshot", empty_shot)
    assert asyncio.run(error_detector.check_for_errors(Page())) == []
