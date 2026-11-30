# Configuration

The toolkit has no config file. Configure it with CLI options and environment
variables.

## CLI options

| Command | Option | Default |
|---|---|---|
| `autonomous-shot` | `--dir` | `figures` |
| `autonomous-md2pdf` | second argument | input path with `.pdf` |

## Environment variables

| Variable | Value | Why |
|---|---|---|
| `QT_LINUX_ACCESSIBILITY_ALWAYS_ON` | `1` | Make Qt apps visible to AT-SPI. Required for `shot --auto` on Qt apps. |
| `QT_QPA_PLATFORM` | `wayland` | Set by `shot` and `control` for spectacle. |
| `PYTHONPATH` | `src` | Set by the legacy wrappers in `scripts/`. |

## Accessibility setup

Persist the accessibility variable for the desktop session:

```bash
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf
```

Log out and back in to apply it.

## ydotool

The `control` module needs the `ydotoold` user service:

```bash
systemctl --user enable --now ydotool
systemctl --user is-active ydotool
```
