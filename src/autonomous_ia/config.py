"""User configuration for the toolkit.

The config file is optional. The toolkit uses the default values when the file
is absent. The file location is
``$XDG_CONFIG_HOME/autonomous-ia/config.yaml``, or the same path under
``~/.config``.

The file holds keys with the same names as the fields of :class:`Config`.
The loader ignores other keys.
"""
import os
from dataclasses import dataclass, fields
from pathlib import Path

import yaml


def config_path():
    """Return the config file path."""
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "autonomous-ia" / "config.yaml"


@dataclass
class Config:
    """Toolkit settings."""

    figures_dir: str = "figures"
    editor: str = "code"

    @classmethod
    def load(cls):
        """Return the configuration. Use defaults when the file is absent."""
        path = config_path()
        if not path.exists():
            return cls()
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})
