"""Console entry points for the installed commands."""
import sys

from . import build_report as _build_report
from . import control as _control
from . import mcp_server as _mcp_server
from . import new_report as _new_report
from . import planner as _planner
from . import registry as _registry
from . import report as _report
from . import run_tp as _run_tp
from . import screenshot as _screenshot
from . import tp as _tp
from .errors import ToolError


def _call(main):
    """Run a command. Turn a tool error into one short line and exit 1."""
    try:
        main()
    except ToolError as exc:
        sys.exit(str(exc))


def new_report():
    _call(_new_report.main)


def shot():
    _call(_screenshot.main)


def md2pdf():
    _call(_report.main)


def build_report():
    _call(_build_report.main)


def control():
    _call(_control.main)


def run_tp():
    _call(_run_tp.main)


def tp():
    _call(_tp.main)


def plan():
    _call(_planner.main)


def autonomous():
    _call(_registry.main)


def mcp():
    _call(_mcp_server.main)
