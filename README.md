# AUTONOMOUS_IA

Desktop tools for OpenCode on KDE Wayland, plus a small Markdown report
builder.

The project has two parts:

- `desktop_mcp`: a stdio MCP server with `screenshot`, `click`, `type`, `scroll`,
  `windows`, and `wait`. OpenCode does all the thinking. The server only sends
  input and returns screenshots with coordinates.
- `autonomous_ia`: an optional report builder for school TPs (comptes rendus).
  It turns Markdown into a styled A4 PDF and DOCX.

## Install

Python 3.12 or newer.

```bash
pip install -e ".[desktop]"        # desktop tools
pip install -e ".[dev,desktop]"    # plus tests and docs
```

The desktop tools need:

- KDE Plasma 6 on Wayland
- `xdg-desktop-portal` and `xdg-desktop-portal-kde`
- `spectacle` (screenshots)
- `wl-clipboard` (`wl-copy` and `wl-paste`)
- system packages for `dbus-python` and `PyGObject`

The report tools also need `pandoc` (DOCX) and ImageMagick (PNG recompress).

The first portal connection shows a permission dialog once. The server saves a
restore token in `~/.local/state/desktop-mcp/restore_token.json`. Later
sessions connect without a dialog. If the token is stale, the server retries
without it.

## OpenCode config

In `~/.config/opencode/opencode.jsonc`:

```jsonc
{
  "mcp": {
    "servers": {
      "desktop_mcp": {
        "type": "local",
        "command": ["desktop-mcp"]
      }
    }
  },
  "permissions": [
    { "action": "desktop_mcp_*", "resource": "*", "effect": "ask" }
  ]
}
```

For a source checkout without install, use
`["python3", "-m", "desktop_mcp.server"]` with `"environment": { "PYTHONPATH": "/path/to/AUTONOMOUS_IA/src" }`.

Use a model with image input. OpenCode shows the returned PNG to the model.
`openrouter/~google/gemini-flash-latest` was tested with an MCP screenshot and
described it correctly. The default `nemotron` model does not read images.

## Desktop tools

| Tool | Action |
|---|---|
| `screenshot` | Capture the full screen or one window. Return a PNG and a `screenshot_id` with offset and scale. |
| `click` | Click left, right, or double, or drag, at coordinates from a `screenshot_id`. |
| `type` | Type text with French accents, or press a key or a chord. |
| `scroll` | Scroll at coordinates from a `screenshot_id`. |
| `windows` | List, focus, or launch a window. Fail when nothing matches. |
| `wait` | Wait for the screen to settle or change. Always stop at the time limit. |

Every input action returns a new screenshot with its own ID. The server
converts the coordinates itself.

Safety and behavior:

- The stop file `/tmp/autonomous-ia.stop` stops the next call. Set
  `AUTONOMOUS_IA_STOP_FILE` to change the path.
- Each input action takes a short desktop lock. A concurrent action from
  another client fails.
- The server returns an error when the same action has no visible effect 3
  times.
- Held keys and buttons release on stop and on error.
- `type` with `text` uses the system clipboard and `Shift+Insert`.
- Set the permission action `desktop_mcp_*` with resource `*` to `ask`. A raw
  click can be destructive and the server cannot classify it.

Each call is logged to `~/.local/state/desktop-mcp/calls.jsonl`, including its
arguments. Do not type secrets.

## Report tools

| Command | Action |
|---|---|
| `autonomous-new-report "TP 1"` | Create `<slug>-<date>.md` and a capture script, then open the editor. |
| `autonomous-md2pdf report.md [out.pdf]` | Build a styled A4 PDF. Add `--typst` for the Pandoc engine. |
| `autonomous-build-report [dir]` | Run `capture.sh`, dedupe and recompress figures, build PDF and DOCX into `output/`. Supports `--dry-run`, `--name`, and `--output-dir`. |

The report builder is optional and independent from the desktop tools.

## Layout

```
src/desktop_mcp/     MCP server: portal input, capture, KWin windows, safety
src/autonomous_ia/   Report builder
tests/               Offline tests
docs/                Short docs
exemples/mockup-tp/  Sample report folder
```

## Tests

```bash
pytest -q
ruff check src tests
python -m mypy
```

The MCP server tests run offline. Tests that need D-Bus or GObject skip when
those packages are absent. The real desktop check is a manual run with the MCP
client.
