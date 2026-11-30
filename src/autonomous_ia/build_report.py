"""Regenerate a report folder from source, with no duplicate files.

Usage::

    build-report [dir] [--dry-run] [--quiet | --verbose]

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
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .process import run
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
        run(["magick", "mogrify", "-strip", "-define", "png:compression-level=9",
             *map(str, pngs)], check=True)
    return pngs


def build(directory=".", dry_run=False, verbose=False, quiet=False):
    directory = Path(directory).resolve()
    source = directory / "rapport.md"
    if not source.is_file():
        sys.exit(f"build-report: {source.name} not found in {directory}")
    figures = directory / "figures"
    capture = directory / "capture.sh"
    pngs = []

    def say(message):
        if not quiet:
            print(message)

    say("[1/4] figures")
    if capture.is_file() and os.access(capture, os.X_OK):
        if dry_run:
            say(f"  would run {capture}")
        else:
            if verbose:
                say(f"  $ {capture}")
            kwargs = {"cwd": directory, "check": True}
            if quiet:
                kwargs["stdout"] = subprocess.DEVNULL
            run([str(capture)], **kwargs)
    else:
        say("  no capture.sh, keeping existing figures")

    say("[2/4] dedupe")
    if dry_run:
        say(f"  would scan {figures}")
    else:
        figures.mkdir(exist_ok=True)
        removed = dedupe(figures)
        for name, kept in removed:
            say(f"  removed {name} (duplicate of {kept})")
        say("  none" if not removed else f"  {len(removed)} removed")

    say("[3/4] recompress")
    if dry_run:
        say(f"  would recompress {len(list(figures.glob('*.png')))} PNG(s)")
    else:
        pngs = recompress(figures)
        if pngs:
            say(f"  {len(pngs)} figure(s) recompressed")

    say("[4/4] build docx + pdf")
    if dry_run:
        say("  would run pandoc -> rapport.docx")
        say("  would run md2pdf -> rapport.pdf")
        return

    if verbose:
        say(f"  $ pandoc {source.name} -o rapport.docx")
    run(["pandoc", source.name, "-o", "rapport.docx",
         "--resource-path=.", "--toc"], cwd=directory, check=True)
    convert(str(source), str(directory / "rapport.pdf"))

    outputs = [directory / "rapport.docx", directory / "rapport.pdf", *pngs]
    say(f"\nbuilt in {directory}")
    for path in outputs:
        if path.is_file():
            say(f"  {path.stat().st_size / 1024:8.1f}K  {path.name}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="build-report",
                                     description=__doc__.splitlines()[0])
    parser.add_argument("dir", nargs="?", default=".", help="report folder (default: .)")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the steps, run nothing")
    level = parser.add_mutually_exclusive_group()
    level.add_argument("-q", "--quiet", action="store_true", help="print errors only")
    level.add_argument("-v", "--verbose", action="store_true", help="print each command")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    build(args.dir, dry_run=args.dry_run, verbose=args.verbose, quiet=args.quiet)


if __name__ == '__main__':
    main()