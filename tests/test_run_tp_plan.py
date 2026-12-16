import json
from datetime import date
from pathlib import Path

import pytest

from autonomous_ia import build_report, run_tp, tp
from autonomous_ia.backends.base import Action, BackendError
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.plan import validate_plan
from autonomous_ia.session import Session


class _FixedDate:
    @staticmethod
    def today():
        return date(2026, 12, 1)


def test_build_plan_converts_legacy_steps():
    plan = run_tp.build_plan(
        "TP", "desc",
        [
            {"app": "konsole", "action": "open", "profile": "TP3"},
            {"action": "wait", "seconds": 1},
            {"action": "execute", "cmd": "echo hi"},
            {"app": "konsole", "action": "capture", "name": "term"},
        ],
        validate=True,
    )
    validate_plan(plan)
    assert plan.apps[0]["name"] == "konsole"
    assert plan.apps[0]["profile"] == "TP3"
    consigne = plan.consignes[0]
    assert consigne.evidence == ["term"]
    assert [step.action for step in consigne.steps] == ["open", "wait", "run", "capture"]
    assert consigne.steps[-1].expect[0].kind == "no_error_phrase"


def test_build_plan_keeps_multiple_apps():
    plan = run_tp.build_plan(
        "TP", "desc",
        [
            {"app": "konsole", "action": "open"},
            {"app": "konsole", "action": "capture", "name": "term"},
            {"app": "browser", "action": "open", "url": "https://example.com"},
            {"app": "browser", "action": "capture", "name": "page"},
        ],
    )
    validate_plan(plan)
    assert [app["name"] for app in plan.apps] == ["konsole", "browser"]
    assert plan.consignes[1].steps[0].action == "open"


def test_real_run_uses_the_plan_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {})
    monkeypatch.setattr(run_tp, "date", _FixedDate)
    called = {}

    def fake_run(plan, out_dir="figures", report_dir=None, budget=None,
                 log=print, allow_destructive=None, finish=True):
        called["plan"] = plan
        called["report_dir"] = report_dir
        target = Path(report_dir)
        (target / "figures").mkdir(parents=True, exist_ok=True)
        (target / "figures" / "term.png").write_bytes(b"png")
        return {"success": True, "reason": "",
                "figures": [str(target / "figures" / "term.png")],
                "steps": [], "retries": 0}

    def fake_build(directory, **kwargs):
        out = Path(kwargs["output_dir"])
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{kwargs['name']}.pdf").write_bytes(b"%PDF")
        (out / f"{kwargs['name']}.docx").write_bytes(b"docx")

    monkeypatch.setattr(tp, "run_plan", fake_run)
    monkeypatch.setattr(build_report, "build", fake_build)

    result = run_tp.run_tp(
        "TP Test",
        steps=[{"app": "konsole", "action": "capture", "name": "term"}],
        work_dir=str(tmp_path / "tps"),
        output_dir=str(tmp_path / "output"),
    )
    assert result["success"] is True
    report_dir = Path(result["report_dir"])
    assert (report_dir / "plan.json").is_file()
    assert not (report_dir / "capture.sh").exists()
    assert called["plan"].title == "TP Test"
    assert result["pdf"] and result["pdf"].endswith(".pdf")


def test_dry_run_writes_the_plan_too(tmp_path, monkeypatch):
    monkeypatch.setattr(run_tp, "get_app_config", lambda app: {})
    monkeypatch.setattr(run_tp, "date", _FixedDate)
    result = run_tp.run_tp(
        "TP Test",
        steps=[{"app": "konsole", "action": "capture", "name": "term"}],
        work_dir=str(tmp_path / "tps"),
        output_dir=str(tmp_path / "output"),
        dry_run=True,
    )
    assert result["success"] is True
    plan = json.loads((Path(result["report_dir"]) / "plan.json").read_text(encoding="utf-8"))
    assert plan["consignes"][0]["evidence"] == ["term"]
    assert (Path(result["report_dir"]) / "capture.sh").is_file()


def test_session_runs_a_command(tmp_path):
    session = Session([FakeBackend(["a"])], out_dir=str(tmp_path / "figures"))
    session.run_command(Action("run", value="true"))
    with pytest.raises(BackendError, match="command failed"):
        session.run_command(Action("run", value="false"))


def test_session_switches_app_backends(tmp_path, monkeypatch):
    built = []

    def fake_build(config, out):
        backend = FakeBackend(["x"])
        backend.name = config["name"]
        built.append(config["name"])
        return [backend]

    monkeypatch.setattr(tp, "build_backends", fake_build)
    first = FakeBackend(["a"])
    first.name = "one"
    session = Session(
        [first],
        configs={"one": {"name": "one"}, "two": {"name": "two"}},
        out_dir=str(tmp_path),
    )
    session.app_backends["one"] = session.backends
    session.use_app("two")
    assert session.backends[0].name == "two"
    assert built == ["two"]
    session.use_app("one")
    assert session.backends[0].name == "one"
    session.cleanup()
