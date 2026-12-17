"""Run the real GUI task suite N times and report a success rate."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.gui_tasks import TASKS


def run_task(name: str, task, runs: int, work_root: Path) -> dict:
    available, reason = task.available()
    if not available:
        return {
            "name": name, "skipped": True, "reason": reason,
            "runs": runs, "passed": 0, "success_rate": None, "details": [],
        }
    passed = 0
    details = []
    for index in range(runs):
        work = work_root / f"{name}-{index}"
        work.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        try:
            info = task.run(work)
            passed += 1
            details.append({
                "ok": True,
                "seconds": round(time.monotonic() - started, 2),
                "info": info,
            })
        except Exception as exc:  # noqa: BLE001 - a failed task is a result, not a crash
            details.append({
                "ok": False,
                "seconds": round(time.monotonic() - started, 2),
                "error": str(exc),
            })
    return {
        "name": name,
        "skipped": False,
        "runs": runs,
        "passed": passed,
        "success_rate": passed / runs if runs else 0.0,
        "details": details,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=3, help="runs per task (default 3)")
    parser.add_argument(
        "--task", action="append", choices=sorted(TASKS), default=None,
        help="task to run (repeatable; default: all)",
    )
    parser.add_argument("--min-rate", type=float, default=0.8,
                        help="minimum success rate per task (default 0.8)")
    parser.add_argument("--json", default=None, help="write the report to this file")
    parser.add_argument("--work-dir", default=None, help="keep task artifacts here")
    args = parser.parse_args(argv)

    selected = args.task or sorted(TASKS)
    work_root = Path(args.work_dir) if args.work_dir else Path(
        tempfile.mkdtemp(prefix="autonomous-ia-bench-")
    )
    results = []
    for name in selected:
        result = run_task(name, TASKS[name], args.runs, work_root)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "runs": args.runs,
        "min_rate": args.min_rate,
        "work_dir": str(work_root),
        "results": results,
    }
    if args.json:
        Path(args.json).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    failed = [
        item["name"] for item in results
        if not item["skipped"] and (item["success_rate"] or 0) < args.min_rate
    ]
    if failed:
        print(f"benchmark below min success rate: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
