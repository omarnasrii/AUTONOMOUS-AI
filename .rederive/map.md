# Decision map
repo: AUTONOMOUS_IA | built from: no-git | date: 2026-11-30
root problem: Automate repetitive school project tasks — writing structured lab reports (comptes rendus) and driving GUI apps like Cisco Packet Tracer and MySQL Workbench on Wayland — without manual repetition.

## D1. Report generation from a reusable template
- Problem: Every TP needs a structured report (objectif, matériel, manipulations, résultats, difficultés, conclusion) with figures, code, tables. Doing this manually in Word is slow and inconsistent.
- Given: Markdown is fast to write; Pandoc converts to DOCX/PDF; WeasyPrint makes styled PDFs.
- Constraints, in order:
  1. Must output A4 PDF with page numbers and styled tables -> breaks: raw markdown-to-HTML pipe
  2. Figures must live in `figures/` and resolve relative paths -> breaks: absolute paths in markdown
  3. Generated files (PDF, DOCX, PNG) must not be committed; only source -> breaks: checking in build artifacts
- Decision: Markdown template + YAML front matter + `md2pdf` script (WeasyPrint primary, wkhtmltopdf fallback) + `build-report` enforcer
- Options:
  A. Pure Pandoc -> no styled page numbers on this distro
  B. Markdown -> HTML -> WeasyPrint -> PDF (chosen) -> styled, page numbers work
  C. LibreOffice headless -> heavy, slow, brittle
- Evidence: code only
- Where: src/autonomous_ia/report.py::main - converts .md to styled A4 PDF
- Where: src/autonomous_ia/build_report.py::build - runs capture.sh, dedupes figures, recompresses PNGs, builds docx/pdf
- Where: src/autonomous_ia/templates/report.md::front-matter - YAML title/author/date + French TP sections

## D2. Screenshot capture on Wayland for report figures
- Problem: Need screenshots of app windows (Packet Tracer, MySQL Workbench, terminal output) to embed in reports. Wayland blocks global screenshot tools.
- Given: KDE Plasma 6 on Wayland; spectacle works; flameshot for annotations.
- Constraints, in order:
  1. Must work on Wayland without X11 tools -> breaks: scrot, gnome-screenshot, xdotool
  2. Must save to `figures/` with predictable names -> breaks: manual rename step
  3. Must optionally include pointer for UI docs -> breaks: spectacle without `-p`
- Decision: `shot` script wraps `spectacle -b -n -f -o figures/fig-<timestamp>.png` (and `-p` variant); `flameshot` for annotated captures
- Options:
  A. grim + slurp (wlroots only) -> KDE uses KWin, not wlroots
  B. spectacle (chosen) -> native KDE, supports `-p` for pointer, `-r` for region
  C. flameshot only -> good for annotations, but `shot` script simpler for quick full-screen
- Evidence: code only
- Where: src/autonomous_ia/screenshot.py::shot - captures to figures/fig-<timestamp>.png or named arg
- Where: TOOLKIT.md::section 4 - documents spectacle flags and Wayland env var

## D3. GUI automation on Wayland (no xdotool/wmctrl)
- Problem: Need to drive Cisco Packet Tracer, MySQL Workbench, terminal apps to configure them and capture steps. X11 tools don't work on Wayland.
- Given: ydotool (uinput daemon), wtype (text), KWin D-Bus scripting, AT-SPI (pyatspi/dogtail), Playwright (web/Electron).
- Constraints, in order:
  1. Must work on Wayland -> breaks: xdotool, wmctrl, kdotool
  2. Qt apps (Dolphin, Kate, Konsole) need accessibility forced on -> breaks: AT-SPI without QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1
  3. Electron/WebKit apps (Packet Tracer?) expose no AT-SPI tree -> breaks: dogtail/pyatspi for those
  4. No absolute mouse in ydotool -> breaks: direct coordinate clicks
- Decision: Decision order — 1) D-Bus/CLI/app API, 2) AT-SPI (dogtail/pyatspi) for GTK/Qt, 3) Playwright for web/Electron, 4) KWin script + ydotool feedback helper (pixel fallback)
- Options:
  A. Pure ydotool with absolute coords -> impossible on Wayland
  B. ydotool + feedback helper (chosen for pixel fallback) -> measures pointer by screenshot diff, corrects iteratively
  C. AT-SPI only -> fails on Electron/custom-drawn apps
  D. Playwright only -> only works for web/Electron with CDP
- Evidence: code only
- Where: TOOLKIT.md::section 569-574 - decision order and known limits
- Where: TOOLKIT.md::section 46-64 - ydotool click codes and relative moves only
- Where: TOOLKIT.md::section 122-175 - AT-SPI setup, dogtail/pyatspi examples, Qt accessibility
- Where: TOOLKIT.md::section 204-231 - Playwright for web/Electron, connectOverCDP
- Where: TOOLKIT.md::section 346-412 - control.py feedback helper (screenshot diff -> pointer pos -> relative move -> click)

## D4. Pointer control without absolute coordinates
- Problem: ydotool only supports relative mouse moves. Need to click specific UI elements (buttons, icons) reliably.
- Given: Can take screenshots with/without pointer via spectacle; numpy + Pillow installed.
- Constraints, in order:
  1. Must not assume fixed screen resolution or window position -> breaks: hardcoded coordinates
  2. Must work without AT-SPI tree -> breaks: dogtail/pyatspi
  3. Must converge in reasonable time -> breaks: open-loop relative moves
- Decision: Feedback loop — park at top-left, diff screenshots to find pointer, move in capped steps toward target, repeat until within tolerance
- Options:
  A. Image template matching (OpenCV) -> finds target by appearance, but still needs pointer to click
  B. Screenshot diff for pointer position + capped relative moves (chosen) -> no template needed, self-correcting
  C. Accessibility tree -> not available for target apps
- Evidence: code only
- Where: TOOLKIT.md::section 346-412 - control.py with cursor_pos(), move(), click(), goto()
- Where: TOOLKIT.md::section 47-57 - ydotool limitations (no EV_ABS, click 0xC0)

## D5. Document toolchain: Markdown to PDF/DOCX with styling
- Problem: Reports need professional output (A4, margins, page numbers, styled tables/code) in both PDF and DOCX.
- Given: Pandoc, WeasyPrint, wkhtmltopdf, LibreOffice, python-markdown all installed.
- Constraints, in order:
  1. Page numbers must appear -> breaks: wkhtmltopdf (ignores footer flags on this distro)
  2. Tables and code blocks must be styled -> breaks: raw pandoc PDF
  3. Relative image paths from markdown must resolve -> breaks: absolute paths
  4. Must work without sudo -> breaks: system-wide installs
- Decision: `md2pdf` uses WeasyPrint (primary) for styled PDF with page numbers; pandoc for DOCX/other formats; `build-report` orchestrates full pipeline
- Options:
  A. wkhtmltopdf only -> no page numbers on this Qt build
  B. WeasyPrint (chosen) -> CSS paged media, page numbers work, styled tables/code
  C. LibreOffice headless -> slow, requires GUI session
- Evidence: code only
- Where: src/autonomous_ia/report.py::main - WeasyPrint first, wkhtmltopdf fallback, CSS for A4/20mm margins/page numbers
- Where: TOOLKIT.md::section 269-306 - documents md2pdf, pandoc, WeasyPrint vs wkhtmltopdf gotchas

## D6. Project structure enforcing source-only storage
- Problem: Generated files (PDF, DOCX, PNG) bloat repos and drift from source. Need a convention that prevents committing artifacts.
- Given: Git repo per TP; scripts can regenerate everything from source.
- Constraints, in order:
  1. Only source files in git -> breaks: committing figures/*.png, *.pdf, *.docx
  2. One figure per unique content -> breaks: duplicate screenshots
  3. PNGs must be compressed -> breaks: wkhtmltoimage outputs 20x too large
- Decision: `build-report` enforces: runs capture.sh, dedupes exact duplicate PNGs, recompresses with `magick mogrify -strip -define png:compression-level=9`, then builds docx/pdf
- Options:
  A. .gitignore only -> doesn't enforce dedup/recompress
  B. build script enforcer (chosen) -> single command regenerates clean deliverables
  C. CI pipeline -> overkill for local TP folders
- Evidence: code only
- Where: src/autonomous_ia/build_report.py::build - dedup, recompress, build docx/pdf
- Where: TOOLKIT.md::section 430-470 - storage rules, canonical folder, measured 8x size reduction