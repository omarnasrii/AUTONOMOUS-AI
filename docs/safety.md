# Safety

This tool controls the desktop. The pixel backend moves the real pointer and
sends keys through ydotool. Read these controls before an automated run.

## Stop a run

Create the stop file, or send SIGINT (Ctrl+C):

```bash
touch /tmp/autonomous-ia.stop      # or the path in AUTONOMOUS_IA_STOP_FILE
```

The session checks the stop guard before every observe, act, and capture. The
run stops before the next action and returns a failure with the reason. `tp run`
removes an old stop file at the start of a run.

The stop guard checks between actions. It does not interrupt one action in the
middle.

## Destructive actions

The plan runner refuses actions that are clearly destructive. The check matches:

- verbs: `delete`, `truncate`, `destroy`, `erase`, `mkfs`, `shutdown`, `reboot`
- SQL and system forms: `drop table`, `drop database`, `rm -rf`, `write erase`,
  `clear config`, `commit replace`
- disk and mail forms: `format disk`, `format drive`, `send mail`,
  `send email`, `send message`

A bare word such as `send`, `password`, or `format` does not match.

`autonomous-tp validate` lists the matching steps under `destructive`. To allow
them, pass `--allow-destructive` or set
`AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1`.

## Stale coordinates

A pixel click reads the window rectangle through AT-SPI before it clicks. When
the window moved more than 4 px since the last observation, the click fails with
a clear error. The tool needs AT-SPI for this check. Without it, the check
skips.

## Secrets

Provider and OCR error messages pass through `redact()`. It replaces configured
key values (names that end in `_API_KEY`, `_KEY`, `_TOKEN`, `_SECRET`), Bearer
tokens, query tokens, and common key shapes with `[redacted]`. Keys come from
the environment at call time and are never written to disk.

## Vision data

With `AUTONOMOUS_IA_VISION=1` and the `VISION_*` variables set, the tool sends a
screenshot to that provider for an optional check. The deterministic checks keep
the final say. Leave vision off to keep screenshots local.

## Desktop lock and overlay

- **One run at a time.** A lock file in `/tmp/autonomous-ia/` blocks a second
  automation run. The second run returns `stage: blocked` and does not touch the
  desktop.
- **Status overlay.** When PySide6 and `layer-shell-qt` are present, a
  click-through top-edge gradient glow and floating outlined text appear while a
  run works. It uses at most three colors. Captures hide it first.
  `AUTONOMOUS_IA_OVERLAY=0` disables it.

## Limits

- A wrong click reaches the desktop. The stop guard is not a sandbox.
- The destructive word list can match normal text. Over-matches wait for
  `--allow-destructive`.
- The stale-window check needs AT-SPI.
- Wayland/KDE only. `ydotool` needs its user service.

See also `SECURITY.md` in the repository.
