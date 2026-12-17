import os
import re
import subprocess
import time
import zlib
from datetime import date
from pathlib import Path

import pytest

from autonomous_ia import build_report, report, run_tp


class _FixedDate:
    """Pin run_tp to one date so the test does not depend on the clock."""

    @staticmethod
    def today():
        return date(2026, 12, 1)


def test_validate_steps_accepts_known_actions():
    steps = [
        {"app": "konsole", "action": "open"},
        {"app": "konsole", "action": "capture", "name": "term"},
        {"action": "execute", "cmd": "echo hi"},
        {"action": "wait", "seconds": 2},
    ]
    assert run_tp.validate_steps(steps) == steps


def test_validate_steps_rejects_unknown_action():
    with pytest.raises(ValueError, match="unknown action"):
        run_tp.validate_steps([{"action": "click", "selector": "x"}])


def test_validate_steps_rejects_unknown_open_app():
    with pytest.raises(ValueError, match="cannot open app"):
        run_tp.validate_steps([{"action": "open", "app": "firefox"}])


def test_validate_steps_rejects_execute_without_cmd():
    with pytest.raises(ValueError, match="execute needs"):
        run_tp.validate_steps([{"action": "execute"}])


def test_validate_steps_rejects_non_list():
    with pytest.raises(TypeError, match="must be a list"):
        run_tp.validate_steps({"action": "wait"})


def test_apply_cheatsheet_defaults_fills_port(monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {"cdp_port": 9222})
    steps = [{"app": "mysql-workbench", "action": "capture", "name": "x"}]
    run_tp.apply_cheatsheet_defaults(steps)
    assert steps[0]["cdp_port"] == 9222


def test_apply_cheatsheet_defaults_keeps_explicit_port(monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {"cdp_port": 9222})
    steps = [{"app": "mysql-workbench", "action": "capture", "cdp_port": 9000, "name": "x"}]
    run_tp.apply_cheatsheet_defaults(steps)
    assert steps[0]["cdp_port"] == 9000


def test_capture_script_fails_when_figure_is_missing():
    script = run_tp.generate_capture_sh(
        [{"app": "konsole", "action": "capture", "name": "term"}], False, 3
    )
    assert "capture failed: term" in script
    assert "exit 1" in script


def test_capture_script_has_no_placeholder_actions():
    script = run_tp.generate_capture_sh(
        [
            {"app": "konsole", "action": "open"},
            {"app": "konsole", "action": "capture", "name": "term"},
        ],
        False,
        3,
    )
    assert "via Playwright" not in script
    assert "not automated without CDP" not in script
    assert "requires app-specific automation" not in script


def test_report_md_has_no_sql_or_click_sections():
    md = run_tp.generate_report_md(
        "TP", "desc", [{"app": "konsole", "action": "capture", "name": "term"}], "2026-12-01"
    )
    assert "figures/term.png" in md
    assert "Cliquer" not in md


def test_dry_run_writes_source_and_returns_script(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {})
    monkeypatch.setattr(run_tp, "date", _FixedDate)
    result = run_tp.run_tp(
        "TP Test",
        steps=[{"app": "konsole", "action": "capture", "name": "term"}],
        work_dir=str(tmp_path / "tps"),
        output_dir=str(tmp_path / "output"),
        dry_run=True,
    )
    assert result["success"] is True
    assert result["dry_run"] is True
    report_dir = tmp_path / "tps" / "tp-test-2026-12-01"
    assert (report_dir / "rapport.md").is_file()
    assert (report_dir / "capture.sh").is_file()
    assert "capture failed: term" in result["capture_script"]


def test_report_md_quotes_the_title():
    md = run_tp.generate_report_md("TP n°3 : Réseaux", "d", [], "2026-12-01")
    assert 'title: "TP n°3 : Réseaux"' in md


def test_report_md_omits_wait_steps():
    md = run_tp.generate_report_md(
        "TP",
        "d",
        [
            {"app": "konsole", "action": "open"},
            {"action": "wait", "seconds": 5},
            {"app": "konsole", "action": "capture", "name": "term"},
        ],
        "2026-12-01",
    )
    assert "Attendre" not in md
    # open is step 1, the capture is step 2 (the wait is dropped).
    assert "### Étape 1 : ouverture" in md
    assert "### Étape 2 : capture" in md


def test_pdf_has_no_producer_metadata(tmp_path):
    pytest.importorskip("weasyprint")
    md = tmp_path / "r.md"
    md.write_text(
        '---\ntitle: "T"\nauthor: \ndate: 2026-12-01\n---\n\n## Objectif\n\nx\n',
        encoding="utf-8",
    )
    out = tmp_path / "r.pdf"
    report.convert(str(md), str(out))

    # The producer name lives in a compressed object stream.
    decompressed = b""
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", out.read_bytes(), re.DOTALL):
        try:
            decompressed += zlib.decompress(match.group(1))
        except zlib.error:
            continue
    assert b"WeasyPrint" not in decompressed


def test_build_report_name_option_controls_output(tmp_path, capsys):
    folder = tmp_path / "report"
    folder.mkdir()
    (folder / "rapport.md").write_text("# Test\n", encoding="utf-8")
    build_report.build(
        str(folder),
        dry_run=True,
        output_dir=str(tmp_path / "output"),
        name="my-tp",
    )
    out = capsys.readouterr().out
    assert "my-tp.docx" in out
    assert "my-tp.pdf" in out


def test_capture_script_forces_a_fresh_figure():
    script = run_tp.generate_capture_sh(
        [{"app": "konsole", "action": "capture", "name": "term"}], False, 3
    )
    assert 'rm -f "figures/term.png"' in script
    assert "--force" in script


def test_capture_script_closes_apps_on_exit():
    script = run_tp.generate_capture_sh(
        [{"app": "konsole", "action": "open"}], False, 3
    )
    assert "trap cleanup EXIT" in script
    assert "PIDS=" in script
    assert "kill -TERM" in script


def test_capture_script_quotes_data_values(tmp_path):
    import shlex

    evil = f"{tmp_path}/a b; $(touch {tmp_path}/pwned).pkt"
    script = run_tp.generate_capture_sh(
        [{"app": "packet-tracer", "action": "open", "file": evil}], False, 3
    )
    assert f"setsid packet-tracer {shlex.quote(evil)}" in script


def test_capture_script_quotes_profile_and_workdir():
    import shlex

    evil = "pro fil'$(id)"
    script = run_tp.generate_capture_sh(
        [{"app": "konsole", "action": "open", "profile": evil, "cd": evil}], False, 3
    )
    assert f"--profile {shlex.quote(evil)}" in script
    assert f"--workdir {shlex.quote(evil)}" in script


def test_rejects_capture_name_with_a_path():
    with pytest.raises(ValueError, match="invalid capture name"):
        run_tp.validate_steps([{"app": "konsole", "action": "capture", "name": "../evil"}])


def test_second_run_does_not_overwrite_the_source(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {})
    monkeypatch.setattr(run_tp, "date", _FixedDate)
    kwargs = {
        "steps": [{"app": "konsole", "action": "capture", "name": "term"}],
        "work_dir": str(tmp_path / "tps"),
        "output_dir": str(tmp_path / "output"),
        "dry_run": True,
    }
    first = run_tp.run_tp("TP Test", **kwargs)
    assert first["success"] is True
    source = Path(first["report_dir"]) / "rapport.md"
    source.write_text(source.read_text(encoding="utf-8") + "\nEDITED\n", encoding="utf-8")

    second = run_tp.run_tp("TP Test", **kwargs)
    assert second["success"] is False
    assert "exists" in second["error"]
    assert "EDITED" in source.read_text(encoding="utf-8")


def test_force_replaces_the_source(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {})
    monkeypatch.setattr(run_tp, "date", _FixedDate)
    kwargs = {
        "steps": [{"app": "konsole", "action": "capture", "name": "term"}],
        "work_dir": str(tmp_path / "tps"),
        "output_dir": str(tmp_path / "output"),
        "dry_run": True,
    }
    first = run_tp.run_tp("TP Test", **kwargs)
    source = Path(first["report_dir"]) / "rapport.md"
    source.write_text(source.read_text(encoding="utf-8") + "\nEDITED\n", encoding="utf-8")

    third = run_tp.run_tp("TP Test", force=True, **kwargs)
    assert third["success"] is True
    assert "EDITED" not in source.read_text(encoding="utf-8")


def test_run_script_times_out_on_a_silent_child(tmp_path):
    script = tmp_path / "hang.sh"
    script.write_text("#!/usr/bin/env bash\nsleep 30\n", encoding="utf-8")
    script.chmod(0o755)
    returncode, log, timed_out = run_tp.run_script(script, tmp_path, timeout_s=0.3)
    assert timed_out is True
    assert returncode != 0
    assert log == []


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_capture_script_closes_the_app_when_a_step_fails(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "marker"
    fake = bin_dir / "konsole"
    fake.write_text(f"#!/usr/bin/env bash\necho $$ > {marker}\nexec sleep 987654\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    script = tmp_path / "capture.sh"
    script.write_text(
        run_tp.generate_capture_sh(
            [{"app": "konsole", "action": "open"}, {"action": "execute", "cmd": "false"}],
            False,
            0,
        ),
        encoding="utf-8",
    )
    script.chmod(0o755)
    proc = subprocess.run(  # nosemgrep - runs the generated test script
        [str(script)], cwd=tmp_path, capture_output=True, text=True, timeout=30, check=False
    )
    assert proc.returncode != 0
    pid = int(marker.read_text(encoding="utf-8").strip())
    for _ in range(40):
        if not _alive(pid):
            break
        time.sleep(0.05)
    assert not _alive(pid)


def test_capture_script_quotes_the_app_name():
    app = 'konsole"; touch /tmp/pwned; echo "'
    script = run_tp.generate_capture_sh(
        [{"action": "capture", "app": app, "name": "fig"}], False, 1
    )
    assert "touch /tmp/pwned" in script  # only as one quoted argument
    assert f'autonomous-shot --auto {run_tp.shlex.quote(app)} fig' in script


def test_validate_steps_rejects_bad_cdp_port():
    with pytest.raises(ValueError, match="cdp_port"):
        run_tp.validate_steps(
            [{"action": "open", "app": "mysql-workbench", "cdp_port": "9222; id"}]
        )


def test_validate_steps_rejects_non_string_execute_cmd():
    with pytest.raises(ValueError, match="cmd"):
        run_tp.validate_steps([{"action": "execute", "cmd": ["echo", "hi"]}])


def test_wait_steps_do_not_shift_capture_names():
    steps = [
        {"app": "konsole", "action": "open"},
        {"action": "wait", "seconds": 1},
        {"app": "konsole", "action": "capture"},
    ]
    md = run_tp.generate_report_md("TP", "d", steps, "2026-12-01")
    script = run_tp.generate_capture_sh(steps, False, 1)
    assert "figures/step2.png" in md
    assert "autonomous-shot --auto konsole step2" in script


def test_execute_echo_does_not_expand_substitutions():
    script = run_tp.generate_capture_sh(
        [{"action": "execute", "cmd": "echo $(touch /tmp/pwned)"}], False, 1
    )
    assert 'echo "[step] execute' not in script
    assert "printf '%s\\n' '[step] execute: echo $(touch /tmp/pwned)'" in script


def test_run_script_kills_a_child_that_ignores_term(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "KILL_GRACE_S", 0.1)
    script = tmp_path / "stubborn.sh"
    script.write_text(
        "#!/usr/bin/env bash\ntrap '' TERM\nwhile true; do sleep 30; done\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    returncode, _, timed_out = run_tp.run_script(script, tmp_path, timeout_s=0.2)
    assert timed_out is True
    assert returncode != 0
