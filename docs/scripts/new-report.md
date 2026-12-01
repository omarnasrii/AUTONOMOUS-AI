# new-report

Start a compte rendu from the template.

## Usage

```bash
autonomous-new-report ["Titre du TP"]
```

The command writes two files in the current directory:

- `<slug>-<date>.md` — the report source, from the template.
- `<slug>-<date>-capture.sh` — an executable figure capture script.

The command opens both files in VS Code, a Flatpak VS Code, or `xdg-open`.

## Notes

- The slug comes from the title. Non-alphanumeric characters become `-`.
- The template sets `title` and `date` in the YAML front matter.
- The command exits with an error if the file exists.
- The generated `capture.sh` uses `autonomous-shot` (installed command), not `./scripts/shot`.
- Includes examples for validation and CDP-based auto-fix.

## Example capture.sh (generated)

```bash
#!/usr/bin/env bash
# capture.sh - regenerate all figures for this report.
set -euo pipefail

# Example figure captures (uncomment and edit as needed):
# autonomous-shot figure1
# autonomous-shot --full figure2
# autonomous-shot --auto konsole figure3
# autonomous-shot --auto mysql-workbench figure4 --validate --cdp-port 9222
# autonomous-shot --auto packet-tracer figure5 --validate --cdp-port 9223
```

## Legacy wrapper

```bash
./scripts/new-report "TP 1"
```
