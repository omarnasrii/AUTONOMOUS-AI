import pytest

from autonomous_ia import build_report


def _report(tmp_path, capture=False):
    (tmp_path / "rapport.md").write_text("# Test\n", encoding="utf-8")
    if capture:
        script = tmp_path / "capture.sh"
        script.write_text("#!/usr/bin/env bash\necho captured\n", encoding="utf-8")
        script.chmod(0o755)
    return tmp_path


def test_dry_run_runs_nothing(tmp_path, capsys):
    _report(tmp_path)
    build_report.build(str(tmp_path), dry_run=True)
    out = capsys.readouterr().out
    assert "would run pandoc" in out
    assert not (tmp_path / "rapport.pdf").exists()
    assert not (tmp_path / "figures").exists()


def test_dry_run_lists_capture_script(tmp_path, capsys):
    _report(tmp_path, capture=True)
    build_report.build(str(tmp_path), dry_run=True)
    assert "capture.sh" in capsys.readouterr().out


def test_missing_source_exits(tmp_path):
    with pytest.raises(SystemExit):
        build_report.build(str(tmp_path))


def test_dedupe_removes_exact_duplicates(tmp_path):
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"same")
    (figures / "b.png").write_bytes(b"same")
    (figures / "c.png").write_bytes(b"other")

    removed = build_report.dedupe(figures)
    assert [name for name, _ in removed] == ["b.png"]
    assert not (figures / "b.png").exists()
    assert (figures / "a.png").exists()
    assert (figures / "c.png").exists()


def test_quiet_suppresses_progress(tmp_path, capsys):
    _report(tmp_path)
    build_report.build(str(tmp_path), dry_run=True, quiet=True)
    assert capsys.readouterr().out == ""


def test_main_parses_flags(tmp_path, capsys):
    _report(tmp_path)
    build_report.main([str(tmp_path), "--dry-run", "--verbose"])
    out = capsys.readouterr().out
    assert "would scan" in out