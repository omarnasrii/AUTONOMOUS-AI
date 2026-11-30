"""Start a compte-rendu from the packaged template.

Creates <slug>-<date>.md and a matching <slug>-<date>-capture.sh in the
current directory, then opens both in an editor.
"""
import re
import shutil
import subprocess
import sys
from datetime import date
from importlib.resources import files
from pathlib import Path

from .config import Config

CAPTURE = """#!/usr/bin/env bash
# capture.sh - regenerate all figures for this report.
# Usage: ./capture.sh
set -euo pipefail

# Example figure captures (uncomment and edit as needed):
# ./scripts/shot figure1
# ./scripts/shot --full figure2
# ./scripts/shot --auto konsole figure3

echo "Edit this file to add your figure captures, then run it."
"""


def slugify(title):
    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')


def _open_editor(*paths):
    editor = Config.load().editor
    if editor and shutil.which(editor):
        subprocess.run([editor, *paths], check=False)
    elif shutil.which("flatpak") and subprocess.run(
        ["flatpak", "info", "com.visualstudio.code"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0:
        subprocess.Popen(
            ["flatpak", "run", "com.visualstudio.code", *paths],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        for path in paths:
            subprocess.run(["xdg-open", path], check=False, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    title = argv[0] if argv else "Nouveau TP"
    today = date.today().isoformat()
    stem = f"{slugify(title) or 'tp'}-{today}"
    md, capture = Path(f"{stem}.md"), Path(f"{stem}-capture.sh")

    if md.exists():
        sys.exit(f"already exists: {md}")

    template = files("autonomous_ia").joinpath("templates/report.md").read_text(encoding="utf-8")
    text = re.sub(r'^title:.*$', lambda _: f'title: {title}', template, count=1, flags=re.MULTILINE)
    text = re.sub(r'^date:.*$', lambda _: f'date: {today}', text, count=1, flags=re.MULTILINE)
    md.write_text(text, encoding="utf-8")

    capture.write_text(CAPTURE, encoding="utf-8")
    capture.chmod(0o755)

    print(md)
    print(capture)
    _open_editor(str(md), str(capture))


if __name__ == '__main__':
    main()
