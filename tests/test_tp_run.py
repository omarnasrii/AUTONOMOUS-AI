import json
from typing import ClassVar

from PIL import Image

from autonomous_ia import tp
from autonomous_ia.backends.base import (
    ActionResult,
    Capability,
    Observation,
    ProbeResult,
)
from autonomous_ia.controller import Budget
from autonomous_ia.plan import parse_plan


class ShotBackend:
    name = "fake-shot"
    capabilities: ClassVar[set[Capability]] = {
        Capability.SCREENSHOT, Capability.TEXT
    }

    def __init__(self, work_dir, text):
        self.work_dir = work_dir
        self.text = text

    def probe(self):
        return ProbeResult(True)

    def observe(self, target=None):
        from PIL import ImageDraw

        path = self.work_dir / "working.png"
        image = Image.new("RGB", (320, 200), (240, 240, 240))
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 320, 40), fill=(40, 60, 90))
        draw.rectangle((20, 80, 250, 160), outline=(20, 20, 20), width=3)
        draw.line((20, 180, 300, 180), fill=(100, 20, 20), width=4)
        image.save(path)
        return Observation(
            app="fake", window="Fake Window", screenshot=path, text=self.text
        )

    def act(self, action):
        return ActionResult(True, self.observe())

    def close(self):
        pass


def _plan():
    return parse_plan({
        "version": 1,
        "tp": {
            "title": "TP Run", "description": "Test run.",
            "module": "M", "group": "G", "author": "A", "date": "2026-12-17",
        },
        "apps": [{"name": "fake"}],
        "consignes": [{
            "id": "1",
            "title": "Verifier",
            "steps": [{
                "action": "capture", "name": "fig", "app": "fake",
                "expect": [{"kind": "text_present", "value": "RESULT OK"}],
            }],
            "evidence": ["fig"],
        }],
    })


def test_run_plan_captures_evidence_authors_and_writes_manifest(tmp_path, monkeypatch):
    report = tmp_path / "report"
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(tp, "get_app_config", lambda name: {"name": name, "app_name": name})
    monkeypatch.setattr(
        tp, "build_backends",
        lambda config, out: [ShotBackend(work, "RESULT OK")],
    )
    result = tp.run_plan(
        _plan(),
        out_dir=str(report / "figures"),
        report_dir=str(report),
        log=lambda message: None,
        budget=Budget(max_seconds=30),
    )
    assert result["success"] is True
    assert (report / "figures" / "fig.png").is_file()
    assert (report / "figures" / "fig.evidence.json").is_file()
    assert (report / "evidence.jsonl").is_file()
    assert (report / "rapport.md").is_file()
    manifest = json.loads((report / "run.json").read_text(encoding="utf-8"))
    assert manifest["figures"][0]["figure"] == "fig"
    assert manifest["figures"][0]["verdict"] == "pass"
    assert "RESULT OK" in (report / "rapport.md").read_text(encoding="utf-8")


def test_run_plan_reports_a_failed_capture(tmp_path, monkeypatch):
    report = tmp_path / "report"
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(tp, "get_app_config", lambda name: {"name": name, "app_name": name})
    monkeypatch.setattr(
        tp, "build_backends",
        lambda config, out: [ShotBackend(work, "wrong text")],
    )
    result = tp.run_plan(
        _plan(),
        out_dir=str(report / "figures"),
        report_dir=str(report),
        log=lambda message: None,
        budget=Budget(max_seconds=30, max_retries_per_action=0),
    )
    assert result["success"] is False
    assert "capture failed" in result["reason"]
    assert (report / "run.json").is_file()
