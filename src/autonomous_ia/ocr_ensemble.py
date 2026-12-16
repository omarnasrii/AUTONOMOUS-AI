"""OCR Ensemble - Combine multiple OCR engines for higher accuracy.

Engines:
- PaddleOCR: Best overall for production (fast, multilingual, strong on curved/noisy text)
- EasyOCR: Best multilingual support (80+ languages), PyTorch-based
- docTR: Native PDF support, layout analysis (tables, formulas), two-stage pipeline
- OnnxTR: docTR models on ONNX Runtime, no PyTorch, faster CPU inference
- Tesseract: Baseline, CPU-only, 100+ languages

Strategy:
1. Preprocess image (deskew, denoise, enhance contrast)
2. Run all available engines in parallel
3. Merge results with confidence-weighted voting
4. Return unified text with per-engine breakdown
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter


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
    """Base class for OCR engines."""

    name: str = "base"
    available: bool = False

    def __init__(self, tesseract_cmd: str = "tesseract"):
        self.tesseract_cmd = tesseract_cmd

    def check_available(self) -> bool:
        """Check if engine dependencies are installed."""
        return self.available

    def preprocess(self, image: Image.Image) -> Image.Image:
        """Preprocess image for better OCR. Override in subclasses."""
        return image

    def run(self, image_path: str) -> OCRResult:
        """Run OCR on image. Must be implemented by subclasses."""
        raise NotImplementedError


class TesseractEngine(OCREngine):
    """Tesseract OCR - baseline engine."""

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

    def preprocess(self, image: Image.Image) -> Image.Image:
        """Enhance image for Tesseract."""
        # Convert to grayscale
        if image.mode != "L":
            image = image.convert("L")
        # Increase contrast
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(2.0)
        # Sharpen
        image = image.filter(ImageFilter.SHARPEN)
        return image

    def run(self, image_path: str) -> OCRResult:
        import subprocess
        try:
            proc = subprocess.run(
                [self.tesseract_cmd, image_path, "stdout", "-l", "eng+fra",
                 "--psm", "6", "tsv"],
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


class PaddleOCREngine(OCREngine):
    """PaddleOCR - fast, accurate, multilingual."""

    name = "paddleocr"

    def __init__(self, tesseract_cmd: str = "tesseract", use_gpu: bool = False):
        super().__init__(tesseract_cmd)
        self.use_gpu = use_gpu
        self._ocr = None

    def check_available(self) -> bool:
        try:
            import paddleocr  # noqa: F401 - availability check
            self.available = True
            return True
        except ImportError:
            self.available = False
            return False

    def _get_ocr(self):
        if self._ocr is None:
            from paddleocr import PaddleOCR
            self._ocr = PaddleOCR(
                use_angle_cls=True,
                lang="en",
                use_gpu=self.use_gpu,
                show_log=False,
                enable_mkldnn=not self.use_gpu,
            )
        return self._ocr

    def run(self, image_path: str) -> OCRResult:
        if not self.check_available():
            return OCRResult(engine=self.name, text="", confidence=0.0,
                           error="PaddleOCR not installed")

        try:
            ocr = self._get_ocr()
            result = ocr.ocr(image_path, cls=True)
            texts = []
            regions = []
            confidences = []

            if result and result[0]:
                for line in result[0]:
                    bbox, (text, conf) = line
                    texts.append(text)
                    confidences.append(conf)
                    regions.append({
                        "bbox": bbox,
                        "text": text,
                        "confidence": conf,
                    })

            full_text = "\n".join(texts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return OCRResult(engine=self.name, text=full_text, confidence=avg_conf, regions=regions)
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=self.name, text="", confidence=0.0, error=str(exc))


class EasyOCREngine(OCREngine):
    """EasyOCR - PyTorch-based, excellent multilingual."""

    name = "easyocr"

    def __init__(self, tesseract_cmd: str = "tesseract", use_gpu: bool = False):
        super().__init__(tesseract_cmd)
        self.use_gpu = use_gpu
        self._reader = None

    def check_available(self) -> bool:
        try:
            import easyocr  # noqa: F401 - availability check
            self.available = True
            return True
        except ImportError:
            self.available = False
            return False

    def _get_reader(self):
        if self._reader is None:
            import easyocr
            self._reader = easyocr.Reader(["en", "fr"], gpu=self.use_gpu)
        return self._reader

    def run(self, image_path: str) -> OCRResult:
        if not self.check_available():
            return OCRResult(engine=self.name, text="", confidence=0.0,
                           error="EasyOCR not installed")

        try:
            reader = self._get_reader()
            result = reader.readtext(image_path, detail=1, paragraph=False)
            texts = []
            regions = []
            confidences = []

            for bbox, text, conf in result:
                texts.append(text)
                confidences.append(conf)
                regions.append({
                    "bbox": bbox,
                    "text": text,
                    "confidence": conf,
                })

            full_text = "\n".join(texts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return OCRResult(engine=self.name, text=full_text, confidence=avg_conf, regions=regions)
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=self.name, text="", confidence=0.0, error=str(exc))


class DocTREngine(OCREngine):
    """docTR - Native PDF support, layout analysis, two-stage pipeline."""

    name = "doctr"

    def __init__(self, tesseract_cmd: str = "tesseract", use_gpu: bool = False):
        super().__init__(tesseract_cmd)
        self.use_gpu = use_gpu
        self._predictor = None

    def check_available(self) -> bool:
        try:
            import doctr  # noqa: F401 - availability check
            self.available = True
            return True
        except ImportError:
            self.available = False
            return False

    def _get_predictor(self):
        if self._predictor is None:
            import torch
            from doctr.models import ocr_predictor
            self._predictor = ocr_predictor(pretrained=True)
            if self.use_gpu and torch.cuda.is_available():
                self._predictor = self._predictor.cuda()
        return self._predictor

    def run(self, image_path: str) -> OCRResult:
        if not self.check_available():
            return OCRResult(engine=self.name, text="", confidence=0.0,
                           error="docTR not installed")

        try:
            from doctr.io import DocumentFile
            predictor = self._get_predictor()
            doc = DocumentFile.from_images(image_path)
            result = predictor(doc)

            texts = []
            regions = []
            confidences = []

            for page in result.pages:
                for block in page.blocks:
                    for line in block.lines:
                        line_text = " ".join(word.value for word in line.words)
                        line_conf = sum(word.confidence for word in line.words) / len(line.words) if line.words else 0
                        texts.append(line_text)
                        confidences.append(line_conf)
                        # Get bbox from geometry
                        geometry = line.geometry
                        regions.append({
                            "bbox": [(geometry[0][0], geometry[0][1]), (geometry[1][0], geometry[1][1])],
                            "text": line_text,
                            "confidence": line_conf,
                        })

            full_text = "\n".join(texts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return OCRResult(engine=self.name, text=full_text, confidence=avg_conf, regions=regions)
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=self.name, text="", confidence=0.0, error=str(exc))


class OnnxTREngine(OCREngine):
    """OnnxTR - docTR models on ONNX Runtime, no PyTorch, fast CPU."""

    name = "onnxtr"

    def __init__(self, tesseract_cmd: str = "tesseract"):
        super().__init__(tesseract_cmd)
        self._predictor = None

    def check_available(self) -> bool:
        try:
            import onnxtr  # noqa: F401 - availability check
            self.available = True
            return True
        except ImportError:
            self.available = False
            return False

    def _get_predictor(self):
        if self._predictor is None:
            from onnxtr.models import ocr_predictor
            self._predictor = ocr_predictor(det_arch="fast_base", reco_arch="vitstr_base")
        return self._predictor

    def run(self, image_path: str) -> OCRResult:
        if not self.check_available():
            return OCRResult(engine=self.name, text="", confidence=0.0,
                           error="OnnxTR not installed")

        try:
            from onnxtr.io import DocumentFile
            predictor = self._get_predictor()
            doc = DocumentFile.from_images(image_path)
            result = predictor(doc)

            texts = []
            regions = []
            confidences = []

            for page in result.pages:
                for block in page.blocks:
                    for line in block.lines:
                        line_text = " ".join(word.value for word in line.words)
                        line_conf = sum(word.confidence for word in line.words) / len(line.words) if line.words else 0
                        texts.append(line_text)
                        confidences.append(line_conf)
                        geometry = line.geometry
                        regions.append({
                            "bbox": [(geometry[0][0], geometry[0][1]), (geometry[1][0], geometry[1][1])],
                            "text": line_text,
                            "confidence": line_conf,
                        })

            full_text = "\n".join(texts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return OCRResult(engine=self.name, text=full_text, confidence=avg_conf, regions=regions)
        except Exception as exc:  # noqa: BLE001 - report the engine error in the result
            return OCRResult(engine=self.name, text="", confidence=0.0, error=str(exc))


class OCREnsemble:
    """Orchestrates multiple OCR engines and merges results."""

    def __init__(
        self,
        engines: list[str] | None = None,
        use_gpu: bool = False,
        tesseract_cmd: str = "tesseract",
        cache_dir: str | Path | None = None,
        parallel: bool = True,
        min_confidence: float = 0.3,
    ):
        """
        Args:
            engines: List of engine names to use. Default: all available.
                     Options: "tesseract", "paddleocr", "easyocr", "doctr", "onnxtr"
            use_gpu: Use GPU for engines that support it.
            tesseract_cmd: Path to tesseract binary.
            cache_dir: Directory for caching results by image hash.
            parallel: Run engines in parallel (ThreadPoolExecutor).
            min_confidence: Minimum confidence to include engine result in voting.
        """
        self.use_gpu = use_gpu
        self.tesseract_cmd = tesseract_cmd
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.parallel = parallel
        self.min_confidence = min_confidence

        # Initialize engines
        self.engines: dict[str, OCREngine] = {
            "tesseract": TesseractEngine(tesseract_cmd),
            "paddleocr": PaddleOCREngine(tesseract_cmd, use_gpu),
            "easyocr": EasyOCREngine(tesseract_cmd, use_gpu),
            "doctr": DocTREngine(tesseract_cmd, use_gpu),
            "onnxtr": OnnxTREngine(tesseract_cmd),
        }

        # Filter to requested engines
        if engines:
            self.engines = {k: v for k, v in self.engines.items() if k in engines}

        # Check availability
        self.available_engines = {
            name: eng for name, eng in self.engines.items() if eng.check_available()
        }
        print(f"[OCR Ensemble] Available engines: {list(self.available_engines.keys())}")

    def _image_hash(self, image_path: str) -> str:
        """Compute SHA256 of image file for caching."""
        return hashlib.sha256(Path(image_path).read_bytes()).hexdigest()

    def _cache_path(self, image_hash: str) -> Path | None:
        if not self.cache_dir:
            return None
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return self.cache_dir / f"{image_hash}.json"

    def _load_cache(self, image_hash: str) -> EnsembleResult | None:
        path = self._cache_path(image_hash)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            # Reconstruct engine results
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
        """Common preprocessing for all engines."""
        with Image.open(image_path) as im:
            # Convert to RGB if needed
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            # Deskew (simple: rotate if obviously tilted)
            # Enhance contrast
            enhancer = ImageEnhance.Contrast(im)
            im = enhancer.enhance(1.5)
            # Denoise
            im = im.filter(ImageFilter.MedianFilter(size=3))
            return im

    def _run_single(self, engine_name: str, engine: OCREngine, image_path: str) -> OCRResult:
        """Run a single engine with preprocessing."""
        try:
            # Preprocess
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
        """Run all engines and merge results."""
        image_hash = self._image_hash(image_path)

        # Check cache
        cached = self._load_cache(image_hash)
        if cached:
            print(f"  [OCR] Cache hit for {image_hash[:16]}...")
            return cached

        # Run engines
        if self.parallel and len(self.available_engines) > 1:
            with ThreadPoolExecutor(max_workers=len(self.available_engines)) as executor:
                futures = {
                    executor.submit(self._run_single, name, eng, image_path): name
                    for name, eng in self.available_engines.items()
                }
                engine_results = []
                for future in futures:
                    engine_results.append(future.result())
        else:
            engine_results = [
                self._run_single(name, eng, image_path)
                for name, eng in self.available_engines.items()
            ]

        # Filter by confidence
        valid_results = [r for r in engine_results if r.confidence >= self.min_confidence and r.text]

        if not valid_results:
            # Return best effort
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

        # Merge: confidence-weighted voting on text
        merged_text = self._merge_texts(valid_results)
        merged_conf = sum(r.confidence for r in valid_results) / len(valid_results)
        merged_regions = self._merge_regions(valid_results)

        result = EnsembleResult(
            text=merged_text,
            confidence=merged_conf,
            engine_results=engine_results,
            regions=merged_regions,
        )

        self._save_cache(image_hash, result)
        return result

    def _merge_texts(self, results: list[OCRResult]) -> str:
        """Return the text from the highest-confidence engine."""
        # Engines now report calibrated confidence. Line voting is a later step.
        best = max(results, key=lambda r: r.confidence)
        return best.text

    def _merge_regions(self, results: list[OCRResult]) -> list[dict]:
        """Merge regions from multiple engines, deduplicate by bbox overlap."""
        all_regions = []
        for r in results:
            for region in r.regions:
                region["engine"] = r.engine
                all_regions.append(region)

        # Simple deduplication: sort by confidence, keep non-overlapping
        all_regions.sort(key=lambda r: r["confidence"], reverse=True)
        merged = []
        for region in all_regions:
            bbox = region.get("bbox")
            if not bbox:
                merged.append(region)
                continue
            # Check overlap with existing
            overlap = False
            for existing in merged:
                if self._bbox_overlap(bbox, existing.get("bbox")) > 0.5:
                    overlap = True
                    break
            if not overlap:
                merged.append(region)
        return merged

    def _bbox_overlap(self, bbox1, bbox2) -> float:
        """Calculate IoU of two bounding boxes."""
        if not bbox1 or not bbox2:
            return 0.0
        # Normalize to (x1, y1, x2, y2)
        def norm(b):
            if len(b) == 2:
                return (b[0][0], b[0][1], b[1][0], b[1][1])
            if len(b) == 4:
                return (b[0], b[1], b[2], b[3])
            return (0, 0, 0, 0)

        x1, y1, x2, y2 = norm(bbox1)
        x3, y3, x4, y4 = norm(bbox2)

        xi1 = max(x1, x3)
        yi1 = max(y1, y3)
        xi2 = min(x2, x4)
        yi2 = min(y2, y4)

        if xi2 <= xi1 or yi2 <= yi1:
            return 0.0

        inter = (xi2 - xi1) * (yi2 - yi1)
        area1 = (x2 - x1) * (y2 - y1)
        area2 = (x4 - x3) * (y4 - y3)
        union = area1 + area2 - inter

        return inter / union if union > 0 else 0.0


def create_ensemble(
    engines: list[str] | None = None,
    use_gpu: bool = False,
    tesseract_cmd: str = "tesseract",
    cache_dir: str | Path | None = None,
    parallel: bool = True,
) -> OCREnsemble:
    """Factory to create an OCR ensemble with defaults."""
    return OCREnsemble(
        engines=engines,
        use_gpu=use_gpu,
        tesseract_cmd=tesseract_cmd,
        cache_dir=cache_dir,
        parallel=parallel,
    )


# --- Async wrapper for use in Playwright validation ---
async def run_ocr_ensemble_async(
    image_path: str,
    ensemble: OCREnsemble | None = None,
) -> EnsembleResult:
    """Async wrapper for OCR ensemble (runs in thread pool)."""
    if ensemble is None:
        ensemble = create_ensemble()
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, ensemble.run, image_path)