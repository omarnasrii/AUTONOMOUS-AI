"""Run external commands with clear errors.

The toolkit calls many system tools: spectacle, flameshot, ydotool, pandoc,
ImageMagick, wkhtmltopdf. A missing binary raises a clear error so the caller
can explain it or recover.
"""
import shutil
from subprocess import CalledProcessError
from subprocess import run as subprocess_run

from .errors import ToolError


def run(cmd, check=False, **kwargs):
    """Run a command and raise ToolError on a missing tool or a failure.

    With ``check=True`` a non-zero exit raises. Without it the caller gets the
    ``CompletedProcess`` and decides.
    """
    if shutil.which(cmd[0]) is None:
        raise ToolError(f"{cmd[0]}: command not found. Install it, then try again.")
    try:
        return subprocess_run(
            cmd, check=check, **kwargs
        )
    except CalledProcessError as exc:
        raise ToolError(f"{cmd[0]} failed with exit code {exc.returncode}.") from exc
