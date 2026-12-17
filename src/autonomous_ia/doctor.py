"""Preflight checks before an automation run."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import status
from .cheatsheet import cheatsheet_path, load_cheatsheet
from .lifecycle import missing_facts, window_problem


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


def _check_desktop(add):
    session = os.environ.get("XDG_SESSION_TYPE", "")
    wayland = bool(os.environ.get("WAYLAND_DISPLAY")) or session == "wayland"
    add("wayland", wayland,
        f"session={session or 'unknown'}, display={os.environ.get('WAYLAND_DISPLAY', 'unset')}",
        fix="Log into a KDE Plasma Wayland session.")

    tools = ["ydotool", "spectacle", "gdbus"]
    missing = [tool for tool in tools if not _has(tool)]
    add("desktop_tools", not missing,
        "ok" if not missing else "missing: " + ", ".join(missing),
        fix="sudo dnf install ydotool spectacle gdbus")
    active = _service_active("ydotool")
    add("ydotoold", active,
        "ydotool user service is active" if active else "ydotool user service is not active",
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


def _check_report_tools(add):
    report_missing = [
        name for name, ok in (
            ("pandoc", _has("pandoc")),
            ("ImageMagick", _has("magick") or _has("convert")),
            ("weasyprint", _module("weasyprint")),
        ) if not ok
    ]
    add("report_tools", not report_missing,
        "ok" if not report_missing else "missing: " + ", ".join(report_missing),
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


def _check_overlay(add):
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


def _list_windows():
    try:
        from .backends import atspi
        return atspi.list_windows()
    except Exception:  # noqa: BLE001 - no accessibility bus means no visible windows
        return []


def _check_apps(add, apps, windows):
    summaries: list[dict] = []
    for name, config in sorted(apps.items()):
        if not isinstance(config, dict):
            continue
        merged = {**config, "app_name": config.get("app_name") or name, "name": name}
        summary = {
            "name": name,
            "window_match": config.get("window_match"),
            "cdp_port": config.get("cdp_port"),
            "has_credentials": bool(config.get("db_password")),
        }
        try:
            from .lifecycle import app_is_open
            summary["open"] = app_is_open(merged)
        except Exception:  # noqa: BLE001 - a probe failure is reported as unknown
            summary["open"] = None
        missing = missing_facts(merged)
        if summary["open"] and windows:
            problem = window_problem(merged, windows)
            if problem:
                missing.append(problem)
        summary["missing"] = missing
        summaries.append(summary)

    path = cheatsheet_path()
    add("cheatsheet", path.is_file(),
        f"{path} ({len(summaries)} app(s))" if path.is_file() else f"not found: {path}",
        required=False,
        fix="Create ~/.config/autonomous-ia/cheatsheet.yaml.")
    if summaries:
        add("apps", True, json.dumps(summaries, ensure_ascii=False), required=False)
        missing_lines = [
            f"{item['name']}: {fact}"
            for item in summaries for fact in item.get("missing", [])
        ]
        add("app_facts", not missing_lines,
            "ok" if not missing_lines else "; ".join(missing_lines),
            required=False,
            fix="Add the missing facts to ~/.config/autonomous-ia/cheatsheet.yaml.")
    return summaries


def _check_environment(add):
    input_files = []
    input_dir = Path("input")
    if input_dir.is_dir():
        input_files = sorted(
            str(p.relative_to(input_dir)) for p in input_dir.rglob("*")
            if p.is_file() and p.name != ".gitkeep"
        )[:_MAX_INPUT_FILES]
    add("input", True, f"{len(input_files)} file(s)", required=False)

    raw_stop = os.environ.get("AUTONOMOUS_IA_STOP_FILE")
    stop_file = Path(raw_stop) if raw_stop else Path(tempfile.gettempdir()) / "autonomous-ia.stop"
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
    return input_files


def _plan_problems(configs, windows):
    problems = []
    for name, config in configs.items():
        for fact in missing_facts(config):
            problems.append(f"{name}: {fact}")
        try:
            from .lifecycle import app_is_open
            opened = app_is_open(config)
        except Exception:  # noqa: BLE001 - a probe failure is not an open app
            opened = False
        if opened and windows:
            problem = window_problem(config, windows)
            if problem:
                problems.append(f"{name}: {problem}")
    return problems


def _check_plan(add, plan_path, windows):
    from .plan import load_plan, plan_hints
    from .tp import all_app_configs

    plan_file = Path(plan_path)
    try:
        plan = load_plan(plan_file)
        configs = all_app_configs(plan)
    except (OSError, ValueError, TypeError) as exc:
        add("plan", False, str(exc), required=True,
            fix="Fix plan.json, or run: autonomous validate --plan <plan>")
        return []
    hints = plan_hints(plan)
    problems = _plan_problems(configs, windows)
    add("plan", True, f"{plan_file} ({len(plan.consignes)} consigne(s))",
        required=True)
    add("plan_facts", not problems,
        "all plan app facts are present" if not problems else "; ".join(problems),
        required=True,
        fix="Complete the named app facts in ~/.config/autonomous-ia/cheatsheet.yaml.")
    add("plan_hints", not hints,
        "ok" if not hints else "; ".join(hints),
        required=False,
        fix="Strengthen plan.json before the run.")
    return hints


def doctor(plan_path: str | None = None) -> dict:
    checks = []

    def add(name, ok, detail, *, required=True, fix=""):
        checks.append({
            "name": name,
            "ok": bool(ok),
            "required": required,
            "detail": detail,
            "fix": fix,
        })

    _check_desktop(add)
    _check_report_tools(add)
    _check_overlay(add)
    windows = _list_windows()
    summaries = _check_apps(add, load_cheatsheet(), windows)
    input_files = _check_environment(add)

    plan_path_str = str(Path(plan_path)) if plan_path else None
    plan_hints_list = _check_plan(add, plan_path, windows) if plan_path else []

    problems = [c for c in checks if c["required"] and not c["ok"]]
    return {
        "ok": not problems,
        "problems": [f"{c['name']}: {c['detail']}" for c in problems],
        "checks": checks,
        "input_files": input_files,
        "apps": summaries,
        "plan": plan_path_str,
        "plan_hints": plan_hints_list,
    }


_MAX_INPUT_FILES = 50


def main(argv=None):
    parser = argparse.ArgumentParser(prog="autonomous doctor")
    parser.add_argument("--plan", default=None,
                        help="check the app facts that a plan needs")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    print(json.dumps(doctor(args.plan), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
