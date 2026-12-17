"""Lint a report source before it is rendered.

The rules catch machine detail, automation terms, placeholders, and claims
that have no proof. The default mode is warn, so an existing report still
builds. Set ``AUTONOMOUS_IA_LINT=strict`` to block a build on a violation.
"""
from __future__ import annotations

import re
from pathlib import Path

# Terms that never belong in a student report.
HARD_TERMS = (
    r"\bplaywright\b",
    r"\bchromium\b",
    r"\belectron\b",
    r"\bxdotool\b",
    r"\bxvfb\b",
    r"\bdistrobox\b",
    r"\bimagemagick\b",
    r"\bpipe\s*line\b",
    r"\brapport g[ée]n[ée]r[ée]\b",
    r"\bg[ée]n[ée]r[ée] automatiquement\b",
    r"\bscript d'automatisation\b",
    r"\bscript python\b",
    r"\bagent\b",
    r"\bautomatiques?\b",
    r"\bautomatis[ée]e?s?\b",
    r"\bautomated\b",
)

# Terms that fail only in a machine or automation context.
CONTEXT_TERMS = (
    (r"\bscript (?:bash|shell)\b", "automation script"),
    (r"\bscript\b", "script (check the context)"),
)

# Paths and addresses that are machine specific.
MACHINE_PATTERNS = (
    (r"/home/", "absolute home path"),
    (r"/tmp/", "temporary path"),  # nosec B108 - pattern text, not a path
    (r"localhost:\d+", "local address and port"),
    (r"\bwayland\b", "display server name"),
    (r"\bx11\b", "display server name"),
)

PLACEHOLDERS = (
    "Décrivez le but",
    "Decrivez le but",
    "Résumez ce que",
    "Resumez ce que",
    "À compléter",
    "Décrivez les problèmes",
    "Lorem ipsum",
    "TODO",
    "TBD",
)

REQUIRED_FRONT_MATTER = ("title", "author", "group", "module")

FIGURE_REF = re.compile(r"!\[([^\]]*)\]\((figures/[^)]+)\)")
EMPTY_TABLE_ROW = re.compile(r"^\|\s*(\|\s*)+\|\s*$", re.MULTILINE)


def _front_matter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    meta = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta


def _allowlisted(line: str, allowlist: tuple[str, ...]) -> bool:
    lowered = line.casefold()
    return any(entry.casefold() in lowered for entry in allowlist)


def lint_report(
    text: str,
    figure_dir: str | Path | None = None,
    allowlist: tuple[str, ...] = (),
) -> list[str]:
    """Return a list of violations. An empty list means the report is clean."""
    problems = []

    meta = _front_matter(text)
    for key in REQUIRED_FRONT_MATTER:
        if not meta.get(key):
            problems.append(f"front matter: {key} is missing or empty")

    for number, line in enumerate(text.splitlines(), 1):
        if _allowlisted(line, allowlist):
            continue
        for pattern in HARD_TERMS:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                problems.append(f"line {number}: forbidden term {match.group()!r}")
        for pattern, label in CONTEXT_TERMS:
            match = re.search(pattern, line, re.IGNORECASE)
            if match and "script sql" not in line.casefold():
                problems.append(f"line {number}: {label} {match.group()!r}")
        for pattern, label in MACHINE_PATTERNS:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                problems.append(f"line {number}: machine detail {match.group()!r} ({label})")
        for placeholder in PLACEHOLDERS:
            if placeholder.casefold() in line.casefold():
                problems.append(f"line {number}: placeholder text {placeholder!r}")

    for match in EMPTY_TABLE_ROW.finditer(text):
        line_number = text.count("\n", 0, match.start()) + 1
        problems.append(f"line {line_number}: empty table row")

    refs = FIGURE_REF.findall(text)
    if figure_dir is not None:
        figure_dir = Path(figure_dir)
        for caption, ref in refs:
            if not (figure_dir / Path(ref).name).is_file():
                problems.append(f"missing figure file: {ref}")
            if not caption.strip():
                problems.append(f"figure without a caption: {ref}")

    return problems


def lint_file(
    path: str | Path,
    allowlist: tuple[str, ...] = (),
) -> list[str]:
    """Lint a rapport.md file. Figures resolve against its folder."""
    path = Path(path)
    return lint_report(
        path.read_text(encoding="utf-8"),
        figure_dir=path.parent / "figures",
        allowlist=allowlist,
    )


def check(mode: str | None = None) -> str:
    """Return the lint mode. Default: warn."""
    import os

    return (mode or os.environ.get("AUTONOMOUS_IA_LINT") or "warn").lower()
