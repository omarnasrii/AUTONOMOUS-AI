# Configuration

The toolkit has an optional config file, a machine-specific cheatsheet, and environment variables.

## Config file (global settings)

- Path: `$XDG_CONFIG_HOME/autonomous-ia/config.yaml`, or `~/.config/autonomous-ia/config.yaml`.
- Start from `config.example.yaml` in the repository.
- The loader ignores keys that are not settings.

```yaml
figures_dir: "figures"
editor: "code"
```

| Key | Default | Used by |
|---|---|---|
| `figures_dir` | `figures` | `autonomous-shot` output directory. |
| `editor` | `code` | `autonomous-new-report` opens the new files in this editor. |

## Machine-specific cheatsheet (not in repo)

For machine-specific paths, ports, and credentials, create
`~/.config/autonomous-ia/cheatsheet.yaml`:

```yaml
mysql-workbench:
  db_host: "127.0.0.1"
  db_port: 3306
  user: "<read-only user>"
  db_password: "<password>"
  database: "DEVSOFT"
  connection_name: "TP Base de Donnees"
  window_match: "mysql-workbench"

packet-tracer:
  launcher: distrobox
  container: "<container>"
  binary: "<path inside the container>"
  window_match: "PacketTracer"
  cdp_port: 9223

konsole:
  profile: "TP3"
  working_dir: "/home/user/TP3"
```

Never commit this file. Use a dedicated read-only database account for
automation. Read at runtime by `autonomous_ia.cheatsheet.load_cheatsheet()`.
Used by `autonomous-run-tp`, `autonomous-tp`, and the app adapters.

Packet Tracer has no CDP endpoint. Do not set `cdp_port` for it unless the
running instance really answers on that port.

## CLI options

| Command | Option | Default |
|---|---|---|
| `autonomous-shot` | `--dir` | the `figures_dir` setting |
| `autonomous-md2pdf` | second argument | input path with `.pdf` |
| `autonomous-tp template` | `--app`, `--report`, `--title`, `--force` | title: `TP <app>` |
| `autonomous-tp run` | `--allow-destructive` | off |
| `autonomous doctor` | `--plan` | off |
| `autonomous-plan` | `--goal`, `--app`, `--out`, `--max-turns`, `--allow-destructive`, `--dry-run`, `--save-plan`, `--window-only`, `--mask` | see [plan](scripts/plan.md) |

## Environment variables

| Variable | Value | Why |
|---|---|---|
| `QT_LINUX_ACCESSIBILITY_ALWAYS_ON` | `1` | Make Qt apps visible to AT-SPI. Required for `shot --auto` on Qt apps. |
| `QT_QPA_PLATFORM` | `wayland` | Set by `shot` for spectacle. |
| `XDG_CONFIG_HOME` | a path | Change the config file location. |
| `AUTONOMOUS_IA_STOP_FILE` | a path | Stop sentinel file. Default: `/tmp/autonomous-ia.stop`. |
| `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE` | `1` | Allow destructive actions such as delete or erase. |
| `AUTONOMOUS_IA_OVERLAY` | `0` to disable | Turn the desktop status overlay off. |
| `AUTONOMOUS_IA_STATE_DIR` | a path | Folder for status, overlay, and lock files. Default: `/tmp/autonomous-ia`. |
| `AUTONOMOUS_IA_LOCK_FILE` | a path | Desktop lock path. |
| `AUTONOMOUS_IA_LINT` | `warn` (default), `strict`, `off` | Report lint mode for `build-report`. `strict` blocks the build. |
| `AUTONOMOUS_IA_VISION` | `1` | Turn on the optional vision check. It can only add a failure. |
| `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODEL` | provider values | Vision endpoint. Keep the key in the environment, never in a file. |
| `PLANNER_API_URL`, `PLANNER_API_KEY`, `PLANNER_MODEL` | provider values | Planner endpoint for `autonomous-plan`. |
| `AUTONOMOUS_IA_OCR_CACHE` | a path | OCR cache folder. |

See [Safety](safety.md) for the stop file and destructive check.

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
