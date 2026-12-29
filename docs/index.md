# AUTONOMOUS_IA

Desktop control tools and report tools for KDE Wayland.

- [Desktop tools](tools.md): the `desktop_mcp` MCP server.
- [Reports](reports.md): Markdown to PDF and DOCX.
- [Safety](safety.md): stop file, lock, and loop guard.

## Install

```bash
pip install -e ".[dev,desktop]"
```

## Quick check

```bash
pytest -q
ruff check src tests
python -m mypy
```

The desktop server registers in `~/.config/opencode/opencode.jsonc`. See
[Desktop tools](tools.md).
