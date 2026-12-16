"""Scrub credentials from text before it is shown or logged.

Provider errors sometimes echo the request back. ``redact`` replaces configured
key values and common token shapes with ``[redacted]``. The pattern is from
Freefall's redact.py.
"""
from __future__ import annotations

import os
import re

MARK = "[redacted]"
_SECRET_SUFFIXES = ("_API_KEY", "_KEY", "_TOKEN", "_SECRET")
_MIN_SECRET_LEN = 8
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE)
_QUERY = re.compile(r"([?&](?:key|api_key|token)=)[^&\s]+", re.IGNORECASE)
_KEY_SHAPE = re.compile(r"\b(?:sk|pk|rk|ghp|gho|xai)-[A-Za-z0-9_\-]{8,}\b")


def secrets_from_env(environ: dict[str, str] | None = None) -> list[str]:
    env = os.environ if environ is None else environ
    return [
        value
        for name, value in env.items()
        if name.endswith(_SECRET_SUFFIXES) and len(value) >= _MIN_SECRET_LEN
    ]


def redact(text: str, secrets: list[str] | None = None) -> str:
    if not text:
        return text
    if secrets is None:
        secrets = secrets_from_env()
    for value in secrets:
        if value and len(value) >= _MIN_SECRET_LEN:
            text = text.replace(value, MARK)
    text = _BEARER.sub(lambda match: match.group(1) + MARK, text)
    text = _QUERY.sub(lambda match: match.group(1) + MARK, text)
    text = _KEY_SHAPE.sub(MARK, text)
    return text
