# AUTONOMOUS_IA — Project Instructions for OpenCode

This file is read automatically when OpenCode starts in this directory.

## Required Reading (load these on startup)

1. **TOOLKIT.md** — Complete reference for GUI, web, desktop automation on this machine (Wayland/KDE). Covers:
   - ydotool / wtype (input injection)
   - KWin D-Bus scripting (window control)
   - AT-SPI / dogtail / pyatspi (accessibility)
   - Playwright (web/Electron)
   - Screenshot tools (spectacle, flameshot)
   - Document pipeline (md2pdf, build-report, pandoc)
   - Pointer control helper (control.py)
   - Decision order for automation tasks

2. **scripts/automation-cheatsheet.md** — Quick reference: which tool to try first, key gotchas

3. **scripts/app-automation-guide.md** — Per-app strategies (Packet Tracer, MySQL Workbench, terminals, browsers, VS Code, LibreOffice)

4. **.rederive/map.md** — Decision map from rederive session (6 core decisions)

## Project Purpose

Automation toolkit for school TPs (travaux pratiques):
- Generate structured lab reports (comptes rendus) from Markdown templates
- Drive GUI apps (Cisco Packet Tracer, MySQL Workbench, terminals) on Wayland
- Capture screenshots for reports
- Enforce source-only storage (no generated files in git)

## Key Scripts

| Script | Purpose |
|--------|---------|
| `scripts/new-report "Title"` | Create markdown + capture.sh from template |
| `scripts/shot [name]` | Interactive screenshot (flameshot) |
| `scripts/shot --full [name]` | Full screen screenshot (spectacle) |
| `scripts/shot --auto <app> [name]` | Automated window capture via AT-SPI |
| `scripts/md2pdf report.md` | Build styled A4 PDF (WeasyPrint, auto-numbered) |
| `scripts/build-report dir/` | Run capture.sh, dedupe, recompress, build PDF/DOCX |
| `scripts/control.py` | Pointer control via ydotool + feedback loop |

## Automation Decision Order (always follow)

1. **D-Bus / CLI / App API** — Native, fastest
2. **AT-SPI (dogtail/pyatspi)** — GTK/Qt apps with a11y on
3. **Playwright (CDP)** — Web/Electron apps
4. **ydotool + control.py** — Pixel fallback (last resort)

## Wayland Constraints

- No xdotool, wmctrl, kdotool — use ydotool/wtype/KWin/AT-SPI/Playwright
- Qt apps need `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` for AT-SPI
- Electron apps (Packet Tracer?) need `--remote-debugging-port` for Playwright
- No absolute mouse in ydotool — use `control.goto(x, y)` feedback loop

## Storage Rules (enforced by build-report)

- Only source in git: `rapport.md`, `capture.sh`, code, `figures/` (regenerated)
- No `*.pdf`, `*.docx`, `figures/*.png` committed
- One figure per unique content (deduped)
- PNGs recompressed (`magick mogrify -strip -define png:compression-level=9`)

## When User Asks

- "new report for TP X" → run `./scripts/new-report "TP X"`
- "capture figure" → run `./scripts/shot [name]`
- "build PDF" → run `./scripts/md2pdf report.md`
- "automate Packet Tracer" → check app-automation-guide.md, use Playwright CDP
- "automate MySQL Workbench" → check app-automation-guide.md, use AT-SPI with a11y on