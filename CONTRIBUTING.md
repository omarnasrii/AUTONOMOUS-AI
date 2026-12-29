# Contributing

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,desktop]"
python -m mypy
pytest -v
ruff check src tests
```

## Merge gate

Every push and pull request runs these jobs:

| Job | Check |
| --- | --- |
| `test` | tests with the coverage floor, `mypy`, `ruff`, `mkdocs build --strict` |
| `build` | `python -m build` |
| `docs` | `mkdocs build --strict` |
| `deploy` | GitHub Pages deploy from `main` only |
| `gitleaks` | secrets in git history |
| `audit` | `pip-audit --strict` |
| `workflows` | `actionlint` |

## Rules

1. Unit tests stay offline. Do not inject real input. Monkeypatch system calls.
2. The stop check stays in the path of every tool call. Every input action
   holds the desktop lock.
3. Do not put secrets in code, tests, or git history.
4. Pin exact versions for dependencies.
5. Do not commit `input/`, `tps/`, `output/`, or `figures/`.
6. Do not add code comments. Use short functions and docstrings.

## Stop a run

Create `/tmp/autonomous-ia.stop`, or the path in `AUTONOMOUS_IA_STOP_FILE`.
The next call returns an error.

## Style

Write docs in short sentences (ASD-STE100 style).
