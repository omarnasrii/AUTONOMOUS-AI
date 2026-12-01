# Quickstart

This page builds a small report in five minutes.

The preferred way is to open this repository in an AI agent and describe the
task. The agent runs the commands below. Run them yourself when you want to.

## 1. Install

The package is not on PyPI. Install it from the repository:

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

## 2. Create and run a TP (one command, agent-friendly)

```bash
autonomous-run-tp \
  --title "TP 1" \
  --desc "Configure OSPF" \
  --steps '[{"app": "konsole", "action": "open", "cd": "/tmp"}, {"app": "konsole", "action": "capture", "name": "terminal"}]' \
  --validate
```

Returns JSON with `pdf` and `docx` paths. Creates report source in `tps/`, outputs in `output/`.

## 3. Manual pipeline (alternative)

```bash
autonomous-new-report "TP 1"
```

The command writes two files in the current directory:

- `tp-1-<date>.md` — the report source.
- `tp-1-<date>-capture.sh` — the figure capture script.

Edit the Markdown file. Add sections, text, and figure placeholders.

## 4. Capture figures

```bash
autonomous-shot figure1              # select a region (flameshot)
autonomous-shot --full figure2       # capture the whole screen
autonomous-shot --auto konsole fig3  # crop to an app window (AT-SPI)
```

### With validation (Electron apps)

```bash
# Start app with: mysql-workbench --remote-debugging-port=9222
autonomous-shot --auto mysql-workbench result --validate --cdp-port 9222 --max-retries 3
```

Each command writes a PNG into `figures/`. Reference the figure in the report:

```markdown
![Capture d'écran](figures/figure1.png)
```

The caption comes from the alt text.

## 5. Build the PDF

```bash
autonomous-md2pdf tp-1-<date>.md
```

The command writes `tp-1-<date>.pdf`. WeasyPrint adds page numbers, and the
toolkit numbers the figures, tables, and headings.

## 6. Build a report folder

Use a folder with `rapport.md` and an optional `capture.sh`:

```bash
autonomous-build-report .
```

The command runs `capture.sh`, removes duplicate figures, recompresses the
PNGs, writes `rapport.pdf` and `rapport.docx` to `output/`, and cleans up the
source directory.

## Where files go

| Folder | Holds | Committed? |
|---|---|---|
| `input/` | Your TP data: consignes, references, SQL, project files | No |
| `tps/` | Report source per run: `rapport.md`, `capture.sh`, `figures/` | No |
| `output/` | The final rapports: PDF and DOCX | No |
| `exemples/` | Worked examples shipped with the toolkit | Yes |

Put your data in `input/`. The agent reads it, writes the source to `tps/`, and
puts the reports in `output/`. The three folders are kept in git by an empty
`.gitkeep` file, their content is not.
