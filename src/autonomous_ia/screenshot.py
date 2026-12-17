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
import contextlib
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import status, verifier, vision
from .config import Config
from .errors import CaptureError
from .process import run

try:
    # dogtail prints a startup notice when ponytail is missing. Keep stdout clean.
    with contextlib.redirect_stdout(io.StringIO()):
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
    Image = None  # type: ignore[assignment]


def _extent_tuple(ext):
    """Normalize an extent object or tuple to (x, y, width, height)."""
    if ext is None:
        return None
    if hasattr(ext, "x"):
        return ext.x, ext.y, ext.width, ext.height
    try:
        x, y, width, height = ext
    except (TypeError, ValueError):
        return None
    return x, y, width, height


def find_window_dogtail(app_name, caption=None):
    """Return (x, y, w, h) of the first matching window via dogtail."""
    root = dogtail.tree.root
    try:
        app = root.application(app_name)
    except Exception:  # noqa: BLE001
        return None
    for window in app:
        if window.roleName == 'frame' or 'window' in window.roleName.lower():
            if caption and caption.casefold() not in (window.name or '').casefold():
                continue
            rect = _extent_tuple(window.get_extents())
            if rect and rect[2] > 0:
                return rect
    return None


def find_window_pyatspi(app_name, caption=None):
    """Return (x, y, w, h) of the first matching window via pyatspi."""
    desktop = pyatspi.Registry.getDesktop(0)
    for app in desktop:
        if app_name.lower() in (app.name or '').lower():
            for child in app:
                if child.getRoleName() not in ('frame', 'window'):
                    continue
                if caption and caption.casefold() not in (child.name or '').casefold():
                    continue
                rect = _extent_tuple(child.queryComponent().getExtents(pyatspi.DESKTOP_COORDS))
                if rect and rect[2] > 0:
                    return rect
    return None


def find_window(app_name, caption=None):
    """Try dogtail first, then pyatspi. A caption filters multiple windows."""
    if DOGTAIL:
        rect = find_window_dogtail(app_name, caption)
        if rect:
            return rect
    if PYATSPI:
        rect = find_window_pyatspi(app_name, caption)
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


def find_window_and_crop(app_name, output_path, caption=None):
    """Find window, capture full screen, crop to window."""
    rect = find_window(app_name, caption)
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


def _capture(mode, app_name, out, caption):
    if mode == "auto":
        if not app_name:
            raise CaptureError("shot --auto: missing <app-name>")
        find_window_and_crop(app_name, str(out), caption)
    elif mode == "full":
        env = os.environ.copy()
        env['QT_QPA_PLATFORM'] = 'wayland'
        run(['spectacle', '-b', '-n', '-f', '-o', str(out)], env=env)
    else:
        run(['flameshot', 'gui', '-p', str(out)])


def _capture_stable(mode, app_name, out, caption, max_frames: int = 4) -> None:
    """Capture until two frames in a row are identical."""
    previous = None
    for index in range(max_frames):
        _capture(mode, app_name, out, caption)
        if not validate_image_file(out):
            return
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        if digest == previous:
            return
        previous = digest
        if index < max_frames - 1:
            time.sleep(0.3)


# --- OCR-based error detection (file-based, no Playwright needed) ---

def check_screenshot_ocr(screenshot_path: str, tesseract_cmd: str = "tesseract") -> list[dict]:
    """Check a saved screenshot for errors via OCR. Raise when OCR cannot run."""
    from .patterns import COMPILED_PATTERNS
    from .verifier import ocr_text

    text = ocr_text(screenshot_path, tesseract_cmd)
    errors = []
    for pattern in COMPILED_PATTERNS:
        for match in pattern.finditer(text):
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 100)
            errors.append({
                "source": "ocr",
                "pattern": pattern.pattern,
                "match": match.group(),
                "context": text[start:end].strip(),
                "file": screenshot_path,
            })
    return errors


def _recompress(path: Path) -> None:
    """Strip and compress once so a later build keeps the same bytes."""
    magick = shutil.which("magick") or shutil.which("mogrify")
    if not magick:
        return
    cmd = [magick]
    if magick.endswith("magick"):
        cmd.append("mogrify")
    cmd += ["-strip", "-define", "png:compression-level=9", str(path)]
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run(  # nosemgrep - ImageMagick from PATH with fixed arguments
            cmd, capture_output=True, timeout=60, check=False
        )


def write_evidence(
    out: Path,
    app_name: str | None,
    verdict,
    error_category: str | None = None,
    fixes_applied: list[str] | None = None,
    retry_count: int = 0,
) -> Path:
    """Write the sidecar record next to the figure. Return its path."""
    from datetime import datetime, timezone

    from .evidence import EvidenceRecord
    from .evidence import write_evidence as write_records
    from .verifier import sha256

    _recompress(out)
    record = EvidenceRecord(
        figure=out.stem,
        source="live",
        app=app_name,
        window=app_name,
        captured_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        sha256=sha256(out),
        width=_image_size(out)[0],
        height=_image_size(out)[1],
        checks=verdict.checks,
        verdict=verdict.status,
        reasons=verdict.reasons,
        error_category=error_category,
        fixes_applied=fixes_applied or [],
        retry_count=retry_count,
    )
    path = out.with_suffix(".evidence.json")
    write_records(path, [record])
    return path


def _image_size(path: Path) -> tuple[int | None, int | None]:
    if Image is None:
        return None, None
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001 - a missing size is not fatal for the record
        return None, None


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
        print("  Playwright not available, cannot validate through CDP")
        return False

    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")
            page = browser.contexts[0].pages[0] if browser.contexts else await browser.new_page()
        except Exception as exc:  # noqa: BLE001 - report the reason, validation stays failed
            print(f"  CDP connection failed: {exc}")
            return False

        if fixer is not None:
            fixer.page = page

        # Track applied fixes
        all_applied: list[str] = []

        for attempt in range(max_retries):
            errors = await check_for_errors(page, screenshot_path)
            if not errors:
                # Store fixes applied on fixer for evidence
                fixer.fixes_applied = all_applied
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

            all_applied.extend(applied)

            # Retake screenshot via Playwright
            await page.screenshot(path=screenshot_path, full_page=True)
            await asyncio.sleep(1)

        fixer.fixes_applied = all_applied
        await browser.close()
        return False


# --- Main shot function with validation loop ---

@dataclass
class VisualChecks:
    """Optional assertions for the visual validation step."""

    baseline: str | None = None
    roi: tuple[int, int, int, int] | None = None
    expected_text: str | None = None
    mask_regions: list[tuple[int, int, int, int]] | None = None


def shot(
    name: str | None,
    mode: str,
    app_name: str | None = None,
    out_dir: str = "figures",
    validate: bool = False,
    max_retries: int = 3,
    cdp_port: int | None = None,
    force: bool = False,
    strict: bool = True,
    caption: str | None = None,
    visual: VisualChecks | None = None,
) -> Path:
    """Capture a screenshot with optional validation and auto-fix retry loop.

    strict mode raises when validation fails. Use strict=False only outside reports.
    """
    visual = visual or VisualChecks()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    name = name or f"fig-{time.strftime('%Y%m%d-%H%M%S')}"
    # Validate name: no path traversal, no directory separators
    if name != Path(name).name:
        raise CaptureError(
            f"Invalid name: {name!r}. Use a simple filename without path separators."
        )
    out = out_path / f"{name}.png"
    if out.exists() and not force:
        raise CaptureError(f"File exists: {out}. Use --force to overwrite.")
    status.ensure_overlay()
    status.finish_on_exit("The screenshot stopped before it finished")

    # For CDP validation, we need a fixer instance
    fixer = None
    if validate and cdp_port:
        from .app_fixers import create_fixer
        fixer = create_fixer()  # page will be set during CDP validation

    last_verdict = None
    vision_budget = vision.Budget()
    all_fixes_applied: list[str] = []
    final_error_category: str | None = None

    for attempt in range(max_retries if validate else 1):
        # --- Capture ---
        status.update("working", "Taking a screenshot")
        with status.hide_for_capture():
            if validate:
                _capture_stable(mode, app_name, out, caption)
            else:
                _capture(mode, app_name, out, caption)

        # --- Validate file ---
        if not validate_image_file(out):
            raise CaptureError(f"Screenshot capture failed or produced invalid file: {out}")

        # --- Validation ---
        if not validate:
            status.update("done", f"Screenshot saved as {name}")
            return out

        print(f"  Validating screenshot (attempt {attempt+1}/{max_retries})...")

        # Build assertions list
        assertions: list[dict[str, Any]] = [{"kind": "no_error_phrase"}]
        if visual.baseline:
            regression: dict[str, Any] = {"baseline": visual.baseline}
            if visual.mask_regions:
                regression["mask_regions"] = [
                    list(region) for region in visual.mask_regions
                ]
            assertions.append({"kind": "visual_regression", "value": regression})
        if visual.roi:
            assertions.append({
                "kind": "roi_ocr",
                "value": {"roi": list(visual.roi), "expected": visual.expected_text},
            })

        # Run deterministic checks
        verdict = verifier.verify(out, assertions)

        # Run vision review in parallel (if enabled)
        if validate and vision.enabled():
            verdict = vision.review(out, verdict, budget=vision_budget)

        last_verdict = verdict

        # Print failed checks
        for check in verdict.checks:
            if not check.passed:
                print(f"    [{check.kind}] {check.reason}")

        # Determine error category from failed checks
        if not verdict.passed:
            from .error_detector import categorize_error
            category = categorize_error(" ".join(verdict.reasons))
            for check in verdict.checks:
                if not check.passed and check.kind in ("no_error_phrase", "ocr", "selector", "red_color"):
                    final_error_category = category if category != "unknown" else check.kind
                    break

        # CDP-based validation + fix (Electron apps)
        if cdp_port and fixer:
            cdp_clean = asyncio.run(validate_and_fix_cdp(
                app_name or "app", str(out), cdp_port, max_retries - attempt, fixer
            ))
            if cdp_clean:
                all_fixes_applied.extend(fixer.fixes_applied if hasattr(fixer, 'fixes_applied') else [])
            if cdp_clean and verdict.passed:
                write_evidence(out, app_name, verdict, final_error_category, all_fixes_applied, attempt)
                status.update("done", f"Screenshot saved as {name}")
                return out
            if attempt < max_retries - 1:
                time.sleep(2)
            continue

        if verdict.passed:
            write_evidence(out, app_name, verdict, final_error_category, all_fixes_applied, attempt)
            status.update("done", f"Screenshot saved as {name}")
            return out

        if app_name and final_error_category:
            try:
                from .app_fixers import fix_native_atspi
                fix = fix_native_atspi(app_name, final_error_category, out)
                if fix:
                    print(f"  Applied native fix: {fix}")
                    all_fixes_applied.append(fix)
                    time.sleep(1)
            except Exception as exc:  # noqa: BLE001 - a failed fix must not stop the loop
                print(f"  Native fix failed: {exc}")

        if attempt < max_retries - 1:
            print("  Retrying capture...")
            time.sleep(2)
            continue
        break

    if last_verdict is not None:
        write_evidence(out, app_name, last_verdict, final_error_category, all_fixes_applied, max_retries - 1)
    reason = f"Screenshot failed validation after {max_retries} attempts: {out}"
    if strict:
        status.update("error", "The screenshot did not pass the checks", step=None, total=None)
        raise RuntimeError(reason)
    print(f"  WARNING: {reason} (best effort, image kept)")
    status.update("done", "Screenshot saved (best effort)")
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
    parser.add_argument(
        "--caption",
        default=None,
        help="match this text in the window title (use with --auto)",
    )
    parser.add_argument(
        "--best-effort",
        action="store_true",
        help="keep the image when validation fails (not for reports)",
    )
    parser.add_argument(
        "--baseline",
        default=None,
        help="visual regression baseline name (stored in cache)",
    )
    parser.add_argument(
        "--roi",
        nargs=4,
        type=int,
        metavar=("X", "Y", "W", "H"),
        help="region of interest for OCR check (x y w h)",
    )
    parser.add_argument(
        "--expected-text",
        default=None,
        help="text expected in ROI (use with --roi)",
    )
    parser.add_argument(
        "--mask",
        nargs=4,
        type=int,
        action="append",
        metavar=("X", "Y", "W", "H"),
        help="region to ignore in visual regression (repeatable)",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    mode = "auto" if args.auto else "full" if args.full else "interactive"
    roi = tuple(args.roi) if args.roi else None
    masks = [tuple(region) for region in args.mask] if args.mask else None
    from .lock import desktop_lock
    try:
        with desktop_lock("screenshot"):
            shot(
                args.name,
                mode,
                args.auto,
                args.dir or Config.load().figures_dir,
                validate=args.validate,
                max_retries=args.max_retries,
                cdp_port=args.cdp_port,
                force=args.force,
                strict=not args.best_effort,
                caption=args.caption,
                visual=VisualChecks(
                    baseline=args.baseline,
                    roi=roi,
                    expected_text=args.expected_text,
                    mask_regions=masks,
                ),
            )
    except RuntimeError as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()