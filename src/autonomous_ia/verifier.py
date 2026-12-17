"""Deterministic checks on a captured figure.

No model is involved. A figure passes only when every check passes. OCR is
required when a text check runs, and a missing OCR tool is a failure, not a
silent pass.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageStat

from .evidence import Check, Verdict
from .ocr_ensemble import OCREnsemble, create_ensemble
from .patterns import COMPILED_PATTERNS

OCR_LANGS = "eng+fra"
DEFAULT_MIN_WIDTH = 200
DEFAULT_MIN_HEIGHT = 120

# Global OCR ensemble instance (lazy initialization)
_OCR_ENSEMBLE: OCREnsemble | None = None

# Visual regression baseline cache
_VISUAL_BASELINE_DIR = Path.home() / ".cache" / "autonomous-ia" / "visual-baselines"


def sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ocr_problem(tesseract_cmd: str = "tesseract") -> str | None:
    """Return a reason when OCR cannot run with English and French."""
    if shutil.which(tesseract_cmd) is None:
        return f"{tesseract_cmd} not found. Install tesseract."
    try:
        proc = subprocess.run(  # nosemgrep - tesseract runs with a fixed argument list
            [tesseract_cmd, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return f"tesseract failed: {exc}"
    langs = set(proc.stdout.split())
    missing = {"eng", "fra"} - langs
    if missing:
        return f"tesseract language data missing: {', '.join(sorted(missing))}"
    return None


def _get_ensemble() -> OCREnsemble:
    """Get or create the global OCR ensemble."""
    global _OCR_ENSEMBLE
    if _OCR_ENSEMBLE is None:
        cache = Path(os.environ.get("AUTONOMOUS_IA_OCR_CACHE")
                     or Path.home() / ".cache" / "autonomous-ia" / "ocr")
        _OCR_ENSEMBLE = create_ensemble(cache_dir=cache)
    return _OCR_ENSEMBLE


def _vlm_ocr(path: str | Path) -> str | None:
    """Optional remote VLM transcription. Returns None when off or not set."""
    try:
        from . import vision
        return vision.read_text(path)
    except Exception:  # noqa: BLE001 - an optional call changes nothing on failure
        return None


def _ocr_text_cache_path(
    path: str | Path, tesseract_cmd: str = "tesseract"
) -> Path | None:
    try:
        digest = sha256(path)
    except OSError:
        return None
    base = Path(
        os.environ.get("AUTONOMOUS_IA_OCR_CACHE")
        or Path.home() / ".cache" / "autonomous-ia" / "ocr"
    )
    cmd_tag = hashlib.sha256(str(tesseract_cmd).encode("utf-8")).hexdigest()[:8]
    return base / "text" / f"{digest}.{OCR_LANGS}.{cmd_tag}.v4.txt"


def _ocr_text_uncached(path: str | Path, tesseract_cmd: str = "tesseract") -> str:
    # Try ensemble first
    with contextlib.suppress(Exception):
        ensemble = _get_ensemble()
        if ensemble.available_engines:
            result = ensemble.run(str(path))
            if result.text:
                text = result.text
                threshold = float(os.environ.get("VISION_OCR_MIN_CONFIDENCE", "0.5"))
                if result.confidence < threshold:
                    extra = _vlm_ocr(path)
                    if extra and extra.casefold() not in text.casefold():
                        text = text + "\n" + extra
                return text
    # Fallback to tesseract
    problem = ocr_problem(tesseract_cmd)
    if problem:
        raise RuntimeError(problem)
    try:
        proc = subprocess.run(  # nosemgrep - fixed tesseract argument list
            [tesseract_cmd, str(path), "-", "-l", OCR_LANGS],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise RuntimeError(f"tesseract failed: {exc}") from exc
    return proc.stdout.decode("utf-8", errors="ignore")


def ocr_text(path: str | Path, tesseract_cmd: str = "tesseract") -> str:
    """Read the text of an image using the OCR ensemble. Fallback to tesseract."""
    cache_path = _ocr_text_cache_path(path, tesseract_cmd)
    if cache_path is not None and cache_path.is_file():
        try:
            return cache_path.read_text(encoding="utf-8")
        except OSError:
            pass
    text = _ocr_text_uncached(path, tesseract_cmd)
    if cache_path is not None:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(text, encoding="utf-8")
        except OSError:
            pass
    return text


def ocr_text_ensemble(path: str | Path) -> tuple[str, float, list[dict]]:
    """Read text using OCR ensemble. Returns (text, confidence, regions)."""
    ensemble = _get_ensemble()
    if not ensemble.available_engines:
        raise RuntimeError("No OCR engines available")
    result = ensemble.run(str(path))
    return result.text, result.confidence, result.regions


def _ssim_compare(img1: Image.Image, img2: Image.Image) -> float:
    """Compute SSIM between two images. Returns score 0-1 (1 = identical)."""
    try:
        import numpy as np
        from skimage.metrics import structural_similarity
    except ImportError as exc:
        raise RuntimeError(
            "scikit-image is required for the visual regression check. "
            'Install it with: pip install -e ".[capture]"'
        ) from exc

    # Convert to grayscale arrays
    arr1 = np.array(img1.convert("L"), dtype=np.float32)
    arr2 = np.array(img2.convert("L"), dtype=np.float32)

    # Resize to match if different sizes
    if arr1.shape != arr2.shape:
        from PIL import Image as PILImage
        img2_resized = img2.resize(img1.size, PILImage.Resampling.LANCZOS)
        arr2 = np.array(img2_resized.convert("L"), dtype=np.float32)

    score = structural_similarity(arr1, arr2, data_range=255, gaussian_weights=True, sigma=1.5)
    return float(score)


def _save_diff(current_img: Image.Image, baseline_img: Image.Image,
               baseline_name: str, current_path: str | Path) -> Path | None:
    """Write a mask of changed pixels into the baseline cache. Return its path."""
    from PIL import ImageChops

    baseline = baseline_img.convert("RGB")
    current = current_img.convert("RGB")
    if baseline.size != current.size:
        baseline = baseline.resize(current.size, Image.Resampling.LANCZOS)
    diff = ImageChops.difference(current, baseline).convert("L")
    mask = diff.point(lambda value: 255 if value > 16 else 0)
    if mask.histogram()[255] == 0:
        return None
    out_dir = _VISUAL_BASELINE_DIR / "diffs"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = Path(baseline_name).name
    digest = hashlib.sha256(Path(current_path).read_bytes()).hexdigest()[:8]
    path = out_dir / f"{name}-{digest}.png"
    mask.save(path)
    return path


def check_visual_regression(
    current_path: str | Path,
    baseline_name: str,
    threshold: float = 0.95,
    mask_regions: list[tuple[int, int, int, int]] | None = None,
) -> tuple[bool, float, str | None]:
    """
    Compare current screenshot against a baseline using SSIM.

    Args:
        current_path: Path to current screenshot
        baseline_name: Name of baseline (stored in cache dir)
        threshold: SSIM threshold (0-1), fail if below
        mask_regions: List of (x, y, w, h) regions to ignore (dynamic content)

    Returns:
        (passed, ssim_score, reason)
    """
    baseline_dir = _VISUAL_BASELINE_DIR
    baseline_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = baseline_dir / f"{baseline_name}.png"

    if not baseline_path.exists():
        # No baseline - save current as baseline and pass
        import shutil
        shutil.copy2(current_path, baseline_path)
        return True, 1.0, "baseline created"

    try:
        with Image.open(current_path) as current_source, Image.open(baseline_path) as baseline_source:
            current_img = current_source.copy()
            baseline_img = baseline_source.copy()
            # Apply masks if provided
            if mask_regions:
                from PIL import ImageDraw
                draw_current = ImageDraw.Draw(current_img)
                draw_baseline = ImageDraw.Draw(baseline_img)
                for x, y, w, h in mask_regions:
                    # Fill with neutral gray
                    draw_current.rectangle([x, y, x + w, y + h], fill=(128, 128, 128))
                    draw_baseline.rectangle([x, y, x + w, y + h], fill=(128, 128, 128))

            score = _ssim_compare(current_img, baseline_img)
            passed = score >= threshold
            reason = None
            if not passed:
                reason = f"visual regression: SSIM {score:.4f} < {threshold}"
                diff = _save_diff(current_img, baseline_img, baseline_name, current_path)
                if diff is not None:
                    reason += f" (diff: {diff})"
            return passed, score, reason
    except Exception as exc:  # noqa: BLE001 - report the failed check
        return False, 0.0, f"visual regression check failed: {exc}"


def check_roi_ocr(
    path: str | Path,
    roi: tuple[int, int, int, int],  # x, y, w, h
    expected_text: str | None = None,
    forbidden_patterns: list[str] | None = None,
) -> tuple[bool, str, str | None]:
    """
    Run OCR on a specific region of interest.

    Args:
        path: Image path
        roi: Region (x, y, w, h)
        expected_text: Text that must be present in ROI
        forbidden_patterns: Patterns that must NOT be present

    Returns:
        (passed, extracted_text, reason)
    """
    try:
        with Image.open(path) as img:
            width, height = img.size
            x, y, w, h = (int(value) for value in roi)
            left = max(0, min(x, width))
            top = max(0, min(y, height))
            right = max(left, min(x + w, width))
            bottom = max(top, min(y + h, height))
            if right <= left or bottom <= top:
                return False, "", "ROI is outside the image"
            roi_img = img.crop((left, top, right, bottom))

        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            roi_img.save(tmp.name, "PNG")
            text, _, _ = ocr_text_ensemble(tmp.name)
            import os
            os.unlink(tmp.name)

        if expected_text and expected_text.casefold() not in text.casefold():
            return False, text, f"expected text not found in ROI: {expected_text!r}"

        if forbidden_patterns:
            import re
            for pattern in forbidden_patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    return False, text, f"forbidden pattern found in ROI: {pattern}"

        return True, text, None
    except Exception as exc:  # noqa: BLE001 - report the failed check
        return False, "", f"ROI OCR failed: {exc}"


def _assertion_parts(assertion) -> tuple[str, str | None]:
    """Accept a plan Assertion or a plain dict."""
    if isinstance(assertion, dict):
        return assertion.get("kind", ""), assertion.get("value")
    return getattr(assertion, "kind", ""), getattr(assertion, "value", None)


def verify(
    path: str | Path,
    assertions: list | tuple = (),
    window: str | None = None,
    min_width: int = DEFAULT_MIN_WIDTH,
    min_height: int = DEFAULT_MIN_HEIGHT,
    text: str | None = None,
) -> Verdict:
    """Run the checks. Return a verdict with every check and its reason.

    When ``text`` contains the app's own text, text checks use it and skip OCR.
    """
    path = Path(path)
    checks: list[Check] = []
    reasons: list[str] = []

    def add(kind: str, passed: bool, value: str | None = None, reason: str | None = None):
        checks.append(Check(kind=kind, passed=passed, value=value, reason=reason))
        if not passed and reason:
            reasons.append(reason)

    # 1. The file exists and decodes.
    valid = path.is_file() and path.stat().st_size > 0
    image = None
    if valid:
        try:
            with Image.open(path) as probe:
                probe.verify()
            with Image.open(path) as image_file:
                image = image_file.convert("RGB")
        except Exception as exc:  # noqa: BLE001 - Pillow raises several error types
            valid = False
            add("file_valid", False, str(path), f"invalid image: {exc}")
    if not checks:
        add("file_valid", valid, str(path), None if valid else "file is missing or empty")
    if not valid or image is None:
        return Verdict("fail", checks, reasons)

    # 2. Size. A cropped title bar or a thumbnail is not proof.
    width, height = image.size
    large = width >= min_width and height >= min_height
    add(
        "min_size",
        large,
        f"{width}x{height}",
        None if large else f"image is too small: {width}x{height}",
    )

    # 3. Not blank. A flat frame proves nothing.
    stddev = ImageStat.Stat(image).stddev
    spread = sum(stddev) / len(stddev)
    not_blank = spread >= 1.0
    add(
        "not_blank",
        not_blank,
        f"stddev={spread:.2f}",
        None if not_blank else "image is blank or nearly blank",
    )

    # 4. The requested checks.
    app_text = text.strip() if isinstance(text, str) and text.strip() else None
    ocr_value = None
    for assertion in assertions:
        kind, value = _assertion_parts(assertion)
        if kind == "file_valid" or kind == "min_size" or kind == "not_blank":
            continue
        elif kind == "window_title":
            matched = window is not None and (value or "").casefold() in window.casefold()
            add(
                "window_title",
                matched,
                window,
                None if matched else f"window title {window!r} does not contain {value!r}",
            )
        elif kind in ("text_present", "no_error_phrase"):
            if app_text is None and ocr_value is None:
                try:
                    ocr_value = ocr_text(path)
                except RuntimeError as exc:
                    add(kind, False, value, str(exc))
                    continue
            text_source = app_text if app_text is not None else (ocr_value or "")
            if kind == "text_present":
                found = (value or "").casefold() in text_source.casefold()
                add(
                    kind,
                    found,
                    value,
                    None if found else f"text not found: {value!r}",
                )
            else:
                hits = sorted({m.group() for p in COMPILED_PATTERNS for m in p.finditer(text_source)})
                add(
                    kind,
                    not hits,
                    value,
                    None if not hits else f"error phrase found: {', '.join(hits[:5])}",
                )
        elif kind == "visual_regression":
            # value: {"baseline": "name", "threshold": 0.95, "mask_regions": [[x,y,w,h],...]}
            if isinstance(value, dict):
                baseline = value.get("baseline", "default")
                threshold = value.get("threshold", 0.95)
                mask_regions = value.get("mask_regions")
            else:
                baseline = value or "default"
                threshold = 0.95
                mask_regions = None
            passed, score, reason = check_visual_regression(path, baseline, threshold, mask_regions)
            add("visual_regression", passed, f"SSIM={score:.4f}", reason)
        elif kind == "roi_ocr":
            # value: {"roi": [x,y,w,h], "expected": "text", "forbidden": ["pattern1", "pattern2"]}
            if not isinstance(value, dict):
                add("roi_ocr", False, None, "roi_ocr needs a dict value")
                continue
            roi = tuple(value.get("roi", [0, 0, 100, 100]))
            expected = value.get("expected")
            forbidden = value.get("forbidden")
            passed, extracted, reason = check_roi_ocr(path, roi, expected, forbidden)
            add("roi_ocr", passed, extracted[:100] if extracted else "", reason)
        else:
            add(kind, False, value, f"unknown assertion {kind!r}")

    status = "pass" if all(check.passed for check in checks) else "fail"
    return Verdict(status, checks, reasons)
