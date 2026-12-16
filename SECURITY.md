# Security

This tool drives the desktop. The pixel backend moves the real pointer and
sends keys through ydotool. Treat it like any tool with those powers.

## Report a vulnerability

Report it privately with a GitHub security advisory on the repository. Do not
open a public issue for a vulnerability. Expect a reply within 7 days.

## Guarantees

- **Stop guard.** `Session` checks the stop guard before each action. Create
  the stop file (`/tmp/autonomous-ia.stop` by default, or the path in
  `AUTONOMOUS_IA_STOP_FILE`) or press Ctrl+C to stop the run.
- **Destructive actions wait.** The plan runner refuses actions that clearly
  delete, erase, or send a mail or message. Pass `--allow-destructive` or set
  `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1` to allow them.
- **Stale coordinates are refused.** A pixel click re-reads the window
  rectangle. It fails when the window moved since the last observation.
- **No keys on disk.** Providers read keys from the environment at call time.
  Logs and error messages redact key values.
- **No telemetry.** Timing logs and manifests stay on this machine.
- **Evidence gate.** A figure enters the report only when its checks pass.

## What leaves this computer

When `AUTONOMOUS_IA_VISION=1` and `VISION_API_URL/KEY/MODEL` are set, the tool
sends a screenshot to that provider for an optional check. The deterministic
checks keep the final say. Leave vision off to keep screenshots local.

## Limits

- The pixel backend injects real input. A wrong click reaches the desktop.
- The stop file and Ctrl+C check between actions. They do not interrupt one
  action in the middle.
- Wayland/KDE only. `ydotool` needs its user service.
