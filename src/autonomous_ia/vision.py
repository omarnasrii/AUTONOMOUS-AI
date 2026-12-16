"""Optional vision check. The deterministic checks keep the final say.

The model can only add a failure. A deterministic failure is never overridden.
The feature is off unless ``AUTONOMOUS_IA_VISION=1`` and a provider is set:

    VISION_API_URL  OpenAI-compatible base URL (without /chat/completions)
    VISION_API_KEY  token
    VISION_MODEL    model name

The answer is cached by image hash, so a retry costs nothing.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .evidence import Check, Verdict
from .verifier import sha256

PROMPT = (
    "Look at this screenshot of a desktop application. "
    "Does it show an error dialog or an error message? "
    'Answer with JSON only: {"error": true or false, "reason": "short text"}'
)
OCR_PROMPT = (
    "Transcribe all visible text in this screenshot exactly, in reading order. "
    "Output only the text. Do not add commentary."
)


@dataclass
class Budget:
    max_calls: int = 20
    calls: int = 0

    def take(self) -> bool:
        if self.calls >= self.max_calls:
            return False
        self.calls += 1
        return True


def enabled() -> bool:
    return os.environ.get("AUTONOMOUS_IA_VISION") == "1"


def provider():
    """Return a callable that sends image bytes and returns the model text."""
    return provider_for(PROMPT)


def provider_for(prompt: str):
    """Return a provider for a custom prompt. None when the config is missing."""
    url = os.environ.get("VISION_API_URL", "").rstrip("/")
    key = os.environ.get("VISION_API_KEY", "")
    model = os.environ.get("VISION_MODEL", "")
    if not (url and key and model):
        return None

    def ask(image: bytes) -> str:
        payload = {
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {
                        "url": "data:image/png;base64," + base64.b64encode(image).decode()
                    }},
                ],
            }],
        }
        request = urllib.request.Request(
            f"{url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.load(response)
        return data["choices"][0]["message"]["content"]

    return ask


def _parse(answer: str) -> dict | None:
    start = answer.find("{")
    end = answer.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(answer[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("error"), bool):
        return None
    return data


def _cache_path(path: Path) -> Path:
    root = Path(os.environ.get(
        "VISION_CACHE", Path.home() / ".cache" / "autonomous-ia" / "vision"
    ))
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{sha256(path)}.json"


def review(path: str | Path, verdict: Verdict, ask=None,
           budget: Budget | None = None, cache_dir: str | Path | None = None) -> Verdict:
    """Add a vision check to a passing verdict. A failed verdict never changes."""
    if not verdict.passed:
        return verdict
    ask = ask or provider()
    if ask is None:
        return verdict
    budget = budget or Budget()
    if not budget.take():
        return verdict

    path = Path(path)
    try:
        if cache_dir:
            cache = Path(cache_dir) / f"{sha256(path)}.json"
            cache.parent.mkdir(parents=True, exist_ok=True)
        else:
            cache = _cache_path(path)
    except OSError:
        return verdict

    data = None
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
    if data is None:
        try:
            answer = ask(path.read_bytes())
        except Exception:  # noqa: BLE001 - an optional check must not crash
            return verdict
        data = _parse(answer)
        if data is None:
            return verdict
        try:
            cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    if data.get("error"):
        reason = str(data.get("reason", "an error is visible"))[:200]
        verdict.checks.append(Check("vision_error", False, reason=reason))
        verdict.reasons.append(f"vision: {reason}")
        verdict.status = "fail"
    else:
        verdict.checks.append(Check("vision_error", True))
    return verdict


def _cache_dir(cache_dir) -> Path:
    root = Path(cache_dir) if cache_dir else Path(os.environ.get(
        "VISION_CACHE", Path.home() / ".cache" / "autonomous-ia" / "vision"
    ))
    root.mkdir(parents=True, exist_ok=True)
    return root


def _ask_cached(cache_file: Path, ask, image: bytes) -> str | None:
    if cache_file.is_file():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8")).get("text")
        except (OSError, json.JSONDecodeError):
            pass
    try:
        text = (ask(image) or "").strip()
    except Exception:  # noqa: BLE001 - a failed optional call changes nothing
        return None
    if not text:
        return None
    try:
        cache_file.write_text(json.dumps({"text": text}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return text


def read_text(path: str | Path, ask=None, cache_dir=None) -> str | None:
    """Transcribe text with a remote VLM. Off unless enabled and configured."""
    if ask is None:
        if not enabled():
            return None
        ask = provider_for(OCR_PROMPT)
        if ask is None:
            return None
    path = Path(path)
    cache_file = _cache_dir(cache_dir) / f"{sha256(path)}.ocr.json"
    return _ask_cached(cache_file, ask, path.read_bytes())


def pick_button(path: str | Path, names: list[str], ask=None, cache_dir=None) -> str | None:
    """Pick one button name from ``names`` with a remote VLM. Return None on no match."""
    if not names:
        return None
    if ask is None:
        if not enabled():
            return None
        prompt = (
            "Look at this screenshot of an application dialog. "
            "Which one of these buttons dismisses or fixes the error? "
            f"Choose one from this list: {', '.join(names)}. "
            'If none match, answer NONE. Answer with the button name only.'
        )
        ask = provider_for(prompt)
        if ask is None:
            return None
    path = Path(path)
    names_hash = hashlib.sha256(",".join(names).encode("utf-8")).hexdigest()[:8]
    key = _cache_dir(cache_dir) / f"{sha256(path)}.{names_hash}.button.json"
    answer = _ask_cached(key, ask, path.read_bytes())
    if not answer:
        return None
    lowered = answer.casefold()
    for name in names:
        if name.casefold() == lowered or name.casefold() in lowered:
            return name
    return None
