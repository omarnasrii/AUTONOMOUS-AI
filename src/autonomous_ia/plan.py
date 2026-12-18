"""Load and validate a TP plan (plan.json).

A plan lists the consignes, the actions, and the assertions that prove each
capture. The plan is checked before any app starts.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

ACTIONS = (
    "focus", "click", "type", "key", "scroll", "drag", "wait", "run", "open",
    "verify", "capture",
)
ASSERTION_KINDS = (
    "file_valid",
    "min_size",
    "not_blank",
    "window_title",
    "text_present",
    "no_error_phrase",
    "visual_regression",
    "roi_ocr",
)
STRUCTURAL_KINDS = ("file_valid", "min_size", "not_blank")
CONTENT_KINDS = (
    "window_title",
    "text_present",
    "no_error_phrase",
    "visual_regression",
    "roi_ocr",
)
CAPTURE_NAME_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


@dataclass
class Assertion:
    kind: str
    value: str | dict | None = None

    @classmethod
    def from_dict(cls, data: dict) -> Assertion:
        if not isinstance(data, dict):
            raise TypeError(f"assertion must be an object, got {type(data).__name__}")
        return cls(kind=data.get("kind", ""), value=data.get("value"))


@dataclass
class Step:
    action: str
    target: dict | None = None
    value: str | None = None
    cmd: str | None = None
    adapter: str | None = None
    name: str | None = None
    timeout_s: float = 10.0
    expect: list[Assertion] = field(default_factory=list)
    app: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> Step:
        if not isinstance(data, dict):
            raise TypeError(f"step must be an object, got {type(data).__name__}")
        expect = [Assertion.from_dict(item) for item in data.get("expect", [])]
        return cls(
            action=data.get("action", ""),
            target=data.get("target"),
            value=data.get("value"),
            cmd=data.get("cmd"),
            adapter=data.get("adapter"),
            name=data.get("name"),
            timeout_s=float(data.get("timeout_s", 10.0)),
            expect=expect,
            app=data.get("app"),
        )


@dataclass
class Consigne:
    id: str
    title: str
    steps: list[Step] = field(default_factory=list)
    instruction: str = ""
    expected: str = ""
    evidence: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> Consigne:
        if not isinstance(data, dict):
            raise TypeError(f"consigne must be an object, got {type(data).__name__}")
        return cls(
            id=str(data.get("id", "")),
            title=data.get("title", ""),
            steps=[Step.from_dict(item) for item in data.get("steps", [])],
            instruction=data.get("instruction", ""),
            expected=data.get("expected", ""),
            evidence=list(data.get("evidence", [])),
        )


@dataclass
class TpPlan:
    title: str
    consignes: list[Consigne] = field(default_factory=list)
    apps: list[dict] = field(default_factory=list)
    version: int = 1
    module: str = ""
    group: str = ""
    author: str = ""
    date: str = ""
    description: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["tp"] = {
            "title": self.title,
            "description": self.description,
            "module": self.module,
            "group": self.group,
            "author": self.author,
            "date": self.date,
        }
        for key in ("title", "description", "module", "group", "author", "date"):
            data.pop(key, None)
        return data


def validate_plan(plan: TpPlan) -> None:
    """Raise ValueError with the first problem. A plan is small, so fail fast."""
    if plan.version != 1:
        raise ValueError(f"plan: unsupported version {plan.version!r}, expected 1")
    if not plan.title.strip():
        raise ValueError("plan: title is required")
    if not plan.consignes:
        raise ValueError("plan: at least one consigne is required")

    seen_ids = set()
    for consigne in plan.consignes:
        where = f"consigne {consigne.id or '?'}"
        if not consigne.id.strip():
            raise ValueError(f"{where}: an id is required")
        if consigne.id in seen_ids:
            raise ValueError(f"{where}: duplicate id")
        seen_ids.add(consigne.id)
        if not consigne.title.strip():
            raise ValueError(f"{where}: a title is required")
        if not consigne.steps:
            raise ValueError(f"{where}: at least one step is required")
        has_verify = any(step.action == "verify" for step in consigne.steps)
        if not consigne.evidence and not has_verify:
            raise ValueError(f"{where}: at least one evidence figure is required")

        capture_names = set()
        for step in consigne.steps:
            if step.action not in ACTIONS:
                raise ValueError(
                    f"{where}: unknown action {step.action!r}. "
                    f"Use one of: {', '.join(ACTIONS)}"
                )
            if step.action == "run" and not (step.cmd or "").strip():
                raise ValueError(f"{where}: run needs a cmd")
            if step.action == "open" and not (step.app or "").strip():
                raise ValueError(f"{where}: open needs an app")
            if step.action == "focus" and not str((step.target or {}).get("window") or "").strip():
                raise ValueError(f"{where}: focus needs target.window")
            if step.action == "click":
                target = step.target or {}
                has_selector = bool(str(target.get("selector") or "").strip())
                has_point = target.get("x") is not None and target.get("y") is not None
                if not (has_selector or has_point):
                    raise ValueError(f"{where}: click needs target.selector or target.x and target.y")
            if step.action in ("type", "key", "verify") and not (step.value or "").strip():
                raise ValueError(f"{where}: {step.action} needs a value")
            if step.action == "scroll":
                direction = str((step.target or {}).get("direction") or "").casefold()
                if direction not in ("up", "down"):
                    raise ValueError(f"{where}: scroll needs target.direction up or down")
                count = step.value or "1"
                if not str(count).isdigit() or int(count) < 1:
                    raise ValueError(f"{where}: scroll needs a positive count")
            if step.action == "drag":
                target = step.target or {}
                coords = [target.get(key) for key in ("x", "y", "x2", "y2")]
                if not all(isinstance(value, (int, float)) for value in coords):
                    raise ValueError(
                        f"{where}: drag needs target.x, target.y, target.x2, and target.y2"
                    )
            if step.action != "capture":
                continue
            name = step.name or ""
            if not name or set(name) - CAPTURE_NAME_CHARS:
                raise ValueError(
                    f"{where}: capture needs a simple name, got {name!r}"
                )
            if name in capture_names:
                raise ValueError(f"{where}: duplicate capture name {name!r}")
            if not step.expect:
                raise ValueError(f"{where}: capture {name!r} needs at least one expect")
            capture_names.add(name)
            for assertion in step.expect:
                if assertion.kind not in ASSERTION_KINDS:
                    raise ValueError(
                        f"{where}: unknown assertion {assertion.kind!r}. "
                        f"Use one of: {', '.join(ASSERTION_KINDS)}"
                    )
                if assertion.kind in ("text_present", "window_title") and not assertion.value:
                    raise ValueError(
                        f"{where}: assertion {assertion.kind!r} needs a value"
                    )
                if assertion.kind == "roi_ocr":
                    roi = assertion.value.get("roi") if isinstance(assertion.value, dict) else None
                    if not (
                        isinstance(roi, list)
                        and len(roi) == 4
                        and all(isinstance(item, (int, float)) for item in roi)
                    ):
                        raise ValueError(
                            f"{where}: assertion 'roi_ocr' needs value.roi with four numbers"
                        )

        for figure in consigne.evidence:
            if figure not in capture_names:
                raise ValueError(
                    f"{where}: evidence {figure!r} has no capture step in this consigne"
                )


def plan_hints(plan: TpPlan) -> list[str]:
    """Return non-fatal suggestions that make a plan stronger to run."""
    hints: list[str] = []
    if not plan.apps:
        hints.append("plan: add an 'apps' entry for each app the plan drives")
    for consigne in plan.consignes:
        where = f"consigne {consigne.id or '?'}"
        has_error_check = False
        for step in consigne.steps:
            if step.action != "capture":
                continue
            name = step.name or "?"
            kinds = {assertion.kind for assertion in step.expect}
            if not (kinds & set(CONTENT_KINDS)):
                hints.append(
                    f"{where}: capture {name!r} has only structural checks; "
                    "add text_present, window_title, or no_error_phrase"
                )
            if "no_error_phrase" in kinds:
                has_error_check = True
        if not has_error_check:
            hints.append(f"{where}: add no_error_phrase to at least one capture")
    return hints


def parse_plan(data: dict) -> TpPlan:
    """Build and validate a TpPlan from a JSON object."""
    if not isinstance(data, dict):
        raise TypeError("plan: the root must be an object")
    tp = data.get("tp") or {}
    plan = TpPlan(
        title=tp.get("title", ""),
        version=data.get("version", 1),
        module=tp.get("module", ""),
        group=tp.get("group", ""),
        author=tp.get("author", ""),
        date=tp.get("date", ""),
        description=tp.get("description", ""),
        consignes=[Consigne.from_dict(item) for item in data.get("consignes", [])],
        apps=list(data.get("apps", [])),
    )
    validate_plan(plan)
    return plan


def load_plan(path: str | Path) -> TpPlan:
    """Read, parse, and validate a plan.json. Raise ValueError on a bad plan."""
    return parse_plan(json.loads(Path(path).read_text(encoding="utf-8")))


def dump_plan(plan: TpPlan) -> str:
    """Serialize a plan to JSON text."""
    return json.dumps(plan.to_dict(), ensure_ascii=False, indent=2)
