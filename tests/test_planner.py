import io
import json
from typing import ClassVar

import pytest
from PIL import Image

from autonomous_ia import plan, planner, tp
from autonomous_ia.backends.base import (
    Action,
    ActionResult,
    Capability,
    Observation,
    ProbeResult,
)
from autonomous_ia.backends.fake import FakeBackend
from autonomous_ia.controller import Controller
from autonomous_ia.session import Session

GRADIENT = Image.linear_gradient("L").convert("RGB")


class ShotBackend:
    name = "shot"
    capabilities: ClassVar[set[Capability]] = {
        Capability.SCREENSHOT,
        Capability.TEXT,
        Capability.WINDOWS,
        Capability.POINTER,
        Capability.KEYBOARD,
        Capability.GESTURE,
    }

    def __init__(self, screenshot):
        self.screenshot = screenshot
        self.actions = []
        self.state = 0

    def probe(self):
        return ProbeResult(True)

    def observe(self, target=None):
        GRADIENT.save(self.screenshot)
        return Observation(
            app="fake", window="Fake", text=f"ready {self.state}",
            screenshot=self.screenshot,
        )

    def act(self, action):
        self.actions.append(action)
        self.state += 1
        return ActionResult(True, self.observe())

    def close(self):
        pass


def test_parse_line_covers_the_grammar():
    assert planner.parse_line('done "all set"') == ("done", None, "all set")
    kind, action, _ = planner.parse_line("click 10 20")
    assert kind == "action" and (action.kind, action.x, action.y) == ("click", 10, 20)
    kind, action, _ = planner.parse_line('click "Apply"')
    assert action.kind == "click" and action.target == "Apply"
    kind, action, _ = planner.parse_line('type "show vlan"')
    assert action.kind == "type" and action.value == "show vlan"
    kind, action, _ = planner.parse_line("key Return")
    assert action.kind == "key" and action.value == "Return"
    kind, action, _ = planner.parse_line("wait 1000")
    assert action.kind == "wait" and action.timeout_s == 1.0
    kind, action, _ = planner.parse_line('capture "topology"')
    assert action.kind == "capture" and action.value == "topology"
    kind, action, _ = planner.parse_line('open "browser"')
    assert action.kind == "open" and action.target == "browser"
    kind, action, _ = planner.parse_line('run "echo ok"')
    assert action.kind == "run" and action.value == "echo ok"
    kind, action, _ = planner.parse_line('verify "VLAN 10"')
    assert action.kind == "verify" and action.value == "VLAN 10"
    kind, action, _ = planner.parse_line("scroll down 3")
    assert action.kind == "scroll" and action.target == "down" and action.value == "3"
    kind, action, _ = planner.parse_line("scroll up")
    assert action.kind == "scroll" and action.target == "up" and action.value == "1"
    kind, action, _ = planner.parse_line("drag 1 2 3 4")
    assert (action.kind, action.x, action.y, action.x2, action.y2) == (
        "drag", 1, 2, 3, 4
    )


@pytest.mark.parametrize("line", [
    "bogus thing",
    "scroll sideways",
    "scroll down zero",
    "drag 1 2 3",
    "drag a b c d",
    'open',
])
def test_parse_line_rejects_bad_commands(line):
    with pytest.raises(ValueError):
        planner.parse_line(line)


def test_run_goal_replans_and_finishes():
    replies = iter(["bogus", 'focus "PT"', 'verify "b"\ndone "all set"'])
    backend = FakeBackend(["a", "b", "c"])
    session = Session([backend])
    result = planner.run_goal(
        "open a window", session, lambda prompt, image: next(replies),
        max_turns=3, log=lambda message: None,
    )
    assert result.success is True
    assert result.summary == "all set"
    assert result.turns == 3
    assert result.proofs == ["verify:b"]
    assert [action.kind for action in backend.actions] == ["focus"]
    assert len(result.timings) == 3
    assert {"turn", "observe_ms", "model_ms", "actions_ms", "verify_ms"} <= set(
        result.timings[2]
    )


def test_run_goal_rejects_done_without_proof():
    backend = FakeBackend(["a"])
    session = Session([backend])
    result = planner.run_goal(
        "finish", session, lambda prompt, image: 'done "all set"',
        max_turns=1, log=lambda message: None,
    )
    assert result.success is False
    assert result.reason == "no done after 1 turns"
    assert result.proofs == []


def test_run_goal_accepts_done_after_a_check():
    replies = iter(['done "all set"', 'verify "a"\ndone "all set"'])
    backend = FakeBackend(["a", "b"])
    session = Session([backend])
    result = planner.run_goal(
        "finish", session, lambda prompt, image: next(replies),
        max_turns=2, log=lambda message: None,
    )
    assert result.success is True
    assert result.summary == "all set"
    assert result.proofs == ["verify:a"]


def test_run_goal_stops_on_a_destructive_action():
    backend = FakeBackend(["a"])
    session = Session([backend])
    result = planner.run_goal(
        "drop the table",
        session,
        lambda prompt, image: 'type "DROP TABLE users"',
        max_turns=2, log=lambda message: None,
    )
    assert result.success is False
    assert "confirmation" in result.reason
    assert backend.actions == []


def test_run_goal_dry_run_lists_actions_and_safety():
    backend = FakeBackend(["a"])
    session = Session([backend])
    result = planner.run_goal(
        "drop it", session,
        lambda prompt, image: 'type "DROP TABLE users"\nclick 1 2\ndone "sent"',
        max_turns=2, dry_run=True, log=lambda message: None,
    )
    assert result.success is False
    assert result.reason == "dry run: nothing was run"
    assert result.summary == "sent"
    assert backend.actions == []
    assert [item["kind"] for item in result.planned] == ["type", "click"]
    assert result.planned[0]["destructive"] is True
    assert result.planned[1]["destructive"] is False


def test_run_goal_captures_timings_and_saves_a_replayable_plan(tmp_path):
    screenshot = tmp_path / "screen.png"
    backend = ShotBackend(screenshot)
    session = Session([backend])
    replies = iter([
        'focus "Fake"\ntype "show vlan"\nscroll down 2\ndrag 1 2 3 4\ncapture "topology"',
        'verify "ready"\ndone "captured"',
    ])
    result = planner.run_goal(
        "capture the topology", session, lambda prompt, image: next(replies),
        out_dir=str(tmp_path / "figures"), max_turns=3, log=lambda message: None,
    )
    assert result.success is True
    assert result.summary == "captured"
    assert result.proofs == ["capture:topology", "verify:ready"]
    assert result.timings[0]["actions_ms"] > 0
    assert result.timings[1]["verify_ms"] > 0

    plan_path, run_path = planner.save_plan(
        "capture the topology", "browser", result, tmp_path / "saved"
    )
    assert plan_path == tmp_path / "saved" / "plan.json"
    data = json.loads(plan_path.read_text(encoding="utf-8"))
    assert data["apps"] == [{"name": "browser"}]
    assert data["consignes"][0]["evidence"] == ["topology"]
    kinds = [step["action"] for step in data["consignes"][0]["steps"]]
    assert kinds == ["focus", "type", "scroll", "drag", "capture", "verify"]

    parsed = plan.load_plan(plan_path)
    actions = tp.plan_actions(parsed)
    assert [action.kind for action in actions] == [
        "focus", "type", "scroll", "drag", "capture", "verify"
    ]
    drag = actions[3]
    assert (drag.x, drag.y, drag.x2, drag.y2) == (1, 2, 3, 4)
    run_data = json.loads(run_path.read_text(encoding="utf-8"))
    assert run_data["timings"] == result.timings


def test_save_plan_rejects_an_empty_run(tmp_path):
    with pytest.raises(ValueError, match="no actions"):
        planner.save_plan("goal", "browser", planner.PlanResult(success=True), tmp_path)


def test_prepare_image_crops_to_window_and_masks():
    buffer = io.BytesIO()
    Image.new("RGB", (100, 80), "white").save(buffer, "PNG")
    original = buffer.getvalue()
    assert planner.prepare_image(original) == original
    changed = planner.prepare_image(
        original, {"rect": [10, 10, 40, 30]}, window_only=True, masks=[(0, 0, 5, 5)]
    )
    with Image.open(io.BytesIO(changed)) as image:
        assert image.size == (40, 30)
        assert image.getpixel((1, 1)) == (0, 0, 0)
    same_size = planner.prepare_image(
        original, {"rect": [0, 0, 100, 80]}, window_only=True
    )
    with Image.open(io.BytesIO(same_size)) as image:
        assert image.size == (100, 80)
    without_rect = planner.prepare_image(original, None, window_only=True)
    with Image.open(io.BytesIO(without_rect)) as image:
        assert image.size == (100, 80)


def test_controller_verify_reads_the_visible_text():
    backend = FakeBackend(["hello"])
    session = Session([backend])
    passed = Controller(session, log=lambda message: None).run(
        [Action("verify", value="HELLO")]
    )
    assert passed.success is True
    missing = Controller(
        Session([FakeBackend(["hello"])]), log=lambda message: None
    ).run([Action("verify", value="goodbye")])
    assert missing.success is False
    assert "text not found" in missing.reason


def test_controller_expands_scroll_into_page_keys():
    backend = FakeBackend(["a", "b", "c", "d"])
    session = Session([backend])
    result = Controller(session, log=lambda message: None).run(
        [Action("scroll", target="down", value="2")]
    )
    assert result.success is True
    assert [action.kind for action in backend.actions] == ["key", "key"]
    assert [action.value for action in backend.actions] == ["PageDown", "PageDown"]


def test_controller_sends_drag_to_a_gesture_backend():
    backend = FakeBackend(["a", "b"])
    session = Session([backend])
    result = Controller(session, log=lambda message: None).run(
        [Action("drag", x=1, y=2, x2=3, y2=4)]
    )
    assert result.success is True
    assert backend.actions[0].x2 == 3


def test_visible_text_uses_ocr_when_no_text_backend(tmp_path, monkeypatch):
    screenshot = tmp_path / "shot.png"
    screenshot.write_bytes(b"png")

    class Shooter:
        name = "shooter"
        capabilities: ClassVar[set[Capability]] = {Capability.SCREENSHOT}

        def probe(self):
            return ProbeResult(True)

        def observe(self, target=None):
            return Observation(screenshot=screenshot)

        def act(self, action):
            return ActionResult(True, self.observe())

        def close(self):
            pass

    monkeypatch.setattr("autonomous_ia.session.ocr_text", lambda path: "ocr words")
    assert Session([Shooter()]).visible_text() == "ocr words"


def _stub_cli(monkeypatch, session, reply, tmp_path):
    from contextlib import nullcontext

    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(tmp_path / "stop"))
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(
        planner, "provider_from_env",
        lambda prefix="PLANNER": (lambda prompt, image: reply),
    )
    monkeypatch.setattr(planner, "get_app_config", lambda name: {})
    monkeypatch.setattr(planner, "build_backends", lambda config, out: [])
    monkeypatch.setattr(planner, "Session", lambda backends: session)
    monkeypatch.setattr(planner, "desktop_lock", lambda name: nullcontext())
    monkeypatch.setattr(planner, "install_signal_handlers", lambda guard: {})
    monkeypatch.setattr(planner, "restore_signal_handlers", lambda previous: None)


def test_main_dry_run_prints_the_actions(tmp_path, monkeypatch, capsys):
    session = Session([FakeBackend(["a"])])
    _stub_cli(monkeypatch, session, 'verify "a"\ndone "ok"', tmp_path)
    planner.main(["--goal", "check", "--app", "fake", "--dry-run"])
    data = json.loads(capsys.readouterr().out)
    assert data["reason"] == "dry run: nothing was run"
    assert data["planned"][0]["kind"] == "verify"
    assert data["planned"][0]["destructive"] is False


def test_main_saves_a_plan_after_proof(tmp_path, monkeypatch, capsys):
    session = Session([FakeBackend(["a"])])
    _stub_cli(monkeypatch, session, 'verify "a"\ndone "ok"', tmp_path)
    target = tmp_path / "saved"
    planner.main([
        "--goal", "check", "--app", "fake", "--save-plan", str(target),
        "--window-only", "--mask", "0", "0", "5", "5",
    ])
    data = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert data["success"] is True
    assert data["plan"] == str(target / "plan.json")
    assert (target / "plan.json").is_file()
    assert (target / "run.json").is_file()


def test_main_exits_nonzero_on_failure(tmp_path, monkeypatch, capsys):
    session = Session([FakeBackend(["a"])])
    _stub_cli(monkeypatch, session, 'done "no proof"', tmp_path)
    with pytest.raises(SystemExit) as error:
        planner.main(["--goal", "check", "--app", "fake", "--max-turns", "1"])
    assert error.value.code == 1
    data = json.loads(capsys.readouterr().out)
    assert data["success"] is False


def test_provider_from_env_is_none_without_config(monkeypatch):
    for key in ("PLANNER_API_URL", "PLANNER_API_KEY", "PLANNER_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert planner.provider_from_env() is None
