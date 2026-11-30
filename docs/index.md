# AUTONOMOUS_IA

Automation toolkit for school TPs on Wayland (KDE).

The toolkit does three jobs:

- Build a lab report (compte rendu) from Markdown.
- Capture screenshots for the report.
- Drive GUI apps (Packet Tracer, MySQL Workbench, terminals) on Wayland.

## Install

The package is not on PyPI. Install it from the repository:

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

Run `./install.sh` to install system packages and the Python package together.

## Commands

| Command | Purpose |
|---|---|
| `autonomous-new-report "TP 1"` | Create a report from the template. |
| `autonomous-shot figure1` | Capture a figure into `figures/`. |
| `autonomous-md2pdf report.md` | Build a styled A4 PDF. |
| `autonomous-build-report .` | Regenerate figures and build PDF and DOCX. |
| `autonomous-control X Y` | Move the pointer and click. |

Start with the [Quickstart](quickstart.md). Read the
[Automation Guide](automation/decision-order.md) to automate a GUI app.

## Requirements

- Python 3.10 or newer.
- A Wayland session with KDE (spectacle, flameshot, ydotool).
- `pandoc` and `ImageMagick` for DOCX output and PNG recompression.

## License

MIT. See `LICENSE`.
