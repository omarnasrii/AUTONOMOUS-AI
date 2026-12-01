import pytest

from autonomous_ia import new_report


def test_slugify():
    assert new_report.slugify("TP Réseau 1") == "tp-reseau-1"
    assert new_report.slugify("Test") == "test"
    assert new_report.slugify("!!!") == ""


def test_main_creates_report_and_capture(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(new_report, "_open_editor", lambda *paths: None)
    new_report.main(["TP 1"])

    md = list(tmp_path.glob("tp-1-*.md"))
    assert len(md) == 1
    text = md[0].read_text(encoding="utf-8")
    # Title is now JSON-escaped (quoted)
    assert "title: \"TP 1\"" in text

    capture = list(tmp_path.glob("tp-1-*-capture.sh"))
    assert len(capture) == 1
    assert capture[0].stat().st_mode & 0o111


def test_main_refuses_existing_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(new_report, "_open_editor", lambda *paths: None)
    new_report.main(["TP 1"])
    with pytest.raises(SystemExit):
        new_report.main(["TP 1"])


def test_main_defaults_title(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(new_report, "_open_editor", lambda *paths: None)
    new_report.main([])
    md = list(tmp_path.glob("nouveau-tp-*.md"))
    assert len(md) == 1
