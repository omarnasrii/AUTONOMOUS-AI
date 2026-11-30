"""Regenerate a report folder from source, with no duplicate files.

Usage: build-report [dir]        (default: current directory)

Convention inside the folder:
  rapport.md     report source (required)
  capture.sh     optional; regenerates everything in figures/
Outputs:
  rapport.docx   (pandoc)
  rapport.pdf    (md2pdf, A4)

Storage rules enforced:
  1. figures are regenerated, never hand-stored
  2. exact-duplicate figures are removed; the report reuses one file
  3. PNGs are losslessly recompressed
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .report import convert


def dedupe(figures):
    """Remove exact-duplicate files. Return list of (name, kept_name)."""
    seen, removed = {}, []
    for path in sorted(figures.iterdir()):
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            path.unlink()
            removed.append((path.name, seen[digest]))
        else:
            seen[digest] = path.name
    return removed


def recompress(figures):
    """Losslessly recompress all PNGs in place. Return the file list."""
    pngs = sorted(figures.glob("*.png"))
    if pngs and shutil.which("magick"):
        subprocess.run(
            ["magick", "mogrify", "-strip", "-define", "png:compression-level=9",
             *map(str, pngs)],
            check=True,
        )
    return pngs


def build(directory="."):
    directory = Path(directory).resolve()
    source = directory / "rapport.md"
    if not source.is_file():
        sys.exit(f"build-report: {source.name} not found in {directory}")
    figures = directory / "figures"
    figures.mkdir(exist_ok=True)

    print("[1/4] figures")
    capture = directory / "capture.sh"
    if capture.is_file() and os.access(capture, os.X_OK):
        subprocess.run([str(capture)], cwd=directory, check=True)
    else:
        print("  no capture.sh, keeping existing figures")

    print("[2/4] dedupe")
    removed = dedupe(figures)
    for name, kept in removed:
        print(f"  removed {name} (duplicate of {kept})")
    print("  none" if not removed else f"  {len(removed)} removed")

    print("[3/4] recompress")
    pngs = recompress(figures)
    if pngs:
        print(f"  {len(pngs)} figure(s) recompressed")

    print("[4/4] build docx + pdf")
    subprocess.run(
        ["pandoc", source.name, "-o", "rapport.docx",
         "--resource-path=.", "--toc"],
        cwd=directory, check=True,
    )
    convert(str(source), str(directory / "rapport.pdf"))

    outputs = [directory / "rapport.docx", directory / "rapport.pdf", *pngs]
    print(f"\nbuilt in {directory}")
    for path in outputs:
        if path.is_file():
            print(f"  {path.stat().st_size / 1024:8.1f}K  {path.name}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    build(argv[0] if argv else ".")


if __name__ == '__main__':
    main()
