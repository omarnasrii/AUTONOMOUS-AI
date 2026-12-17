"""Tesseract OCR wrapper.

Tesseract is the only supported OCR engine. Optional engines (PaddleOCR,
EasyOCR, docTR, OnnxTR) had no installable wheels on Python 3.15 and were
never used by the pipeline.

Preprocess with contrast only so thin glyphs stay intact. Tesseract uses its
default page segmentation so UI buttons on separate lines stay readable.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageEnhance

CACHE_VERSION = "v4"


@dataclass
class OCRResult:
    """Result from a single OCR engine."""
    engine: str
    text: str
    confidence: float
    regions: list[dict] = field(default_factory=list)  # [{bbox, text, conf}, ...]
    error: str | None = None


@dataclass
class EnsembleResult:
    """Merged result from all engines."""
    text: str
    confidence: float
    engine_results: list[OCRResult]
    regions: list[dict] = field(default_factory=list)


class OCREngine:
    """Base class for an OCR engine."""

    name: str = "base"
    available: bool = False

    def __init__(self, tesseract_cmd: str = "tesseract"):
        self.tesseract_cmd = tesseract_cmd

    def check_available(self) -> bool:
        """Check if engine dependencies are installed."""
        return self.available

    def run(self, image_path: str) -> OCRResult:
        """Run OCR on image. Must be implemented in subclasses."""
        raise NotImplementedError


class TesseractEngine(OCREngine):
    """Tesseract OCR engine."""

    name = "tesseract"

    def check_available(self) -> bool:
        if shutil.which(self.tesseract_cmd) is None:
            return False
        try:
            import subprocess
            proc = subprocess.run(
                [self.tesseract_cmd, "--list-langs"],
                capture_output=True, text=True, timeout=10, check=False
            )
            langs = set(proc.stdout.split())
            return {"eng", "fra"}.issubset(langs)
        except Exception:  # noqa: BLE001 - a probe failure means unavailable
            return False

    def run(self, image_path: str) -> OCRResult:
        import subprocess
        try:
            proc = subprocess.run(
                [self.tesseract_cmd, image_path, "stdout", "-l", "eng+fra", "tsv"],
                capture_output=True, timeout=30, check=False
            )
            if proc.returncode != 0:
                message = proc.stderr.decode("utf-8", errors="ignore").strip()[:200]
                return OCRResult(engine=self.name, text="", confidence=0.0, error=message)
            rows = [
                line.split("\t")
                for line in proc.stdout.decode("utf-8", errors="ignore").splitlines()
                if line.strip()
            ]
            if not rows or rows[0][0] != "level":
                # Fallback for an old tesseract that ignores the tsv config.
                return OCRResult(engine=self.name, text="\n".join(rows[0]) if rows else "",
                                 confidence=0.0)
            lines: dict[tuple, list[str]] = {}
            confs = []
            for row in rows[1:]:
                if len(row) < 12:
                    continue
                try:
                    conf = float(row[10])
                except ValueError:
                    continue
                word = row[11].strip()
                if not word:
                    continue
                if conf >= 0:
                    confs.append(conf)
                key = (row[1], row[2], row[3], row[4])
                lines.setdefault(key, []).append(word)
            text = "\n".join(" ".join(words) for words in lines.values())
            confidence = (sum(confs) / len(confs) / 100.0) if confs else 0.0
            return OCRResult(engine=self.name, text=text, confidence=confidence)
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=self.name, text="", confidence=0.0, error=str(exc))


class OCREnsemble:
    """Run the Tesseract engine and cache its result."""

    def __init__(
        self,
        tesseract_cmd: str = "tesseract",
        cache_dir: str | Path | None = None,
        min_confidence: float = 0.3,
    ):
        self.tesseract_cmd = tesseract_cmd
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.min_confidence = min_confidence
        engine = TesseractEngine(tesseract_cmd)
        self.available_engines = (
            {"tesseract": engine} if engine.check_available() else {}
        )
        print(
            f"[OCR Ensemble] Available engines: {list(self.available_engines.keys())}",
            file=sys.stderr,
        )

    def _image_hash(self, image_path: str) -> str:
        """Compute SHA256 of image file for caching."""
        return hashlib.sha256(Path(image_path).read_bytes()).hexdigest()

    def _cache_path(self, image_hash: str) -> Path | None:
        if not self.cache_dir:
            return None
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return self.cache_dir / f"{CACHE_VERSION}-{image_hash}.json"

    def _load_cache(self, image_hash: str) -> EnsembleResult | None:
        path = self._cache_path(image_hash)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            engine_results = [
                OCRResult(**r) for r in data.get("engine_results", [])
            ]
            return EnsembleResult(
                text=data["text"],
                confidence=data["confidence"],
                engine_results=engine_results,
                regions=data.get("regions", []),
            )
        except Exception:  # noqa: BLE001 - a bad cache entry is ignored
            return None

    def _save_cache(self, image_hash: str, result: EnsembleResult):
        path = self._cache_path(image_hash)
        if not path:
            return
        try:
            data = {
                "text": result.text,
                "confidence": result.confidence,
                "engine_results": [
                    {
                        "engine": r.engine,
                        "text": r.text,
                        "confidence": r.confidence,
                        "regions": r.regions,
                        "error": r.error,
                    }
                    for r in result.engine_results
                ],
                "regions": result.regions,
            }
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001, S110 - a failed cache write is ignored
            pass

    def _preprocess_image(self, image_path: str) -> Image.Image:
        """Keep thin glyphs intact with contrast only."""
        with Image.open(image_path) as opened:
            image = opened.convert("RGB")
            return ImageEnhance.Contrast(image).enhance(1.5)

    def _run_single(self, engine_name: str, engine: OCREngine, image_path: str) -> OCRResult:
        """Run a single engine with preprocessing."""
        try:
            im = self._preprocess_image(image_path)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                im.save(tmp.name, "PNG")
                try:
                    result = engine.run(tmp.name)
                finally:
                    os.unlink(tmp.name)
            return result
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=engine_name, text="", confidence=0.0, error=str(exc))

    def run(self, image_path: str) -> EnsembleResult:
        """Run the available engine and return the result."""
        image_hash = self._image_hash(image_path)
        cached = self._load_cache(image_hash)
        if cached:
            print(f"  [OCR] Cache hit for {image_hash[:16]}...", file=sys.stderr)
            return cached

        engine_results = [
            self._run_single(name, eng, image_path)
            for name, eng in self.available_engines.items()
        ]
        valid_results = [
            result for result in engine_results
            if result.confidence >= self.min_confidence and result.text
        ]

        if not valid_results:
            best = max(engine_results, key=lambda r: r.confidence) if engine_results else OCRResult(
                engine="none", text="", confidence=0.0, error="No engine available"
            )
            result = EnsembleResult(
                text=best.text,
                confidence=best.confidence,
                engine_results=engine_results,
            )
            self._save_cache(image_hash, result)
            return result

        best = max(valid_results, key=lambda r: r.confidence)
        confidence = sum(r.confidence for r in valid_results) / len(valid_results)
        result = EnsembleResult(
            text=best.text,
            confidence=confidence,
            engine_results=engine_results,
        )
        self._save_cache(image_hash, result)
        return result


def create_ensemble(
    tesseract_cmd: str = "tesseract",
    cache_dir: str | Path | None = None,
) -> OCREnsemble:
    """Factory to create an OCR ensemble with defaults."""
    return OCREnsemble(tesseract_cmd=tesseract_cmd, cache_dir=cache_dir)


async def run_ocr_ensemble_async(
    image_path: str,
    ensemble: OCREnsemble | None = None,
) -> EnsembleResult:
    """Async wrapper for OCR ensemble (runs in thread pool)."""
    if ensemble is None:
        ensemble = create_ensemble()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, ensemble.run, image_path)
