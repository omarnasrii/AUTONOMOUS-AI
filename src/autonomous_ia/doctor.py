"""Preflight checks before an automation run."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import status
from .cheatsheet import cheatsheet_path, load_cheatsheet


def _has(name: str) -> bool:
    return shutil.which(name) is not None


def _module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _service_active(unit: str) -> bool:
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", unit],
            capture_output=True, check=False, timeout=5,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def doctor() -> dict:
    checks = []

    def add(name, ok, detail, *, required=True, fix=""):
        checks.append({
            "name": name,
            "ok": bool(ok),
            "required": required,
            "detail": detail,
            "fix": fix,
        })

    session = os.environ.get("XDG_SESSION_TYPE", "")
    wayland = bool(os.environ.get("WAYLAND_DISPLAY")) or session == "wayland"
    add("wayland", wayland, f"session={session or 'unknown'}, display={os.environ.get('WAYLAND_DISPLAY', 'unset')}",
        fix="Log into a KDE Plasma Wayland session.")

    tools = ["ydotool", "spectacle", "gdbus"]
    missing = [tool for tool in tools if not _has(tool)]
    add("desktop_tools", not missing, "ok" if not missing else "missing: " + ", ".join(missing),
        fix="sudo dnf install ydotool spectacle gdbus")
    add("ydotoold", _service_active("ydotool"),
        "ydotool user service is active" if _service_active("ydotool") else "ydotool user service is not active",
        fix="systemctl --user enable --now ydotool")

    a11y_env = os.environ.get("QT_LINUX_ACCESSIBILITY_ALWAYS_ON") == "1"
    a11y_mod = _module("pyatspi")
    add("accessibility_env", a11y_env,
        "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1" if a11y_env else "QT_LINUX_ACCESSIBILITY_ALWAYS_ON is not 1",
        required=False,
        fix="Add QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 to ~/.config/environment.d/a11y.conf, then log out.")
    add("accessibility_module", a11y_mod,
        "pyatspi is installed" if a11y_mod else "pyatspi is not installed",
        required=False,
        fix="sudo dnf install python3-pyatspi")

    report_missing = [
        name for name, ok in (
            ("pandoc", _has("pandoc")),
            ("ImageMagick", _has("magick") or _has("convert")),
            ("weasyprint", _module("weasyprint")),
        ) if not ok
    ]
    add("report_tools", not report_missing, "ok" if not report_missing else "missing: " + ", ".join(report_missing),
        fix="sudo dnf install pandoc ImageMagick; pip install weasyprint")

    tesseract_ok = False
    ocr_detail = "tesseract is missing"
    if _has("tesseract"):
        try:
            from .verifier import ocr_problem
            problem = ocr_problem("tesseract")
            tesseract_ok = problem is None
            ocr_detail = problem or "tesseract works"
        except Exception as exc:  # noqa: BLE001 - report the check failure
            ocr_detail = f"tesseract check failed: {exc}"
    add("ocr", tesseract_ok, ocr_detail, required=False,
        fix="sudo dnf install tesseract tesseract-langpack-fra")

    overlay_ok = status.overlay_available()
    add("overlay", overlay_ok,
        "PySide6 and org.kde.layershell are available" if overlay_ok else
        "overlay unavailable (PySide6 or org.kde.layershell missing)",
        required=False,
        fix="Install PySide6 and layer-shell-qt.")
    add("overlay_running", True,
        "running" if status.overlay_pid() else "not running", required=False)

    logo = Path(__file__).resolve().parent / "templates" / "logo-ensam.png"
    add("logo", logo.is_file(),
        "local logo present" if logo.is_file() else "no local logo (reports omit it)",
        required=False,
        fix="Put logo-ensam.png in src/autonomous_ia/templates/.")

    path = cheatsheet_path()
    apps = load_cheatsheet()
    summaries = []
    for name, config in sorted(apps.items()):
        if not isinstance(config, dict):
            continue
        summary = {
            "name": name,
            "window_match": config.get("window_match"),
            "cdp_port": config.get("cdp_port"),
            "has_credentials": bool(config.get("db_password")),
        }
        try:
            from .lifecycle import app_is_open
            summary["open"] = app_is_open({**config, "app_name": config.get("app_name") or name})
        except Exception:  # noqa: BLE001 - a probe failure is reported as unknown
            summary["open"] = None
        summaries.append(summary)
    add("cheatsheet", path.is_file(),
        f"{path} ({len(summaries)} app(s))" if path.is_file() else f"not found: {path}",
        required=False,
        fix="Create ~/.config/autonomous-ia/cheatsheet.yaml.")
    if summaries:
        add("apps", True, json.dumps(summaries, ensure_ascii=False), required=False)

    input_files = []
    input_dir = Path("input")
    if input_dir.is_dir():
        input_files = sorted(
            str(p.relative_to(input_dir)) for p in input_dir.rglob("*")
            if p.is_file() and p.name != ".gitkeep"
        )[:_MAX_INPUT_FILES]
    add("input", True, f"{len(input_files)} file(s)", required=False)

    stop_file = Path(os.environ.get("AUTONOMOUS_IA_STOP_FILE", "/tmp/autonomous-ia.stop"))
    add("stop_file", not stop_file.exists(),
        "no stop file" if not stop_file.exists() else f"stop file present: {stop_file}",
        required=False, fix=f"rm -f {stop_file}")

    from .lock import lock_path
    lpath = lock_path()
    busy = False
    detail = "no lock"
    if lpath.is_file():
        try:
            raw = lpath.read_text(encoding="utf-8").strip()
            if raw:
                info = json.loads(raw)
                pid = int(info.get("pid", 0))
                os.kill(pid, 0)
                busy = True
                detail = f"locked by pid {pid}: {info.get('reason', '')}"
            else:
                detail = "lock file empty"
        except (OSError, ValueError):
            detail = "lock file present"
    add("desktop_lock", not busy, detail, fix=f"Stop the other run or remove {lpath}.")

    problems = [c for c in checks if c["required"] and not c["ok"]]
    return {
        "ok": not problems,
        "problems": [f"{c['name']}: {c['detail']}" for c in problems],
        "checks": checks,
        "input_files": input_files,
        "apps": summaries,
    }


_MAX_INPUT_FILES = 50


def main(argv=None):
    print(json.dumps(doctor(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
