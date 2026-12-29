# AUTONOMOUS_IA — Agent Instructions

This repo gives OpenCode desktop control tools and a report builder.

## Desktop control

Use the `desktop_mcp` MCP tools: `screenshot`, `click`, `type`, `scroll`,
`windows`, `wait`.

1. Call `screenshot` first. Use the returned `screenshot_id` for `click` and
   `scroll`. The server maps coordinates to screen coordinates.
2. Read the new screenshot after each action. Do not assume the action worked.
3. Use `windows` to list, focus, or launch a window. A failed match returns an
   error. Read it.
4. Call `type` with `keys` for a key or chord such as `Return` or `ctrl+s`.
5. Call `wait` with `mode: "settle"` after a slow app starts.
6. The server stops after 3 actions with no visible effect. Change the
   approach. Do not repeat the action.

The stop file `/tmp/autonomous-ia.stop` stops the next call. Set
`AUTONOMOUS_IA_STOP_FILE` to change the path. Each call is logged with its
arguments, including typed text. Do not type secrets.

## Model requirement

The model must accept images. OpenCode shows each MCP image to the model.

## Reports (optional)

- `autonomous-new-report "TP 1"` creates the Markdown source and a capture
  script.
- `autonomous-build-report [dir]` builds PDF and DOCX into `output/`.
  Keep `rapport.md`, `capture.sh`, and `figures/` in the report folder.
- Link figures with `![alt](figures/name.png)`.
- Put input files in `input/`. Do not modify them.

## Code rules

- No comments in code. Keep docstrings and `#!` shebangs.
- Run `pytest -q`, `ruff check src tests`, and `python -m mypy` after a change.
- Pin exact versions.
- Do not commit `input/`, `tps/`, `output/`, or `figures/`.
- Write docs and replies in short sentences (ASD-STE100 style).
- Do not commit or push unless the user asks.
