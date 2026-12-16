import asyncio

from autonomous_ia import error_detector
from autonomous_ia.redact import redact, secrets_from_env


def test_redacts_configured_env_secrets(monkeypatch):
    monkeypatch.setenv("VISION_API_KEY", "super-secret-key-xyz")
    text = redact("error: super-secret-key-xyz rejected")
    assert "super-secret-key-xyz" not in text
    assert "[redacted]" in text


def test_short_values_are_kept():
    assert redact("value = abc", secrets=["abc"]) == "value = abc"


def test_redacts_bearer_and_url_query_tokens():
    token = "abcdefgh" + "12345678"
    out = redact(f"Authorization: Bearer {token} ?key={token}")
    assert token not in out


def test_secrets_from_env_only_reads_secret_names():
    secrets = secrets_from_env({
        "OPENAI_API_KEY": "1234567890",
        "MY_TOKEN": "abcdefghij",
        "AUDIT_SECRET": "zzzzzzzzzz",
        "HOME": "/home/user/long",
    })
    assert set(secrets) == {"1234567890", "abcdefghij", "zzzzzzzzzz"}


def test_ocr_error_redacts_a_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_API_KEY", "super-secret-key-xyz")

    async def boom(path, ensemble=None):
        raise RuntimeError("model rejected super-secret-key-xyz")

    async def bad_tesseract(self, path):
        raise RuntimeError("tesseract failed with super-secret-key-xyz")

    monkeypatch.setattr(error_detector, "run_ocr_ensemble_async", boom)
    monkeypatch.setattr(error_detector.ErrorDetector, "_run_tesseract", bad_tesseract)
    detector = error_detector.ErrorDetector(page=None, use_ensemble=True)
    errors = asyncio.run(detector.check_screenshot(str(tmp_path / "shot.png")))
    assert "super-secret-key-xyz" not in errors[0]["text"]
    assert "OCR unavailable" in errors[0]["text"]
