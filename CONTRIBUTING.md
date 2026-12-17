# Contributing

Thank you for helping. These rules keep the project safe to run on a desktop.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m mypy
pytest -v
python3 benchmarks/run.py
ruff check src tests benchmarks
```

## The merge gate: CI

Every push and pull request runs the same jobs. All must pass:

| Job | What it checks |
| --- | --- |
| `test` | every test, with line coverage at or above the floor in `ci.yml`; `mypy`; `ruff check`; `zensical build --strict` |
| `build` | `python -m build` |
| `docs` | `mkdocs build --strict` and the Pages deploy |
| `gitleaks` | secrets in the full git history |
| `audit` | `pip-audit --strict` on the installed packages |
| `workflows` | `actionlint` on the workflow files |

Actions are pinned by commit SHA.

## Rules

1. **Unit tests stay offline.** Do not inject real input or touch the network. Use
   `backends/fake.py` and monkeypatch the system calls. The GUI success-rate
   tests and benchmark start their own test apps and skip when no display or
   browser is available.
2. **Input stays guarded.** Keep the stop-guard check and the destructive-action
   check in the path of every action.
3. **No secrets.** Do not put keys, tokens, or passwords in code, tests,
   fixtures, or git history. Read them from the environment.
4. **Pin exact versions** for core and dev dependencies.
5. **Keep user data out of commits.** `input/`, `tps/`, and `output/` hold
   user data. Never commit their content.

## Stopping a run

Create `/tmp/autonomous-ia.stop` (or the path in `AUTONOMOUS_IA_STOP_FILE`)
during a run. Press Ctrl+C to send SIGINT. The runner stops before the next
action and exits with a failure that names the reason.

## Allowing a destructive action

The plan runner refuses actions that clearly delete, erase, or send a message.
Use `autonomous-tp run --plan plan.json --allow-destructive` or set
`AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1`.

## Style

Use short modules and plain docstrings that say why. Run `pytest -v` and
`ruff check src tests` before a change. Write generated text in ASD-STE100
Simplified Technical English.
