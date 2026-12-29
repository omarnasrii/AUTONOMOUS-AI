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

def test_dedupe_rewrites_referenced_duplicates(tmp_path):
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"same")
    (figures / "b.png").write_bytes(b"same")
    md = tmp_path / "rapport.md"
    md.write_text("![x](figures/b.png)\n", encoding="utf-8")

    removed = build_report.dedupe(figures, md)
    assert removed == [("b.png", "a.png")]
    assert not (figures / "b.png").exists()
    assert "figures/a.png" in md.read_text(encoding="utf-8")


def test_build_removes_docx_when_pdf_conversion_fails(tmp_path, monkeypatch):
    _report(tmp_path)

    def fake_run(cmd, **kwargs):
        for arg in cmd:
            if str(arg).endswith("rapport.docx"):
                (tmp_path / "rapport.docx").write_bytes(b"docx")

    def failing_convert(src, out):
        raise RuntimeError("no pdf engine")

    monkeypatch.setattr(build_report, "run", fake_run)
    monkeypatch.setattr(build_report, "convert", failing_convert)
    with pytest.raises(RuntimeError, match="no pdf engine"):
        build_report.build(str(tmp_path), quiet=True)
    assert not (tmp_path / "rapport.docx").exists()
    assert not (tmp_path / "rapport.pandoc.md").exists()
