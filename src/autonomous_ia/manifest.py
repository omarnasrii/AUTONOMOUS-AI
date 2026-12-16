"""Run manifest: what ran, what it produced, and how to check it again."""
from __future__ import annotations

import json
from pathlib import Path

from .verifier import sha256

REQUIRED = ("version", "title", "started_at", "duration_s", "actions", "figures")


def write_manifest(path: str | Path, data: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_manifest(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError("run manifest: the root must be an object")
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ValueError("run manifest: missing " + ", ".join(missing))
    return data


def verify_manifest(path: str | Path, report_dir: str | Path | None = None) -> list[str]:
    """Re-check a run. Return the problems. Empty means the run is intact."""
    data = read_manifest(path)
    root = Path(report_dir) if report_dir else Path(path).parent
    problems = []

    for figure in data.get("figures", []):
        name = figure.get("figure")
        if not name:
            problems.append("a figure entry has no name")
            continue
        image = root / "figures" / f"{name}.png"
        if not image.is_file():
            problems.append(f"{name}: figure file is missing")
            continue
        recorded = figure.get("sha256")
        if recorded and sha256(image) != recorded:
            problems.append(f"{name}: the file changed since the run")

    for action in data.get("actions", []):
        if "kind" not in action:
            problems.append("an action entry has no kind")

    return problems
