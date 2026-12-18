import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks import gui_tasks
from benchmarks.run import main as benchmark_main
from benchmarks.run import run_task


def _task_available(name: str) -> tuple[bool, str]:
    task = gui_tasks.TASKS[name]
    return task.available()


def test_chromium_task_is_registered():
    assert gui_tasks.chromium_path() is not None or "chromium" in gui_tasks.TASKS


@pytest.mark.parametrize("name", ["chromium_cdp", "gtk_atspi"])
def test_real_gui_task_succeeds(name, tmp_path):
    available, reason = _task_available(name)
    if not available:
        pytest.skip(reason)
    result = run_task(name, gui_tasks.TASKS[name], 1, tmp_path)
    assert result["skipped"] is False
    assert result["success_rate"] == 1.0, result["details"]


def test_cdp_page_ready_checks_the_target_list(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.data).encode()

    monkeypatch.setattr(
        gui_tasks, "urlopen",
        lambda url, timeout=1: Response([{"type": "background"}]),
    )
    assert gui_tasks._cdp_page_ready(9222) is False
    monkeypatch.setattr(
        gui_tasks, "urlopen",
        lambda url, timeout=1: Response([{"type": "page"}]),
    )
    assert gui_tasks._cdp_page_ready(9222) is True
    assert gui_tasks._cdp_page_ready(0) is False


def test_mysql_task_is_skipped_without_opt_in(monkeypatch):
    monkeypatch.delenv("AUTONOMOUS_IA_BENCH_REAL", raising=False)
    available, reason = gui_tasks.mysql_available()
    if gui_tasks.shutil.which("mysql-workbench") is None:
        assert available is False
    else:
        assert available is False
        assert "AUTONOMOUS_IA_BENCH_REAL" in reason


def test_benchmark_runner_reports_a_success_rate(tmp_path):
    class Task:
        def __init__(self, fail=False):
            self.fail = fail

        def available(self):
            return True, ""

        def run(self, work):
            if self.fail:
                raise RuntimeError("task failed")
            return {"ok": True}

    assert run_task("good", Task(), 2, tmp_path)["success_rate"] == 1.0
    bad = run_task("bad", Task(fail=True), 2, tmp_path)
    assert bad["success_rate"] == 0.0
    assert "task failed" in bad["details"][0]["error"]


def test_benchmark_runner_marks_missing_tasks_as_skipped(tmp_path):
    class Missing:
        def available(self):
            return False, "not installed"

        def run(self, work):
            raise AssertionError("must not run")

    result = run_task("missing", Missing(), 2, tmp_path)
    assert result["skipped"] is True
    assert result["reason"] == "not installed"
    assert result["success_rate"] is None


def test_benchmark_cli_writes_a_report(tmp_path, monkeypatch):
    class Task:
        def available(self):
            return True, ""

        def run(self, work):
            return {"ok": True}

    monkeypatch.setitem(gui_tasks.TASKS, "fake_task", Task())
    monkeypatch.setattr("benchmarks.run.TASKS", gui_tasks.TASKS)
    report = tmp_path / "report.json"
    code = benchmark_main([
        "--task", "fake_task", "--runs", "2", "--min-rate", "1.0",
        "--json", str(report), "--work-dir", str(tmp_path / "work"),
    ])
    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["results"][0]["success_rate"] == 1.0


def test_benchmark_cli_fails_below_the_rate(tmp_path, monkeypatch, capsys):
    class BadTask:
        def available(self):
            return True, ""

        def run(self, work):
            raise RuntimeError("broken task")

    monkeypatch.setitem(gui_tasks.TASKS, "bad_task", BadTask())
    monkeypatch.setattr("benchmarks.run.TASKS", gui_tasks.TASKS)
    code = benchmark_main([
        "--task", "bad_task", "--runs", "1", "--min-rate", "0.5",
        "--work-dir", str(tmp_path / "work"),
    ])
    assert code == 1
    assert "below min success rate" in capsys.readouterr().err
