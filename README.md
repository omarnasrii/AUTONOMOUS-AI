# AUTONOMOUS_IA

[![CI](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-online-brightgreen.svg)](https://omarnasrii.github.io/AUTONOMOUS-AI/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Turn a TP brief into a verified lab report. AUTONOMOUS_IA drives GUI apps on
KDE Wayland, captures proof, checks the evidence, and builds a styled A4 PDF
and DOCX.

Built for school TPs (travaux pratiques), but the report pipeline works with
any Markdown source.

---

## What it does

- Drive GUI apps through D-Bus or CLI, AT-SPI, Playwright/CDP, or ydotool.
- Capture screenshots and reject missing, blank, changed, or error-bearing
  figures.
- Write `rapport.md` only from figures that passed verification.
- Deduplicate figures, recompress PNGs, lint the report, and build PDF and DOCX.
- Run safely with stop guards, destructive-action approval, a desktop lock,
  stale-window checks, and secret redaction.

Desktop automation requires KDE and Wayland. It is not optional for driving a
real desktop app. The Python package can still be used for report building and
document conversion on systems that do not provide the desktop automation
stack.

---

## Prerequisites

### Required

- Python 3.10 or newer
- A KDE Wayland session for desktop automation
- Git to install directly from this repository
- `ydotoold` for pointer and keyboard input
- `pandoc` and ImageMagick for DOCX output and PNG recompression
- Tesseract with the `eng` and `fra` language packs for OCR checks

### Optional

- PySide6 and `layer-shell-qt` for the status overlay
- `flameshot` or `spectacle` for interactive or full-screen capture
- AT-SPI helpers for GTK and Qt apps
- A CDP debug port for browsers and Electron apps
- `scikit-image` for visual-regression checks
- Docling for PDF and scanned-document brief import

For the exact system checks and fixes, run:

```bash
autonomous doctor
```

---

## Agent-first workflow

Open this repository in an AI coding agent such as OpenCode, Claude Code, or
Codex, then describe the work in plain language:

```text
Make my TP report for TP3. The brief is in input/consignes.md.
```

The agent calls `autonomous_task`, then the conductor checks or resumes the
workflow:

1. Read `input/`.
2. Create or validate `tps/<name>/plan.json`.
3. Open the app and run the guarded actions.
4. Capture and verify every proof figure.
5. Write `rapport.md` from passing evidence.
6. Lint, build, and replay the final report.

The shell equivalent is:

```bash
autonomous task --report tps/tp3
```

Use the low-level commands from [Other ways](#other-ways) only when you need a
single stage.

---

## Install

The package is not on PyPI. Git is required for the following install:

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

To keep the installed commands synchronized with local source edits, clone the
repository and install it in editable mode:

```bash
git clone https://github.com/omarnasrii/AUTONOMOUS-AI
cd AUTONOMOUS-AI
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

For a combined system and Python setup:

```bash
./install.sh
```

One-time Wayland accessibility setup:

```bash
systemctl --user enable --now ydotool
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf
```

Log out and back in after changing the accessibility setting.

### Smoke test

After installation, verify the package and console entry point:

```bash
python -c "import autonomous_ia; print(autonomous_ia.__version__)"
autonomous --help
autonomous tools
autonomous doctor
```

`autonomous tools` should print JSON containing `task`, `doctor`, `run`,
`validate`, `shot`, and `build`.

---

## Folder model

### Source folders

| Folder | Purpose |
|---|---|
| `input/` | TP briefs, consignes, SQL, references, and project files |
| `tps/` | Report source for each run: `rapport.md`, `capture.sh`, and `figures/` |
| `exemples/` | Worked examples shipped with the repository |

### Generated artifacts

| Folder | Purpose |
|---|---|
| `output/` | Final PDF and DOCX reports |

Keep brief and report content out of Git unless a specific project intentionally
tracks it. Machine-specific values belong in
`~/.config/autonomous-ia/cheatsheet.yaml`, not in source or Git.

See [Storage and data layout](docs/quickstart.md#where-files-go).

---

## Minimal plan

Create `tps/tp3/plan.json` with at least one app, one consigne, and one verified
capture:

```json
{
  "version": 1,
  "tp": {
    "title": "TP Reseau",
    "module": "Reseaux",
    "group": "INDIA"
  },
  "apps": [
    {
      "name": "packet-tracer",
      "adapter": "packet_tracer"
    }
  ],
  "consignes": [
    {
      "id": "1",
      "title": "Verifier la topologie",
      "steps": [
        {
          "action": "focus",
          "target": {"window": "Cisco Packet Tracer"}
        },
        {
          "action": "capture",
          "name": "topology",
          "expect": [{"kind": "no_error_phrase"}]
        }
      ],
      "evidence": ["topology"]
    }
  ]
}
```

Every capture needs a unique simple name and at least one `expect` check. Every
consigne needs evidence or a `verify` step. Validate before starting an app:

```bash
autonomous-tp validate --plan tps/tp3/plan.json
```

Full plan syntax: [TP plan runner](docs/scripts/tp.md).

---

## Other ways

| Task | Command |
|---|---|
| Run or resume the complete workflow | `autonomous task --report DIR` |
| Check setup and the exact plan prerequisites | `autonomous doctor --plan plan.json` |
| Show saved workflow state | `autonomous status --report DIR` |
| Template, validate, run, author, lint, or replay | `autonomous-tp ...` |
| Model-driven action loop | `autonomous-plan --goal "..." --app <name>` |
| Capture a screenshot | `autonomous-shot [name]` |
| Build a report folder | `autonomous-build-report DIR` |
| Convert Markdown directly to PDF | `autonomous-md2pdf report.md` |
| Create a report template | `autonomous-new-report "Title"` |
| Run the legacy one-command pipeline | `autonomous-run-tp --title "T" --steps '[...]'` |

The OpenCode plugin exposes `autonomous_task`, `autonomous_doctor`, and
`autonomous_status`. The low-level commands are also available directly.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| A Qt app is absent from AT-SPI | Set `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` before starting the app, then restart it. |
| AT-SPI has no nodes or window | Install `python3-pyatspi` or the `auto` extra and confirm the app exposes accessibility nodes. |
| `ydotool` does nothing | Run `systemctl --user enable --now ydotool` and verify `systemctl --user is-active ydotool`. |
| `wtype` reports no virtual keyboard | It is unsupported on this compositor. Use `ydotool` or `control.goto`. |
| OCR does not pass or is missing | Install Tesseract with `eng` and `fra`; use `autonomous-shot --validate` to inspect the result. |
| CDP cannot connect | Verify the app's debug port and place the value in `~/.config/autonomous-ia/cheatsheet.yaml`. |
| A pixel click misses or reports a move | Re-run preflight, maximize or stabilize the window, and use `control.goto` with a fresh observation. |
| PDF or DOCX is missing | Check `pandoc`, ImageMagick, and the WeasyPrint installation with `autonomous doctor`. |

The automation fallback order is: D-Bus or CLI, AT-SPI, Playwright/CDP, then
ydotool. See [Automation decision order](docs/automation/decision-order.md)
and [Per-app guide](docs/automation/app-guide.md).

---

## Project layout

```text
src/autonomous_ia/
├── conductor.py     end-to-end workflow orchestration
├── cli.py           console entry points
├── registry.py      unified `autonomous` command and tool catalog
├── doctor.py        preflight checks
├── tp.py            plan pipeline
├── plan.py          plan schema and validation
├── controller.py    retries, budgets, loop and safety checks
├── session.py       backend, deadline, capture, and cleanup lifecycle
├── backends/        AT-SPI, CDP, pixel, fake, and backend selection
├── apps/            Packet Tracer, MySQL Workbench, and terminal adapters
├── verifier.py      deterministic screenshot checks
├── evidence.py      evidence records and report gate
├── author.py        report Markdown from verified evidence
├── build_report.py  capture, dedupe, recompress, lint, and build
├── report.py        Markdown to PDF and DOCX support
└── templates/       report template and bundled resources

tests/               unit and integration coverage
docs/                documentation source
benchmarks/          GUI automation benchmark tasks
.opencode/plugins/   OpenCode agent tools
scripts/             code and terminal figure helpers
input/               source data
tps/                 report workspaces
output/              generated PDF and DOCX files
exemples/            worked examples
```

---

## Safety and configuration

Automation moves a real pointer and sends real keys. Before a run, read
[Safety](docs/safety.md). It covers the stop sentinel, destructive-action
approval, stale-window checks, the one-run desktop lock, and secret handling.

Machine-specific values belong in
`~/.config/autonomous-ia/cheatsheet.yaml`, while model providers and vision
settings are environment variables. See [Configuration](docs/config.md).

---

## Development

```bash
python -m pip install -e ".[dev]"

pytest -v
ruff check src tests benchmarks
python -m mypy
coverage run -m pytest && coverage report --fail-under=80
mkdocs build --strict
```

CI runs the same checks plus gitleaks, pip-audit, and actionlint. See
[CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

Build the package:

```bash
python -m build --wheel
pip install dist/*.whl
autonomous-tp --help
```

---

## Documentation

- [Quickstart](docs/quickstart.md)
- [Agent task workflow](docs/scripts/task.md)
- [TP plan runner](docs/scripts/tp.md)
- [Safety](docs/safety.md)
- [Automation decision order](docs/automation/decision-order.md)
- [Evidence and report lint](docs/evidence.md)
- [Configuration](docs/config.md)
- [API reference](docs/reference.md)

---

## License

MIT. See [LICENSE](LICENSE).
