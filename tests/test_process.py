import sys

import pytest

from autonomous_ia.errors import ToolError
from autonomous_ia.process import run


def test_missing_command_raises():
    with pytest.raises(ToolError, match="command not found"):
        run(["definitely-not-a-real-command-xyz"])


def test_runs_command():
    proc = run([sys.executable, "-c", "print('ok')"],
               capture_output=True, text=True)
    assert proc.stdout.strip() == "ok"


def test_check_failure_raises():
    with pytest.raises(ToolError, match="exit code 3"):
        run([sys.executable, "-c", "import sys; sys.exit(3)"], check=True)


def test_failure_without_check_returns():
    proc = run([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert proc.returncode == 3