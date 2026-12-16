# AUTONOMOUS_IA

Automation toolkit for school TPs on Wayland (KDE).

The toolkit does three jobs:

- Build a lab report (compte rendu) from Markdown.
- Capture screenshots for the report.
- Drive GUI apps (Packet Tracer, MySQL Workbench, terminals) on Wayland.

## Start here

The preferred way is to open this repository in an AI agent and describe the
task. The agent runs the commands below.

- [Quickstart](quickstart.md) — install the toolkit and build your first report.
- [Safety](safety.md) — stop a run, confirm destructive actions, protect secrets.
- [Automation guide](automation/decision-order.md) — drive a GUI app on Wayland.
- [Evidence and lint](evidence.md) — how a figure proves a result.

## Commands

| Command | Purpose |
|---|---|
| `autonomous-run-tp --title "TP 1" --steps '[...]'` | Full pipeline: source, capture, report. |
| `autonomous-new-report "TP 1"` | Create a report from the template. |
| `autonomous-shot figure1` | Capture a figure into `figures/`. |
| `autonomous-md2pdf report.md` | Build a styled A4 PDF. |
| `autonomous-build-report .` | Regenerate figures and build PDF and DOCX. |
| `autonomous-tp run --plan plan.json` | Run a plan: validated figures, evidence, report. |
| `autonomous-plan --goal "..." --app <name>` | Let a model plan the actions in a loop. |
| `autonomous task --report DIR` | Run or resume the whole workflow for a report folder. |
| `autonomous doctor` | Check the setup before a run. |
| `autonomous status --report DIR` | Show the saved task state. |
| `autonomous-control X Y` | Move the pointer and click. |

## Requirements

- Python 3.10 or newer.
- A Wayland session with KDE (spectacle, flameshot, ydotool).
- `pandoc` and `ImageMagick` for DOCX output and PNG recompression.

## License

MIT. See `LICENSE`.
