from pathlib import Path

import pytest
from PIL import Image

from autonomous_ia import author
from autonomous_ia.errors import ValidationError
from autonomous_ia.evidence import Check, EvidenceRecord
from autonomous_ia.plan import Consigne, Step, TpPlan
from autonomous_ia.report_lint import lint_file


def _plan():
    return TpPlan(
        title="TP Reseau",
        author="Omar Nasri",
        group="INDIA",
        module="Reseaux IPV6",
        date="2026-12-04",
        description="Configurer un reseau d'entreprise.",
        consignes=[
            Consigne(
                id="1",
                title="Configuration des VLAN",
                steps=[Step(action="capture", name="vlans")],
                instruction="Creer les VLAN sur le commutateur.",
                expected="Les VLAN sont presents.",
                evidence=["vlans"],
            )
        ],
    )


def _record(name="vlans", source="live", verdict="pass", value="VLAN0010"):
    return EvidenceRecord(
        figure=name, source=source, verdict=verdict,
        checks=[Check("text_present", True, value)],
    )


def _figure(report_dir, name="vlans"):
    figures = Path(report_dir) / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (320, 200), (220, 220, 220)).save(figures / f"{name}.png")


def test_report_uses_verified_evidence(tmp_path):
    _figure(tmp_path)
    path = author.write_report(_plan(), [_record()], tmp_path)

    text = path.read_text(encoding="utf-8")
    assert 'title: "TP Reseau"' in text
    assert "### Configuration des VLAN" in text
    assert "![Configuration des VLAN](figures/vlans.png)" in text
    assert "| VLAN0010 | présent |" in text
    assert "**Résultat attendu :** Les VLAN sont presents." in text


def test_report_passes_the_lint(tmp_path):
    _figure(tmp_path)
    path = author.write_report(_plan(), [_record()], tmp_path)
    assert lint_file(path) == []


def test_missing_evidence_stops_the_author(tmp_path):
    _figure(tmp_path)
    with pytest.raises(ValidationError, match="no verified figure"):
        author.write_report(_plan(), [], tmp_path)


def test_synthetic_evidence_is_refused(tmp_path):
    _figure(tmp_path)
    with pytest.raises(ValidationError, match="no verified figure"):
        author.write_report(_plan(), [_record(source="synthetic")], tmp_path)


def test_missing_figure_file_is_refused(tmp_path):
    with pytest.raises(ValidationError, match="no verified figure"):
        author.write_report(_plan(), [_record()], tmp_path)


def test_passed_text_values_appear_once(tmp_path):
    _figure(tmp_path)
    record = EvidenceRecord(
        figure="vlans", verdict="pass",
        checks=[
            Check("text_present", True, "VLAN0010"),
            Check("text_present", True, "VLAN0020"),
            Check("not_blank", True),
        ],
    )
    text = author.write_report(_plan(), [record], tmp_path).read_text(encoding="utf-8")
    assert text.count("| VLAN0010 | présent |") == 1
    assert "| VLAN0020 | présent |" in text
    assert "not_blank" not in text
