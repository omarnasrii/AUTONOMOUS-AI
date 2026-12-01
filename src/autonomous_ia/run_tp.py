"""Run a full TP automatically: create report, capture screenshots, build PDF.

Usage (agent):
    autonomous-run-tp --title "TP3" --desc "Configure OSPF" --steps '[...]' --validate

Returns JSON with output paths.
"""
import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from slugify import slugify

from .cheatsheet import get_app_config

# Actions the pipeline understands.
ACTIONS = ("open", "capture", "execute", "wait")
# Apps that `open` knows how to launch. `capture` accepts any window name.
OPEN_APPS = ("packet-tracer", "mysql-workbench", "konsole", "vscode", "browser")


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


def run_tp(
    title: str,
    desc: str = "",
    steps: list[dict] | None = None,
    validate: bool = False,
    max_retries: int = 3,
    output_dir: str | None = None,
    work_dir: str | None = None,
    dry_run: bool = False,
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
    md_path = report_dir / "rapport.md"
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
    log = []
    proc = subprocess.Popen(
        [str(capture_path)],
        cwd=report_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            log.append(line)
            print(line, flush=True)
        proc.wait(timeout=300)
    except subprocess.TimeoutExpired:
        proc.kill()
        return {
            "success": False,
            "error": "capture.sh timed out",
            "report_dir": str(report_dir),
            "log": "\n".join(log[-30:]),
        }
    if proc.returncode != 0:
        return {
            "success": False,
            "error": "capture.sh failed",
            "report_dir": str(report_dir),
            "log": "\n".join(log[-30:]),
        }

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


def generate_report_md(title: str, desc: str, steps: list[dict], today: str) -> str:
    """Generate rapport.md from the template and the steps."""
    safe_title = json.dumps(title, ensure_ascii=False)
    lines = [
        "---",
        f"title: {safe_title}",
        "author: ",
        f"date: {today}",
        "---",
        "",
        "**Groupe :** ",
        "**Module :** ",
        "",
        "## Objectif",
        "",
        desc or "Décrivez le but du TP en deux ou trois phrases.",
        "",
        "## Manipulations",
        "",
    ]

    step_no = 0
    for step in steps:
        app = step.get("app", "")
        action = step.get("action", "")
        name = step.get("name") or f"step{step_no + 1}"

        # A wait is automation timing, not a manipulation. Keep it out of the report.
        if action == "wait":
            continue
        step_no += 1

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
        "| Test | Attendu | Obtenu | Statut |",
        "|---|---|---|---|",
        "| | | | |",
        "",
        '{: caption="Résultats des tests" }',
        "",
        "## Difficultés rencontrées",
        "",
        "Décrivez les problèmes et leur résolution.",
        "",
        "## Conclusion",
        "",
        "Résumez ce que vous avez appris et validé.",
    ])

    return "\n".join(lines)


def generate_capture_sh(steps: list[dict], validate: bool, max_retries: int) -> str:
    """Generate capture.sh from the steps."""
    lines = [
        "#!/usr/bin/env bash",
        "# capture.sh - auto-generated by autonomous-run-tp",
        "set -euo pipefail",
        "",
        "# Make Qt apps visible to AT-SPI.",
        "export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1",
        "",
        "mkdir -p figures",
        "",
    ]

    opened_apps = []

    for i, step in enumerate(steps, 1):
        app = step.get("app", "")
        action = step.get("action", "")
        name = step.get("name") or f"step{i}"

        if action == "open":
            file_arg = step.get("file", "")
            cdp_port = step.get("cdp_port")
            profile = step.get("profile", "Default")
            cd = step.get("cd", "")
            url = step.get("url", "about:blank")
            lines.append(f'echo "[step] open: {app}"')

            if app == "packet-tracer":
                opened_apps.append("packet-tracer")
                if file_arg:
                    lines.append(f'packet-tracer "{file_arg}" &')
                    lines.append("PID_PT=$!")
                    lines.append("sleep 8")
                else:
                    lines.append("packet-tracer &")
                    lines.append("PID_PT=$!")
                    lines.append("sleep 5")

            elif app == "mysql-workbench":
                opened_apps.append("mysql-workbench")
                lines.append(f"mysql-workbench --remote-debugging-port={cdp_port or 9222} &")
                lines.append("PID_MWB=$!")
                lines.append("sleep 8")

            elif app == "konsole":
                opened_apps.append("konsole")
                cmd = f"konsole --profile '{profile}'"
                if cd:
                    cmd += f" --workdir '{cd}'"
                lines.append(cmd + " &")
                lines.append("PID_KON=$!")
                lines.append("sleep 3")

            elif app == "vscode":
                opened_apps.append("code")
                cmd = "code"
                if file_arg:
                    cmd += f" '{file_arg}'"
                lines.append(cmd + " &")
                lines.append("PID_VSC=$!")
                lines.append("sleep 3")

            elif app == "browser":
                opened_apps.append("browser")
                lines.append(f'xdg-open "{url}" &')
                lines.append("PID_BR=$!")
                lines.append("sleep 3")

        elif action == "capture":
            cdp_port = step.get("cdp_port")
            validate_flag = " --validate" if (validate or step.get("validate")) else ""
            retry_flag = f" --max-retries {max_retries}" if validate_flag else ""
            cdp_flag = f" --cdp-port {cdp_port}" if cdp_port else ""
            mode = step.get("mode", "auto")

            lines.append(f'echo "[step] capture: {name}"')
            if mode == "full":
                lines.append(f"autonomous-shot --full {name}{validate_flag}{retry_flag}")
            else:
                lines.append('for try in {1..10}; do')
                lines.append(
                    f'  autonomous-shot --auto "{app}" {name}{validate_flag}{retry_flag}{cdp_flag} 2>/dev/null && break'
                )
                lines.append("  sleep 1")
                lines.append("done")
            # A missing figure must stop the build. Never ship a broken image.
            lines.append(
                f'[ -s "figures/{name}.png" ] || {{ echo "capture failed: {name}" >&2; exit 1; }}'
            )
            lines.append("")

        elif action == "execute":
            lines.append(f'echo "[step] execute: {step.get("cmd", "")}"')
            lines.append(step["cmd"])

        elif action == "wait":
            lines.append(f"sleep {step.get('seconds', 2)}")

    if opened_apps:
        lines.append("# Close the apps that were opened.")
        pid_var = {
            "packet-tracer": "PID_PT",
            "mysql-workbench": "PID_MWB",
            "konsole": "PID_KON",
            "code": "PID_VSC",
            "browser": "PID_BR",
        }
        for app in opened_apps:
            lines.append(f'kill ${pid_var[app]} 2>/dev/null || true')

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
        )
    except (TypeError, ValueError) as exc:
        sys.exit(f"Invalid steps: {exc}")

    print(json.dumps(result, ensure_ascii=False))
    if not result.get("success"):
        sys.exit(1)


if __name__ == "__main__":
    main()
