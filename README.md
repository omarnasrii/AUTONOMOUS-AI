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

The same guarded controller runs every path: a plan, the one-command pipeline,
and the model planner loop. The stop guard and the destructive-action check
stay in force for all of them.

---

## Pick the right path

| When you want to... | Use | Start with |
|---|---|---|
| Describe the task in plain words | **Agent-driven** (recommended) | Open the repo in OpenCode, Claude Code, or Codex. |
| Prove each step of a multi-step TP | **Plan-driven** | `autonomous-tp` |
| Build a small report from one Markdown file | **Manual** | `autonomous-new-report` |
| Let a model pick the actions | **Planner loop** | `autonomous-plan` |
| Run a scripted pipeline in one call | **Legacy pipeline** | `autonomous-run-tp` |

### Agent-driven (recommended)

Open this folder in an AI coding agent such as OpenCode, Claude Code, or Codex.
Describe the task in plain words:

```text
write my TP report for today's lab
open Packet Tracer and capture the switch configuration
open these three websites and capture each one
```

The agent reads `AGENTS.md`, `TOOLKIT.md`, and `docs/safety.md`. It reads your
`input/` folder and writes the report to `output/`. The agent picks the
commands and runs them.

The rest of this page lists those same commands for when you run them yourself.

### Plan-driven report

Use a plan when each consigne needs its own figure and a proof. The plan states
the actions and the checks that prove each capture.

```bash
autonomous-tp validate --plan plan.json                 # start nothing
autonomous-tp run --plan plan.json --report tps/tp3     # figures, evidence, run.json
autonomous-tp author --plan plan.json --report tps/tp3  # rapport.md from proof
autonomous-tp replay --run tps/tp3/run.json --report tps/tp3
autonomous-tp lint --report tps/tp3
```

A small plan:

```json
{
  "version": 1,
  "tp": {"title": "TP Reseau", "module": "Reseaux", "group": "INDIA"},
  "apps": [{"name": "packet-tracer"}],
  "consignes": [
    {
      "id": "1",
      "title": "Verifier la topologie",
      "steps": [
        {"action": "focus", "target": {"window": "Cisco Packet Tracer"}},
        {"action": "capture", "name": "topology",
         "expect": [{"kind": "no_error_phrase"}]}
      ],
      "evidence": ["topology"]
    }
  ]
}
```

Plan rules:

- Every consigne has an `id`, a `title`, steps, and at least one evidence figure.
- Every capture has a simple unique `name` and at least one `expect`.
- `expect` kinds: `file_valid`, `min_size`, `not_blank`, `window_title`,
  `text_present`, `no_error_phrase`.
- Plan steps: `focus`, `click`, `type`, `key`, `wait`, `run`, `open`, `capture`.
- A `run` step runs a shell command (subject to the safety check).
- An `open` step needs an `app` name and optional launch options.
- A plan can use more than one app. Each action can name its `app`.

The run stops on a failed check, a repeated action, two actions without
progress, the action budget, the deadline, a stop file, or a destructive action
that lacks approval. Each action entry in `run.json` records its `duration_ms`.
Read [tp](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/tp/) and
[Evidence and lint](https://omarnasrii.github.io/AUTONOMOUS-AI/evidence/).

### Manual report (small)

```bash
autonomous-new-report "TP 1"      # creates tp-1-<date>.md and capture.sh
autonomous-shot figure1           # capture into figures/
autonomous-md2pdf tp-1-<date>.md  # build tp-1-<date>.pdf
```

The PDF has page numbers. Headings, figures, and tables are numbered
automatically. Refer to a figure in Markdown:

```markdown
![Capture d'écran](figures/figure1.png)
```

The caption comes from the alt text. For a table caption, leave a blank line
before the marker:

```markdown
| A | B |
|---|---|
| 1 | 2 |

{: caption="Résultats des tests" }
```

### Planner loop (optional)

Give a goal. The model reads the screen and replies with one command per line.
The loop runs each line through the same controller.

```bash
export PLANNER_API_URL=https://provider.example/v1
export PLANNER_API_KEY=...
export PLANNER_MODEL=...
autonomous-plan --goal "open the topology and capture it" --app packet-tracer
```

The command language is `focus`, `click X Y` or `click "element"`, `type`,
`key`, `wait`, `capture`, and `done`. An unknown line never runs. Read
[planner](https://omarnasrii.github.io/AUTONOMOUS-AI/scripts/plan/).

### Legacy one-command pipeline

`autonomous-run-tp` takes a JSON list of steps and returns JSON with the output
paths. It is useful for simple scripted TPs.

```bash
autonomous-run-tp \
  --title "TP 1" --desc "Configure OSPF" \
  --steps '[{"app": "konsole", "action": "open", "cd": "/tmp"}, {"app": "konsole", "action": "capture", "name": "terminal"}]' \
  --validate
```

For new work with proof per step, prefer `autonomous-tp` or `autonomous-plan`.

---

## Use it well

- **Put the brief in `input/`.** Keep consignes and references there. The agent
  reads the folder. Never edit `tps/` by hand.
- **One consigne, one objective.** Use a unique capture name per proof.
- **Validate before you run.** `autonomous-tp validate --plan plan.json` starts
  nothing. It lists destructive steps.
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
| `autonomous doctor` | Check desktop tools, backends, accessibility, cheatsheet, input, lock, and overlay. |
| `autonomous status --report DIR` | Show the saved task state and next action. |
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
| `autonomous-tp validate --plan plan.json` | Check the plan before any app starts. Lists destructive steps. |
| `autonomous-tp run --plan plan.json --report DIR` | Run a plan: figures, evidence, manifest, report. |
| `autonomous-tp run --plan plan.json --dry-run` | Print the actions. Start nothing. |
| `autonomous-tp author --plan plan.json --report DIR` | Write `rapport.md` from verified evidence. |
| `autonomous-tp replay --run DIR/run.json --report DIR` | Re-check the figure hashes of a run. |
| `autonomous-tp lint --report DIR` | Report violations as JSON. |
| `autonomous-plan --goal "..." --app <name>` | Light model loop on the shared controller. |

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
pip install -e ".[ocr]"      # OCR engine ensemble
pip install -e ".[input]"    # docling for PDF briefs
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
tests/               unit tests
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

pytest -v
coverage run -m pytest && coverage report --fail-under=60
ruff check src tests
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
