# AUTONOMOUS_IA

[![CI](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-online-brightgreen.svg)](https://omarnasrii.github.io/AUTONOMOUS-AI/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Turn Markdown notes and screenshots into a styled A4 lab report. Drive GUI apps
on KDE Wayland. Keep the folder clean: figures are regenerated, duplicates are
removed, PNGs are recompressed.

Built for school TPs (travaux pratiques), useful for any Markdown report.

---

## Folders

Put your files in `input/`. Receive your documents in `output/`.

| Folder | Role |
|---|---|
| `input/` | Give your data here: consignes, references, SQL, project files. |
| `output/` | Receive your documents here: the PDF and the DOCX. |
| `tps/` | Report source per run. The agent's work area. Leave it alone. |

The content of these three folders stays out of git. Only the empty folder is
kept.

---

## Preferred: let an agent drive it

Open this folder in an AI coding agent, such as OpenCode/Claude Code/Codex/etc... Describe the task in
plain words, and the agent works out the steps and runs the commands:

```text
write my TP report for today's lab
open Packet Tracer and build this topology
open these three websites and capture each one
```

The agent reads `AGENTS.md` and `TOOLKIT.md`, then calls the `autonomous-*`
commands and the scripts in `scripts/`. It reads your `input/` folder and
writes the report to `output/`. The agent decides the steps and runs them. The
toolkit itself does not interpret a prompt.

The rest of this page lists those same commands, for when you want to run them
yourself.

---

## The report pipeline

```mermaid
flowchart LR
    A["autonomous-new-report<br/>.md + capture.sh"] --> B["Edit Markdown"]
    B --> C["autonomous-shot<br/>figures/*.png"]
    C --> D["autonomous-md2pdf<br/>report.pdf"]
    B --> E["autonomous-build-report<br/>capture, dedupe, recompress"]
    E --> F["rapport.pdf<br/>rapport.docx"]
```

Two ways to build:

| Path | When |
|---|---|
| `new-report` → `shot` → `md2pdf` | Small report, one Markdown file. |
| `build-report` | Report folder with `rapport.md` and a `capture.sh` that regenerates all figures. |

---

## Quick start

```bash
# The package is not on PyPI.
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

### Option A: One command (agent-friendly)

```bash
autonomous-run-tp \
  --title "TP 1" \
  --desc "Configure OSPF" \
  --steps '[{"app": "konsole", "action": "open", "cd": "/tmp"}, {"app": "konsole", "action": "capture", "name": "terminal"}]' \
  --validate
```

Returns JSON with PDF path. Creates report source in `tps/`, outputs PDF to `output/`.

### Option B: Manual pipeline

```bash
autonomous-new-report "TP 1"      # creates tp-1-<date>.md
autonomous-shot figure1           # capture a figure into figures/
autonomous-md2pdf tp-1-<date>.md  # build tp-1-<date>.pdf
```

The PDF has page numbers. Headings, figures, and tables are numbered
automatically.

For the full walkthrough and the report-folder convention (`rapport.md` and
`capture.sh`), read the
[Quickstart](https://omarnasrii.github.io/AUTONOMOUS-AI/quickstart/).

---

## Commands

| Command | What it does |
|---|---|
| `autonomous-run-tp --title "T" --steps '[...]'` | **Full automation**: create report, capture screenshots, build PDF/DOCX. Returns JSON. |
| `autonomous-new-report "Title"` | Create `.md` and `capture.sh` from the template, then open the editor. |
| `autonomous-shot [name]` | Interactive region capture into `figures/`. |
| `autonomous-shot --full [name]` | Full-screen capture. |
| `autonomous-shot --auto <app> [name]` | Find the app window via AT-SPI, capture, crop. |
| `autonomous-md2pdf in.md [out.pdf]` | Styled A4 PDF. Default output is `in.pdf`. |
| `autonomous-build-report [dir]` | Figures, dedupe, recompress, PDF and DOCX. |
| `autonomous-control <x> <y>` | Move the pointer to `(x, y)` and click. |

The legacy wrappers in `scripts/` call the same code. `scripts/code2img` and
`scripts/term2img` render code and terminal output as PNG figures.

### Figures in the report

```markdown
![Capture d'écran](figures/figure1.png)
```

The caption comes from the alt text. For a table caption, leave a **blank line**
before the marker:

```markdown
| A | B |
|---|---|
| 1 | 2 |

{: caption="Résultats des tests" }
```

---

## Automating a GUI app on Wayland

Try the tools in this order. Stop at the first one that works.

```mermaid
flowchart TD
    Q{"D-Bus, CLI, or script API?"} -->|yes| A["Use it (fastest, stable)"]
    Q -->|no| Q2{"Accessibility tree?"}
    Q2 -->|yes| B["AT-SPI: dogtail / pyatspi"]
    Q2 -->|no| Q3{"Web or Electron?"}
    Q3 -->|yes| C["Playwright over CDP"]
    Q3 -->|no| D["ydotool + control (slowest)"]
```

| App | Best path |
|---|---|
| Packet Tracer | Playwright with `--remote-debugging-port=9222` |
| MySQL Workbench | AT-SPI, launch with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` |
| Terminals | `wtype` keystrokes, or AT-SPI for menus |
| Browsers, VS Code | Playwright |
| LibreOffice | UNO API |
| Anything else | `control.py` (pixel feedback loop) |

Full guides: [docs/automation](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/decision-order/).

---

## Install

### System packages (Fedora)

```bash
sudo dnf install ydotool flameshot spectacle pandoc ImageMagick okular
```

For `shot --auto` on Qt apps, also install the accessibility helpers:

```bash
sudo dnf install python3-pyatspi
pip install "autonomous-ia[auto] @ git+https://github.com/omarnasrii/AUTONOMOUS-AI"
```

`install.sh` does the system packages and the Python package in one step.

### One-time setup

```bash
# ydotool service (needed by autonomous-control)
systemctl --user enable --now ydotool

# Make Qt apps visible to AT-SPI, for the whole session
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf
```

Log out and back in after the accessibility change.

---

## Configuration

Optional. The toolkit uses defaults when the file is absent.

`~/.config/autonomous-ia/config.yaml`:

```yaml
figures_dir: "figures"   # screenshot output directory
editor: "code"           # editor for new-report
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `X: command not found` | Install the named system package. The message tells you which tool. |
| A Qt app is not in the AT-SPI tree | Restart it with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. |
| `ydotool` click does nothing | Start the service: `systemctl --user enable --now ydotool`. The command warns when it is inactive. |
| The table caption is missing | Leave a blank line before `{: caption="..." }`. |
| The PDF has no page numbers | Install WeasyPrint (`pip install weasyprint`). The fallback, wkhtmltopdf, has none. |
| The window position changes between clicks | Maximize it first, or find the window again before each click. |
| The DOCX or PDF is not produced | Install `pandoc` and `ImageMagick`. |

---

## Project layout

```
src/autonomous_ia/
├── run_tp.py        full TP automation (create → capture → build)
├── report.py        Markdown -> PDF (WeasyPrint, wkhtmltopdf fallback)
├── screenshot.py    flameshot, spectacle, AT-SPI crop
├── control.py       pointer control via ydotool + feedback
├── new_report.py    report template
├── build_report.py  report folder build
├── config.py        optional user config
├── process.py       clear errors for external tools
├── app_fixers.py    portable auto-fix strategies
├── cheatsheet.py    machine-specific config loader
├── error_detector.py OCR + Playwright error detection
├── cli.py           console entry points
└── templates/       report template (package data)
scripts/             legacy wrappers, code2img, term2img, guides
tests/               unit tests
docs/                documentation site
.opencode/plugins/   OpenCode plugin: run_tp tool
input/               your TP data (consignes, references) - content not committed
output/              generated reports (PDF, DOCX) - content not committed
tps/                 report source per run - content not committed
exemples/            worked examples
```

## Development

```bash
git clone https://github.com/omarnasrii/AUTONOMOUS-AI
cd AUTONOMOUS-AI
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest -v
ruff check src tests
mkdocs build --strict
```

## Documentation

- [Quickstart](https://omarnasrii.github.io/AUTONOMOUS-AI/quickstart/)
- [Automation guide](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/decision-order/)
- [Command reference](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/new-report/)
- [API reference](https://omarnasrii.github.io/AUTONOMOUS-AI/reference/)

## License

MIT. See [LICENSE](LICENSE).
