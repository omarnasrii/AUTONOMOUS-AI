# shot

Capture a screenshot into `figures/`.

## Usage

```bash
autonomous-shot [name]                      # interactive region (flameshot)
autonomous-shot --full [name]               # full screen (spectacle)
autonomous-shot --auto <app> [name]         # crop to an app window (AT-SPI)
autonomous-shot --dir <dir> [name]          # change the output directory
autonomous-shot --validate [name]           # validate with OCR error detection
autonomous-shot --auto <app> --validate --cdp-port <port> [name]  # Electron app validation+fix
autonomous-shot --validate --best-effort [name]  # keep the image when validation fails
```

The default name is `fig-<YYYYmmdd-HHMMSS>`. The default directory is
`figures/`.

## Modes

| Mode | Tool | Use |
|---|---|---|
| interactive | flameshot | A human selects a region and adds annotations. |
| full | spectacle | No interaction. The whole screen. |
| auto | AT-SPI + spectacle + Pillow | Find a window, capture, and crop. |

## Automatic mode

The automatic mode needs an accessibility tree.

```bash
export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1
autonomous-shot --auto mysql-workbench workbench
```

The command tries `dogtail` first, then `pyatspi`. If the window is missing,
the command prints a hint about the accessibility variable.

Install the optional helpers:

```bash
pip install "autonomous-ia[auto] @ git+https://github.com/omarnasrii/AUTONOMOUS-AI"
```

## Validation & Auto-fix (Electron apps)

For an Electron or CEF app that really answers on a CDP port:

```bash
# Start app with: mysql-workbench --remote-debugging-port=9222
autonomous-shot --auto mysql-workbench result --validate --cdp-port 9222 --max-retries 3
```

- `--validate` — OCR-based error detection (requires tesseract). An OCR
  failure is a validation failure, not a pass.
- `--cdp-port` — Connect via Playwright for full validation + auto-fix
- `--max-retries` — Retry attempts after applying fixes (default: 3)
- `--best-effort` — Keep the image when validation fails. Without this flag, a
  failed validation exits with an error, so a bad image never enters a report.
- `--mask X Y W H` — Ignore a region in the visual regression check. Repeat the
  flag for more regions. The check needs `scikit-image` (install the `capture`
  extra). A missing package fails the check.
- Validation waits for two identical frames before it checks the image.
- Native apps use an AT-SPI dialog fix before a retake. The tool searches
  dialog and alert windows only. The button must be in the allowlist (OK,
  Close, Cancel, Retry, and others). A non-error failure does not trigger it.

Auto-fix strategies (portable, app-agnostic):
- Dismiss error dialogs
- Retry with delay for transient errors
- Reload page for stale state
- Clear invalid input
- MySQL Workbench: execute `USE <database>`, re-run script for missing tables.
  The `database` key in the cheatsheet is required. The fix does not use a
  default name.

Machine-specific config (not in repo) in `~/.config/autonomous-ia/cheatsheet.yaml`:
```yaml
mysql-workbench:
  cdp_port: 9222
  database: "DEVSOFT"
  window_match: "mysql-workbench"
```

Packet Tracer has no CDP endpoint. Capture its window and validate by OCR.

## Legacy wrapper

```bash
./scripts/shot --full figure2
```
