"""One thin client for OpenAI-compatible chat endpoints.

vision.py and the planner share this client. Keys come from the environment at
call time and are never written to disk.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request
from dataclasses import dataclass

from .redact import redact


@dataclass(frozen=True)
class Config:
    url: str
    key: str
    model: str


def config_from_env(prefix: str = "VISION") -> Config | None:
    """Read {prefix}_API_URL, {prefix}_API_KEY, and {prefix}_MODEL."""
    url = os.environ.get(f"{prefix}_API_URL", "").rstrip("/")
    key = os.environ.get(f"{prefix}_API_KEY", "")
    model = os.environ.get(f"{prefix}_MODEL", "")
    if not (url and key and model):
        return None
    return Config(url=url, key=key, model=model)


def chat(config: Config, prompt: str, image: bytes | None = None,
         timeout: float = 60) -> str:
    """Send one prompt to the chat endpoint and return the answer text."""
    messages: list[dict] = []
    if image is None:
        messages = [{"role": "user", "content": prompt}]
    else:
        messages = [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(image).decode()
            }},
        ]}]
    payload = {"model": config.model, "messages": messages}
    request = urllib.request.Request(
        f"{config.url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {config.key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except Exception as exc:  # noqa: BLE001 - any transport failure gets a redacted message
        raise RuntimeError(redact(f"model request failed: {exc}")) from None
    return data["choices"][0]["message"]["content"]
