# AUTONOMOUS_IA

Desktop tools and report tools for KDE Wayland.

The project has two parts:

- `desktop_mcp`: an MCP server with `screenshot`, `click`, `type`, `scroll`,
  `windows`, and `wait`. OpenCode does the thinking. The server only sends input
  and returns screenshots with coordinates.
- `autonomous_ia`: a small report builder. It turns Markdown into a styled A4
  PDF and DOCX.

## Install

```bash
pip install -e ".[dev,desktop]"
```

The desktop tools need KDE Plasma 6, `spectacle`, and `wl-clipboard`. The first
portal connection shows a permission dialog once. The server saves a restore
token in `~/.local/state/desktop-mcp/restore_token.json`. Later sessions connect
without a dialog.

## OpenCode config

In `~/.config/opencode/opencode.jsonc`:

```jsonc
{
  "mcp": {
    "servers": {
      "desktop_mcp": {
        "type": "local",
        "command": ["python3", "-m", "desktop_mcp.server"],
        "environment": { "PYTHONPATH": "/path/to/AUTONOMOUS_IA/src" }
      }
    }
  },
  "permissions": [
    { "action": "desktop_mcp_*", "resource": "*", "effect": "ask" }
  ]
}
```

Use a model with image input. OpenCode shows the returned PNG to the model.
`openrouter/~google/gemini-flash-latest` was tested with an MCP screenshot
and described it correctly. The OpenCode default model does not read images.

## Desktop tools

| Tool | Action |
|---|---|
| `screenshot` | Capture the full screen or one window. Return a PNG and a `screenshot_id` with offset and scale. |
| `click` | Click left, right, or double, or drag, at coordinates from a `screenshot_id`. |
| `type` | Type text with French accents, or press a key or a chord. |
| `scroll` | Scroll at coordinates from a `screenshot_id`. |
| `windows` | List, focus, or launch a window. Fail when nothing matches. |
| `wait` | Wait for the screen to settle or change. Always stop at the time limit. |

Every action returns a new screenshot with its own ID. The server converts the
coordinates itself.

Safety:

- The stop file `/tmp/autonomous-ia.stop` stops the next call. Set
  `AUTONOMOUS_IA_STOP_FILE` to change the path.
- One run holds the desktop lock. A second run fails with a clear error.
- The server returns an error when the same action has no visible effect 3
  times.
- Held keys and buttons release on stop and on error.
- Set the permission action `desktop_mcp_*` with resource `*` to `ask`. A raw click can be
  destructive and the server cannot classify it.

Each call is logged to `~/.local/state/desktop-mcp/calls.jsonl`.

## Report tools

| Command | Action |
|---|---|
| `autonomous-new-report "TP 1"` | Create `<slug>-<date>.md` and a capture script. |
| `autonomous-md2pdf report.md [out.pdf]` | Build a styled A4 PDF. |
| `autonomous-build-report [dir]` | Run `capture.sh`, dedupe and recompress figures, build PDF and DOCX into `output/`. |

The report builder is optional and independent from the desktop tools.

## Layout

```
src/desktop_mcp/     MCP server: portal input, capture, KWin windows, safety
src/autonomous_ia/   Report builder
tests/               Offline tests
docs/                Short docs
```

## Tests

```bash
pytest -q
ruff check src tests
python -m mypy
```

The MCP server tests run offline. The real desktop check is a manual run with
the MCP client.
