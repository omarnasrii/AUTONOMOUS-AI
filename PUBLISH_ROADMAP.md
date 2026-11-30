# Publish Roadmap — AUTONOMOUS_IA

Step-by-step plan to turn this toolkit into a publishable, installable package.

---

## Status (as built)

| Area | Result |
|---|---|
| Package | `src/autonomous_ia/`, five `autonomous-*` commands, template as package data |
| Install | From the repository: `pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI`. Not on PyPI. |
| Tests | 41 tests, `pytest` and `ruff` in GitHub Actions |
| CI | `test`, `build`, `docs` jobs. Docs deploy to GitHub Pages from `main`. |
| Docs | MkDocs + Material, Zensical as the fallback builder |
| Config | `~/.config/autonomous-ia/config.yaml` (`figures_dir`, `editor`) |
| Errors | `process.run` gives clear messages for a missing tool or a failed command |
| CLI | `build-report --dry-run`, `--quiet`, `--verbose` |
| Release | `release.yml` builds and creates a GitHub Release on `v*` tags |

Deliberate deviations:

- No PyPI publish. Install from the repository.
- No `rich` progress bars. The steps already print `[1/4]`…`[4/4]`.
- `templates/` lives in the package, not at the repository root.
- Config holds only the keys that a tool reads.

---

## Phase 0: Prep (do first)

- [ ] **Choose license** — MIT or Apache-2.0 (add `LICENSE` file)
- [ ] **Create `.gitignore`** — exclude `__pycache__/`, `*.pyc`, `.pytest_cache/`, `figures/`, `*.pdf`, `*.docx`, `.venv/`, `dist/`, `build/`
- [ ] **Init git repo** — `git init`, `git add .`, `git commit -m "Initial commit: automation toolkit for school TPs on Wayland"`

---

## Phase 1: Packaging (MVP)

### 1.1 `pyproject.toml`

Create at repo root:

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "autonomous-ia"
version = "0.1.0"
description = "Automation toolkit for school TPs on Wayland (KDE): reports, screenshots, GUI automation"
readme = "README.md"
license = {text = "MIT"}
authors = [{name = "Your Name", email = "you@example.com"}]
requires-python = ">=3.10"
dependencies = [
    "markdown>=3.5",
    "weasyprint>=70",
    "pillow>=10",
    "numpy>=1.26",
    "playwright>=1.40",
    "dogtail>=2.0",
    "pyatspi2>=2.50",
]
optional-dependencies = {
    "dev" = ["pytest>=8", "ruff>=0.5", "mkdocs>=1.5", "mkdocs-material>=9"]
}
entry-points = {
    "console_scripts" = [
        "autonomous-new-report = autonomous_ia.cli:new_report",
        "autonomous-shot = autonomous_ia.cli:shot",
        "autonomous-md2pdf = autonomous_ia.cli:md2pdf",
        "autonomous-build-report = autonomous_ia.cli:build_report",
        "autonomous-control = autonomous_ia.cli:control",
    ]
}

[project.urls]
Homepage = "https://github.com/yourname/autonomous-ia"
Repository = "https://github.com/yourname/autonomous-ia"
Issues = "https://github.com/yourname/autonomous-ia/issues"

[tool.setuptools.packages.find]
where = ["src"]
```

### 1.2 Restructure to `src/` layout

```
AUTONOMOUS_IA/
├── src/
│   └── autonomous_ia/
│       ├── __init__.py
│       ├── cli.py              # entry points
│       ├── report.py           # md2pdf logic
│       ├── screenshot.py       # shot logic
│       ├── control.py          # pointer control
│       ├── shot_auto.py        # AT-SPI capture
│       └── build_report.py     # build-report logic
├── scripts/                    # keep as legacy wrappers or remove
├── templates/
├── figures/
├── exemples/
├── tests/
├── docs/
├── pyproject.toml
├── README.md
├── LICENSE
└── AGENTS.md
```

- Move `scripts/md2pdf` → `src/autonomous_ia/report.py` (as module)
- Move `scripts/shot` + `scripts/shot_auto.py` → `src/autonomous_ia/screenshot.py`
- Move `scripts/control.py` → `src/autonomous_ia/control.py`
- Move `scripts/build-report` → `src/autonomous_ia/build_report.py`
- Create `src/autonomous_ia/cli.py` with `typer` or `argparse` entry points
- Keep `scripts/` as thin wrappers calling the module (for backward compat)

### 1.3 `README.md`

Sections:
- Badge row (PyPI version, Python versions, License, CI status)
- One-liner description
- **Quick install**: `pipx install autonomous-ia` or `pip install --user autonomous-ia`
- **5-min quickstart**: `autonomous-new-report "TP 1"` → edit → `autonomous-shot figure1` → `autonomous-md2pdf report.md`
- **Key features** (bulleted)
- **Wayland automation guide** link
- **Requirements**: Fedora/Ubuntu/Arch package names
- **License**

### 1.4 Install script (`install.sh`)

```bash
#!/usr/bin/env bash
# install.sh - install system deps + Python package
set -euo pipefail

# Detect distro
if command -v dnf >/dev/null; then
    PKG="dnf install -y"
    DEPS="ydotool flameshot spectacle python3-pillow python3-numpy python3-markdown weasyprint pandoc libreoffice-writer okular"
elif command -v apt >/dev/null; then
    PKG="apt install -y"
    DEPS="ydotool flameshot spectacle python3-pillow python3-numpy python3-markdown weasyprint pandoc libreoffice-writer okular"
elif command -v pacman >/dev/null; then
    PKG="pacman -S --noconfirm"
    DEPS="ydotool flameshot spectacle python-pillow python-numpy python-markdown weasyprint pandoc libreoffice-fresh okular"
else
    echo "Unsupported distro. Install deps manually." >&2
    exit 1
fi

echo "Installing system dependencies..."
sudo $PKG $DEPS

echo "Enabling ydotool user service..."
systemctl --user enable --now ydotool

echo "Setting QT accessibility..."
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf

echo "Installing Python package..."
pip install --user -e .  # or pipx install .

echo "Adding ~/bin to PATH if needed..."
mkdir -p ~/.local/bin
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc

echo "Done. Restart shell or run: source ~/.bashrc"
```

---

## Phase 2: Tests & CI

### 2.1 `tests/test_report.py`

```python
import tempfile
import subprocess
from pathlib import Path

def test_md2pdf_basic():
    md = """---
title: Test
author: Me
date: 2026-01-01
---
## Section
Text.
![Fig](fig.png)
| A | B |
|---|---|
| 1 | 2 |
{: caption="Table" }
"""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "test.md"
        src.write_text(md)
        (Path(tmp) / "fig.png").write_bytes(b"\x89PNG\r\n\x1a\n")  # minimal PNG
        out = Path(tmp) / "test.pdf"
        result = subprocess.run(
            ["python", "-m", "autonomous_ia.report", str(src), str(out)],
            capture_output=True, text=True
        )
        assert result.returncode == 0
        assert out.exists()
        assert out.stat().st_size > 1000
```

### 2.2 `tests/test_screenshot.py`

- Mock `spectacle`/`flameshot` — test argument parsing, output path logic

### 2.3 `tests/test_control.py`

- Unit test `cursor_pos()` logic with synthetic images
- Test `goto()` convergence (mock `ydotool`)

### 2.4 GitHub Actions (`.github/workflows/ci.yml`)

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - run: pip install -e ".[dev]"
      - run: pytest -v
      - run: ruff check src tests
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - run: pip install build
      - run: python -m build
      - uses: actions/upload-artifact@v4
        with: {name: dist, path: dist/}
```

---

## Phase 3: Documentation Site

### 3.1 `mkdocs.yml`

```yaml
site_name: AUTONOMOUS_IA
theme:
  name: material
  palette:
    - scheme: default
      primary: indigo
    - scheme: slate
      primary: indigo
nav:
  - Home: index.md
  - Quickstart: quickstart.md
  - Automation Guide:
      - Decision Order: automation/decision-order.md
      - Packet Tracer: automation/packet-tracer.md
      - MySQL Workbench: automation/mysql-workbench.md
      - Terminals: automation/terminals.md
  - Scripts Reference:
      - new-report: scripts/new-report.md
      - shot: scripts/shot.md
      - md2pdf: scripts/md2pdf.md
      - build-report: scripts/build-report.md
      - control: scripts/control.md
  - Configuration: config.md
  - Contributing: contributing.md
markdown_extensions:
  - admonition
  - codehilite
  - toc:
      permalink: true
```

### 3.2 `docs/` structure

```
docs/
├── index.md
├── quickstart.md
├── automation/
│   ├── decision-order.md
│   ├── packet-tracer.md
│   ├── mysql-workbench.md
│   └── terminals.md
├── scripts/
│   ├── new-report.md
│   ├── shot.md
│   ├── md2pdf.md
│   ├── build-report.md
│   └── control.md
├── config.md
└── contributing.md
```

- Auto-generate script docs from docstrings: `mkdocstrings` plugin

### 3.3 Deploy

- GitHub Pages: add `gh-pages` action to `ci.yml`

---

## Phase 4: Config System

### 4.1 `src/autonomous_ia/config.py`

```python
from pathlib import Path
from dataclasses import dataclass, field
import yaml

@dataclass
class Config:
    figures_dir: str = "figures"
    pdf_engine: str = "weasyprint"  # or wkhtmltopdf
    editor: str = "code"
    apps: dict = field(default_factory=lambda: {
        "packet-tracer": {"cmd": "packettracer", "debug_port": 9222},
        "mysql-workbench": {"cmd": "mysql-workbench", "a11y": true},
    })
    ydotool_socket: str = "/run/user/1000/.ydotool_socket"

    @classmethod
    def load(cls):
        path = Path.home() / ".config" / "autonomous-ia" / "config.yaml"
        if path.exists():
            with path.open() as f:
                data = yaml.safe_load(f) or {}
            return cls(**data)
        return cls()

    def save(self):
        path = Path.home() / ".config" / "autonomous-ia" / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as f:
            yaml.safe_dump(self.__dict__, f)
```

### 4.2 Use in CLI

```python
# cli.py
from autonomous_ia.config import Config
config = Config.load()
# use config.figures_dir, config.apps["packet-tracer"], etc.
```

### 4.3 Default config (`config.example.yaml`)

```yaml
figures_dir: "figures"
pdf_engine: "weasyprint"
editor: "code"
apps:
  packet-tracer:
    cmd: "packettracer"
    debug_port: 9222
  mysql-workbench:
    cmd: "mysql-workbench"
    a11y: true
ydotool_socket: "/run/user/1000/.ydotool_socket"
```

---

## Phase 5: Polish & Extras

### 5.1 Error handling

- Wrap all `subprocess.run` with try/except → friendly messages
- Check `ydotoold` running at startup of `control.py` / `shot --auto`
- Verify `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` for Qt apps

### 5.2 Progress / UX

- `rich` progress bars for `build-report`, `md2pdf`
- `--verbose` / `--quiet` flags
- `--dry-run` for `build-report` (show what would run)

### 5.3 TUI (optional, later)

```bash
pip install textual
# autonomous-tui → interactive menu for new-report, shot, build
```

---

## Phase 6: Release

### 6.1 Version bump

- `pyproject.toml` version → `0.1.0`
- `git tag v0.1.0`

### 6.2 PyPI publish

```bash
python -m build
twine upload dist/*
```

### 6.3 GitHub Release

- Generate changelog from commits
- Attach `dist/*.whl`, `dist/*.tar.gz`

---

## Checklist Summary

| Phase | Task | Done |
|-------|------|------|
| 0 | License, .gitignore, git init | ✅ |
| 1 | pyproject.toml, src/ layout, cli.py, README, install.sh | ✅ |
| 2 | Unit tests, GitHub Actions CI | ✅ |
| 3 | MkDocs site, deploy to GitHub Pages | ✅ |
| 4 | Config system (config.yaml) | ✅ |
| 5 | Error handling, `--dry-run` / `--quiet` / `--verbose` | ✅ |
| 5b | rich progress bars | skipped |
| 5c | TUI (optional) | not started |
| 6 | Release workflow, GitHub Release | ✅ |
| 6b | PyPI publish | declined |

---

## Estimated Effort

| Phase | Time |
|-------|------|
| 0–1 | 2–4 hours |
| 2 | 1–2 hours |
| 3 | 2–3 hours |
| 4 | 1 hour |
| 5 | 2–4 hours |
| 6 | 30 min |

**Total: ~8–16 hours** for a solid v0.1.0 release.