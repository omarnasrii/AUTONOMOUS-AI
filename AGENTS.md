# AUTONOMOUS_IA — Project Instructions for OpenCode

This file is read automatically when OpenCode starts in this directory.

## Required Reading (load these on startup)

1. **TOOLKIT.md** — Complete reference for GUI, web, desktop automation on this machine (Wayland/KDE). Covers:
   - ydotool (input injection; `wtype` does not work on this compositor)
   - KWin D-Bus scripting (window control)
   - AT-SPI / dogtail / pyatspi (accessibility)
   - Playwright (web/Electron)
   - Screenshot tools (spectacle, flameshot)
   - Validated capture and auto-fix (OCR, Playwright CDP)
   - Document pipeline (tp, plan, run-tp, md2pdf, build-report, pandoc)
   - TP plan runner: validate, run, author, replay, lint
   - Planner loop: `autonomous-plan` (model plans the steps)
   - Conductor workflow: `autonomous task`, `autonomous doctor`, `autonomous status`
   - Safety: stop file, destructive-action check, stale-window check, redaction, desktop lock, overlay
   - Evidence records and the report gate
   - Pointer control helper (control.py)
   - Decision order for automation tasks

2. **docs/automation/cheatsheet.md** — Quick reference: which tool to try first, key gotchas

3. **docs/automation/app-guide.md** — Per-app strategies (Packet Tracer, MySQL Workbench, terminals, browsers, VS Code, LibreOffice)

4. **docs/safety.md** — Stop, confirm, and secret rules.

5. **docs/scripts/task.md** — The conductor workflow and tool routing.

## Agent Tool Routing (automatic)

Do not wait for the user to name a command. For any report, TP, capture, or
build request:

1. Call the plugin tool `autonomous_task` with a report folder such as
   `tps/<name>`. The CLI equivalent is `autonomous task --report tps/<name>`.
2. If it returns stage `needs_plan`: read `input/`, write `plan.json` in the
   report folder, and call `autonomous_task` again. Start from a template when
   one fits: `autonomous-tp template --app <app> --report <dir>`.
3. If it returns `needs_approval`: ask the user once. Call again with
   `allowDestructive: true` or `--allow-destructive`.
4. If it returns `lint_failed`: fix `rapport.md`, then call again. It resumes at
   lint without overwriting the report.
5. If it returns `app_error` or a missing tool: call `autonomous_doctor` with
   the plan path, fix the reported item, then retry.
6. If it returns `done`: report the PDF and DOCX paths from the result.

For one-off or low-level work, keep using `run_tp`, `tp_plan_validate`,
`tp_run_plan`, `tp_lint_report`, `autonomous-shot`, and the other commands.

## Project Purpose

Automation toolkit for school TPs (travaux pratiques):
- Generate structured lab reports (comptes rendus) from Markdown templates
- Drive GUI apps (Cisco Packet Tracer, MySQL Workbench, terminals) on Wayland
- Capture screenshots for reports
- Enforce source-only storage (no generated files in git)

## Key Commands

| Command | Purpose |
|---------|---------|
| `autonomous-run-tp` | One command end-to-end: source, launch, validated screenshots, PDF/DOCX. Returns JSON. |
| `autonomous-new-report` | Create markdown + capture.sh from template |
| `autonomous-shot` | Interactive screenshot (flameshot) |
| `autonomous-shot --full` | Full screen screenshot (spectacle) |
| `autonomous-shot --auto <app>` | Automated window capture via AT-SPI |
| `autonomous-shot --validate` | Capture and check the image for errors (OCR, needs tesseract) |
| `autonomous-shot --cdp-port P` | Also fix errors through the app (Playwright), then retake |
| `autonomous-md2pdf report.md` | Build styled A4 PDF (WeasyPrint, auto-numbered) |
| `autonomous-build-report dir/` | Run capture.sh, dedupe, recompress, build PDF/DOCX (outputs to output/) |
| `autonomous-control <x> <y>` | Pointer control via ydotool (origin clamp, one move) |
| `autonomous-tp template --app <app> --report DIR` | Write a starter `plan.json` for an app. |
| `autonomous-tp validate --plan plan.json` | Check a plan before any app starts. Lists destructive steps and quality hints. |
| `autonomous-tp run --plan plan.json --report DIR` | Run a plan: figures, evidence, manifest, report. |
| `autonomous-tp run --plan plan.json --allow-destructive` | Allow destructive actions (delete, drop table, erase, send mail). |
| `autonomous-tp author --plan plan.json --report DIR` | Write `rapport.md` from verified evidence. |
| `autonomous-tp replay --run DIR/run.json` | Re-check the figures of a past run. |
| `autonomous-tp lint --report DIR` | Report violations as JSON. |
| `autonomous-plan --goal "..." --app <name>` | Light model loop: observe, read command lines, run them. |
| `autonomous task --report DIR` | Run or resume the whole workflow for a report folder. |
| `autonomous doctor --plan PATH` | Check setup and the exact app facts a plan needs. |
| `autonomous status --report DIR` | Show task state and next action. |
| `autonomous tools` | Print the tool catalog as JSON. |

`scripts/code2img` and `scripts/term2img` are local image helpers. The OpenCode
plugin adds the tools `autonomous_task`, `autonomous_doctor`,
`autonomous_status`, `run_tp`, `tp_plan_validate`, `tp_run_plan`, and
`tp_lint_report`.

## Safety and stop

- Stop a run: create `/tmp/autonomous-ia.stop` (or the path in
  `AUTONOMOUS_IA_STOP_FILE`) or press Ctrl+C. The session checks before each
  action.
- Destructive actions (`delete`, `drop table`, `erase`, `mkfs`, `rm -rf`,
  `shutdown`, `send mail`) are refused unless you pass `--allow-destructive` or
  set `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1`.
- A pixel click fails when the window moved since the last observation.
- Error text redacts key values. Keys come from the environment only.
- One run holds a desktop lock. A second run stops with stage `blocked`.
- The optional overlay shows a top-edge gradient glow and floating outlined
  status text (3 colors at most). Captures hide it. Set
  `AUTONOMOUS_IA_OVERLAY=0` to turn it off.
- `autonomous-plan` needs `PLANNER_API_URL`, `PLANNER_API_KEY`, and
  `PLANNER_MODEL`. Read `docs/scripts/plan.md`, `docs/scripts/task.md`, and
  `docs/safety.md`.

## OpenCode Plugins & Skills (configured)

| Plugin / Skill | Source | Purpose | Why Not Alternatives |
|----------------|--------|---------|----------------------|
| `@dietrichgebert/ponytail` | npm (global) | Concise agent behavior | Built-in |
| `opencode-agent-skills` | npm (project) | Dynamic skill discovery from `.opencode/skills/`, `~/.config/opencode/skills/` | `opencode-skills-collection` auto-downloads; this is lighter, no vault sync |
| `playwright-cli` skill | `playwright-cli install --skills` | Interactive Playwright commands for quick browser tasks | Playwright MCP adds server hop; you use Playwright direct in Python |
| `packet-tracer` skill | `.opencode/skills/packet-tracer/` | Cisco Packet Tracer: CLI + KWin + pixel fallback | `opencode-power-pack` is generic |
| `mysql-workbench` skill | `.opencode/skills/mysql-workbench/` | MySQL Workbench: CDP + AT-SPI + KWin | Custom skill for Qt app with CDP |
| `terminal` skill | `.opencode/skills/terminal/` | Terminal: ydotool + clipboard + KWin | `opencode-power-pack` is generic |

### Quality Skills (accuracy, error handling, reliability)

| Skill | Source | What It Improves |
|-------|--------|------------------|
| `systematic-debugging` | osmontero/opencode-skills | Flaky captures, intermittent failures — forces root-cause before fix |
| `verifying-before-completion` | osmontero/opencode-skills | Requires fresh evidence (run mockup TP, check PDF) before "done" |
| `test-driven-development` | osmontero/opencode-skills | Bug fixes in pipeline — write failing test first, then fix |
| `tdd-workflow` | archibate/dotfiles-opencode | Strict 7-step TDD cycle for `src/autonomous_ia/` changes |
| `anti-defensive` | archibate/dotfiles-opencode | Fail-fast: no swallowed errors, no `try/except: pass`, explicit error handling |
| `mistake-notebook` | archibate/dotfiles-opencode | Records severe mistakes with solutions for future reference |
| `testing-safe-protocol` | archibate/dotfiles-opencode | Safe testing: no side effects on network, DB, filesystem |
| `testing-skills` | osmontero/opencode-skills | Skill discipline: ensures skills actually change behavior |
| `code-quality-metrics` | archibate/dotfiles-opencode | Measures complexity, coupling, test coverage on toolkit code |
| `receiving-code-review` | osmontero/opencode-skills | Structured feedback processing, verify claims before implementing |
| `writing-plans` | osmontero/opencode-skills | Decompose specs into ordered tasks with acceptance criteria |

**Explicitly skipped (duplicate or incompatible):**
- `@isac322/kwin-mcp-opencode` — OpenCode V1 only; duplicates KWin D-Bus + ydotool stack
- `kwin-mcp` MCP server — duplicates `gdbus` + `control.py`; adds network hop
- `playwright-mcp` MCP server — duplicates direct Playwright (already in `pyproject.toml`); adds network hop
- `opencode-skills-collection` — overlaps with `opencode-agent-skills` (both do discovery)
- `opencode-power-pack` — 55 generic skills; Packet Tracer / MySQL Workbench need custom skills
- `ravinani02/opencode-agent-skills` (python-testing-patterns, error-handling-patterns) — private repo, auth failed

## Automation Decision Order (always follow)

1. **D-Bus / CLI / App API** — Native, fastest
2. **AT-SPI (dogtail/pyatspi)** — GTK/Qt apps with a11y on
3. **Playwright (CDP)** — Web/Electron apps
4. **ydotool + control.py** — Pixel fallback (last resort)

## Wayland Constraints

- No xdotool, wmctrl, kdotool — use ydotool/KWin/AT-SPI/Playwright
- `wtype` fails with "Compositor does not support the virtual keyboard protocol".
  Use `ydotool` for text and keys.
- Qt apps need `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` for AT-SPI
- An app with a debug port (`--remote-debugging-port`) works with Playwright.
  Test the running app, do not trust the app type. A CDP path also enables
  validated capture with auto-fix.
- No absolute mouse in ydotool. `control.goto(x, y)` parks the pointer at the
  origin, then moves once in screen pixels. Cursor detection is unreliable here,
  so verify a click by its effect.

## Storage Rules (enforced by build-report)

- **Every report must show the local ENSAM logo on its first page when the file
  is present.** The logo is `src/autonomous_ia/templates/logo-ensam.png`. It is
  not in git; keep it locally. `md2pdf` and `build-report` add it automatically
  when the file exists.
- Only source in git: `rapport.md`, `capture.sh`, code, `figures/` (regenerated)
- No `*.pdf`, `*.docx`, `figures/*.png` committed
- One figure per unique content (deduped)
- PNGs recompressed (`magick mogrify -strip -define png:compression-level=9`)
- **Input data (consignes, references, SQL, project files) goes in `input/`** — read it, never modify it
- **Generated documents (PDF, DOCX) go in `output/`** — never in project root
- **Screenshots go in `figures/`** — never in project root
- **Report source per run goes in `tps/`** — the agent's work area, the user does not touch it
- **Opened applications must be closed after automation finishes** — no orphan processes
- **Generated documents must not include machine-specific details** (OS version, DE, Wayland/X11, app implementation details like Electron/Chromium, automation method). Keep reports portable and professional. The file must carry no generator or tool metadata, and no line that says it was produced automatically. It must read as if a person wrote it.
- **Machine-specific values (ports, database names, container names, credentials, paths) go in the cheatsheet** (`~/.config/autonomous-ia/cheatsheet.yaml`). Repo code stays portable. Never commit the cheatsheet.

## Overlay during automation

The overlay is for automation and report work, not for plain code edits or
tests. The conductor, plan runner, screenshot command, planner, and build
commands start it themselves.

For a custom automation script (for example, VSCode captures for a TP), update
the overlay before each step and mark the end:

```bash
autonomous overlay --phrase "Compiling the C++ exercises" --step 1 --total 5
autonomous overlay --done
```

The capture and input helpers also show a fallback phrase and hide the overlay
during every screenshot.

## How to Fulfil a Request

The user speaks in plain words. Select the cheapest path that reaches the goal.
Never ask the user to name a command.

### "Make me a report for TP X"
Read `input/` for the brief and the reference data. If the brief is missing,
ask the user. Read machine values (ports, database, container) from the
cheatsheet.

Start with `autonomous_task` on a report folder such as `tps/<name>`. Follow the
routing steps above. For a simple scripted run, `run_tp` remains available as a
native tool.

### "Make a TP report with a proof for each step"
Write `plan.json` in the report folder, then call `autonomous_task`. A template
gives a starter plan: `autonomous-tp template --app <app> --report tps/<name>`.
The conductor validates, opens the app, runs the plan, authors, lints, builds,
and replays. It resumes after a lint fix. The low-level commands remain
available:

```bash
autonomous-tp template --app <app> --report tps/<name>
autonomous-tp validate --plan plan.json
autonomous-tp run --plan plan.json --report tps/<name>
autonomous-tp author --plan plan.json --report tps/<name>
```

A figure enters the report only when its evidence record passes. Do not paste a
result that no capture shows. Read `docs/scripts/tp.md`, `docs/scripts/task.md`,
and `docs/evidence.md` before the first plan.

### "Do it with the model"
When the user asks for a model-driven run, use
`autonomous-plan --goal "..." --app <name>`. Read `docs/scripts/plan.md`. The
same stop and destructive checks apply.

### "Capture this result in <app>"
Capture a figure. When the app can show an error (red text, a dialog), turn on
validation. When the app answers on a CDP port, turn on auto-fix so the tool
fixes and retakes by itself. Then the report never contains an error image.

### "Build the PDF"
Build the report folder. Output goes to `output/`. The source folder keeps
only `rapport.md`, `capture.sh`, and `figures/`.

### Code comments

Write no comments in code. Do not add `#`, `//`, or `/* */` comments to
source, test, script, or configuration files. Put behavior and invariants in
tests and lint settings, not comments. Keep code clear with short functions and
good names. Keep docstrings and `#!` shebangs. A test rejects comments in code
files.

### Rules for every path
- Put machine-specific values in the cheatsheet, never in repo code.
- Do not change repo code while you build a TP. You may write only:
  - the cheatsheet (`~/.config/autonomous-ia/cheatsheet.yaml`),
  - `.local-cheatsheet.md`,
  - the data folders `input/`, `tps/`, `output/`.
  Never edit `src/`, `scripts/`, `docs/`, `tests/`, `AGENTS.md`, `README.md`,
  `TOOLKIT.md`, or `pyproject.toml`. To change the toolkit, the user starts a
  development session.
- Close every app you open. No orphan processes.
- Never leave a PDF, DOCX, or PNG in the project root.
- **Never ask the user to perform manual steps (clicking, typing, wiring, configuring) unless there is no other possible way to progress.** The agent must exhaust all automation options (D-Bus, CLI, AT-SPI, Playwright, ydotool, KWin scripts, IPC) before requesting human intervention. If manual action is truly unavoidable, state exactly what, why automation failed, and what was attempted.