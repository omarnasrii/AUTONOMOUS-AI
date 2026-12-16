# run-tp

Legacy full pipeline. It converts the steps into `plan.json` and runs the shared
plan engine, so the lock, status, evidence, author, lint, and build paths are the
same. For new work with proof per step, prefer `autonomous-tp` or
`autonomous-plan`.

Run a full TP automatically: create report, capture screenshots, build PDF/DOCX.

Designed for agent use — single command, returns JSON with output paths.
OpenCode also exposes it as a native tool, `run_tp`.

## Usage

```bash
autonomous-run-tp \
  --title "TP3 Réseau" \
  --desc "Configure OSPF sur 3 routeurs" \
  --steps '[...]' \
  --validate \
  --work-dir /tmp
```

## Options

| Option | Effect |
|---|---|
| `--title` | TP title (required) |
| `--desc` | Description/objective |
| `--steps` | JSON array of step objects |
| `--validate` | Enable screenshot validation (OCR) |
| `--max-retries` | Max validation retries (default: 3) |
| `--output-dir` | Output directory for PDF/DOCX (default: `./output/`) |
| `--work-dir` | Work directory for report source (default: `tps/` in cwd) |
| `--dry-run` | Write the source and return the capture script. Run nothing. |
| `--force` | Replace an existing report source for the same title and date. |

## Step Format

Steps are a JSON array. Each step has an `action`.

| Action | Fields | Effect |
|---|---|---|
| `open` | `app`, `file`?, `cdp_port`?, `profile`?, `cd`?, `url`? | Launch an app |
| `capture` | `app`, `name`, `mode`? (`auto` or `full`), `cdp_port`? | Screenshot the app |
| `execute` | `cmd` | Run a shell command |
| `wait` | `seconds` | Pause |

The apps `open` can launch: `packet-tracer`, `mysql-workbench`, `konsole`,
`vscode`, `browser`. `capture` accepts any window name.

An invalid action or app stops the run with a clear message. Nothing is
dropped silently.

### Examples

```json
{"app": "konsole", "action": "open", "cd": "/home/user/tp3", "profile": "TP3"}
{"app": "mysql-workbench", "action": "open", "cdp_port": 9222}
{"app": "packet-tracer", "action": "open", "file": "/home/user/tp3.pkt", "cdp_port": 9223}
{"action": "wait", "seconds": 8}
{"app": "mysql-workbench", "action": "capture", "name": "themes", "cdp_port": 9222}
{"action": "execute", "cmd": "python3 server.py"}
```

## Complete Example

```bash
autonomous-run-tp \
  --title "TP3 Base de Données" \
  --desc "Créer et interroger la base DEVSOFT" \
  --steps '[
    {"app": "mysql-workbench", "action": "open"},
    {"action": "wait", "seconds": 8},
    {"app": "mysql-workbench", "action": "capture", "name": "editor"}
  ]' \
  --validate
```

The `cdp_port` comes from the cheatsheet when a step omits it.

## Behaviour

- A capture that produces no figure **stops the run**. A report never contains a
  missing or error image.
- A second run with the same title and date **does not overwrite** the report
  source. Pass `--force` to replace it.
- Each capture writes an evidence record. `build-report` rejects a figure with a
  missing or failed record. See [Evidence and lint](../evidence.md).
- Screenshots with `--validate` are checked by OCR. With `--cdp-port`, the tool
  fixes the error through the app and retakes, up to `--max-retries`.
- The PDF and DOCX are named after the title and **replace** the previous run:
  `output/<title-slug>.pdf` and `output/<title-slug>.docx`.
- The report reads as if a person wrote it. It holds no machine detail, no
  automation term, and no generator metadata. The PDF carries no producer name.
  `wait` steps are timing only and never appear in the text.
- Progress is reported per step.

## Output

Returns JSON on stdout:

```json
{
  "success": true,
  "title": "TP3 Base de Données",
  "report_dir": "/home/user/.../tps/tp3-base-de-donnees-2026-12-01",
  "pdf": "/home/user/.../output/tp3-base-de-donnees.pdf",
  "docx": "/home/user/.../output/tp3-base-de-donnees.docx",
  "figures": ["/home/user/.../figures/themes.png"],
  "warnings": [],
  "log": "..."
}
```

On failure, `success` is `false` and `error` explains why. The command exits
non-zero.

## Dry run

```bash
autonomous-run-tp --title "TP3" --steps '[...]' --dry-run
```

Writes `rapport.md` and `capture.sh`, then returns the generated script. Use it
to review the plan before any app starts.

## Machine-Specific Config

Create `~/.config/autonomous-ia/cheatsheet.yaml` (not in repo):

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

A step that omits `cdp_port` takes it from the cheatsheet.

## Agent Usage

OpenCode exposes the pipeline as a native tool, `run_tp`. Prefer it over a shell
call. It takes the fields `title`, `description`, `steps`, `validate`,
`dryRun`, and `outputDir`.
