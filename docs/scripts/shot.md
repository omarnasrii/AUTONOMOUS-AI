# shot

Capture a screenshot into `figures/`.

## Usage

```bash
autonomous-shot [name]                  # interactive region (flameshot)
autonomous-shot --full [name]           # full screen (spectacle)
autonomous-shot --auto <app> [name]     # crop to an app window (AT-SPI)
autonomous-shot --dir <dir> [name]      # change the output directory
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

## Legacy wrapper

```bash
./scripts/shot --full figure2
```
