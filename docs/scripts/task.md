# task, doctor, and status

The unified agent workflow. The agent does not need to name individual commands.

## Automatic routing

For any report, TP, capture, or build request, call `autonomous_task` (plugin)
or `autonomous task` (CLI) first with the report folder. The conductor checks
the state and runs only the missing stages.

| Stage | Meaning | What the agent does |
|---|---|---|
| `needs_plan` | No `plan.json` exists in the report folder. | Write `plan.json` with the consignes, actions, and assertions, or start from a template (`autonomous-tp template --app <app> --report <dir>`). Call `autonomous_task` again. |
| `plan_invalid` | The plan does not load or has an invalid step. | Fix the plan, then call again. |
| `needs_approval` | The plan has an action that deletes, erases, or sends a message. | Ask the user once. Call again with `allowDestructive` or `--allow-destructive`. |
| `app_error` | The app did not open or lacks launch config. | Call `autonomous_doctor`, fix the cheatsheet or open the app, then retry. |
| `run_failed` | A capture check or action failed. | Read the reason and `run.json`, fix the plan, and retry. |
| `lint_failed` | The report has wording, machine-detail, or front-matter problems. | Fix `rapport.md`, then call again. The run resumes at lint. |
| `build_failed` | The PDF or DOCX build failed. | Read the reason, fix the tool or source, then call again. |
| `replay_failed` | The figures changed after the run. | Rerun the plan. |
| `done` | All stages passed. | Report the PDF and DOCX paths to the user. |
| `blocked` | Another run holds the desktop lock. | Wait for it to finish, then retry. |

## `autonomous task`

```bash
autonomous task --report tps/tp3 [--plan PATH] [--goal TEXT] \
  [--output-dir DIR] [--allow-destructive]
```

Stages, in order:

1. Check the plan and the destructive-action list.
2. Open the app if it is closed. Close it at the end only if the conductor
   started it.
3. Run the plan through the same controller (stop guard, stale-window check,
   budgets, evidence).
4. Author `rapport.md` from verified evidence.
5. Lint the report text and front matter.
6. Build the PDF and DOCX into `output/`.
7. Replay the manifest hashes.
8. Write `task.json` in the report folder and return JSON.

The conductor resumes safely. A finished run returns the saved result. After a
lint fix it skips the capture stage and keeps the edited `rapport.md`.

The report folder may also hold an existing `rapport.md` without a plan. The
conductor then runs lint, build, and replay.

## `autonomous doctor`

```bash
autonomous doctor
autonomous doctor --plan tps/tp3/plan.json
```

Returns JSON checks with `ok`, `detail`, `required`, and `fix` fields. It checks
the Wayland session, `ydotool`, the user service, AT-SPI, `pandoc`,
`ImageMagick`, WeasyPrint, OCR, overlay availability, the local logo, the
cheatsheet, configured apps, `input/` files, the stop file, and the desktop
lock.

Each app entry in `apps` lists the exact missing facts. With `--plan`, doctor
also checks the facts that the plan needs: the app config, launch config, and
the live window title. A window title mismatch lists the open windows. Doctor
also returns `plan_hints` from the plan check.

## `autonomous status`

```bash
autonomous status --report tps/tp3
```

Returns the saved `task.json` and the live overlay status.

## `autonomous tools`

Prints the full tool catalog as JSON. The OpenCode plugin tools
`autonomous_task`, `autonomous_doctor`, and `autonomous_status` call the same
CLI commands.

## Desktop lock and overlay

- One run owns the desktop. A second run gets stage `blocked` until the first
  finishes. The lock lives in `/tmp/autonomous-ia/desktop.lock` (override with
  `AUTONOMOUS_IA_LOCK_FILE`).
- When the overlay is available (PySide6 + `layer-shell-qt`), a click-through
  top-edge gradient glow and floating outlined status text appear while the run
  works. It uses at most three colors and has no background pill. Captures hide
  the overlay before the screenshot and show it again after. Set
  `AUTONOMOUS_IA_OVERLAY=0` to disable it.
- For custom automation scripts outside the conductor or plan runner, update
  the overlay per step with `autonomous overlay --phrase "..." --step N --total M`
  and finish with `autonomous overlay --done`. The capture and input helpers
  also show a fallback phrase and hide the overlay during every screenshot.
  Do not update it for plain code edits or tests.
- State files live in `/tmp/autonomous-ia/` (override with
  `AUTONOMOUS_IA_STATE_DIR`).
