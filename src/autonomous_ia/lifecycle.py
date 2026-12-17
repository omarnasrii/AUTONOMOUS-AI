"""Open and close the app for a plan, using cheatsheet configuration."""
from __future__ import annotations

import shutil
import time

from .backends import atspi, cdp
from .errors import ToolError
from .launcher import DistroboxLauncher, HostLauncher

KNOWN = {
    "mysql-workbench": "mysql-workbench",
    "packet-tracer": "packet-tracer",
    "konsole": "konsole",
    "terminal": "konsole",
    "vscode": "code",
    "browser": "xdg-open",
}

# The host session can set NO_AT_BRIDGE=1. Turn it off for the app process so
# GTK and Qt widgets appear in the AT-SPI tree.
A11Y_ENV = {
    "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1",
    "NO_AT_BRIDGE": "0",
    "GTK_A11Y": "1",
}


def app_name(config: dict) -> str:
    return str(config.get("app_name") or config.get("name") or "")


def _normalize(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def window_matches(pattern: str, windows: list[dict]) -> bool:
    """Return True when an open window app or title matches the pattern."""
    needle = _normalize(pattern)
    if not needle:
        return False
    for window in windows:
        hay = (
            _normalize(str(window.get("app") or ""))
            + "|"
            + _normalize(str(window.get("title") or ""))
        )
        if needle in hay:
            return True
    return False


def window_problem(config: dict, windows: list[dict]) -> str | None:
    pattern = str(
        config.get("window_match") or app_name(config) or config.get("name") or ""
    )
    if not pattern or not windows:
        return None
    if window_matches(pattern, windows):
        return None
    titles = sorted({
        f"{window.get('app') or ''}: {window.get('title') or ''}".strip(": ")
        for window in windows
    })[:8]
    return (
        f"window_match {pattern!r} does not match an open window; "
        f"open windows: {', '.join(titles)}"
    )


def missing_facts(config: dict) -> list[str]:
    """Return the config facts that block a plan run."""
    missing = []
    if not config.get("window_match") and not config.get("cdp_port"):
        missing.append("window_match (or cdp_port) is not set")
    name = app_name(config)
    can_launch = bool(
        config.get("binary")
        or config.get("launch_argv")
        or (config.get("container") and config.get("binary"))
        or (name and (name in KNOWN or shutil.which(name)))
    )
    if not can_launch:
        missing.append(
            "launch config is missing (set binary, container, or launch_argv)"
        )
    return missing


def preflight_window_titles(configs: dict[str, dict]) -> str | None:
    """Return a problem when an open app window does not match its window_match."""
    if not atspi.available():
        return None
    try:
        windows = atspi.list_windows()
    except Exception:  # noqa: BLE001 - no accessibility bus means no window check
        return None
    if not windows:
        return None
    for name, config in configs.items():
        if not config.get("window_match"):
            continue
        if not app_is_open(config):
            continue
        problem = window_problem(config, windows)
        if problem:
            return f"{name}: {problem}"
    return None


def app_is_open(config: dict) -> bool:
    port = config.get("cdp_port")
    if port:
        try:
            if cdp._version(int(port)) is not None:
                return True
        except Exception:  # noqa: BLE001, S110 - a bad port is not an open app
            pass
    name = app_name(config)
    return bool(name and atspi.available() and atspi.find_window(name) is not None)


def adapter_app(config: dict):
    """Build a launcher for an app config, or return None when unknown."""
    name = app_name(config)
    if config.get("container") and config.get("binary"):
        args = [str(x) for x in (config.get("args") or [])]
        path = config.get("project_path") or config.get("file")
        if path:
            args.append(str(path))
        return DistroboxLauncher(
            str(config["container"]), str(config["binary"]), args,
            env=dict(A11Y_ENV),
        )
    if config.get("launch_argv"):
        argv = [str(x) for x in config["launch_argv"]]
        return HostLauncher(argv[0], argv[1:], env=dict(A11Y_ENV))
    if config.get("binary"):
        return HostLauncher(
            str(config["binary"]),
            [str(x) for x in (config.get("args") or [])],
            env=dict(A11Y_ENV),
        )
    binary = KNOWN.get(name)
    if binary is None and name and shutil.which(name):
        binary = name
    if not binary:
        return None
    args = []
    if binary == "mysql-workbench" and config.get("cdp_port"):
        args.append(f"--remote-debugging-port={int(config['cdp_port'])}")
    if binary == "konsole":
        profile = config.get("profile")
        if profile:
            args += ["--profile", str(profile)]
        workdir = config.get("working_dir") or config.get("cd")
        if workdir:
            args += ["--workdir", str(workdir)]
    if binary == "xdg-open":
        args.append(str(config.get("url") or "about:blank"))
    return HostLauncher(binary, args, env=dict(A11Y_ENV))


def ensure_open(config: dict, out_dir, timeout_s: float = 30.0, log=print):
    """Return (launcher, record), or (None, None) when the app is already open."""
    if app_is_open(config):
        return None, None
    launcher = adapter_app(config)
    if launcher is None:
        raise ToolError(
            f"cannot find {app_name(config) or 'the app'}. Open it first, or add "
            "its binary or container to the cheatsheet."
        )
    reason = launcher.probe()
    if reason:
        raise ToolError(reason)
    if log is not None:
        log(f"[status] Opening {app_name(config) or 'the app'}")
    record = launcher.launch()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if app_is_open(config):
            return launcher, record
        time.sleep(0.5)
    launcher.cleanup(record)
    raise ToolError(f"{app_name(config) or 'the app'} did not open in {timeout_s:.0f}s")


def close(launcher, record) -> None:
    if launcher is not None and record is not None:
        launcher.cleanup(record)
