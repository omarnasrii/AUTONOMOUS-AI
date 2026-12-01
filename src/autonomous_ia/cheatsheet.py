"""Load machine-specific cheatsheet (not in repo)."""
import os
from pathlib import Path
from typing import Any

import yaml


def cheatsheet_path() -> Path:
    """Return the cheatsheet file path."""
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "autonomous-ia" / "cheatsheet.yaml"


def load_cheatsheet() -> dict[str, Any]:
    """Load machine-specific cheatsheet. Returns empty dict if not found."""
    path = cheatsheet_path()
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        # A broken cheatsheet must not stop a report.
        return {}
    return data if isinstance(data, dict) else {}


def get_app_config(app_name: str) -> dict[str, Any]:
    """Get configuration for a specific app from cheatsheet."""
    return load_cheatsheet().get(app_name, {})