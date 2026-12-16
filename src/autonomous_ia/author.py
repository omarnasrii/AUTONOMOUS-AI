"""Write a French report from a plan and verified evidence.

Only a figure with a passing, live record appears in the report. No result is
invented: a row exists only when a check passed. The text stays neutral, so a
student can defend every line.
"""
from __future__ import annotations

import json
from datetime import date as _date
from pathlib import Path

from .errors import ValidationError
from .evidence import EvidenceRecord, gate
from .plan import TpPlan


def _yaml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _caption(title: str, index: int, total: int) -> str:
    if total == 1:
        return title
    return f"{title} ({index})"


def _verified_values(record: EvidenceRecord) -> list[str]:
    values = []
    for check in record.checks:
        if check.passed and check.kind == "text_present" and check.value:
            values.append(check.value)
    return values


def write_report(plan: TpPlan, records: list[EvidenceRecord],
                 report_dir: str | Path, today: str | None = None) -> Path:
    """Write rapport.md. Raise when a consigne has no verified figure."""
    report_dir = Path(report_dir)
    figures = report_dir / "figures"
    usable = {}
    for record in records:
        if gate(record):
            continue
        if (figures / f"{record.figure}.png").is_file():
            usable[record.figure] = record

    stamp = plan.date or today or _date.today().isoformat()
    lines = [
        "---",
        f"title: {_yaml(plan.title)}",
        f"author: {_yaml(plan.author)}",
        f"date: {_yaml(stamp)}",
        f"group: {_yaml(plan.group)}",
        f"module: {_yaml(plan.module)}",
        "---",
        "",
        "## Objectif",
        "",
        plan.description or f"Réaliser les manipulations du TP « {plan.title} ».",
        "",
        "## Manipulations",
        "",
    ]

    for consigne in plan.consignes:
        missing = [name for name in consigne.evidence if name not in usable]
        if missing:
            raise ValidationError(
                f"consigne {consigne.id}: no verified figure for {', '.join(missing)}"
            )

        lines.append(f"### {consigne.title}")
        lines.append("")
        if consigne.instruction:
            lines.append(consigne.instruction)
            lines.append("")
        if consigne.expected:
            lines.append(f"**Résultat attendu :** {consigne.expected}")
            lines.append("")

        for index, name in enumerate(consigne.evidence, 1):
            caption = _caption(consigne.title, index, len(consigne.evidence))
            lines.append(f"![{caption}](figures/{name}.png)")
            lines.append("")

        values = []
        for name in consigne.evidence:
            values.extend(_verified_values(usable[name]))
        if values:
            lines.extend([
                "| Élément vérifié | Constat |",
                "|---|---|",
            ])
            for value in values:
                lines.append(f"| {value} | présent |")
            lines.extend(["", '{: caption="Éléments vérifiés" }', ""])

    lines.extend([
        "## Conclusion",
        "",
        ("Les manipulations décrites dans ce TP sont terminées. "
         "Les figures ci-dessus montrent le résultat obtenu."),
        "",
    ])

    path = report_dir / "rapport.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
