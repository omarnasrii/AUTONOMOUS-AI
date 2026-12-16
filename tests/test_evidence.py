import json

import pytest

from autonomous_ia.evidence import (
    Check,
    EvidenceRecord,
    Verdict,
    gate,
    gate_all,
    read_evidence,
    write_evidence,
)


def _record(**overrides):
    data = {
        "figure": "04-mls1-04",
        "source": "live",
        "consigne": "2.2",
        "verdict": "pass",
        "checks": [Check("text_present", True, "VLAN0010")],
    }
    data.update(overrides)
    return EvidenceRecord(**data)


def test_write_and_read_round_trip(tmp_path):
    path = tmp_path / "evidence.jsonl"
    write_evidence(path, [_record(), _record(figure="04-mls1-05")])
    records = read_evidence(path)
    assert [r.figure for r in records] == ["04-mls1-04", "04-mls1-05"]
    assert records[0].checks[0].kind == "text_present"
    assert records[0].checks[0].passed is True


def test_blank_lines_are_ignored(tmp_path):
    path = tmp_path / "evidence.jsonl"
    path.write_text("\n" + json.dumps(_record().to_dict()) + "\n\n", encoding="utf-8")
    assert len(read_evidence(path)) == 1


def test_broken_line_raises(tmp_path):
    path = tmp_path / "evidence.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        read_evidence(path)


def test_gate_accepts_a_live_pass():
    assert gate(_record()) == []


def test_gate_rejects_a_failed_verdict():
    problems = gate(_record(verdict="fail"))
    assert any("verdict" in problem for problem in problems)


def test_gate_rejects_synthetic_proof():
    problems = gate(_record(source="synthetic"))
    assert any("synthetic" in problem for problem in problems)


def test_gate_rejects_an_unknown_source():
    problems = gate(_record(source="magic"))
    assert any("unknown source" in problem for problem in problems)


def test_gate_all_names_the_figure():
    problems = gate_all([_record(figure="fig-a", verdict="fail")])
    assert problems and problems[0].startswith("fig-a:")


def test_verdict_passed_property():
    assert Verdict("pass").passed is True
    assert Verdict("fail").passed is False
