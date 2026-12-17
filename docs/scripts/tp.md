# tp

Validate and run a TP plan. The plan states the consignes, the actions, and the
assertions that prove each capture.

```bash
autonomous-tp template --app packet-tracer --report tps/tp3
autonomous-tp validate --plan plan.json
autonomous-tp run --plan plan.json --report tps/tp3
autonomous-tp author --plan plan.json --report tps/tp3
autonomous-tp replay --run tps/tp3/run.json --report tps/tp3
autonomous-tp lint --report tps/tp3
```

| Option | Applies to | Effect |
|---|---|---|
| `--plan PATH` | validate, run, author | The plan file. |
| `--report DIR` | template, run, author, replay, lint | Report folder. |
| `--app NAME` | template | App name: `packet-tracer`, `mysql-workbench`, `konsole`, or `browser`. |
| `--title TEXT` | template | Plan title. |
| `--force` | template | Replace an existing `plan.json`. |
| `--out DIR` | run | Figure directory. Default: `figures/` next to the plan. |
| `--max-seconds N` | run | Deadline for the run. Default: 1800. |
| `--dry-run` | run | Print the actions. Start nothing. |
| `--allow-destructive` | run | Allow destructive actions. |

## Plan

```json
{
  "version": 1,
  "tp": {"title": "TP Reseau", "module": "Reseaux", "group": "INDIA"},
  "apps": [{"name": "packet-tracer", "adapter": "packet_tracer"}],
  "consignes": [
    {
      "id": "1",
      "title": "Verifier la topologie",
      "steps": [
        {"action": "focus", "target": {"window": "Cisco Packet Tracer"}},
        {"action": "capture", "name": "topology",
         "expect": [{"kind": "no_error_phrase"}]}
      ],
      "evidence": ["topology"]
    }
  ]
}
```

Rules:

- Every consigne has an `id`, a `title`, steps, and at least one evidence figure.
- Every capture has a simple `name` and at least one `expect`.
- `expect` kinds: `file_valid`, `min_size`, `not_blank`, `window_title`,
  `text_present`, `no_error_phrase`, `visual_regression`, `roi_ocr`.
  `window_title` compares the text with the real window title from the
  backend. `text_present` and `no_error_phrase` use the app text when the
  backend gives it. `roi_ocr` uses a dict value with `roi` and four numbers.
- Plan steps: `focus`, `click`, `type`, `key`, `wait`, `run`, `open`, `capture`.
- A `focus` step needs `target.window`.
- A `click` step needs `target.selector`, or `target.x` and `target.y`.
- A `type` or `key` step needs a `value`.
- A `run` step runs a shell command and obeys the destructive-action check.
- An `open` step needs an `app` and optional launch options. A plan can use more
  than one app, and each action can name its `app`.
- `validate` also prints `hints`. A hint names a weak check, such as a capture
  with only structural checks or a consigne without `no_error_phrase`.

## Templates

A template writes a starter `plan.json` with `open`, `focus`, `wait`, and
`capture` steps. It fills the focus window from the cheatsheet `window_match`.
Edit the consignes, names, and checks for the TP.

The cheatsheet holds machine facts: paths, containers, ports, and window names.
A template holds the reusable step and proof recipe. The two roles are
different.

```bash
autonomous-tp template --app mysql-workbench --report tps/tp3 --title "TP SQL"
```

## Run

The runner picks a backend by capability:

1. CDP when the app answers on its port.
2. AT-SPI when the window is in the accessibility tree.
3. Pixels: KWin focus plus an active-window capture.

Before the run, the conductor checks that each open app window matches its
`window_match`. A mismatch stops with stage `app_error` and lists the open
windows.

The controller stops on a failed assertion, a repeated action, two actions
without progress, the action budget, or the deadline.

The runner checks the stop guard before each action. Create the stop file
(`/tmp/autonomous-ia.stop` by default) or press Ctrl+C to stop the run. A
coordinate click re-reads the window rectangle and fails when the window moved
since the last observation. The runner refuses destructive actions unless you
pass `--allow-destructive`. See [Safety](../safety.md).

## Keyboard

This desktop does not offer the Wayland virtual-keyboard protocol, so `wtype`
cannot type. The pixel backend uses `ydotool` for text and keys. A key step
takes one key or a chord: `Return`, `Escape`, `ctrl+c`. Cleanup runs in a
`finally` block and stops only the apps that the run started.

Each capture writes `figures/<name>.evidence.json`. The run writes
`evidence.jsonl` next to the figure folder. In the OpenCode plan tool, the
default figure folder is `tps/<plan-stem>/figures`.

## Author

`run --report DIR` writes `rapport.md` after the run. The author uses verified
evidence only:

- a figure appears only when its record passes and the file exists
- a result row appears only for a text check that passed
- a consigne without a verified figure stops the author

No result is invented. The text stays neutral, so each line is defensible.

## Manifest and replay

Each run writes `run.json`:

```json
{
  "version": 1,
  "title": "TP Reseau Entreprise",
  "started_at": "2026-12-03T23:23:23Z",
  "duration_s": 2.9,
  "actions": [{"kind": "capture", "target": null, "value": "projet-ouvert",
               "duration_ms": 120.4}],
  "retries": 0,
  "figures": [{"figure": "projet-ouvert", "verdict": "pass", "sha256": "..."}],
  "evidence": "evidence.jsonl",
  "deployment": {"apps": [{"name": "Cisco Packet Tracer",
                           "container": "pt", "binary": "..."}],
                 "display": "wayland"},
  "orphans": []
}
```

Each action entry carries `duration_ms` for the action time, including retries.

`replay` re-checks the run without a display. It confirms the schema, the action
list, and the hash of every figure. A changed or missing figure fails the
replay. A full UI replay needs the app, so it stays manual.

## Lint

`autonomous-tp lint` prints JSON and exits 1 on a violation. The same rules run
inside `build-report`, in warn mode by default.

See [Evidence and lint](../evidence.md).
