# Safety

The desktop server sends real input. A click reaches the desktop.

## Stop

Create `/tmp/autonomous-ia.stop`, or the path in `AUTONOMOUS_IA_STOP_FILE`.
The server stops the next call and returns an error. Press Ctrl+C to send
SIGINT.

## Lock

Each input action takes `/tmp/desktop-mcp.lock` for the duration of the
action. A concurrent input action from another client fails with a clear
error. Screenshots, `wait`, and `windows list` take no lock. Set
`DESKTOP_MCP_LOCK_FILE` to change the path.

## Loop guard

After the same action has no visible effect 3 times, the server returns an
error. The agent must change the approach.

## Held input

On stop and on error, the server releases held keys and buttons.

## Permission

Set the OpenCode permission action `desktop_mcp_*` with resource `*` to `ask`
until you decide otherwise. The server cannot classify a raw click as
destructive.

## Typed text and clipboard

`type` with `text` copies the text to the system clipboard and sends
`Shift+Insert`. It replaces the clipboard content. If `wl-paste` returns data,
the server tries to restore it, but a newline or non-text clipboard can lose
data.

## Log

The server writes one JSON line per call to
`~/.local/state/desktop-mcp/calls.jsonl`: time, tool, arguments, duration, and
result. The arguments include typed text and launch commands. Do not type
secrets.

## Limits

- The stop check runs before each call. It does not interrupt a call in the
  middle.
- The portal connection has a 30 second total limit. A slow or unapproved
  portal dialog returns an error with instructions.
- The server reads keys and text from arguments only. It stores no secrets.
- Wayland/KDE only.
