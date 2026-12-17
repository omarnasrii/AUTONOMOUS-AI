"""Starter plans for common apps.

The cheatsheet holds machine facts (paths, containers, ports, window names).
A template holds the reusable step and proof recipe. Build a starter plan,
then edit it for the TP consignes.
"""
from __future__ import annotations

from .cheatsheet import get_app_config
from .plan import parse_plan

ALIASES = {"terminal": "konsole"}
TEMPLATE_APPS = ("browser", "konsole", "mysql-workbench", "packet-tracer")


def template_names() -> list[str]:
    return list(TEMPLATE_APPS)


def _normalize(app: str) -> str:
    key = ALIASES.get(app.strip().casefold(), app.strip().casefold())
    if key not in TEMPLATE_APPS:
        raise ValueError(
            f"no template for {app!r}. Use one of: {', '.join(TEMPLATE_APPS)}"
        )
    return key


def build_template(app: str, title: str | None = None) -> dict:
    """Return a valid starter plan dict for an app, filled from the cheatsheet."""
    key = _normalize(app)
    config = get_app_config(key)
    window = str(
        config.get("window_match") or config.get("app_name") or key
    )
    capture = f"capture-{key}"
    data = {
        "version": 1,
        "tp": {"title": title or f"TP {key}"},
        "apps": [{"name": key}],
        "consignes": [
            {
                "id": "1",
                "title": f"Capture {key}",
                "steps": [
                    {"action": "open", "app": key},
                    {"action": "focus", "app": key, "target": {"window": window}},
                    {"action": "wait", "timeout_s": 2, "app": key},
                    {
                        "action": "capture",
                        "app": key,
                        "name": capture,
                        "expect": [{"kind": "no_error_phrase"}],
                    },
                ],
                "evidence": [capture],
            }
        ],
    }
    parse_plan(data)
    return data
