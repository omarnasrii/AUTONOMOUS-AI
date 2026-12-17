"""PDF and DOCX must contain the same headings, captions, and text."""
import re
import shutil
import subprocess
import zipfile

import pytest
from PIL import Image

from autonomous_ia import build_report

REPORT = """---
title: "TP Reseau"
author: "Omar Nasri"
date: "2026-12-03"
group: "INDIA"
module: "Reseaux IPV6"
---

## Objectif

Configurer les VLAN et les trunks.

## Manipulations

### Etape 1 : configuration

![Schema du reseau](figures/schema.png)

| Test | Attendu | Obtenu | Statut |
|---|---|---|---|
| VLAN 10 | Present | Present | Conforme |

{: caption="Resultats des tests" }

## Conclusion

Le reseau fonctionne.
"""


def _docx_text(path):
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))


def _pdf_text(path):
    proc = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, check=False)
    return re.sub(r"\s+", " ", proc.stdout)


def _strip_numbering(text):
    text = re.sub(r"Figure\s+\d+\s*[—-]\s*", "", text)
    return re.sub(r"Table\s+\d+\s*[—-]\s*", "", text)


def _report_folder(tmp_path):
    from autonomous_ia.evidence import EvidenceRecord, write_evidence
    from autonomous_ia.verifier import sha256

    folder = tmp_path / "report"
    (folder / "figures").mkdir(parents=True)
    figure = folder / "figures" / "schema.png"
    Image.new("RGB", (320, 200), (200, 200, 200)).save(figure)
    (folder / "rapport.md").write_text(REPORT, encoding="utf-8")
    write_evidence(
        folder / "evidence.jsonl",
        [EvidenceRecord(
            figure="schema", source="live", verdict="pass", sha256=sha256(figure)
        )],
    )
    return folder


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext is not installed")
def test_pdf_and_docx_agree_on_text(tmp_path, monkeypatch):
    pytest.importorskip("weasyprint")
    monkeypatch.setenv("AUTONOMOUS_IA_LINT", "off")

    folder = _report_folder(tmp_path)
    build_report.build(str(folder), output_dir=str(tmp_path / "output"), name="tp", quiet=True)
    docx = tmp_path / "output" / "tp.docx"
    pdf = tmp_path / "output" / "tp.pdf"
    assert docx.is_file() and pdf.is_file()

    docx_text = _strip_numbering(_docx_text(docx))
    pdf_text = _strip_numbering(_pdf_text(pdf))

    for heading in ("Objectif", "Manipulations", "Conclusion"):
        assert heading in docx_text
        assert heading in pdf_text

    for caption in ("Schema du reseau", "Resultats des tests"):
        assert caption in docx_text
        assert caption in pdf_text


def test_no_temp_markdown_left_behind(tmp_path, monkeypatch):
    pytest.importorskip("weasyprint")
    monkeypatch.setenv("AUTONOMOUS_IA_LINT", "off")

    folder = _report_folder(tmp_path)
    build_report.build(str(folder), output_dir=str(tmp_path / "output"), name="tp", quiet=True)
    assert not (folder / "rapport.pandoc.md").exists()
    assert not (folder / "rapport.docx").exists()
    assert not (folder / "rapport.pdf").exists()
