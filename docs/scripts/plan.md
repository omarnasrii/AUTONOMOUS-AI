# plan

Run a goal with a model in the loop. The loop observes the screen, asks the
model for commands, and runs them through the same controller as the plan
runner. The model explores and the deterministic layer proves the result.

## Usage

```bash
autonomous-plan --goal "open the topology and capture it" --app packet-tracer
```

Set the model endpoint with environment variables:

```bash
export PLANNER_API_URL=https://provider.example/v1
export PLANNER_API_KEY=...
export PLANNER_MODEL=...
```

The client is OpenAI-compatible. It uses the shared provider code in
`providers.py`.

## Options

| Option | Default | Effect |
|---|---|---|
| `--goal TEXT` | required | The task for the model. |
| `--app NAME` | required | App name in the cheatsheet. |
| `--out DIR` | `figures` | Figure directory. |
| `--max-turns N` | `8` | Maximum observe and plan turns. |
| `--allow-destructive` | off | Allow destructive actions. |
| `--dry-run` | off | Print the parsed actions and the safety check. Run nothing. |
| `--save-plan PATH` | off | Write a replayable `plan.json` and a `run.json` after a successful run. |
| `--window-only` | off | Crop the prompt image to the app window. |
| `--mask X Y W H` | off | Paint a black box over one region in the prompt image. Repeat for more regions. |

## Command language

The model replies with one command per line. Prose and code fences are ignored.

| Command | Effect |
|---|---|
| `focus "window"` | Focus a window by name. |
| `open "app"` | Open an app from the cheatsheet. |
| `click X Y` | Click at screenshot pixels. |
| `click "element"` | Click an accessible element by name. |
| `type "text"` | Type text. |
| `key Return` | Press one key or a chord. |
| `scroll down 3` | Press PageDown or PageUp one to N times. |
| `drag X1 Y1 X2 Y2` | Drag from one point to another. |
| `run "cmd"` | Run a shell command. |
| `wait 1000` | Wait milliseconds. |
| `verify "text"` | Check that the app text or OCR text contains the text. |
| `capture "name"` | Save a validated figure. |
| `done "summary"` | Finish the task. |

An unknown command line becomes an error for the next turn. It never runs.

## Proof for done

The loop accepts `done` only when the run has proof. Proof is a passed capture
or a passed `verify` step. A `done` with no proof becomes an error for the next
turn. The model must capture a figure or verify the expected text first.

## Save a plan

Use `--save-plan tps/demo/plan.json` to turn a successful run into a
replayable plan. The command writes `plan.json` and `run.json` in the same
folder. The plan holds the ordered actions, the capture names, and the
assertions. Run it later with no model:

```bash
autonomous-tp run --plan tps/demo/plan.json --report tps/demo
```

## Dry run

Use `--dry-run` to inspect the first model reply without touching the desktop.
The JSON output lists each action and its `destructive` flag.

## Private prompt image

Use `--window-only` to crop the prompt image to the window rectangle. Use
`--mask X Y W H` to paint a black box over a sensitive region. Mask coordinates
use the cropped image when `--window-only` is on. The tool sends the masked
image to the model only. Captured figures keep the original pixels.

## Timing record

Every result includes one timing entry per turn:

```json
{"turn": 1, "observe_ms": 120.0, "model_ms": 840.0, "actions_ms": 60.0, "verify_ms": 0}
```

`verify_ms` sums the capture and verify steps of the turn. The saved
`run.json` also holds these timings.

## How it works

1. Observe the screen. The loop takes a screenshot when the backend can.
2. Build a prompt with the goal, the app, the window, and accessible text.
3. Ask the model. Parse the reply into actions.
4. Run the actions through `Controller`. The stop guard, the destructive check,
   the stale-window check, and the retry limits stay in force.
5. On a normal failure, the next turn tells the model the error. On a stop or a
   confirmation request, the loop returns at once.

The loop is light. It does not stream tokens and it does not re-plan inside one
action. A text-only model may get little screen context, because the loop
prefers a screenshot backend.

## Output

The command prints JSON:

```json
{
  "success": true,
  "summary": "topology captured",
  "reason": "",
  "turns": 2,
  "figures": ["figures/topology.png"],
  "steps": [{"kind": "capture", "ok": true, "duration_ms": 120.4}],
  "proofs": ["capture:topology"],
  "timings": [{"turn": 1, "observe_ms": 120.0, "model_ms": 840.0}],
  "planned": []
}
```

On failure, `success` is `false`, `reason` explains why, and the command exits
non-zero. A dry run prints the same shape with `planned` and exits zero.

## MCP server

Use `autonomous-mcp` to expose the planner to an MCP client over stdio. The
server speaks newline-delimited JSON-RPC 2.0 and uses only the standard
library. Tools:

| Tool | Arguments | Effect |
|---|---|---|
| `observe` | `app`, `out` | Read the app title, text, and screenshot. |
| `run_goal` | `goal`, `app`, `max_turns`, `out`, `allow_destructive` | Run the planner loop. |
| `status` | none | Read the work status file. |
| `stop` | `reason` | Write the stop file. |
| `save_plan` | `path` | Save the last successful run as a plan. |

See [Safety](../safety.md) and [tp](tp.md).
