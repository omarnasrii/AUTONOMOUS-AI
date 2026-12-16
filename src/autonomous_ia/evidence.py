"""Evidence records for captured figures.

One record per figure. Only a live figure that passed validation can prove a
result in a report. A synthetic figure exists only for tests.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SOURCES = ("live", "diagram", "synthetic")
STATUSES = ("pass", "fail", "skip")


@dataclass
class Check:
    kind: str
    passed: bool
    value: str | None = None
    reason: str | None = None


@dataclass
class Verdict:
    status: str
    checks: list[Check] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == "pass"


@dataclass
class EvidenceRecord:
    figure: str
    source: str = "live"
    consigne: str | None = None
    app: str | None = None
    window: str | None = None
    captured_at: str | None = None
    sha256: str | None = None
    width: int | None = None
    height: int | None = None
    checks: list[Check] = field(default_factory=list)
    verdict: str = "fail"
    reasons: list[str] = field(default_factory=list)
    # New fields for enhanced tracking
    error_category: str | None = None
    fixes_applied: list[str] = field(default_factory=list)
    retry_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> EvidenceRecord:
        checks = [
            Check(
                kind=item.get("kind", ""),
                passed=bool(item.get("passed")),
                value=item.get("value"),
                reason=item.get("reason"),
            )
            for item in data.get("checks", [])
        ]
        return cls(
            figure=data.get("figure", ""),
            source=data.get("source", "live"),
            consigne=data.get("consigne"),
            app=data.get("app"),
            window=data.get("window"),
            captured_at=data.get("captured_at"),
            sha256=data.get("sha256"),
            width=data.get("width"),
            height=data.get("height"),
            checks=checks,
            verdict=data.get("verdict", "fail"),
            reasons=list(data.get("reasons", [])),
            error_category=data.get("error_category"),
            fixes_applied=list(data.get("fixes_applied", [])),
            retry_count=int(data.get("retry_count", 0)),
        )


def write_evidence(path: str | Path, records: list[EvidenceRecord]) -> Path:
    """Write one JSON object per line."""
    path = Path(path)
    lines = [json.dumps(record.to_dict(), ensure_ascii=False) for record in records]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def read_evidence(path: str | Path) -> list[EvidenceRecord]:
    """Read a JSONL file. A broken line is an error, not a silent skip."""
    records = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            records.append(EvidenceRecord.from_dict(json.loads(line)))
        except (json.JSONDecodeError, AttributeError) as exc:
            raise ValueError(f"{path}: line {number} is not valid evidence: {exc}") from exc
    return records


def gate(record: EvidenceRecord) -> list[str]:
    """Return the reasons why a record cannot prove a result. Empty means usable."""
    problems = []
    if record.source not in SOURCES:
        problems.append(f"unknown source {record.source!r}")
    if record.source == "synthetic":
        problems.append("a synthetic figure cannot prove a result")
    if record.verdict != "pass":
        problems.append(f"verdict is {record.verdict!r}")
    problems.extend(record.reasons)
    return problems


def gate_all(records: list[EvidenceRecord]) -> list[str]:
    """Check every record. Return a flat list of problems."""
    problems = []
    for record in records:
        for problem in gate(record):
            problems.append(f"{record.figure}: {problem}")
    return problems
