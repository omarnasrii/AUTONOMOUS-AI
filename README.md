# AUTONOMOUS_IA

Automation toolkit for school TPs on Wayland (KDE): lab reports, screenshots, and GUI automation.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

Turn Markdown notes and screenshots into a styled A4 PDF report. Drive GUI apps
(Cisco Packet Tracer, MySQL Workbench, terminals) on Wayland. Keep the repo clean:
figures are regenerated, duplicates removed, PNGs recompressed.

## Install

The package is not on PyPI. Install it from this repository:

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
# or
pip install --user git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

System dependencies (screenshots, PDF, images):

```bash
sudo dnf install ydotool flameshot spectacle pandoc ImageMagick okular   # Fedora
```

Run `./install.sh` to install system packages and the Python package together.

## Quickstart (5 minutes)

```bash
autonomous-new-report "TP 1"        # create report.md + capture.sh from template
# edit the report, then capture figures:
autonomous-shot figure1             # interactive region (flameshot)
autonomous-shot --full figure2      # full screen (spectacle)
autonomous-shot --auto konsole fig3 # crop to an app window (AT-SPI)
autonomous-md2pdf report.md         # build report.pdf
```

For a report folder with `rapport.md` and `capture.sh`:

```bash
autonomous-build-report .           # run capture.sh, dedupe, recompress, build PDF + DOCX
```

## Features

- `autonomous-md2pdf` — Markdown to A4 PDF with auto-numbered figures, tables, headings, and page numbers.
- `autonomous-new-report` — start a report from a template.
- `autonomous-shot` — interactive, full-screen, or AT-SPI window-cropped screenshots.
- `autonomous-build-report` — regenerate figures, remove exact duplicates, recompress PNGs, build PDF and DOCX.
- `autonomous-control` — pointer control via ydotool with screenshot feedback (no absolute mouse on Wayland).

Legacy wrappers stay in `scripts/` and call the same code.

## Automation on Wayland

See `TOOLKIT.md` and `scripts/app-automation-guide.md`. Decision order:

1. D-Bus / CLI / app API
2. AT-SPI (dogtail / pyatspi)
3. Playwright (CDP) for web and Electron
4. ydotool + `control.py` as the pixel fallback

## Requirements

- Python 3.10 or newer.
- Wayland session with KDE (spectacle, flameshot, ydotool).
- `pandoc` and `ImageMagick` for DOCX output and PNG recompression.
- `wdogtail` and `python3-pyatspi` for `shot --auto` (Fedora names).

## License

MIT. See `LICENSE`.
