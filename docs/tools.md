# Desktop tools

`desktop_mcp` is a stdio MCP server for KDE Plasma 6 on Wayland. It is a thin
tool layer: OpenCode plans and reads the screenshots.

- Input uses XDG RemoteDesktop and ScreenCast portals. The server saves a
  restore token, so later sessions connect without a dialog.
- Window control uses KWin D-Bus scripting.
- Screenshots use `spectacle`.
- The server fails clearly when no window matches.

## Tools

| Tool | Input | Result |
|---|---|---|
| `screenshot` | `window` (optional class, title, or ID) | PNG, `screenshot_id`, offset, scale |
| `click` | `screenshot_id`, `x`, `y`, `button`, `clicks`, `to_x`, `to_y` | PNG and new ID |
| `type` | `text` or `keys` | PNG and new ID |
| `scroll` | `screenshot_id`, `x`, `y`, `dx`, `dy` | PNG and new ID |
| `windows` | `action`: `list`, `focus`, `launch` | Window list (no screenshot) for `list`; window and screenshot for `focus` and `launch` |
| `wait` | `mode`: `settle` or `change`, `timeout_s` | PNG and new ID |

Details:

- `click`: `button` is `left`, `right`, or `middle`. `clicks` is 1 to 3. Set
  `to_x` and `to_y` for a drag.
- `windows`: `launch` takes a command in `target` and an optional
  `wait_pattern`. It fails if no new window matches within `timeout_s`
  (default 10).
- `wait`: `timeout_s` defaults to 3 and is limited to 30.
- Coordinates are screenshot pixels of the given `screenshot_id`. A point
  outside the image returns an error.
- Every input action returns a new screenshot. The server maps the coordinates
  from the screenshot to the screen with the saved offset and scale.

## Install and register

```bash
pip install -e ".[desktop]"
```

This installs the `desktop-mcp` command. In `~/.config/opencode/opencode.jsonc`:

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

Use a model with image input. `openrouter/~google/gemini-flash-latest` was
verified with an MCP screenshot.

## How it works

- `screenshot` runs `spectacle -f`. For a window, it crops the full screen to
  the KWin frame geometry.
- Settle detection compares downscaled frames and ignores small changes such
  as a cursor blink. Each action waits up to 3 seconds for the screen to
  settle.
- `type` with `text` copies to the clipboard with `wl-copy` and sends
  `Shift+Insert`. This path keeps accents correct and replaces the clipboard
  content. `type` with `keys` sends keycodes through the portal.
- `click` and `drag` use absolute pointer motion.
- The portal connection has a 30 second total limit. A slow or unapproved
  dialog returns an error with instructions.
- Each call writes one JSON line to
  `~/.local/state/desktop-mcp/calls.jsonl`. The line includes the arguments,
  so typed text is stored on disk.
