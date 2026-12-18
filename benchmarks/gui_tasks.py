"""Real GUI tasks used by the benchmark and success-rate tests.

Each task starts its own app, drives it through the toolkit backends, verifies
the result, and closes the app in a finally block. Tasks skip when their
desktop or app prerequisites are missing.
"""
from __future__ import annotations

import base64
import importlib
import json
import os
import shutil
import signal
import socket
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from subprocess import DEVNULL, Popen, TimeoutExpired
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("AUTONOMOUS_IA_OVERLAY", "0")


@dataclass(frozen=True)
class GuiTask:
    name: str
    run: Callable[[Path], dict]
    available: Callable[[], tuple[bool, str]]


def _display_available() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for(predicate, timeout_s: float = 15.0, step: float = 0.25):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    return None


def _cdp_ready(port: int) -> bool:
    if not 0 < port < 65536:
        return False
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/json/version", timeout=1
        ) as response:
            return bool(json.load(response).get("Browser"))
    except Exception:
        return False


def _cdp_page_ready(port: int) -> bool:
    if not 0 < port < 65536:
        return False
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as response:
            targets = json.load(response)
    except Exception:
        return False
    return any(
        isinstance(target, dict) and target.get("type") == "page"
        for target in targets
    )


def chromium_path() -> Path | None:
    candidates = sorted(
        Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome")
    )
    if candidates:
        return candidates[-1]
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def chromium_available() -> tuple[bool, str]:
    path = chromium_path()
    if path is None:
        return False, "no Chromium binary (run: playwright install chromium)"
    if not path.is_file():
        return False, f"Chromium binary is missing: {path}"
    return True, ""


def run_chromium_cdp(work_dir: Path) -> dict:
    """Open a headless Chromium page, click, type, and verify DOM text."""
    work_dir.mkdir(parents=True, exist_ok=True)
    chrome = chromium_path()
    if chrome is None:
        raise RuntimeError("no Chromium binary")
    port = _free_port()
    html = (
        "<title>CDP Task</title>"
        "<input id='name'>"
        "<button id='run' onclick=\"document.getElementById('out').textContent='Result 1010'\">Run</button>"
        "<p id='out'>Start</p>"
    )
    url = "data:text/html;base64," + base64.b64encode(html.encode()).decode()
    log_path = work_dir / "chromium.log"
    with log_path.open("wb") as log:
        proc = Popen(
            [
                str(chrome), "--headless=new", "--no-sandbox", "--disable-gpu",
                "--disable-dev-shm-usage", "--no-first-run",
                "--no-default-browser-check", "--disable-extensions",
                "--disable-background-networking",
                f"--remote-debugging-port={port}",
                f"--user-data-dir={work_dir / 'profile'}", url,
            ],
            stdout=DEVNULL, stderr=log,
            start_new_session=True,
        )
    try:
        if not _wait_for(lambda: _cdp_ready(port), timeout_s=60):
            tail = log_path.read_text(encoding="utf-8", errors="ignore").strip()[-300:]
            raise RuntimeError(
                f"Chromium CDP did not open (exit={proc.poll()}): {tail}"
            )
        if not _wait_for(lambda: _cdp_page_ready(port), timeout_s=30):
            raise RuntimeError("Chromium CDP has no page target")

        from autonomous_ia.backends.base import Action
        from autonomous_ia.backends.cdp import CdpBackend
        from autonomous_ia.verifier import verify

        backend = CdpBackend(port, work_dir)
        try:
            first = backend.observe()
            if "Start" not in first.text:
                raise RuntimeError(f"initial text missing: {first.text!r}")
            backend.act(Action("click", target="#name"))
            typed = backend.act(Action("type", value="abc"))
            if typed.observation.screenshot is not None:
                raise RuntimeError("action observation wrote a screenshot")
            click = backend.act(Action("click", target="#run"))
            if "Result 1010" not in click.observation.text:
                raise RuntimeError(f"click text missing: {click.observation.text!r}")
            final = backend.observe()
            verdict = verify(
                final.screenshot,
                [
                    {"kind": "text_present", "value": "abc"},
                    {"kind": "text_present", "value": "Result 1010"},
                    {"kind": "no_error_phrase"},
                ],
                text=final.text,
                window=final.window,
            )
            if not verdict.passed:
                raise RuntimeError("; ".join(verdict.reasons))
        finally:
            backend.close()
        if not _cdp_ready(port):
            raise RuntimeError("CDP close killed the app")
        return {"app": "chromium", "title": final.window, "figure": str(final.screenshot)}
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def gtk_available() -> tuple[bool, str]:
    if not _display_available():
        return False, "no DISPLAY or WAYLAND_DISPLAY"
    try:
        importlib.import_module("pyatspi")
    except ImportError:
        return False, "pyatspi is not installed"
    if shutil.which("spectacle") is None:
        return False, "spectacle is not installed"
    if not (ROOT / "tests" / "fake_app" / "app.py").is_file():
        return False, "tests/fake_app/app.py is missing"
    return True, ""


def run_gtk_atspi(work_dir: Path) -> dict:
    """Open the GTK smoke app, click through AT-SPI, and verify the capture."""
    work_dir.mkdir(parents=True, exist_ok=True)
    app = ROOT / "tests" / "fake_app" / "app.py"
    env = dict(os.environ)
    env.update(
        {
            "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1",
            "NO_AT_BRIDGE": "0",
            "GTK_A11Y": "1",
        }
    )
    proc = Popen(
        [sys.executable, str(app)],
        env=env, stdout=DEVNULL, stderr=DEVNULL,
        start_new_session=True,
    )
    try:
        from autonomous_ia.backends import atspi
        from autonomous_ia.backends.atspi import AtspiBackend
        from autonomous_ia.backends.base import Action
        from autonomous_ia.backends.pixel import PixelBackend
        from autonomous_ia.verifier import verify

        if not _wait_for(lambda: atspi.find_window("tp-smoke-app"), timeout_s=15):
            raise RuntimeError("GTK app did not appear in the accessibility tree")
        atspi_backend = AtspiBackend("tp-smoke-app")
        first = atspi_backend.observe()
        if "IDLE" not in first.text:
            raise RuntimeError(f"initial label missing: {first.text!r}")
        atspi_backend.act(Action("click", target="Show result"))
        after = atspi_backend.observe()
        if "RESULT OK" not in after.text:
            raise RuntimeError(f"label did not change: {after.text!r}")
        time.sleep(0.5)

        pixel_backend = PixelBackend(
            "tp-smoke-app", capture_dir=work_dir, app_name="tp-smoke-app"
        )
        observation = pixel_backend.observe()
        if observation.screenshot is None or not observation.screenshot.is_file():
            raise RuntimeError("pixel backend produced no screenshot")
        verdict = verify(
            observation.screenshot,
            [
                {"kind": "text_present", "value": "RESULT OK"},
                {"kind": "min_size"},
            ],
        )
        if not verdict.passed:
            raise RuntimeError("; ".join(verdict.reasons))
        return {
            "app": "gtk-smoke",
            "title": "TP Smoke App",
            "figure": str(observation.screenshot),
        }
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def mysql_available() -> tuple[bool, str]:
    if os.environ.get("AUTONOMOUS_IA_BENCH_REAL") != "1":
        return False, "set AUTONOMOUS_IA_BENCH_REAL=1 to run the MySQL Workbench task"
    if not _display_available():
        return False, "no DISPLAY or WAYLAND_DISPLAY"
    if shutil.which("mysql-workbench") is None:
        return False, "mysql-workbench is not installed"
    return True, ""


def run_mysql_workbench_cdp(work_dir: Path) -> dict:
    """Start MySQL Workbench with CDP and observe its window."""
    work_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    env = dict(os.environ)
    env.update(
        {
            "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1",
            "NO_AT_BRIDGE": "0",
        }
    )
    proc = Popen(
        ["mysql-workbench", f"--remote-debugging-port={port}"],
        env=env, stdout=DEVNULL, stderr=DEVNULL,
        start_new_session=True,
    )
    try:
        if not _wait_for(lambda: _cdp_ready(port), timeout_s=45):
            raise RuntimeError("MySQL Workbench CDP did not open")
        from autonomous_ia.backends.cdp import CdpBackend
        from autonomous_ia.verifier import verify

        backend = CdpBackend(port, work_dir)
        try:
            observation = backend.observe()
            verdict = verify(
                observation.screenshot,
                [{"kind": "min_size"}, {"kind": "not_blank"}],
            )
            if not verdict.passed:
                raise RuntimeError("; ".join(verdict.reasons))
        finally:
            backend.close()
        return {
            "app": "mysql-workbench",
            "title": observation.window,
            "figure": str(observation.screenshot),
        }
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


TASKS: dict[str, GuiTask] = {
    "chromium_cdp": GuiTask("chromium_cdp", run_chromium_cdp, chromium_available),
    "gtk_atspi": GuiTask("gtk_atspi", run_gtk_atspi, gtk_available),
    "mysql_workbench_cdp": GuiTask(
        "mysql_workbench_cdp", run_mysql_workbench_cdp, mysql_available
    ),
}
