# AUTONOMOUS_IA

[![CI](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/omarnasrii/AUTONOMOUS-AI/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-online-brightgreen.svg)](https://omarnasrii.github.io/AUTONOMOUS-AI/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Turn a TP brief into a verified lab report. Drive GUI apps on KDE Wayland,
capture proof from the running apps, and build a styled A4 PDF and DOCX.

Built for school TPs (travaux pratiques). Works for any Markdown report.

---

## What it does

The toolkit does four jobs:

- **Drive GUI apps** on KDE Wayland: Packet Tracer, MySQL Workbench, terminals,
  browsers, and other apps.
- **Capture proof** as screenshots. Each figure gets a deterministic check and
  an evidence record.
- **Build the report** from verified evidence. The author uses only figures
  that passed.
- **Keep the folder clean**: figures are regenerated, duplicates are removed,
  and PNGs are recompressed.

Three folders hold your work:

| Folder | Role | Committed? |
|---|---|---|
| `input/` | Your data: consignes, references, SQL, project files. Read only. | No |
| `output/` | The built PDF and DOCX. | No |
| `tps/` | Report source per run. The agent's work area. | No |

Only the empty folders are in git.

---

## How it works

```mermaid
flowchart LR
    I["input/<br/>consignes and data"] --> W["Agent or commands"]
    W --> A["GUI apps on Wayland"]
    A --> F["figures/<br/>PNG + evidence record"]
    F -->|"checks pass"| R["author<br/>rapport.md + report"]
    R --> O["output/<br/>PDF + DOCX"]
    F -->|"check fails"| S["Stop and report the reason"]
```

1. **You state the work.** An AI agent reads your brief, or you write a
   `plan.json`, or you run a command.
2. **The controller picks the cheapest backend.** The order is: D-Bus or CLI,
   then AT-SPI accessibility, then Playwright over CDP, then ydotool pixel
   input.
3. **Every capture is checked.** The verifier checks the file, size, blank
   frame, window title, expected text, and error phrases. An optional vision
   check can only add a failure. It never overrides a deterministic failure.
4. **Only passing figures become evidence.** The author writes the report from
   verified evidence only. It does not invent a result.
5. **The build enforces the rules.** `autonomous-build-report` runs the capture
   script, removes duplicates, recompresses PNGs, lints the source, rejects a
   failed evidence record, and writes the PDF and DOCX. When the local ENSAM
   logo file exists, it goes on the first page.

The same guarded controller runs every path: a plan, the legacy one-command
pipeline (converted to `plan.json`), and the model planner loop. The stop
guard and the destructive-action check stay in force for all of them.

---

## Pick the right path

| When you want to... | Use | Start with |
|---|---|---|
| Describe the task in plain words | **Agent-driven** (recommended) | Ask the agent in OpenCode, Claude Code, or Codex. The agent calls `autonomous_task`. |
| Run one specific low-level step | **Other ways** | See [Other ways (secondary)](#other-ways-secondary). |

### Agent-driven (recommended)

This is the intended way to use the toolkit. Open this folder in an AI coding
agent such as OpenCode, Claude Code, or Codex. Describe the task in plain words:

```text
make my TP report for TP3. The brief is in input/consignes.md
```

The OpenCode plugin exposes three tools for this:

| Tool | Purpose |
|---|---|
| `autonomous_task` | Run or resume the whole workflow for a report folder. |
| `autonomous_doctor` | Check tools, backends, accessibility, cheatsheet, input, lock, overlay. |
| `autonomous_status` | Show the saved task state and next action. |

The agent reads `AGENTS.md`, `TOOLKIT.md`, `docs/safety.md`, and
`docs/scripts/task.md`. It calls `autonomous_task` with a report folder such as
`tps/tp3`. **You do not name commands.** The agent reads your `input/` folder
and writes the report to `output/`.

The conductor walks the stages and returns JSON:

1. Check the plan. If none exists (`needs_plan`), the agent reads `input/`,
   writes `plan.json`, and calls `autonomous_task` again.
2. Stop with `needs_approval` for a destructive action. The agent asks you once
   and retries with approval.
3. Open the app if it is closed and close it at the end only if the conductor
   started it.
4. Run the actions, capture figures, and verify every figure.
5. Author `rapport.md` from verified evidence, lint it, build the PDF and DOCX
   into `output/`, and replay the hashes.
6. On `lint_failed`, the agent fixes `rapport.md` and calls again. The run
   resumes at lint without overwriting the fix. On `app_error`, the agent calls
   `autonomous_doctor` and fixes the setup.

The same workflow is available from the shell as
`autonomous task --report tps/tp3`. Read
[task](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/task/).

### Live status overlay

While a run works, a small click-through overlay shows a plain-language
description of the current step at the top edge of the screen:

- **Top edge only**: a soft animated gradient glow with at most three calm
  colors and gentle moving sheens.
- **Floating text**: white text with a dark outline near the top edge, for
  example `Taking a screenshot of the topology · 2 of 5`. It has no background
  pill.
- **Capture safe**: the overlay hides automatically before every screenshot,
  so report figures stay clean.
- **Optional**: it needs PySide6 and `layer-shell-qt` (present on KDE Plasma).
  Set `AUTONOMOUS_IA_OVERLAY=0` to turn it off.

### Other ways (secondary)

The agent uses these building blocks internally. Call them directly only when
you need one specific step:

| Way | Command | Details |
|---|---|---|
| Plan-driven | `autonomous-tp template/validate/run/author/lint/replay` | [tp](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/tp/) |
| Model planner loop | `autonomous-plan --goal "..." --app <name>` | [planner](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/plan/) |
| Manual report | `autonomous-new-report`, `autonomous-shot`, `autonomous-md2pdf`, `autonomous-build-report` | [Quickstart](https://omarnasrii.github.io/AUTONOMOUS-AI/quickstart/) |
| Legacy one-command | `autonomous-run-tp --title ... --steps '[...]'` | [run-tp](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/run-tp/) |

The plan rules stay short: every capture needs a unique simple `name` and at
least one `expect` check. Every consigne needs at least one evidence figure or
a `verify` step.
Read [task](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/task/),
[tp](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/tp/), and
[Evidence and lint](https://omarnasrii.github.io/AUTONOMOUS-AI/evidence/).

---

## Use it well

- **Put the brief in `input/`.** Keep consignes and references there. The agent
  reads the folder. Never edit `tps/` by hand.
- **One consigne, one objective.** Use a unique capture name per proof.
- **Validate before you run.** The conductor checks the plan before any app
  starts and lists destructive steps.
- **Prefer a real API over pixels.** The order is D-Bus/CLI, AT-SPI, CDP, then
  ydotool. A bottom-of-screen app may need a focus call first.
- **Turn on validation for risky screens.** Use `--validate` for error-prone
  screens. Add `--cdp-port` when the app answers on a debug port. The tool can
  fix the error through the app and retake the figure.
- **Keep machine values out of code.** Ports, database names, containers, and
  credentials go in `~/.config/autonomous-ia/cheatsheet.yaml`. Never commit the
  cheatsheet.
- **Read the reason on failure.** The run reports the failed check or action.
  The evidence record and `run.json` hold the details.
- **Stop a run when you need to.** Create `/tmp/autonomous-ia.stop` or press
  Ctrl+C. The runner stops before the next action.
- **Allow destructive actions on purpose.** The runner refuses actions that
  delete, drop a table, erase, or send a mail. Pass `--allow-destructive` or set
  `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1` only when you intend it.
- **Test a new app by its effect.** Run the app, check its real capabilities,
  then pick the backend. Do not trust the app type alone.

---

## Safety

The tool moves the real pointer and sends keys. The guards limit the risk:

- **Stop guard.** `Session` checks the stop guard before each action. Create
  the stop file (`/tmp/autonomous-ia.stop` or `AUTONOMOUS_IA_STOP_FILE`) or
  send SIGINT.
- **Destructive actions wait.** Actions that clearly delete, erase, or send a
  message are refused. `autonomous-tp validate` lists them.
- **Stale clicks fail.** A pixel click reads the window rectangle through AT-SPI
  before it clicks. It fails when the window moved more than 4 px since the last
  observation.
- **Secrets are redacted.** Provider and OCR error text replaces key values and
  tokens with `[redacted]`. Keys come from the environment at call time.
- **One run at a time.** A desktop lock blocks a second automation run.
- **Optional overlay.** A click-through top-edge gradient glow and floating
  outlined text show a plain-language phrase while a run works. It uses at most
  three colors and hides during captures. Set `AUTONOMOUS_IA_OVERLAY=0` to turn
  it off.

Read [Safety](https://omarnasrii.github.io/AUTONOMOUS-AI/safety/) and
[SECURITY.md](SECURITY.md).

---

## Commands

| Command | What it does |
|---|---|
| `autonomous task --report DIR` | Run or resume the whole workflow: check plan, open app, capture, author, lint, build, replay. |
| `autonomous doctor` | Check desktop tools, backends, accessibility, cheatsheet, input, lock, and overlay. Use `--plan PATH` to check the exact facts a plan needs. |
| `autonomous status --report DIR` | Show the saved task state and next action. |
| `autonomous overlay --phrase "..." --step N --total M` | Update the automation status overlay during a custom script. |
| `autonomous tools` | List all tools as JSON. |
| `autonomous-run-tp --title "T" --steps '[...]'` | Legacy full pipeline: report, capture, PDF/DOCX. Returns JSON. |
| `autonomous-new-report "Title"` | Create the Markdown template and `capture.sh`, then open the editor. |
| `autonomous-shot [name]` | Interactive region capture into `figures/`. |
| `autonomous-shot --full [name]` | Full-screen capture. |
| `autonomous-shot --auto <app> [name]` | Find the window through AT-SPI, capture, crop. |
| `autonomous-shot --validate` | Check the image for errors through OCR. |
| `autonomous-shot --cdp-port P` | Fix errors through a CDP app, then retake. |
| `autonomous-md2pdf in.md [out.pdf]` | Styled A4 PDF. Default output is `in.pdf`. |
| `autonomous-build-report [dir]` | Capture, dedupe, recompress, gate evidence, build PDF and DOCX. |
| `autonomous-control <x> <y>` | Move the pointer to `(x, y)` and click. |
| `autonomous-tp template --app packet-tracer --report DIR` | Write a starter `plan.json` from a per-app template. |
| `autonomous-tp validate --plan plan.json` | Check the plan before any app starts. Lists destructive steps and quality hints. |
| `autonomous-tp run --plan plan.json --report DIR` | Run a plan: figures, evidence, manifest, report. |
| `autonomous-tp run --plan plan.json --dry-run` | Print the actions. Start nothing. |
| `autonomous-tp author --plan plan.json --report DIR` | Write `rapport.md` from verified evidence. |
| `autonomous-tp replay --run DIR/run.json --report DIR` | Re-check the figure hashes of a run. |
| `autonomous-tp lint --report DIR` | Report violations as JSON. |
| `autonomous-plan --goal "..." --app <name>` | Light model loop on the shared controller. Supports `--dry-run`, `--save-plan`, `--window-only`, and `--mask`. |
| `autonomous-mcp` | Serve `observe`, `run_goal`, `status`, `stop`, and `save_plan` over MCP on stdio. |

Add `--allow-destructive` to `autonomous task`, `autonomous-tp run`, or
`autonomous-plan` to allow actions that the safety check refuses.

The OpenCode plugin exposes `autonomous_task`, `autonomous_doctor`, and
`autonomous_status` so the agent picks the workflow without the user naming a
command. Read [task](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/task/).

`scripts/code2img` and `scripts/term2img` render code and terminal output as
PNG figures.

---

## Install and setup

The package is not on PyPI.

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

Or from a clone:

```bash
git clone https://github.com/omarnasrii/AUTONOMOUS-AI
cd AUTONOMOUS-AI
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

### System packages (Fedora)

```bash
sudo dnf install ydotool flameshot spectacle pandoc ImageMagick okular
```

For `--auto` on Qt apps, install the accessibility helpers:

```bash
sudo dnf install python3-pyatspi
pip install "autonomous-ia[auto] @ git+https://github.com/omarnasrii/AUTONOMOUS-AI"
```

`install.sh` does the system packages and the Python package in one step.

### One-time setup

```bash
# ydotool service (used by pointer and key input)
systemctl --user enable --now ydotool

# Make Qt apps visible to AT-SPI for the whole session
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf
```

Log out and back in after the accessibility change.

### Optional extras

```bash
pip install -e ".[auto]"     # dogtail / AT-SPI helpers
pip install -e ".[capture]"  # scikit-image for visual regression checks
pip install -e ".[input]"    # docling for PDF briefs

OCR uses the system `tesseract` command with the `eng` and `fra` language packs.
```

---

## Configuration

The toolkit uses defaults when the files are absent.

`~/.config/autonomous-ia/config.yaml`:

```yaml
figures_dir: "figures"   # screenshot output directory
editor: "code"           # editor for new-report
```

Machine-specific values go in `~/.config/autonomous-ia/cheatsheet.yaml`. The
app adapters and `autonomous-run-tp` read it. Never commit it.

| Variable | Value | Why |
|---|---|---|
| `AUTONOMOUS_IA_STOP_FILE` | a path | Stop sentinel file. Default: `/tmp/autonomous-ia.stop`. |
| `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE` | `1` | Allow destructive actions such as delete or erase. |
| `AUTONOMOUS_IA_LINT` | `warn` (default), `strict`, `off` | Report lint mode for `build-report`. |
| `AUTONOMOUS_IA_VISION` | `1` | Turn on the optional vision check. |
| `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODEL` | provider values | Vision endpoint. |
| `PLANNER_API_URL`, `PLANNER_API_KEY`, `PLANNER_MODEL` | provider values | Planner endpoint. |
| `QT_LINUX_ACCESSIBILITY_ALWAYS_ON` | `1` | Make Qt apps visible to AT-SPI. |

Full list: [Configuration](https://omarnasrii.github.io/AUTONOMOUS-AI/config/).

---

## GUI automation on Wayland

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
| Packet Tracer | An already-open device CLI. The canvas has no accessibility nodes and no CDP. |
| MySQL Workbench | The SQL adapter, or AT-SPI with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. |
| Terminals | `ydotool` text, or AT-SPI for menus. |
| Browsers, VS Code | Playwright. |
| LibreOffice | UNO API. |
| Anything else | `autonomous-control` (pixel fallback). |

`wtype` does not work on this desktop: the compositor has no virtual-keyboard
protocol. Use `ydotool` for text and keys. `control.goto` parks the pointer at
the origin, then moves once, because cursor detection is unreliable here.

Guides: [decision order](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/decision-order/),
[cheatsheet](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/cheatsheet/),
and [per-app guide](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/app-guide/).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `X: command not found` | Install the named system package. The message tells you which tool. |
| A Qt app is not in the AT-SPI tree | Restart it with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. |
| `ydotool` click does nothing | Start the service: `systemctl --user enable --now ydotool`. |
| `wtype` prints "Compositor does not support the virtual keyboard protocol" | Use `ydotool`. The pixel backend already does. |
| The table caption is missing | Leave a blank line before `{: caption="..." }`. |
| The PDF has no page numbers | Install WeasyPrint. The wkhtmltopdf fallback has none. |
| A pixel click fails with "window moved" | Re-observe the app. Maximize the window for a stable layout. |
| A click lands on the wrong target | Cursor detection misreads this screen. Use `control.goto` and check the effect. |
| The DOCX or PDF is not produced | Install `pandoc` and `ImageMagick`. |
| `python -m build` fails with `Operation not permitted` on `build/` | Remove the stale `build/` folder. |

---

## Project layout

```
src/autonomous_ia/
├── conductor.py     unified workflow: plan, app lifecycle, author, lint, build, replay
├── registry.py      unified CLI and tool catalog (autonomous)
├── doctor.py        preflight checks for tools, backends, cheatsheet, input
├── lifecycle.py     open and close the app for a plan
├── lock.py          single-run desktop lock
├── status.py        status file, overlay start, capture hiding
├── overlay.py       optional Qt/QML status overlay (KDE Wayland)
├── overlay.qml      click-through top-edge glow and floating status text
├── tp.py            plan pipeline: validate, run, author, replay, lint
├── plan.py          plan schema and validation
├── planner.py       light model planning loop (autonomous-plan)
├── mcp_server.py    MCP stdio server for the planner tools (autonomous-mcp)
├── session.py       one run: deadline, stop guard, backend, captures, cleanup
├── controller.py    action budget, retries, stop and safety checks
├── stop.py          stop flag, stop file, signal handlers
├── safety.py        destructive-action check
├── redact.py        secret redaction in error text
├── providers.py     shared OpenAI-compatible chat client
├── backends/        atspi, cdp, pixel, fake, registry
├── apps/            packet_tracer, mysql, terminal adapters
├── verifier.py      deterministic image and text checks
├── evidence.py      evidence records and the report gate
├── author.py        rapport.md from verified evidence
├── manifest.py      run.json, timings, replay
├── report_lint.py   machine, tool, and placeholder checks
├── vision.py        optional vision check
├── run_tp.py        legacy full TP automation (create -> capture -> build)
├── report.py        Markdown to PDF (WeasyPrint, wkhtmltopdf fallback)
├── screenshot.py    flameshot, spectacle, AT-SPI crop, validation
├── control.py       pointer control via ydotool
├── new_report.py    report template
├── build_report.py  report folder build
├── config.py        optional user config
├── process.py       clear errors for external tools
├── app_fixers.py    portable auto-fix strategies
├── cheatsheet.py    machine-specific config loader
├── error_detector.py OCR + Playwright error detection
├── cli.py           console entry points
└── templates/       report template (local logo not in git)
scripts/             code2img, term2img, local TP helpers
tests/               unit tests and GUI success-rate tests
benchmarks/          real GUI task suite and success-rate runner (see docs/benchmarks.md)
docs/                documentation site
.opencode/plugins/   OpenCode tools: autonomous_task, autonomous_doctor, autonomous_status, run_tp, tp_plan_validate, tp_run_plan, tp_lint_report
input/               your TP data (consignes, references) - content not committed
output/              generated reports (PDF, DOCX) - content not committed
tps/                 report source per run - content not committed
exemples/            worked examples
```

---

## Development

```bash
git clone https://github.com/omarnasrii/AUTONOMOUS-AI
cd AUTONOMOUS-AI
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python -m mypy
pytest -v
coverage run -m pytest && coverage report --fail-under=80
ruff check src tests benchmarks
python3 benchmarks/run.py
mkdocs build --strict
```

The CI merge gate runs the same checks, plus gitleaks, pip-audit, and
actionlint. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
The pull request rules are in `CONTRIBUTING.md`.

Build the package:

```bash
python -m build --wheel          # writes dist/*.whl
pip install dist/*.whl           # then: autonomous-tp --help
```

Remove a stale `build/` folder first if a container owns it.

---

## Documentation

- [Quickstart](https://omarnasrii.github.io/AUTONOMOUS-AI/quickstart/)
- [Safety](https://omarnasrii.github.io/AUTONOMOUS-AI/safety/)
- [Agent task workflow](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/task/)
- [Automation guide](https://omarnasrii.github.io/AUTONOMOUS-AI/automation/decision-order/)
- [tp plan runner](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/tp/)
- [Planner](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/plan/)
- [Evidence and lint](https://omarnasrii.github.io/AUTONOMOUS-AI/evidence/)
- [Configuration](https://omarnasrii.github.io/AUTONOMOUS-AI/config/)
- [API reference](https://omarnasrii.github.io/AUTONOMOUS-AI/reference/)

## License

MIT. See [LICENSE](LICENSE).
