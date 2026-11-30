"""Run external commands with clear errors.

The toolkit calls many system tools: spectacle, flameshot, ydotool, pandoc,
ImageMagick, wkhtmltopdf. A missing binary otherwise fails with a traceback.
"""
import shutil
import subprocess
import sys


def run(cmd, check=False, **kwargs):
    """Run a command and give a clear error on a missing tool or a failure.

    With ``check=True`` a non-zero exit stops the program with a message.
    Without it the caller gets the ``CompletedProcess`` and decides.
    """
    if shutil.which(cmd[0]) is None:
        sys.exit(f"{cmd[0]}: command not found. Install it, then try again.")
    try:
        return subprocess.run(cmd, check=check, **kwargs)
    except subprocess.CalledProcessError as exc:
        sys.exit(f"{cmd[0]} failed with exit code {exc.returncode}.")