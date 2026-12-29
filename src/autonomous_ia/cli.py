"""Console entry points for the report commands."""
import sys

from . import build_report as _build_report
from . import new_report as _new_report
from . import report as _report
from .errors import ToolError


def _call(main):
    """Run a command. Turn a tool error into one short line and exit 1."""
    try:
        main()
    except ToolError as exc:
        sys.exit(str(exc))


def new_report():
    _call(_new_report.main)


def md2pdf():
    _call(_report.main)


def build_report():
    _call(_build_report.main)
