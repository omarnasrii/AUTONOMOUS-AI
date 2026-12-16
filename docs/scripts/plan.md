# plan

Run a goal with a model in the loop. The loop observes the screen, asks the
model for commands, and runs them through the same controller as the plan
runner.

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

## Command language

The model replies with one command per line. Prose and code fences are ignored.

| Command | Effect |
|---|---|
| `focus "window"` | Focus a window by name. |
| `click X Y` | Click at screenshot pixels. |
| `click "element"` | Click an accessible element by name. |
| `type "text"` | Type text. |
| `key Return` | Press one key or a chord. |
| `wait 1000` | Wait milliseconds. |
| `capture "name"` | Save a validated figure. |
| `done "summary"` | Finish the task. |

An unknown command line becomes an error for the next turn. It never runs.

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
  "steps": [{"kind": "capture", "ok": true, "duration_ms": 120.4}]
}
```

On failure, `success` is `false`, `reason` explains why, and the command exits
non-zero.

See [Safety](../safety.md) and [tp](tp.md).
