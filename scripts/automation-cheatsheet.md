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
**Use for:** Web sites, VS Code, Packet Tracer (if Electron), Discord, etc.

---

## 4. ydotool + control.py (Pixel Fallback)
**When:** No accessibility tree, no CDP, custom-drawn UI.
**Prereq:** `ydotoold` running (`systemctl --user is-active ydotool`).
**Key limits:**
- **No absolute mouse** — only relative moves (`mousemove -x DX -y DY`)
- **Left click = `0xC0`** (down+up), not `0x00`
- **No pointer query** — use `control.py` feedback loop

**control.py API:**
```python
import control
control.goto(x, y)    # move to absolute screen coords (via feedback)
control.click()       # left click
control.move(dx, dy)  # relative move
```

---

## Screenshot Capture (scripts/shot)

| Mode | Command | Use case |
|------|---------|----------|
| Interactive | `shot [name]` | Human selects region, adds annotations (flameshot) |
| Full screen | `shot --full [name]` | Non-interactive, whole screen (spectacle) |
| Automated | `shot --auto <app> [name]` | Find window via AT-SPI, crop (needs a11y on) |

---

## Document Pipeline (scripts/)

| Script | Purpose |
|--------|---------|
| `new-report "Title"` | Create markdown + capture.sh from template |
| `shot [name]` | Capture figure to `figures/` |
| `md2pdf report.md` | Build styled A4 PDF (WeasyPrint) |
| `build-report dir/` | Run capture.sh, dedupe, recompress, build PDF/DOCX |

---

## Known Gotchas

| Issue | Fix |
|-------|-----|
| Qt apps invisible to AT-SPI | `export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` before launch |
| ydotool click does nothing | Use `0xC0` not `0x00` |
| ydotool absolute move ignored | Use relative moves only; `control.goto()` handles it |
| wkhtmltopdf no page numbers | Use WeasyPrint (default in `md2pdf`) |
| Packet Tracer / Electron no AT-SPI | Use Playwright + `--remote-debugging-port` |
| Window position shifts | Maximize window first (KWin script) or re-detect before each click |