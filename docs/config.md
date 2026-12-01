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

For machine-specific paths, ports, passwords — create `~/.config/autonomous-ia/cheatsheet.yaml`:

```yaml
mysql-workbench:
  docker_container: "tp3-mariadb"
  database: "DEVSOFT"
  cdp_port: 9222
  db_password: "root"
  connection_name: "Local MariaDB"

packet-tracer:
  cdp_port: 9223
  project_path: "/home/user/packettracer/projects/tp3.pkt"

konsole:
  profile: "TP3"
  working_dir: "/home/user/TP3"
```

Read at runtime by `autonomous_ia.cheatsheet.load_cheatsheet()`. Used by `autonomous-run-tp` and auto-fix strategies.

## CLI options

| Command | Option | Default |
|---|---|---|
| `autonomous-shot` | `--dir` | the `figures_dir` setting |
| `autonomous-md2pdf` | second argument | input path with `.pdf` |

## Environment variables

| Variable | Value | Why |
|---|---|---|
| `QT_LINUX_ACCESSIBILITY_ALWAYS_ON` | `1` | Make Qt apps visible to AT-SPI. Required for `shot --auto` on Qt apps. |
| `QT_QPA_PLATFORM` | `wayland` | Set by `shot` for spectacle. |
| `XDG_CONFIG_HOME` | a path | Change the config file location. |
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
