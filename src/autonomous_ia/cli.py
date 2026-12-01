"""Console entry points for the installed commands."""
from . import build_report as _build_report
from . import control as _control
from . import new_report as _new_report
from . import report as _report
from . import run_tp as _run_tp
from . import screenshot as _screenshot


def new_report():
    _new_report.main()


def shot():
    _screenshot.main()


def md2pdf():
    _report.main()


def build_report():
    _build_report.main()


def control():
    _control.main()


def run_tp():
    _run_tp.main()
