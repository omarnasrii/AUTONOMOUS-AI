"""Take a screenshot into figures/.

Modes:
    interactive  interactive region capture (flameshot gui)
    full         full screen (spectacle)
    auto         find a window via AT-SPI, capture full screen, crop to it

Validation (--validate):
    - OCR-based error detection on saved screenshot
    - For Electron apps (--cdp): full validation + auto-fix via Playwright
    - Retries up to --max-retries times
"""
import argparse
import asyncio
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import Config
from .process import run

try:
    import dogtail.tree
    DOGTAIL = True
except ImportError:
    DOGTAIL = False

try:
    import pyatspi
    PYATSPI = True
except ImportError:
    PYATSPI = False

try:
    from PIL import Image
except ImportError:
    Image = None


def find_window_dogtail(app_name):
    """Return (x, y, w, h) of the first matching window via dogtail."""
    root = dogtail.tree.root
    try:
        app = root.application(app_name)
    except Exception:  # noqa: BLE001
        return None
    for window in app:
        if window.roleName == 'frame' or 'window' in window.roleName.lower():
            ext = window.get_extents()
            return ext.x, ext.y, ext.width, ext.height
    return None


def find_window_pyatspi(app_name):
    """Return (x, y, w, h) of the first matching window via pyatspi."""
    desktop = pyatspi.Registry.getDesktop(0)
    for app in desktop:
        if app_name.lower() in (app.name or '').lower():
            for child in app:
                if child.getRoleName() in ('frame', 'window'):
                    ext = child.get_extents(pyatspi.DESKTOP_COORDS)
                    return ext.x, ext.y, ext.width, ext.height
    return None


def find_window(app_name):
    """Try dogtail first, then pyatspi."""
    if DOGTAIL:
        rect = find_window_dogtail(app_name)
        if rect:
            return rect
    if PYATSPI:
        rect = find_window_pyatspi(app_name)
        if rect:
            return rect
    return None


def capture_fullscreen(output_path):
    """Capture full screen using spectacle."""
    env = os.environ.copy()
    env['QT_QPA_PLATFORM'] = 'wayland'
    run(
        ['spectacle', '-b', '-n', '-f', '-o', output_path],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.3)  # let file write


def crop_image(src, dst, x, y, w, h):
    """Crop image to rectangle."""
    if Image is None:
        raise RuntimeError("Pillow not installed")
    with Image.open(src) as im:
        cropped = im.crop((x, y, x + w, y + h))
        cropped.save(dst)


def find_window_and_crop(app_name, output_path):
    """Find window, capture full screen, crop to window."""
    rect = find_window(app_name)
    if not rect:
        msg = f"Window not found for app: {app_name}"
        if not os.environ.get('QT_LINUX_ACCESSIBILITY_ALWAYS_ON'):
            msg += "\nHint: Qt apps need QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 (see TOOLKIT.md)"
        raise RuntimeError(msg)
    x, y, w, h = rect
    print(f"Found window at ({x}, {y}) size {w}x{h}")

    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
        full_path = tmp.name

    try:
        capture_fullscreen(full_path)
        crop_image(full_path, output_path, x, y, w, h)
        print(f"Saved cropped screenshot to {output_path}")
    finally:
        if os.path.exists(full_path):
            os.unlink(full_path)


def validate_image_file(path: Path) -> bool:
    """Verify image file exists, non-zero, and is valid PNG."""
    if not path.is_file():
        return False
    if path.stat().st_size == 0:
        return False
    if Image is not None:
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception:  # noqa: BLE001 - Pillow raises various errors on a bad file
            return False
    return True


# --- OCR-based error detection (file-based, no Playwright needed) ---

ERROR_PATTERNS = [
    r'\berror\b', r'\berror\b', r'\bfailed\b', r'\bfailure\b',
    r'\bexception\b', r'\binvalid\b', r'\bnot found\b', r'\bdenied\b',
    r'\btimeout\b', r'\bcrash\b', r'\bunable to\b', r'\bcould not\b',
    r'\berror code\b', r'\bstack trace\b', r'\bsyntax error\b',
    r'\bdoesn\'t exist\b', r'\bdoes not exist\b', r'\bunknown\b',
    r'\bconnection refused\b', r'\baccess denied\b', r'\bpermission\b',
    r'\bnull\b', r'\bundefined\b',
]

COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in ERROR_PATTERNS]


def check_screenshot_ocr(screenshot_path: str, tesseract_cmd: str = 'tesseract') -> list[dict]:
    """Check a saved screenshot for errors via OCR. Returns list of detected errors."""
    errors = []
    try:
        result = subprocess.run(
            [tesseract_cmd, screenshot_path, '-', '-l', 'eng+fra'],
            capture_output=True, timeout=30, check=False
        )
        text = result.stdout.decode('utf-8', errors='ignore')

        for pattern in COMPILED_PATTERNS:
            for match in pattern.finditer(text):
                start = max(0, match.start() - 100)
                end = min(len(text), match.end() + 100)
                context = text[start:end].strip()
                errors.append({
                    'source': 'ocr',
                    'pattern': pattern.pattern,
                    'match': match.group(),
                    'context': context,
                    'file': screenshot_path
                })
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass  # tesseract not available or failed
    return errors


# --- Playwright-based validation + fix (for Electron apps with CDP) ---

async def validate_and_fix_cdp(
    app_name: str,
    screenshot_path: str,
    cdp_port: int,
    max_retries: int,
    fixer
) -> bool:
    """Connect via CDP, validate, apply fixes, retake screenshot. Returns True if clean."""
    try:
        from playwright.async_api import async_playwright

        from .error_detector import check_for_errors
    except ImportError:
        print("  Playwright not available, skipping CDP validation")
        return True

    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")
            page = browser.contexts[0].pages[0] if browser.contexts else await browser.new_page()
        except Exception as exc:  # noqa: BLE001 - any CDP error just skips validation
            print(f"  CDP connection failed: {exc}")
            return True

        for attempt in range(max_retries):
            errors = await check_for_errors(page, screenshot_path)
            if not errors:
                await browser.close()
                return True

            print(f"  Attempt {attempt+1}/{max_retries}: Found {len(errors)} error(s)")
            for e in errors:
                src = e.get('source', 'unknown')
                txt = e.get('text') or e.get('context') or e.get('match', '')[:80]
                print(f"    [{src}] {txt}")

            applied = await fixer.fix(errors)
            if not applied:
                print("  No fixes applied")
                break

            # Retake screenshot via Playwright
            await page.screenshot(path=screenshot_path, full_page=True)
            await asyncio.sleep(1)

        await browser.close()
        return False


# --- Main shot function with validation loop ---

def shot(
    name: str | None,
    mode: str,
    app_name: str | None = None,
    out_dir: str = "figures",
    validate: bool = False,
    max_retries: int = 3,
    cdp_port: int | None = None,
    force: bool = False,
) -> Path:
    """Capture a screenshot with optional validation and auto-fix retry loop."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = name or f"fig-{time.strftime('%Y%m%d-%H%M%S')}"
    # Validate name: no path traversal, no directory separators
    if name != Path(name).name:
        sys.exit(f"Invalid name: {name!r}. Use a simple filename without path separators.")
    out = out_dir / f"{name}.png"
    if out.exists() and not force:
        sys.exit(f"File exists: {out}. Use --force to overwrite.")

    # For CDP validation, we need a fixer instance
    fixer = None
    if validate and cdp_port:
        from .app_fixers import create_fixer
        fixer = create_fixer()  # page will be set during CDP validation

    for attempt in range(max_retries if validate else 1):
        # --- Capture ---
        if mode == "auto":
            if not app_name:
                sys.exit("shot --auto: missing <app-name>")
            find_window_and_crop(app_name, str(out))
        elif mode == "full":
            env = os.environ.copy()
            env['QT_QPA_PLATFORM'] = 'wayland'
            run(['spectacle', '-b', '-n', '-f', '-o', str(out)], env=env)
        else:
            run(['flameshot', 'gui', '-p', str(out)])

        # --- Validate file ---
        if not validate_image_file(out):
            raise RuntimeError(f"Screenshot capture failed or produced invalid file: {out}")

        # --- Validation ---
        if not validate:
            return out

        print(f"  Validating screenshot (attempt {attempt+1}/{max_retries})...")

        # OCR-based validation (works for any app)
        ocr_errors = check_screenshot_ocr(str(out))
        if ocr_errors:
            print(f"  OCR found {len(ocr_errors)} potential error(s)")
            for e in ocr_errors[:3]:
                print(f"    [ocr] {e['match']}: ...{e['context'][:60]}...")

        # CDP-based validation + fix (Electron apps)
        cdp_clean = True
        if cdp_port and fixer:
            cdp_clean = asyncio.run(validate_and_fix_cdp(
                app_name or "app", str(out), cdp_port, max_retries - attempt, fixer
            ))
            if cdp_clean:
                return out
            # If CDP validation ran but not clean, loop continues

        # For AT-SPI mode: only OCR validation, no auto-fix
        if not cdp_port:
            if not ocr_errors:
                return out
            print("  Errors detected (OCR). No auto-fix available for AT-SPI mode.")
            if attempt < max_retries - 1:
                print("  Retrying capture...")
                time.sleep(2)
                continue
            else:
                raise RuntimeError(f"Screenshot contains errors after {max_retries} attempts (OCR validation)")

    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shot", description=__doc__.splitlines()[0])
    parser.add_argument("name", nargs="?", help="output file stem (default: fig-<timestamp>)")
    parser.add_argument("--full", action="store_true", help="full screen (spectacle)")
    parser.add_argument("--auto", metavar="APP", help="crop to an app window via AT-SPI")
    parser.add_argument("--dir", default=None, help="output directory (default: config figures_dir)")
    parser.add_argument("--validate", action="store_true", help="validate screenshot for errors (OCR)")
    parser.add_argument("--max-retries", type=int, default=3, help="max retry attempts with validation")
    parser.add_argument("--cdp-port", type=int, default=None, help="CDP port for Electron app validation+fix")
    parser.add_argument("--force", action="store_true", help="overwrite existing file")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    mode = "auto" if args.auto else "full" if args.full else "interactive"
    shot(
        args.name,
        mode,
        args.auto,
        args.dir or Config.load().figures_dir,
        validate=args.validate,
        max_retries=args.max_retries,
        cdp_port=args.cdp_port,
        force=args.force,
    )


if __name__ == '__main__':
    main()