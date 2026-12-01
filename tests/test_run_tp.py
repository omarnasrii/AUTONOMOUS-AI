import re
import zlib

import pytest

from autonomous_ia import build_report, report, run_tp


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
