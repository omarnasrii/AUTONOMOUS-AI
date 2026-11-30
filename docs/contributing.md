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

The `Release` workflow builds the packages, publishes them to PyPI with
Trusted Publishing, and creates a GitHub Release. No token is stored.

PyPI must trust this repository once. Add a pending publisher for the project
`autonomous-ia` with the repository `omarnasrii/AUTONOMOUS-AI`, the workflow
`release.yml`, and the environment `pypi`.

## Repository layout

```
src/autonomous_ia/     package source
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
