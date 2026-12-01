"""Error detection for GUI automation via Playwright + OCR fallback."""
import asyncio
import contextlib
import re

from playwright.async_api import Page

# Generic error patterns (case-insensitive)
ERROR_PATTERNS = [
    r'\berror\b', r'\bfailed\b', r'\bfailure\b',
    r'\bexception\b', r'\binvalid\b', r'\bnot found\b', r'\bdenied\b',
    r'\btimeout\b', r'\bcrash\b', r'\bunable to\b', r'\bcould not\b',
    r'\berror code\b', r'\bstack trace\b', r'\bsyntax error\b',
    r'\bdoesn\'t exist\b', r'\bdoes not exist\b', r'\bunknown\b',
    r'\bconnection refused\b', r'\baccess denied\b', r'\bpermission\b',
    r'\bnull\b', r'\bundefined\b',
]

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


class ErrorDetector:
    """Detect errors in a GUI application via Playwright and OCR."""

    def __init__(self, page: Page, tesseract_cmd: str = 'tesseract'):
        self.page = page
        self.tesseract_cmd = tesseract_cmd
        self.compiled_patterns = [re.compile(p, re.IGNORECASE) for p in ERROR_PATTERNS]

    async def check_page(self) -> list[dict]:
        """Check the current page. Return the list of detected errors."""
        errors = []
        errors.extend(await self._check_selectors())
        errors.extend(await self._check_red_colors())
        errors.extend(await self._check_ocr())
        return errors

    async def _check_selectors(self) -> list[dict]:
        errors = []
        for selector in ERROR_SELECTORS:
            # A missing selector is normal. Suppress lookup errors.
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

    async def _check_ocr(self) -> list[dict]:
        """OCR error detection on a fresh screenshot."""
        errors = []
        # OCR is a best effort. Suppress a missing tesseract or a failed shot.
        with contextlib.suppress(Exception):
            screenshot_path = '/tmp/error_check.png'
            await self.page.screenshot(path=screenshot_path, full_page=True)
            text = await self._run_tesseract(screenshot_path)
            for pattern in self.compiled_patterns:
                for match in pattern.finditer(text):
                    errors.append({
                        'source': 'ocr',
                        'pattern': pattern.pattern,
                        'match': match.group(),
                        'context': _context(text, match),
                    })
        return errors

    async def check_screenshot(self, screenshot_path: str) -> list[dict]:
        """Check a saved screenshot file for errors via OCR."""
        errors = []
        with contextlib.suppress(Exception):
            text = await self._run_tesseract(screenshot_path)
            for pattern in self.compiled_patterns:
                for match in pattern.finditer(text):
                    errors.append({
                        'source': 'ocr_file',
                        'pattern': pattern.pattern,
                        'match': match.group(),
                        'context': _context(text, match),
                        'file': screenshot_path,
                    })
        return errors

    async def _run_tesseract(self, screenshot_path: str) -> str:
        proc = await asyncio.create_subprocess_exec(
            self.tesseract_cmd, screenshot_path, '-', '-l', 'eng+fra',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await proc.communicate()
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
