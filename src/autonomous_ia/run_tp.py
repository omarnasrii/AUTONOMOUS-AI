"""Run a full TP automatically: create report, capture screenshots, build PDF.

Usage (agent):
    autonomous-run-tp --title "TP3" --desc "Configure OSPF" --steps '[...]' --validate

Returns JSON with output paths.
"""
import argparse
import contextlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

from slugify import slugify

from .cheatsheet import get_app_config

# Actions the pipeline understands.
ACTIONS = ("open", "capture", "execute", "wait")
# Apps that `open` knows how to launch. `capture` accepts any window name.
OPEN_APPS = ("packet-tracer", "mysql-workbench", "konsole", "vscode", "browser")
# Figure names become shell arguments and file names. Keep them simple.
NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
KILL_GRACE_S = 2.0


def validate_steps(steps):
    """Check every step. Raise ValueError with a clear message."""
    if not isinstance(steps, list):
        raise TypeError("steps must be a list of step objects")
    for i, step in enumerate(steps, 1):
        where = f"step {i}"
        if not isinstance(step, dict):
            raise TypeError(f"{where}: must be an object")
        action = step.get("action")
        if action not in ACTIONS:
            raise ValueError(
                f"{where}: unknown action {action!r}. Use one of: {', '.join(ACTIONS)}"
            )
        if action in ("open", "capture"):
            app = step.get("app")
            if not isinstance(app, str) or not app:
                raise ValueError(f"{where}: {action} needs an 'app' string")
        if action == "open" and step["app"] not in OPEN_APPS:
            raise ValueError(
                f"{where}: cannot open app {step['app']!r}. Use one of: {', '.join(OPEN_APPS)}"
            )
        if action == "execute" and not step.get("cmd"):
            raise ValueError(f"{where}: execute needs a non-empty 'cmd' string")
        if action == "capture" and step.get("name") is not None:
            name = step["name"]
            if not isinstance(name, str) or not NAME_RE.match(name):
                raise ValueError(
                    f"{where}: invalid capture name {name!r}. "
                    "Use letters, digits, dot, dash, and underscore."
                )
        if action in ("open", "capture") and step.get("cdp_port") is not None:
            port = step["cdp_port"]
            if isinstance(port, bool) or not isinstance(port, int) or port <= 0:
                raise ValueError(f"{where}: cdp_port must be a positive integer")
        if action == "execute" and not isinstance(step.get("cmd"), str):
            raise ValueError(f"{where}: execute needs a 'cmd' string")
        if action == "wait":
            seconds = step.get("seconds", 2)
            if not isinstance(seconds, (int, float)) or seconds < 0:
                raise ValueError(f"{where}: wait needs a non-negative 'seconds' number")
    return steps


def apply_cheatsheet_defaults(steps):
    """Fill cdp_port from the cheatsheet when a step omits it."""
    for step in steps:
        if step.get("action") not in ("open", "capture"):
            continue
        if step.get("cdp_port"):
            continue
        port = get_app_config(step["app"]).get("cdp_port")
        if port:
            step["cdp_port"] = port
    return steps


def run_script(script, cwd, timeout_s: float = 300):
    """Run a generated script. Return (returncode, log lines, timed out).

    The script starts a new process group so a timeout kills its children.
    """
    log = []
    timed_out = False
    proc = subprocess.Popen(
        [str(script)],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )

    def force_kill():
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)

    def kill():
        nonlocal timed_out
        timed_out = True
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGTERM)
        escalation = threading.Timer(KILL_GRACE_S, force_kill)
        escalation.daemon = True
        escalation.start()

    timer = threading.Timer(timeout_s, kill)
    timer.daemon = True
    timer.start()
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            log.append(line)
            print(line, flush=True)
        proc.wait()
    finally:
        timer.cancel()
    return proc.returncode, log, timed_out


def run_tp(
    title: str,
    desc: str = "",
    steps: list[dict] | None = None,
    validate: bool = False,
    max_retries: int = 3,
    output_dir: str | None = None,
    work_dir: str | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict:
    """Run a full TP automation. Return a dict with the output paths."""
    steps = list(steps or [])
    validate_steps(steps)
    apply_cheatsheet_defaults(steps)

    today = date.today().isoformat()
    slug = slugify(title) or "tp"
    stem = f"{slug}-{today}"

    # Report source directory.
    if work_dir:
        report_dir = Path(work_dir).resolve() / stem
    else:
        report_dir = Path.cwd() / "tps" / stem

    # Never overwrite a report source by accident. It holds the written text.
    md_path = report_dir / "rapport.md"
    if md_path.exists() and not force:
        return {
            "success": False,
            "error": (
                f"report source exists: {md_path}. "
                "Use --force to replace it or change the title."
            ),
            "report_dir": str(report_dir),
        }
    report_dir.mkdir(parents=True, exist_ok=True)

    # Output directory for the PDF and DOCX.
    if output_dir:
        out_dir = Path(output_dir).resolve()
    else:
        out_dir = Path.cwd() / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    figures_dir = report_dir / "figures"
    figures_dir.mkdir(exist_ok=True)

    # 1. Generate rapport.md.
    md_path.write_text(generate_report_md(title, desc, steps, today), encoding="utf-8")

    # 2. Generate capture.sh.
    capture_path = report_dir / "capture.sh"
    capture_content = generate_capture_sh(steps, validate, max_retries)
    capture_path.write_text(capture_content, encoding="utf-8")
    capture_path.chmod(0o755)

    if dry_run:
        return {
            "success": True,
            "dry_run": True,
            "title": title,
            "report_dir": str(report_dir),
            "capture_script": capture_content,
        }

    # 3. Run capture.sh. Stream the output so the caller can show progress.
    print(f"[step] run capture: {capture_path}", flush=True)
    returncode, log, timed_out = run_script(capture_path, report_dir, timeout_s=300)
    if timed_out:
        return {
            "success": False,
            "error": "capture.sh timed out",
            "report_dir": str(report_dir),
            "log": "\n".join(log[-30:]),
        }
    if returncode != 0:
        return {
            "success": False,
            "error": "capture.sh failed",
            "report_dir": str(report_dir),
            "log": "\n".join(log[-30:]),
        }

    # 3b. Collect the evidence records that the capture step wrote.
    from .evidence import read_evidence, write_evidence

    records = []
    for sidecar in sorted(figures_dir.glob("*.evidence.json")):
        records.extend(read_evidence(sidecar))
    if records:
        write_evidence(report_dir / "evidence.jsonl", records)

    # 4. Build the PDF and DOCX. The output name is the title slug, replaced
    #    on every run.
    print("[step] build: pdf + docx", flush=True)
    build = subprocess.run(
        [
            sys.executable, "-m", "autonomous_ia.build_report",
            str(report_dir),
            "--output-dir", str(out_dir),
            "--name", slug,
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if build.returncode != 0:
        return {
            "success": False,
            "error": "build-report failed",
            "report_dir": str(report_dir),
            "log": (build.stderr or build.stdout).strip(),
        }

    # 5. Collect the results and any warning.
    pdf = out_dir / f"{slug}.pdf"
    docx = out_dir / f"{slug}.docx"
    figures = sorted(figures_dir.glob("*.png"))

    warnings = []
    if not figures:
        warnings.append("no figures were captured")
    for step in steps:
        if step.get("action") == "capture":
            figure_name = step.get("name")
            if figure_name and not (figures_dir / f"{figure_name}.png").is_file():
                warnings.append(f"figure missing: {figure_name}")

    return {
        "success": True,
        "title": title,
        "report_dir": str(report_dir),
        "pdf": str(pdf) if pdf.is_file() else None,
        "docx": str(docx) if docx.is_file() else None,
        "figures": [str(f) for f in figures],
        "warnings": warnings,
        "log": "\n".join(log[-40:]),
    }


def _numbered_steps(steps):
    """Yield (step, number). A wait gets None and does not use a number."""
    number = 0
    for step in steps:
        if step.get("action") == "wait":
            yield step, None
            continue
        number += 1
        yield step, number


def generate_report_md(title: str, desc: str, steps: list[dict], today: str) -> str:
    """Generate rapport.md from the template and the steps."""
    safe_title = json.dumps(title, ensure_ascii=False)
    lines = [
        "---",
        f"title: {safe_title}",
        'author: ""',
        f"date: {today}",
        'group: ""',
        'module: ""',
        "---",
        "",
        "## Objectif",
        "",
        desc or "<!-- Objectif du TP -->",
        "",
        "## Manipulations",
        "",
    ]

    for step, step_no in _numbered_steps(steps):
        app = step.get("app", "")
        action = step.get("action", "")
        # A wait is automation timing, not a manipulation. Keep it out of the report.
        if step_no is None:
            continue
        name = step.get("name") or f"step{step_no}"

        if action == "open":
            file_arg = step.get("file", "")
            lines.append(f"### Étape {step_no} : ouverture de {app}")
            lines.append("")
            if file_arg:
                lines.append(f"Fichier ouvert : `{file_arg}`")
                lines.append("")

        elif action == "capture":
            lines.append(f"### Étape {step_no} : capture d'écran")
            lines.append("")
            lines.append(f"![{name}](figures/{name}.png)")
            lines.append("")

        elif action == "execute":
            lines.append(f"### Étape {step_no} : commande exécutée")
            lines.append("")
            lines.append("```bash")
            lines.append(f"{step.get('cmd', '')}")
            lines.append("```")
            lines.append("")

    lines.extend([
        "## Résultats",
        "",
        "<!-- Une ligne par test, avec la figure qui le prouve. -->",
        "",
        "## Difficultés rencontrées",
        "",
        "## Conclusion",
        "",
    ])

    return "\n".join(lines)


def generate_capture_sh(steps: list[dict], validate: bool, max_retries: int) -> str:
    """Generate capture.sh from the steps."""
    lines = [
        "#!/usr/bin/env bash",
        "# capture.sh - generated by autonomous-run-tp",
        "set -euo pipefail",
        "",
        "# Make Qt apps visible to AT-SPI.",
        "export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1",
        "",
        "# Close every app this script starts, on success or failure.",
        "PIDS=",
        "cleanup() {",
        "  for pid in ${PIDS}; do",
        '    kill -TERM -- "-${pid}" 2>/dev/null || kill -TERM "${pid}" 2>/dev/null || true',
        "  done",
        "}",
        "trap cleanup EXIT",
        "",
        "mkdir -p figures",
        "",
    ]

    for step, step_no in _numbered_steps(steps):
        app = step.get("app", "")
        action = step.get("action", "")
        name = step.get("name") or (f"step{step_no}" if step_no else "")

        if action == "open":
            file_arg = step.get("file", "")
            cdp_port = step.get("cdp_port")
            profile = step.get("profile", "Default")
            cd = step.get("cd", "")
            url = step.get("url", "about:blank")
            lines.append(f'echo "[step] open: {app}"')

            if app == "packet-tracer":
                cmd = "setsid packet-tracer"
                if file_arg:
                    cmd += f" {shlex.quote(file_arg)}"
                lines.append(cmd + " &")
                lines.append('PIDS="$PIDS $!"')
                lines.append("sleep 8" if file_arg else "sleep 5")

            elif app == "mysql-workbench":
                port = int(cdp_port) if cdp_port else 9222
                lines.append(f"setsid mysql-workbench --remote-debugging-port={port} &")
                lines.append('PIDS="$PIDS $!"')
                lines.append("sleep 8")

            elif app == "konsole":
                cmd = f"setsid konsole --profile {shlex.quote(profile)}"
                if cd:
                    cmd += f" --workdir {shlex.quote(cd)}"
                lines.append(cmd + " &")
                lines.append('PIDS="$PIDS $!"')
                lines.append("sleep 3")

            elif app == "vscode":
                cmd = "setsid code"
                if file_arg:
                    cmd += f" {shlex.quote(file_arg)}"
                lines.append(cmd + " &")
                lines.append('PIDS="$PIDS $!"')
                lines.append("sleep 3")

            elif app == "browser":
                # xdg-open hands the URL to a browser that may outlive its PID.
                lines.append(f"setsid xdg-open {shlex.quote(url)} &")
                lines.append('PIDS="$PIDS $!"')
                lines.append("sleep 3")

        elif action == "capture":
            cdp_port = int(step["cdp_port"]) if step.get("cdp_port") else None
            validate_flag = " --validate" if (validate or step.get("validate")) else ""
            retry_flag = f" --max-retries {max_retries}" if validate_flag else ""
            cdp_flag = f" --cdp-port {cdp_port}" if cdp_port else ""
            mode = step.get("mode", "auto")

            lines.append(f'echo "[step] capture: {name}"')
            # A stale image from a previous run must never pass the check below.
            lines.append(f'rm -f "figures/{name}.png"')
            if mode == "full":
                lines.append(
                    f"autonomous-shot --full {name}{validate_flag}{retry_flag} --force"
                )
            else:
                lines.append("for try in {1..10}; do")
                lines.append(
                    f"  autonomous-shot --auto {shlex.quote(app)} {name}"
                    f"{validate_flag}{retry_flag}{cdp_flag} --force 2>/dev/null && break"
                )
                lines.append("  sleep 1")
                lines.append("done")
            # A missing figure must stop the build. Never ship a broken image.
            lines.append(
                f'[ -s "figures/{name}.png" ] || {{ echo "capture failed: {name}" >&2; exit 1; }}'
            )
            lines.append("")

        elif action == "execute":
            # The command is intentional. Quote only data values, never this.
            label = "[step] execute: " + step.get("cmd", "")
            lines.append(f"printf '%s\\n' {shlex.quote(label)}")
            lines.append(step["cmd"])

        elif action == "wait":
            lines.append(f"sleep {step.get('seconds', 2)}")

    lines.append('echo "[step] done"')
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="autonomous-run-tp",
        description=__doc__.splitlines()[0],
    )
    parser.add_argument("--title", required=True, help="TP title")
    parser.add_argument("--desc", default="", help="Description/objective")
    parser.add_argument("--steps", default="[]", help="JSON array of step objects")
    parser.add_argument("--validate", action="store_true", help="Enable screenshot validation")
    parser.add_argument("--max-retries", type=int, default=3, help="Max validation retries")
    parser.add_argument("--output-dir", default=None, help="Output directory for PDF/DOCX")
    parser.add_argument("--work-dir", default=None, help="Work directory for report source")
    parser.add_argument("--dry-run", action="store_true", help="Write the source only, run nothing")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing report source for the same title and date",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    try:
        steps = json.loads(args.steps)
    except json.JSONDecodeError as exc:
        sys.exit(f"Invalid --steps JSON: {exc}")

    try:
        result = run_tp(
            title=args.title,
            desc=args.desc,
            steps=steps,
            validate=args.validate,
            max_retries=args.max_retries,
            output_dir=args.output_dir,
            work_dir=args.work_dir,
            dry_run=args.dry_run,
            force=args.force,
        )
    except (TypeError, ValueError) as exc:
        sys.exit(f"Invalid steps: {exc}")

    print(json.dumps(result, ensure_ascii=False))
    if not result.get("success"):
        sys.exit(1)


if __name__ == "__main__":
    main()
