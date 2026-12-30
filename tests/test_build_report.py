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


def test_recompress_uses_magick_or_skips(tmp_path, monkeypatch):
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"png")

    calls = []
    monkeypatch.setattr(build_report.shutil, "which", lambda name: "/usr/bin/magick" if name == "magick" else None)
    monkeypatch.setattr(build_report, "run", lambda cmd, **kw: calls.append(cmd))
    assert build_report.recompress(figures) == [figures / "a.png"]
    assert calls and calls[0][0] == "/usr/bin/magick"
    assert "mogrify" in calls[0]

    calls.clear()
    monkeypatch.setattr(build_report.shutil, "which", lambda name: "/usr/bin/mogrify" if name == "mogrify" else None)
    build_report.recompress(figures)
    assert calls and "mogrify" not in calls[0][:2]

    calls.clear()
    monkeypatch.setattr(build_report.shutil, "which", lambda name: None)
    assert build_report.recompress(figures) == [figures / "a.png"]
    assert calls == []


def test_dedupe_skips_directories(tmp_path):
    figures = tmp_path / "figures"
    (figures / "sub").mkdir(parents=True)
    (figures / "a.png").write_bytes(b"same")
    assert build_report.dedupe(figures) == []


def test_build_verbose_success_with_logo_duplicates_and_name(tmp_path, monkeypatch, capsys):
    (tmp_path / "rapport.md").write_text(
        '---\ntitle: "T"\n---\n\nText.\n\n{: caption="C" }\n',
        encoding="utf-8",
    )
    capture = tmp_path / "capture.sh"
    capture.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    capture.chmod(0o755)
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"same")
    (figures / "b.png").write_bytes(b"same")
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"png")

    def fake_run(cmd, **kwargs):
        if any(str(arg).endswith("rapport.docx") for arg in cmd):
            (tmp_path / "rapport.docx").write_bytes(b"docx")

    def fake_convert(src, out):
        (tmp_path / "rapport.pdf").write_bytes(b"pdf")

    monkeypatch.setattr(build_report, "logo_path", lambda: logo)
    monkeypatch.setattr(build_report, "run", fake_run)
    monkeypatch.setattr(build_report, "convert", fake_convert)
    monkeypatch.setattr(build_report, "recompress", lambda f: [f / "a.png"])
    out_dir = tmp_path / "out"
    build_report.build(
        str(tmp_path), verbose=True, output_dir=str(out_dir), name="livrable"
    )
    assert (out_dir / "livrable.docx").is_file()
    assert (out_dir / "livrable.pdf").is_file()
    printed = capsys.readouterr().out
    assert "removed b.png" in printed
    assert "built in" in printed


def test_build_capture_not_executable_dry_run(tmp_path, capsys):
    (tmp_path / "rapport.md").write_text("# T\n", encoding="utf-8")
    capture = tmp_path / "capture.sh"
    capture.write_text("#!/bin/sh\n", encoding="utf-8")
    capture.chmod(0o644)
    build_report.build(str(tmp_path), dry_run=True)
    assert "not executable" in capsys.readouterr().out


def test_build_dry_run_with_name_and_pngs(tmp_path, capsys):
    (tmp_path / "rapport.md").write_text("# T\n", encoding="utf-8")
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"png")
    build_report.build(str(tmp_path), dry_run=True, name="x")
    out = capsys.readouterr().out
    assert "would recompress 1 PNG" in out
    assert "x.docx" in out
