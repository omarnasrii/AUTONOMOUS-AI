# Automation Cheatsheet — Wayland GUI Automation Decision Order

## Quick Reference: Which Tool to Try First

```
┌─────────────────────────────────────────────────────────────────┐
│  1. D-Bus / CLI / App API          → Native, fastest, stable   │
│  2. AT-SPI (dogtail / pyatspi)     → GTK/Qt apps (a11y on)     │
│  3. Playwright (CDP)               → Web / Electron apps        │
│  4. ydotool + control.py (pixel)   → Everything else (fallback) │
└─────────────────────────────────────────────────────────────────┘
```

---

## 1. D-Bus / CLI / App API
**When:** App exposes D-Bus, CLI args, or scripting interface.
**Examples:** KWin scripts, `qdbus`/`gdbus`, app-specific CLI.
**Check:** `busctl --user list`, `gdbus introspect`, `app --help`.

---

## 2. AT-SPI (Accessibility)
**When:** GTK/Qt app with accessibility enabled.
**Prereq:** `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` (for Qt apps).
**Tools:**
- `dogtail` (higher-level): `from dogtail.tree import root; app = root.application('name')`
- `pyatspi` (lower-level): `pyatspi.Registry.getDesktop(0)`
**Discover:** `accerciser` GUI → point at window → copy node path.

---

## 3. Playwright (Web / Electron)
**When:** Browser page or Electron app with debug port.
**Launch:** `electron --remote-debugging-port=9222`
**Connect:** `playwright.connectOverCDP('http://localhost:9222')`
**Use for:** Web sites, VS Code, Discord, etc. Packet Tracer has no CDP endpoint.

---

## 4. ydotool + control.py (Pixel Fallback)
**When:** No accessibility tree, no CDP, custom-drawn UI.
**Prereq:** `ydotoold` running (`systemctl --user is-active ydotool`).
**Key limits:**
- **No absolute mouse** — `control.goto` parks the pointer, then moves once
- **Left click = `0xC0`** (down+up), not `0x00`
- **Cursor detection is wrong here** — check a click by its effect
- **`wtype` fails here** — no virtual-keyboard protocol. Use `ydotool`.

**control.py API:**
```python
from autonomous_ia import control
control.goto(x, y)    # move to screen (x, y) in one move
control.click()       # left click
control.move(dx, dy)  # relative move
```

---

## Screenshot Capture

| Mode | Use case |
|------|----------|
| Interactive | Human selects region, adds annotations (flameshot) |
| Full screen | Non-interactive, whole screen (spectacle) |
| Automated | Find window via AT-SPI, crop (needs a11y on) |
| Validated | Also check the image for errors (OCR, needs tesseract) |
| Validated + auto-fix | Fix the error through the app, then retake |

---

## Validated Capture

Turn on validation when the app can show an error in the image: red text, a
dialog, a stack trace.

1. OCR reads the saved image.
2. If it finds an error, the auto-fixer runs a strategy.
3. The tool retakes the image. It retries up to `--max-retries`.

**Auto-fix strategies (portable, app-agnostic):**
- Dismiss an error dialog
- Retry after a wait for a transient error
- Reload the page on stale state
- Clear invalid input
- MySQL Workbench: run `USE <database>`, or re-run the script for a missing table

**When to use auto-fix:** only when the app answers on a CDP port
(Playwright). Without a port, the tool still validates by OCR and retries the
capture, but it cannot fix the app.

**Machine values:** read the CDP port, database name, and container name from
the cheatsheet (`~/.config/autonomous-ia/cheatsheet.yaml`). Never hardcode them.

---

## Document Pipeline

| Command | Purpose |
|---------|---------|
| `autonomous-run-tp` | Whole pipeline in one step: source, launch, validated capture, PDF/DOCX. Returns JSON with the paths. |
| `autonomous-tp` | Plan runner: validate, run, author, replay, lint. Writes evidence and a manifest. |
| `autonomous-new-report "Title"` | Create markdown + capture.sh from template |
| `autonomous-shot` | Capture figure to `figures/` |
| `autonomous-md2pdf report.md` | Build styled A4 PDF (WeasyPrint) |
| `autonomous-build-report dir/` | Run capture.sh, dedupe, recompress, build PDF/DOCX |

OpenCode also exposes the pipeline as the native tool `run_tp`, and the plan
runner as `tp_plan_validate`, `tp_run_plan`, and `tp_lint_report`.

Generated PDF and DOCX go to `output/`, named after the title and replaced each
run. The build removes them from the source folder. Report source stays in
`tps/`. Screenshots stay in `figures/`. A capture that produces no figure stops
the run, so no broken image reaches the report.

**Where data lives:**
- `input/` — your TP data (consignes, references, SQL, project files). Read-only.
- `tps/` — report source per run. The agent's work area.
- `output/` — the final rapports.

---

## Known Gotchas

| Issue | Fix |
|-------|-----|
| Qt apps invisible to AT-SPI | `export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` before launch |
| ydotool click does nothing | Use `0xC0` not `0x00` |
| ydotool absolute move ignored | `control.goto()` parks the pointer, then moves once |
| Cursor reports a fixed row | Cursor detection misreads this screen. Check the click effect. |
| `wtype` says the compositor has no virtual keyboard | Use `ydotool` for text and keys. |
| wkhtmltopdf no page numbers | Use WeasyPrint (default in `md2pdf`) |
| Packet Tracer canvas has no AT-SPI | Type into an already-open device CLI. No CDP. |
| Window position shifts | Maximize window first (KWin script) or re-detect before each click |
| Error image enters the report | Validate the capture. Add auto-fix when a CDP port answers. |
| Auto-fix cannot connect | Check the CDP port in the cheatsheet matches the running app |
| OCR flags normal text | Check the log. Tighten the error patterns if it repeats. |