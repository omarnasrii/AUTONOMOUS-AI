import asyncio

from autonomous_ia import error_detector


def test_screenshot_ocr_failure_is_an_error(monkeypatch, tmp_path):
    async def boom(path, ensemble=None):
        raise RuntimeError("no model")

    async def bad_tesseract(self, path):
        raise RuntimeError("tesseract missing")

    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", boom)
    monkeypatch.setattr(error_detector.ErrorDetector, "_run_tesseract", bad_tesseract)
    detector = error_detector.ErrorDetector(page=None, use_ensemble=True)
    errors = asyncio.run(detector.check_screenshot(str(tmp_path / "shot.png")))
    assert errors and "OCR unavailable" in errors[0]["text"]
    assert errors[0]["category"] == "runtime"


def test_low_confidence_falls_back_to_tesseract(monkeypatch, tmp_path):
    class Result:
        text = ""
        confidence = 0.05

    async def low(path, ensemble=None):
        return Result()

    async def read(self, path):
        return "Error: bad command"

    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", low)
    monkeypatch.setattr(error_detector.ErrorDetector, "_run_tesseract", read)
    detector = error_detector.ErrorDetector(page=None, use_ensemble=True)
    errors = asyncio.run(detector.check_screenshot(str(tmp_path / "shot.png")))
    assert any(e.get("match") for e in errors)
