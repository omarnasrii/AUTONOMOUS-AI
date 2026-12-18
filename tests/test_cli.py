import pytest

from autonomous_ia import cli
from autonomous_ia.errors import ToolError

WRAPPERS = {
    "new_report": "_new_report",
    "shot": "_screenshot",
    "md2pdf": "_report",
    "build_report": "_build_report",
    "control": "_control",
    "run_tp": "_run_tp",
    "tp": "_tp",
    "plan": "_planner",
    "autonomous": "_registry",
    "mcp": "_mcp_server",
}


@pytest.mark.parametrize("wrapper,module", sorted(WRAPPERS.items()))
def test_cli_wrapper_calls_the_module_main(monkeypatch, wrapper, module):
    called = []
    monkeypatch.setattr(
        getattr(cli, module), "main", lambda: called.append(module)
    )
    getattr(cli, wrapper)()
    assert called == [module]


def test_cli_converts_a_tool_error_to_exit(monkeypatch):
    def boom():
        raise ToolError("missing tool")

    monkeypatch.setattr(cli._report, "main", boom)
    with pytest.raises(SystemExit, match="missing tool"):
        cli.md2pdf()
