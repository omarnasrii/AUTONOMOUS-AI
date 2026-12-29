# Security

The desktop server sends real pointer and keyboard input. Treat it like any
tool with that power.

## Report a vulnerability

Report it privately with a GitHub security advisory. Do not open a public
issue for a vulnerability. Expect a reply within 7 days.

## Guarantees

- **Stop file.** The server checks the stop file before each call. The default
  path is `/tmp/autonomous-ia.stop`. Set `AUTONOMOUS_IA_STOP_FILE` to change it.
- **Per-action lock.** Each input action holds the desktop lock. A concurrent
  input action from another client fails.
- **Loop guard.** The same action with no visible effect 3 times returns an
  error.
- **Release on stop.** Held keys and buttons release on stop and on error.
- **No secrets in code or config.** The server reads input from call
  arguments only. It needs no API keys.
- **Permission.** OpenCode asks before each `desktop_mcp` call while the
  permission effect is `ask`.
- **Call log.** Each call writes one JSON line to
  `~/.local/state/desktop-mcp/calls.jsonl`. The log includes call arguments,
  including typed text. Do not type secrets.

## Accepted vulnerability risk

`pillow==13.0.0` has CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9) in `ImageMath`
division and modulo. No fixed release exists yet. The CI audit ignores this
ID. Remove the ignore when a fixed Pillow release is available.

## Limits

- The server cannot classify a raw click as destructive.
- The stop check runs before each call, not inside a call.
- `type` with text replaces the system clipboard.
- Wayland/KDE only.
