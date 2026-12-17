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

def test_evidence_gate_rejects_a_synthetic_figure(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence

    _report(tmp_path)
    write_evidence(
        tmp_path / "evidence.jsonl",
        [EvidenceRecord(figure="schema", source="synthetic", verdict="pass")],
    )
    with pytest.raises(SystemExit, match="evidence rejected"):
        build_report.build(str(tmp_path), quiet=True)


def test_evidence_gate_accepts_a_live_figure(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence

    _report(tmp_path)
    write_evidence(
        tmp_path / "evidence.jsonl",
        [EvidenceRecord(figure="schema", source="live", verdict="pass")],
    )
    build_report.build(str(tmp_path), dry_run=True, quiet=True)


def test_lint_strict_blocks_a_forbidden_term(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTONOMOUS_IA_LINT", "strict")
    (tmp_path / "rapport.md").write_text(
        '---\ntitle: "T"\nauthor: "A"\ndate: "2026-12-03"\ngroup: "G"\nmodule: "M"\n---\n\n'
        "Produit avec Playwright.\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="report lint"):
        build_report.build(str(tmp_path), quiet=True)


def test_lint_warn_does_not_block(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTONOMOUS_IA_LINT", "warn")
    _report(tmp_path)
    build_report.build(str(tmp_path), dry_run=True, quiet=True)
    assert "report lint" in capsys.readouterr().err


def test_lint_off_is_silent(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTONOMOUS_IA_LINT", "off")
    _report(tmp_path)
    build_report.build(str(tmp_path), dry_run=True, quiet=True)
    assert capsys.readouterr().err == ""


def test_evidence_gate_reads_figure_sidecars_without_jsonl(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence

    _report(tmp_path)
    figures = tmp_path / "figures"
    figures.mkdir()
    write_evidence(
        figures / "a.evidence.json",
        [EvidenceRecord(figure="a", source="synthetic", verdict="pass")],
    )
    problems = build_report._evidence_problems(tmp_path, figures)
    assert any("synthetic" in problem for problem in problems)


def test_evidence_gate_requires_a_record_for_each_referenced_figure(tmp_path):
    _report(tmp_path)
    (tmp_path / "rapport.md").write_text(
        "# Test\n\n![x](figures/a.png)\n", encoding="utf-8"
    )
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / "a.png").write_bytes(b"png")
    problems = build_report._evidence_problems(tmp_path, figures)
    assert any("no evidence record" in problem for problem in problems)


def test_evidence_gate_accepts_a_covered_figure(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence
    from autonomous_ia.verifier import sha256

    _report(tmp_path)
    (tmp_path / "rapport.md").write_text(
        "# Test\n\n![x](figures/a.png)\n", encoding="utf-8"
    )
    figures = tmp_path / "figures"
    figures.mkdir()
    image = figures / "a.png"
    image.write_bytes(b"png")
    write_evidence(
        tmp_path / "evidence.jsonl",
        [EvidenceRecord(
            figure="a", source="live", verdict="pass", sha256=sha256(image)
        )],
    )
    assert build_report._evidence_problems(tmp_path, figures) == []


def test_evidence_gate_rejects_a_changed_figure(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence

    _report(tmp_path)
    (tmp_path / "rapport.md").write_text(
        "# Test\n\n![x](figures/a.png)\n", encoding="utf-8"
    )
    figures = tmp_path / "figures"
    figures.mkdir()
    image = figures / "a.png"
    image.write_bytes(b"png")
    write_evidence(
        tmp_path / "evidence.jsonl",
        [EvidenceRecord(
            figure="a", source="live", verdict="pass", sha256="wrong"
        )],
    )
    problems = build_report._evidence_problems(tmp_path, figures)
    assert any("hash does not match" in problem for problem in problems)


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
