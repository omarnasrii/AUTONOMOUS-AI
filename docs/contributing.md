# Contributing

## Set up a development environment

```bash
git clone https://github.com/omarnasrii/AUTONOMOUS-AI
cd autonomous-ia
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Run the checks

```bash
pytest -v
ruff check src tests
mkdocs build --strict
```

## Check the package

```bash
python -m build --wheel
python3 -m venv /tmp/wheel-venv
/tmp/wheel-venv/bin/pip install dist/*.whl
/tmp/wheel-venv/bin/autonomous-tp --help
```

If the build stops with `Operation not permitted` on `build/`, remove the stale
`build/` folder. A container may own it.

## Documentation fallback

Material for MkDocs reaches end of life in May 2027. Zensical is the fallback
builder. It reads the same `mkdocs.yml`, so both commands build the same site:

```bash
mkdocs build --strict   # primary
zensical build --strict --clean # fallback (--clean avoids a stale cache)
```

Install it with `pip install ".[dev]"`. Zensical does not provide `gh-deploy`.
Deploy the `site/` directory with the CI workflow instead.

## Release

1. Set the version in `pyproject.toml`.
2. Commit the change on `main`.
3. `git tag vX.Y.Z`
4. `git push origin vX.Y.Z`

The `Release` workflow builds the packages and creates a GitHub Release with
generated notes and the built files. It does not publish to PyPI.

## Repository layout

```
src/autonomous_ia/     package source
  tp.py                plan runner: validate, run, author, replay, lint
  plan.py              plan schema and validation
  session.py           one run: deadline, backend, captures, cleanup
  controller.py        budget, retries, stop conditions
  backends/            atspi, cdp, pixel, registry
  apps/                packet_tracer, mysql, terminal adapters
  verifier.py          deterministic checks
  evidence.py          evidence records and the report gate
  author.py            rapport.md from verified evidence
  manifest.py          run.json and replay
  report_lint.py       machine, tool, and placeholder checks
  vision.py            optional vision check
  report.py            Markdown to PDF
  screenshot.py        screenshots
  control.py           pointer control
  new_report.py        report template
  build_report.py      report folder build
  cli.py               console entry points
  templates/           package data
scripts/               legacy wrappers and guides
tests/                 unit tests
docs/                  documentation site
```

## Add a command

1. Add the logic to a module in `src/autonomous_ia/`.
2. Add a `main(argv=None)` function to the module.
3. Add an entry to `[project.scripts]` in `pyproject.toml`.
4. Add a thin function to `cli.py` that calls `main`.
5. Add a test under `tests/`.
6. Add a page under `docs/scripts/` and a nav entry in `mkdocs.yml`.

## Style

- Match the surrounding code.
- Keep the diff small and focused.
- Add a test for new non-trivial logic.
- Run the checks before you commit.
