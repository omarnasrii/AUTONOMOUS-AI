"""Start a compte-rendu from the packaged template.

Creates <slug>-<date>.md and a matching <slug>-<date>-capture.sh in the
current directory, then opens both in an editor.
"""
import argparse
import json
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
# autonomous-shot figure1
# autonomous-shot --full figure2
# autonomous-shot --auto konsole figure3
# autonomous-shot --auto mysql-workbench figure4 --validate --cdp-port 9222
# autonomous-shot --auto packet-tracer figure5 --validate --cdp-port 9223

echo "Edit this file to add your figure captures, then run it."
"""


def slugify(title):
    import unicodedata
    # Normalize accents (NFKD) and remove non-ASCII
    title = unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')


def _open_editor(*paths):
    editor = Config.load().editor
    editor_path = shutil.which(editor) if editor else None
    if editor_path:
        subprocess.run(  # nosemgrep - editor from the user config
            [editor_path, *paths], check=False
        )
        return
    flatpak = shutil.which("flatpak")
    if flatpak and subprocess.run(  # nosemgrep - fixed flatpak arguments
        [flatpak, "info", "com.visualstudio.code"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0:
        subprocess.Popen(  # nosemgrep - fixed flatpak arguments
            [flatpak, "run", "com.visualstudio.code", *paths],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return
    opener = shutil.which("xdg-open")
    if opener is None:
        print("xdg-open not found. Open the files manually.", file=sys.stderr)
        return
    for path in paths:
        subprocess.run(  # nosemgrep - fixed desktop opener
            [opener, path], check=False, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="new-report", description=__doc__.splitlines()[0])
    parser.add_argument("title", nargs="?", default="Nouveau TP", help="Report title (default: Nouveau TP)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    title = args.title
    today = date.today().isoformat()
    stem = f"{slugify(title) or 'tp'}-{today}"
    md, capture = Path(f"{stem}.md"), Path(f"{stem}-capture.sh")

    if md.exists():
        sys.exit(f"already exists: {md}")

    template = files("autonomous_ia").joinpath("templates/report.md").read_text(encoding="utf-8")
    # Use json.dumps to safely escape title for YAML (handles colons, quotes, etc.)
    safe_title = json.dumps(title, ensure_ascii=False)
    text = re.sub(r'^title:.*$', lambda _: f'title: {safe_title}', template, count=1, flags=re.MULTILINE)
    text = re.sub(r'^date:.*$', lambda _: f'date: {today}', text, count=1, flags=re.MULTILINE)
    md.write_text(text, encoding="utf-8")

    capture.write_text(CAPTURE, encoding="utf-8")
    capture.chmod(0o755)

    print(md)
    print(capture)
    _open_editor(str(md), str(capture))


if __name__ == '__main__':
    main()
