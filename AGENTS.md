# AUTONOMOUS_IA — Project Instructions for OpenCode

This file is read automatically when OpenCode starts in this directory.

## Required Reading (load these on startup)

1. **TOOLKIT.md** — Complete reference for GUI, web, desktop automation on this machine (Wayland/KDE). Covers:
   - ydotool / wtype (input injection)
   - KWin D-Bus scripting (window control)
   - AT-SPI / dogtail / pyatspi (accessibility)
   - Playwright (web/Electron)
   - Screenshot tools (spectacle, flameshot)
   - Validated capture and auto-fix (OCR, Playwright CDP)
   - Document pipeline (run-tp, md2pdf, build-report, pandoc)
   - Pointer control helper (control.py)
   - Decision order for automation tasks

2. **scripts/automation-cheatsheet.md** — Quick reference: which tool to try first, key gotchas

3. **scripts/app-automation-guide.md** — Per-app strategies (Packet Tracer, MySQL Workbench, terminals, browsers, VS Code, LibreOffice)

## Project Purpose

Automation toolkit for school TPs (travaux pratiques):
- Generate structured lab reports (comptes rendus) from Markdown templates
- Drive GUI apps (Cisco Packet Tracer, MySQL Workbench, terminals) on Wayland
- Capture screenshots for reports
- Enforce source-only storage (no generated files in git)

## Key Commands

| Command | Purpose |
|---------|---------|
| `autonomous-run-tp` | One command end-to-end: source, launch, validated screenshots, PDF/DOCX. Returns JSON. |
| `autonomous-new-report` | Create markdown + capture.sh from template |
| `autonomous-shot` | Interactive screenshot (flameshot) |
| `autonomous-shot --full` | Full screen screenshot (spectacle) |
| `autonomous-shot --auto <app>` | Automated window capture via AT-SPI |
| `autonomous-shot --validate` | Capture and check the image for errors (OCR, needs tesseract) |
| `autonomous-shot --cdp-port P` | Also fix errors through the app (Playwright), then retake |
| `autonomous-md2pdf report.md` | Build styled A4 PDF (WeasyPrint, auto-numbered) |
| `autonomous-build-report dir/` | Run capture.sh, dedupe, recompress, build PDF/DOCX (outputs to output/) |
| `autonomous-control <x> <y>` | Pointer control via ydotool + feedback loop |

The legacy wrappers in `scripts/` call the same code.

## Automation Decision Order (always follow)

1. **D-Bus / CLI / App API** — Native, fastest
2. **AT-SPI (dogtail/pyatspi)** — GTK/Qt apps with a11y on
3. **Playwright (CDP)** — Web/Electron apps
4. **ydotool + control.py** — Pixel fallback (last resort)

## Wayland Constraints

- No xdotool, wmctrl, kdotool — use ydotool/wtype/KWin/AT-SPI/Playwright
- Qt apps need `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` for AT-SPI
- An app with a debug port (`--remote-debugging-port`) works with Playwright.
  Test the running app, do not trust the app type. A CDP path also enables
  validated capture with auto-fix.
- No absolute mouse in ydotool — use `control.goto(x, y)` feedback loop

## Storage Rules (enforced by build-report)

- Only source in git: `rapport.md`, `capture.sh`, code, `figures/` (regenerated)
- No `*.pdf`, `*.docx`, `figures/*.png` committed
- One figure per unique content (deduped)
- PNGs recompressed (`magick mogrify -strip -define png:compression-level=9`)
- **Input data (consignes, references, SQL, project files) goes in `input/`** — read it, never modify it
- **Generated documents (PDF, DOCX) go in `output/`** — never in project root
- **Screenshots go in `figures/`** — never in project root
- **Report source per run goes in `tps/`** — the agent's work area, the user does not touch it
- **Opened applications must be closed after automation finishes** — no orphan processes
- **Generated documents must not include machine-specific details** (OS version, DE, Wayland/X11, app implementation details like Electron/Chromium, automation method). Keep reports portable and professional. The file must carry no generator or tool metadata, and no line that says it was produced automatically. It must read as if a person wrote it.
- **Machine-specific values (ports, database names, container names, credentials, paths) go in the cheatsheet** (`~/.config/autonomous-ia/cheatsheet.yaml`). Repo code stays portable. Never commit the cheatsheet.

## How to Fulfil a Request

The user speaks in plain words. Select the cheapest path that reaches the goal.
Never ask the user to name a command.

### "Make me a report for TP X"
Read `input/` for the brief and the reference data. If the brief is missing,
ask the user. Read the goal, then run the whole pipeline with one command. It
creates the source, launches each app, captures validated screenshots, retries
after each auto-fix, builds PDF/DOCX into `output/`, and prints the paths.
Read machine values (ports, database, container) from the cheatsheet.

An OpenCode plugin exposes this pipeline as a native tool, `run_tp`. Prefer
the tool over shelling out. It takes the same inputs and returns the paths.

### "Capture this result in <app>"
Capture a figure. When the app can show an error (red text, a dialog), turn on
validation. When the app answers on a CDP port, turn on auto-fix so the tool
fixes and retakes by itself. Then the report never contains an error image.

### "Build the PDF"
Build the report folder. Output goes to `output/`. The source folder keeps
only `rapport.md`, `capture.sh`, and `figures/`.

### Rules for every path
- Put machine-specific values in the cheatsheet, never in repo code.
- Do not change repo code while you build a TP. You may write only:
  - the cheatsheet (`~/.config/autonomous-ia/cheatsheet.yaml`),
  - `.local-cheatsheet.md`,
  - the data folders `input/`, `tps/`, `output/`.
  Never edit `src/`, `scripts/`, `docs/`, `tests/`, `AGENTS.md`, `README.md`,
  `TOOLKIT.md`, or `pyproject.toml`. To change the toolkit, the user starts a
  development session.
- Close every app you open. No orphan processes.
- Never leave a PDF, DOCX, or PNG in the project root.