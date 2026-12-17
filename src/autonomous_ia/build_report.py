"""Regenerate a report folder from source, with no duplicate files.

Usage::

    build-report [dir] [--dry-run] [--quiet | --verbose]

Convention inside the folder:
  rapport.md     report source (required)
  capture.sh     optional; regenerates everything in figures/
Outputs (default directory ./output/):
  <stem>-<timestamp>.docx   (pandoc)
  <stem>-<timestamp>.pdf    (md2pdf, A4)
With --name STEM, one file per report: <STEM>.docx and <STEM>.pdf, replaced
on each run.

Storage rules enforced:
  1. figures are regenerated, never hand-stored
  2. exact-duplicate figures are removed; the report reuses one file
  3. PNGs are losslessly recompressed
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import status
from .process import run
from .report import convert, logo_path


def dedupe(figures, rapport_md=None):
    """Remove exact-duplicate files and rewrite report links to the kept one.

    Return a list of (removed_name, kept_name).
    """
    content = None
    if rapport_md and rapport_md.is_file():
        content = rapport_md.read_text(encoding="utf-8")

    seen: dict[str, str] = {}
    removed: list[tuple[str, str]] = []
    changed = False
    for path in sorted(figures.iterdir()):
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            kept = seen[digest]
            if content is not None:
                old_ref = f"figures/{path.name}"
                new_ref = f"figures/{kept}"
                if old_ref in content:
                    content = content.replace(old_ref, new_ref)
                    changed = True
            path.unlink()
            path.with_suffix(".evidence.json").unlink(missing_ok=True)
            removed.append((path.name, kept))
        else:
            seen[digest] = path.name
    if changed and rapport_md is not None and content is not None:
        rapport_md.write_text(content, encoding="utf-8")
    return removed


def recompress(figures):
    """Losslessly recompress all PNGs in place. Return the file list."""
    pngs = sorted(figures.glob("*.png"))
    if not pngs:
        return pngs
    magick = shutil.which("magick") or shutil.which("mogrify")
    if magick:
        cmd = [magick]
        if magick.endswith("magick"):
            cmd.append("mogrify")
        cmd += ["-strip", "-define", "png:compression-level=9", *map(str, pngs)]
        run(cmd, check=True)
    else:
        print("  ImageMagick not found, skipping recompression", file=sys.stderr)
    return pngs


def _referenced_figures(rapport_md: Path) -> list[str]:
    """Return the unique figure names that the report source links to."""
    if not rapport_md.is_file():
        return []
    names = []
    text = rapport_md.read_text(encoding="utf-8")
    for match in re.finditer(r"(?:\./)?figures/([A-Za-z0-9._-]+)\.png", text):
        name = match.group(1)
        if name not in names:
            names.append(name)
    return names


def _evidence_problems(directory: Path, figures: Path) -> list[str]:
    """Gate the evidence records. Use evidence.jsonl, else the per-figure sidecars."""
    from .evidence import gate_all, read_evidence

    evidence_file = directory / "evidence.jsonl"
    records = []
    if evidence_file.is_file():
        records.extend(read_evidence(evidence_file))
    elif figures.is_dir():
        for sidecar in sorted(figures.glob("*.evidence.json")):
            records.extend(read_evidence(sidecar))
    problems = gate_all(records)
    from .verifier import sha256

    for name in _referenced_figures(directory / "rapport.md"):
        matches = [record for record in records if record.figure == name]
        if not matches:
            problems.append(f"{name}: no evidence record for this figure")
            continue
        image = figures / f"{name}.png"
        if not image.is_file():
            problems.append(f"{name}: figure file is missing")
            continue
        digest = sha256(image)
        if not any(record.sha256 == digest for record in matches):
            problems.append(f"{name}: figure hash does not match the evidence record")
    return problems


def build(directory=".", dry_run=False, verbose=False, quiet=False, output_dir=None, name=None):
    directory = Path(directory).resolve()
    source = directory / "rapport.md"
    if not source.is_file():
        sys.exit(f"build-report: {source.name} not found in {directory}")
    figures = directory / "figures"
    capture = directory / "capture.sh"
    pngs = []
    if not dry_run:
        status.ensure_overlay()
        status.finish_on_exit("The build stopped before it finished")
        status.update("working", "Building the PDF and Word files")

    # Lint the report source. Warn by default, block only in strict mode.
    from .report_lint import check, lint_file

    lint_mode = check()
    if lint_mode != "off":
        problems = lint_file(source)
        if problems:
            report = "report lint:\n  " + "\n  ".join(problems)
            if lint_mode == "strict":
                sys.exit(f"build-report: {report}")
            print(f"warning: {report}", file=sys.stderr)

    # Default output directory: output/ in the current directory
    if output_dir is None:
        output_dir = Path.cwd() / "output"
    else:
        output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Output name. With `name`, one file per report, replaced on each run.
    # Without it, a unique name per run: <stem>-<timestamp>.
    stem = source.stem  # e.g., "rapport" or "tp3-base-de-donnees"
    if name:
        docx_name = f"{name}.docx"
        pdf_name = f"{name}.pdf"
    else:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        docx_name = f"{stem}-{timestamp}.docx"
        pdf_name = f"{stem}-{timestamp}.pdf"

    def say(message):
        if not quiet:
            print(message)

    say("[1/4] figures")
    if capture.is_file():
        if os.access(capture, os.X_OK):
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
            say("  capture.sh exists but is not executable, skipping (chmod +x capture.sh)")
    else:
        say("  no capture.sh, keeping existing figures")

    say("[2/4] dedupe")
    if dry_run:
        say(f"  would scan {figures}")
    else:
        figures.mkdir(exist_ok=True)
        removed = dedupe(figures, source)
        for dupe_name, kept in removed:
            say(f"  removed {dupe_name} (duplicate of {kept})")
        say("  none" if not removed else f"  {len(removed)} removed")

    if not dry_run:
        # Evidence gate: a rejected, synthetic, or unproven figure must never reach the report.
        problems = _evidence_problems(directory, figures)
        if problems:
            sys.exit("build-report: evidence rejected:\n  " + "\n  ".join(problems))

    say("[3/4] recompress")
    if dry_run:
        say(f"  would recompress {len(list(figures.glob('*.png')))} PNG(s)")
    else:
        pngs = recompress(figures)
        if pngs:
            say(f"  {len(pngs)} figure(s) recompressed")

    say("[4/4] build docx + pdf")
    if dry_run:
        say(f"  would run pandoc -> {docx_name}")
        say(f"  would run md2pdf -> {pdf_name}")
        return

    # Build in source directory first
    docx_src = directory / "rapport.docx"
    pdf_src = directory / "rapport.pdf"
    # Pandoc reads `: caption` below a table. The source uses the attr_list
    # form that the PDF renderer understands, so hand pandoc a converted copy.
    pandoc_src = directory / "rapport.pandoc.md"
    content = re.sub(
        r'\{:\s*caption="([^"]*)"\s*\}',
        r": \1",
        source.read_text(encoding="utf-8"),
    )
    if logo_path().is_file():
        logo_line = f"![]({logo_path().resolve().as_posix()}){{width=4cm}}"
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) == 3:
                content = f"---{parts[1]}---\n\n{logo_line}\n\n{parts[2].lstrip(chr(10))}"
            else:
                content = f"{logo_line}\n\n{content}"
        else:
            content = f"{logo_line}\n\n{content}"
    pandoc_src.write_text(content, encoding="utf-8")
    docx_dst = output_dir / docx_name
    pdf_dst = output_dir / pdf_name
    try:
        if verbose:
            say(f"  $ pandoc {pandoc_src.name} -o {docx_src.name}")
        try:
            run(["pandoc", pandoc_src.name, "-o", docx_src.name,
                 "--resource-path=.", "--toc"], cwd=directory, check=True)
        finally:
            pandoc_src.unlink(missing_ok=True)
        convert(str(source), str(pdf_src))

        # Copy to output_dir with unique names
        shutil.copy2(docx_src, docx_dst)
        shutil.copy2(pdf_src, pdf_dst)
    finally:
        # Storage rule: no PDF or DOCX stays in the source folder.
        docx_src.unlink(missing_ok=True)
        pdf_src.unlink(missing_ok=True)

    if not dry_run:
        status.update("done", "Finished — your report is ready", step=None, total=None)
    outputs = [docx_dst, pdf_dst, *pngs]
    say(f"\nbuilt in {directory}")
    say(f"outputs copied to {output_dir}")
    for path in outputs:
        if path.is_file():
            say(f"  {path.stat().st_size / 1024:8.1f}K  {path.name}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="build-report",
                                     description=__doc__.splitlines()[0])
    parser.add_argument("dir", nargs="?", default=".", help="report folder (default: .)")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the steps, run nothing")
    parser.add_argument("--output-dir", default=None,
                        help="output directory for PDF/DOCX (default: ./output/)")
    parser.add_argument("--name", default=None,
                        help="output file stem, replaced each run (default: <stem>-<timestamp>)")
    level = parser.add_mutually_exclusive_group()
    level.add_argument("-q", "--quiet", action="store_true", help="print errors only")
    level.add_argument("-v", "--verbose", action="store_true", help="print each command")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    build(args.dir, dry_run=args.dry_run, verbose=args.verbose, quiet=args.quiet,
          output_dir=args.output_dir, name=args.name)


if __name__ == '__main__':
    main()