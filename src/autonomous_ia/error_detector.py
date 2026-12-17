"""Error detection for GUI automation via Playwright + OCR fallback."""
import asyncio
import contextlib
import re
import tempfile
from pathlib import Path

from playwright.async_api import Page

from .ocr_ensemble import run_ocr_ensemble_async
from .patterns import ERROR_PATTERNS
from .redact import redact

# UI selectors that commonly indicate errors (generic across apps)
ERROR_SELECTORS = [
    '[role="alert"]', '[role="status"]', '.error', '.alert', '.toast',
    '.notification', '.message.error', '[class*="error"]', '[class*="alert"]',
    '.dialog[open]', 'dialog[open]', '[aria-live="assertive"]',
    '[data-testid*="error"]', '[data-testid*="alert"]',
]

# Color-based detection (red text)
RED_COLOR_PATTERNS = [
    'rgb(255, 0, 0)', 'rgb(220, 53, 69)', '#ff0000', '#dc3545',
    'rgb(255, 69, 58)', '#ff453a',
]

# Error taxonomy categories
ERROR_CATEGORIES = {
    "syntax": [r"syntax error", r"invalid syntax", r"malformed", r"parse error"],
    "connection": [r"connection refused", r"timeout", r"network error", r"unreachable", r"dns"],
    "permission": [r"access denied", r"permission denied", r"unauthorized", r"forbidden"],
    "not_found": [r"not found", r"doesn't exist", r"does not exist", r"missing", r"unknown"],
    "database": [r"database", r"table", r"schema", r"sql", r"query", r"constraint"],
    "validation": [r"invalid input", r"validation failed", r"required field", r"format"],
    "runtime": [r"exception", r"crash", r"stack trace", r"null", r"undefined", r"internal error"],
    "ui": [r"dialog", r"alert", r"popup", r"modal", r"toast", r"notification"],
}


def categorize_error(text: str) -> str:
    """Categorize an error message into a taxonomy category."""
    text_lower = text.lower()
    for category, patterns in ERROR_CATEGORIES.items():
        for pattern in patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                return category
    return "unknown"


class ErrorDetector:
    """Detect errors in a GUI application via Playwright and OCR."""

    def __init__(self, page: Page, tesseract_cmd: str = 'tesseract', use_ensemble: bool = True):
        self.page = page
        self.tesseract_cmd = tesseract_cmd
        self.use_ensemble = use_ensemble
        self.compiled_patterns = [re.compile(p, re.IGNORECASE) for p in ERROR_PATTERNS]

    async def check_page(self) -> list[dict]:
        """Check the current page. Return the list of detected errors."""
        errors = []
        errors.extend(await self._check_selectors())
        errors.extend(await self._check_red_colors())
        errors.extend(await self._check_ocr())
        # Add category to each error
        for error in errors:
            error_text = error.get('text', '') + ' ' + error.get('context', '') + ' ' + error.get('match', '')
            error['category'] = categorize_error(error_text)
        return errors

    async def _check_selectors(self) -> list[dict]:
        errors = []
        for selector in ERROR_SELECTORS:
            with contextlib.suppress(Exception):
                elements = await self.page.query_selector_all(selector)
                for element in elements:
                    text = await element.text_content()
                    if text and text.strip() and any(
                        p.search(text) for p in self.compiled_patterns
                    ):
                        errors.append({
                            'source': 'selector',
                            'selector': selector,
                            'text': text.strip()[:500],
                            'element': element,
                        })
        return errors

    async def _check_red_colors(self) -> list[dict]:
        errors = []
        with contextlib.suppress(Exception):
            elements = await self.page.query_selector_all('*')
            for element in elements[:200]:
                with contextlib.suppress(Exception):
                    color = await element.evaluate(
                        'el => window.getComputedStyle(el).color'
                    )
                    if any(red in color for red in RED_COLOR_PATTERNS):
                        text = await element.text_content()
                        if text and text.strip() and any(
                            p.search(text) for p in self.compiled_patterns
                        ):
                            errors.append({
                                'source': 'red_color',
                                'color': color,
                                'text': text.strip()[:500],
                                'element': element,
                            })
        return errors

    async def _ocr_text(self, screenshot_path: str) -> str:
        """Read screenshot text. Fall back to tesseract on low confidence."""
        if self.use_ensemble:
            with contextlib.suppress(Exception):
                result = await run_ocr_ensemble_async(screenshot_path)
                if result.confidence >= 0.3:
                    return result.text
        return await self._run_tesseract(screenshot_path)

    async def _check_ocr(self) -> list[dict]:
        """OCR error detection on a fresh screenshot using ensemble."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
            screenshot_path = handle.name
        try:
            await self.page.screenshot(path=screenshot_path, full_page=True)
            text = await self._ocr_text(screenshot_path)
        except Exception as exc:  # noqa: BLE001 - a failed OCR check is an error
            return [{
                'source': 'ocr', 'text': f'OCR unavailable: {redact(str(exc))}',
                'match': '', 'context': '', 'category': 'runtime',
            }]
        finally:
            Path(screenshot_path).unlink(missing_ok=True)
        return [
            {
                'source': 'ocr', 'pattern': pattern.pattern,
                'match': match.group(), 'context': _context(text, match),
            }
            for pattern in self.compiled_patterns
            for match in pattern.finditer(text)
        ]

    async def check_screenshot(self, screenshot_path: str) -> list[dict]:
        """Check a saved screenshot file for errors via OCR ensemble."""
        try:
            text = await self._ocr_text(screenshot_path)
        except Exception as exc:  # noqa: BLE001 - a failed OCR check is an error
            return [{
                'source': 'ocr_file', 'text': f'OCR unavailable: {redact(str(exc))}',
                'match': '', 'context': '', 'file': screenshot_path,
                'category': 'runtime',
            }]
        return [
            {
                'source': 'ocr_file', 'pattern': pattern.pattern,
                'match': match.group(), 'context': _context(text, match),
                'file': screenshot_path,
            }
            for pattern in self.compiled_patterns
            for match in pattern.finditer(text)
        ]

    async def _run_tesseract(self, screenshot_path: str) -> str:
        proc = await asyncio.create_subprocess_exec(  # nosemgrep
            self.tesseract_cmd, screenshot_path, '-', '-l', 'eng+fra',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            message = redact(stderr.decode('utf-8', errors='ignore').strip())[:200]
            raise RuntimeError(f"tesseract failed: {message or proc.returncode}")
        return stdout.decode('utf-8', errors='ignore')


def _context(text: str, match: re.Match) -> str:
    """Return the text around a match, for the report."""
    start = max(0, match.start() - 100)
    end = min(len(text), match.end() + 100)
    return text[start:end].strip()


async def check_for_errors(page: Page, screenshot_path: str | None = None) -> list[dict]:
    """Convenience function to check for errors on a page."""
    detector = ErrorDetector(page)
    errors = await detector.check_page()
    if screenshot_path:
        errors.extend(await detector.check_screenshot(screenshot_path))
    return errors
