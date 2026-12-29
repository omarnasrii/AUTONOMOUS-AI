# AUTONOMOUS_IA

Desktop control tools for OpenCode on KDE Wayland, plus an optional report
builder.

OpenCode does the thinking. `desktop_mcp` only sends input and returns
screenshots with coordinates. The server has no planner and no model calls.

- [Desktop tools](tools.md): the `desktop_mcp` MCP server.
- [Reports](reports.md): Markdown to PDF and DOCX for school TPs.
- [Safety](safety.md): stop file, lock, loop guard, and log.

## Install

```bash
pip install -e ".[desktop]"
```

## Quick check

```bash
pytest -q
ruff check src tests
python -m mypy
```

The desktop server registers in `~/.config/opencode/opencode.jsonc`. See
[Desktop tools](tools.md).
