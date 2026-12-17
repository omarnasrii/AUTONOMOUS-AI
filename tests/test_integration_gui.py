"""Real GUI test: launch a GTK app, click a button, and see the result.

This test needs a display. It skips on a headless machine.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from autonomous_ia import screenshot
from autonomous_ia.backends import atspi
from autonomous_ia.verifier import verify

APP = Path(__file__).parent / "fake_app" / "app.py"
HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _wait_for(predicate, timeout_s=10, step=0.2):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    return None


@pytest.mark.skipif(not HAS_DISPLAY, reason="no display")
@pytest.mark.skipif(not atspi.available(), reason="pyatspi is not installed")
def test_click_changes_the_label_and_capture_passes(tmp_path):
    env = dict(os.environ, NO_AT_BRIDGE="0", GTK_A11Y="1")
    proc = subprocess.Popen(  # nosemgrep - local test fixture
        [sys.executable, str(APP)], env=env, start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        found = _wait_for(lambda: atspi.find_window("tp-smoke-app"))
        assert found is not None, "the app did not appear in the accessibility tree"
        window = found[0]

        assert "IDLE" in atspi.tree_text(window)

        button = atspi.find_by_name(window, "Show result")
        assert button is not None, "the button is missing from the tree"
        button.queryAction().doAction(0)

        assert _wait_for(lambda: "RESULT OK" in atspi.tree_text(window)) is not None

        out = tmp_path / "gui.png"
        screenshot.find_window_and_crop("tp-smoke-app", str(out))
        verdict = verify(out)
        assert verdict.passed, verdict.reasons
    finally:
        os.killpg(proc.pid, 15)
        proc.wait(timeout=10)
