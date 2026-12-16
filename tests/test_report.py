import sys

from autonomous_ia import report

MD = """---
title: Test
author: Me
date: 2026-01-01
---

## Section

Text.

![Fig](fig.png)

| A | B |
|---|---|
| 1 | 2 |

{: caption="Table" }
"""


def _write_source(tmp_path):
    from PIL import Image

    Image.new("RGB", (4, 4), "white").save(tmp_path / "fig.png")
    src = tmp_path / "test.md"
    src.write_text(MD, encoding="utf-8")
    return src


def test_build_html_structures(tmp_path):
    html = report.build_html(str(_write_source(tmp_path)))
    assert "<h1 class='doctitle'>Test</h1>" in html
    assert "<p class='docmeta'>Me — 2026-01-01</p>" in html
    if report.logo_path().is_file():
        assert "class='doc-logo'" in html
        assert "Logo ENSAM" in html
    else:
        assert "class='doc-logo'" not in html
    assert "<figure>" in html
    assert "<figcaption>Fig</figcaption>" in html
    assert "<caption>Table</caption>" in html


def test_build_html_works_without_the_local_logo(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "logo_path", lambda: tmp_path / "missing.png")
    html = report.build_html(str(_write_source(tmp_path)))
    assert "class='doc-logo'" not in html
    assert "<h1 class='doctitle'>Test</h1>" in html


def test_md2pdf_writes_pdf(tmp_path):
    src = _write_source(tmp_path)
    out = tmp_path / "test.pdf"
    report.main([str(src), str(out)])
    assert out.exists()
    assert out.stat().st_size > 1000


def test_main_defaults_output_next_to_input(tmp_path):
    src = _write_source(tmp_path)
    report.main([str(src)])
    assert (tmp_path / "test.pdf").exists()


def test_main_missing_file_exits(tmp_path, capsys):
    try:
        report.main([str(tmp_path / "absent.md")])
    except SystemExit as exc:
        assert "no such file" in str(exc)
    else:
        raise AssertionError("expected SystemExit")


def test_module_runs_as_script(tmp_path):
    src = _write_source(tmp_path)
    out = tmp_path / "cli.pdf"
    argv = sys.argv
    sys.argv = ["md2pdf", str(src), str(out)]
    try:
        report.main()
    finally:
        sys.argv = argv
    assert out.exists()


def test_convert_typst_calls_pandoc(tmp_path, monkeypatch):
    src = _write_source(tmp_path)
    out = tmp_path / "t.pdf"
    calls = []
    monkeypatch.setattr(report.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(report, "run", lambda cmd, **kw: calls.append(cmd))
    assert report.convert(str(src), str(out), engine="typst") == "typst"
    assert calls[0][0] == "pandoc"
    assert "--pdf-engine=typst" in calls[0]


def test_convert_typst_needs_the_binary(tmp_path, monkeypatch):
    src = _write_source(tmp_path)
    monkeypatch.setattr(report.shutil, "which", lambda name: None)
    try:
        report.convert(str(src), str(tmp_path / "t.pdf"), engine="typst")
    except SystemExit as exc:
        assert "typst" in str(exc)
    else:
        raise AssertionError("expected SystemExit")
