"""Screenshot capture, coordinate registry, and screen-settle detection."""
from __future__ import annotations

import base64
import io
import os
import subprocess
import tempfile
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from . import windows

DIFF_SIZE = (160, 90)
PIXEL_DIFF_THRESHOLD = 12
CHANGE_FRACTION_THRESHOLD = 0.002
DETAIL_SIZE = (320, 180)
DETAIL_DIFF_THRESHOLD = 20
DETAIL_FRACTION_THRESHOLD = 0.001


@dataclass
class Shot:
    id: str
    png_bytes: bytes
    offset_x: float
    offset_y: float
    width: int
    height: int
    scale: float
    signature: np.ndarray
    window_title: str = ""
    timestamp: float = 0.0
    detail: np.ndarray | None = None

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        if x < 0 or y < 0 or x >= self.width or y >= self.height:
            raise ValueError(
                f"Point ({x}, {y}) is outside screenshot {self.id} ({self.width}x{self.height})"
            )
        return self.offset_x + x / self.scale, self.offset_y + y / self.scale

    def meta(self) -> dict:
        return {
            "screenshot_id": self.id,
            "offset_x": round(self.offset_x, 2),
            "offset_y": round(self.offset_y, 2),
            "width": self.width,
            "height": self.height,
            "scale": round(self.scale, 4),
            "window_title": self.window_title,
        }

    def image_b64(self) -> str:
        return base64.b64encode(self.png_bytes).decode("ascii")


def frame_signature(img: Image.Image) -> np.ndarray:
    gray = img.convert("L").resize(DIFF_SIZE, Image.Resampling.BILINEAR)
    return np.asarray(gray, dtype=np.int16)


def changed_fraction(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape:
        return 1.0
    diff = np.abs(a - b)
    return float(np.mean(diff > PIXEL_DIFF_THRESHOLD))


def detail_signature(img: Image.Image) -> np.ndarray:
    gray = img.convert("L").resize(DETAIL_SIZE, Image.Resampling.BILINEAR)
    return np.asarray(gray, dtype=np.int16)


def has_significant_change(a: np.ndarray, b: np.ndarray) -> bool:
    if a.shape != b.shape:
        return True
    mask = np.abs(a - b) > DETAIL_DIFF_THRESHOLD
    if mask.size == 0:
        return False
    if float(np.mean(mask)) >= DETAIL_FRACTION_THRESHOLD:
        return True
    if mask.shape[0] < 2 or mask.shape[1] < 2:
        return bool(mask.any())
    blocks = mask[:-1, :-1] & mask[1:, :-1] & mask[:-1, 1:] & mask[1:, 1:]
    return bool(blocks.any())


def capture_full_image() -> Image.Image:
    fd, path = tempfile.mkstemp(suffix=".png", prefix="dmcp_")
    os.close(fd)
    try:
        proc = subprocess.run(
            ["spectacle", "-b", "-n", "-f", "-o", path],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0 or not Path(path).is_file():
            raise RuntimeError(f"spectacle failed: {proc.stderr.strip()[:200]}")
        with Image.open(path) as img:
            return img.convert("RGB")
    finally:
        Path(path).unlink(missing_ok=True)


def _encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()


class ScreenshotStore:
    def __init__(self, max_items: int = 64):
        self.max_items = max_items
        self._items: OrderedDict[str, Shot] = OrderedDict()
        self._counter = 0

    def _next_id(self) -> str:
        self._counter += 1
        return f"s{self._counter}"

    def get(self, shot_id: str) -> Shot:
        shot = self._items.get(shot_id)
        if shot is None:
            raise ValueError(f"Unknown screenshot_id: {shot_id!r}. Take a new screenshot first.")
        return shot

    def latest(self) -> Shot | None:
        if not self._items:
            return None
        return next(reversed(self._items.values()))

    def capture_signature(self, logical_size: tuple[int, int] | None = None) -> np.ndarray:
        img = capture_full_image()
        return detail_signature(img)

    def _store_image(
        self,
        img: Image.Image,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        scale: float = 1.0,
        title: str = "",
        sig: np.ndarray | None = None,
    ) -> Shot:
        shot = Shot(
            id=self._next_id(),
            png_bytes=_encode_png(img),
            offset_x=offset_x,
            offset_y=offset_y,
            width=img.width,
            height=img.height,
            scale=scale,
            signature=sig if sig is not None else frame_signature(img),
            window_title=title,
            timestamp=time.time(),
            detail=detail_signature(img),
        )
        self._items[shot.id] = shot
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)
        return shot

    def capture(self, window: str | None = None, logical_size: tuple[int, int] | None = None) -> Shot:
        img = capture_full_image()
        full_w, full_h = img.size
        scale = 1.0
        if logical_size and logical_size[0] > 0:
            scale = full_w / logical_size[0]

        offset_x = 0.0
        offset_y = 0.0
        title = ""
        if window:
            info = windows.find_window(window)
            title = info.title
            left = max(0, round(info.x * scale))
            top = max(0, round(info.y * scale))
            right = min(full_w, round((info.x + info.width) * scale))
            bottom = min(full_h, round((info.y + info.height) * scale))
            if right <= left or bottom <= top:
                raise RuntimeError(f"Window {window!r} is outside the visible screen")
            img = img.crop((left, top, right, bottom))
            offset_x = left / scale
            offset_y = top / scale

        return self._store_image(img, offset_x=offset_x, offset_y=offset_y, scale=scale, title=title)

    def wait_settled(
        self,
        max_wait_s: float = 3.0,
        poll_s: float = 0.12,
        logical_size: tuple[int, int] | None = None,
    ) -> tuple[Shot, bool]:
        deadline = time.monotonic() + max_wait_s
        prev_img = capture_full_image()
        prev_sig = frame_signature(prev_img)
        settled = False
        while time.monotonic() < deadline:
            time.sleep(poll_s)
            curr_img = capture_full_image()
            curr_sig = frame_signature(curr_img)
            if changed_fraction(prev_sig, curr_sig) < CHANGE_FRACTION_THRESHOLD:
                prev_img = curr_img
                prev_sig = curr_sig
                settled = True
                break
            prev_img = curr_img
            prev_sig = curr_sig
        scale = 1.0
        if logical_size and logical_size[0] > 0:
            scale = prev_img.width / logical_size[0]
        return self._store_image(prev_img, scale=scale, sig=prev_sig), settled

    def wait_changed(
        self,
        base_sig: np.ndarray,
        max_wait_s: float = 3.0,
        poll_s: float = 0.12,
        logical_size: tuple[int, int] | None = None,
    ) -> tuple[Shot, bool]:
        deadline = time.monotonic() + max_wait_s
        curr_img = capture_full_image()
        curr_sig = frame_signature(curr_img)
        changed = False
        while time.monotonic() < deadline:
            if changed_fraction(base_sig, curr_sig) >= CHANGE_FRACTION_THRESHOLD:
                changed = True
                break
            time.sleep(poll_s)
            curr_img = capture_full_image()
            curr_sig = frame_signature(curr_img)
        scale = 1.0
        if logical_size and logical_size[0] > 0:
            scale = curr_img.width / logical_size[0]
        return self._store_image(curr_img, scale=scale, sig=curr_sig), changed
