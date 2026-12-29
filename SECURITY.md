# Security

The desktop server sends real pointer and keyboard input. Treat it like any
tool with that power.

## Report a vulnerability

Report it privately with a GitHub security advisory. Do not open a public
issue for a vulnerability. Expect a reply within 7 days.

## Guarantees

- **Stop file.** The server checks the stop file before each call. The default
  path is `/tmp/autonomous-ia.stop`. Set `AUTONOMOUS_IA_STOP_FILE` to change it.
- **Single-run lock.** One run holds the desktop lock. A second run fails.
- **Loop guard.** The same action with no visible effect 3 times returns an
  error.
- **Release on stop.** Held keys and buttons release on stop and on error.
- **No secrets on disk.** The server reads keys from the environment only.
- **Call log.** Each call writes one JSON line to
  `~/.local/state/desktop-mcp/calls.jsonl`.
- **Permission.** OpenCode asks before each `desktop_mcp` call while the
  permission effect is `ask`.

## Limits

- The server cannot classify a raw click as destructive.
- The stop check runs before each call, not inside a call.
- Wayland/KDE only.
