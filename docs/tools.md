# Desktop tools

`desktop_mcp` is a stdio MCP server for KDE Plasma 6 on Wayland.

- Input uses XDG RemoteDesktop and ScreenCast portals. The server saves a
  restore token, so later sessions connect without a dialog.
- Window control uses KWin D-Bus scripting.
- The server fails clearly when no window matches.

## Tools

| Tool | Input | Result |
|---|---|---|
| `screenshot` | `window` (optional class, title, or ID) | PNG, `screenshot_id`, offset, scale |
| `click` | `screenshot_id`, `x`, `y`, `button`, `clicks`, `to_x`, `to_y` | PNG and new ID |
| `type` | `text` or `keys` | PNG and new ID |
| `scroll` | `screenshot_id`, `x`, `y`, `dx`, `dy` | PNG and new ID |
| `windows` | `action`: `list`, `focus`, `launch` | Window list or window, with a screenshot |
| `wait` | `mode`: `settle` or `change`, `timeout_s` | PNG and new ID |

Every action returns a new screenshot. The server maps the coordinates from the
screenshot to the screen with the saved offset and scale.

## Register with OpenCode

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

Use a model with image input. `openrouter/~google/gemini-flash-latest` was
verified with an MCP screenshot.

## How it works

- `screenshot` runs `spectacle -f`. For a window, it crops the full screen to
  the KWin frame geometry.
- `wait_settled` compares downscaled frames. It ignores small changes such as
  a cursor blink.
- `type` with `text` copies to the clipboard with `wl-copy` and sends
  `Shift+Insert`. This path keeps accents correct. `type` with `keys` sends
  evdev keycodes through the portal.
- `click` and `drag` use absolute pointer motion. Each action waits up to 3
  seconds for the screen to settle.
