import json

from autonomous_ia import vision
from autonomous_ia.evidence import Check, Verdict

IMAGE = b"fake png bytes"


def _pass():
    return Verdict("pass", [Check("not_blank", True)])


def _image(tmp_path):
    path = tmp_path / "shot.png"
    path.write_bytes(IMAGE)
    return path


def test_deterministic_failure_is_never_overridden(tmp_path):
    verdict = Verdict("fail", [Check("not_blank", False)], ["blank"])
    calls = []
    result = vision.review(
        _image(tmp_path), verdict,
        ask=lambda image: calls.append(1) or '{"error": false}',
    )
    assert result.status == "fail"
    assert calls == []


def test_model_can_add_a_failure(tmp_path):
    result = vision.review(
        _image(tmp_path), _pass(),
        ask=lambda image: '{"error": true, "reason": "dialog"}',
        cache_dir=tmp_path / "cache",
    )
    assert result.status == "fail"
    assert result.checks[-1].kind == "vision_error"
    assert "vision" in result.reasons[-1]


def test_model_clean_keeps_the_pass(tmp_path):
    result = vision.review(
        _image(tmp_path), _pass(),
        ask=lambda image: '{"error": false}',
        cache_dir=tmp_path / "cache",
    )
    assert result.status == "pass"
    assert result.checks[-1].kind == "vision_error"


def test_budget_stops_the_calls(tmp_path):
    image = _image(tmp_path)
    budget = vision.Budget(max_calls=1)

    def ask(data):
        return '{"error": false}'

    first = vision.review(image, _pass(), ask=ask, budget=budget, cache_dir=tmp_path / "c1")
    second = vision.review(image, _pass(), ask=ask, budget=budget, cache_dir=tmp_path / "c2")
    assert budget.calls == 1
    assert first.status == "pass"
    assert second.status == "pass"


def test_answer_is_cached_by_image_hash(tmp_path):
    image = _image(tmp_path)
    calls = []

    def ask(data):
        calls.append(1)
        return '{"error": false}'

    vision.review(image, _pass(), ask=ask, cache_dir=tmp_path / "cache")
    vision.review(image, _pass(), ask=ask, cache_dir=tmp_path / "cache")
    assert len(calls) == 1


def test_unparsable_answer_changes_nothing(tmp_path):
    result = vision.review(
        _image(tmp_path), _pass(), ask=lambda image: "I cannot tell.",
        cache_dir=tmp_path / "cache",
    )
    assert result.status == "pass"


def test_missing_provider_is_a_no_op(tmp_path, monkeypatch):
    for key in ("VISION_API_URL", "VISION_API_KEY", "VISION_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert vision.provider() is None
    assert vision.review(_image(tmp_path), _pass()).status == "pass"


def test_flag_is_off_by_default(monkeypatch):
    monkeypatch.delenv("AUTONOMOUS_IA_VISION", raising=False)
    assert vision.enabled() is False
    monkeypatch.setenv("AUTONOMOUS_IA_VISION", "1")
    assert vision.enabled() is True


def test_cache_file_holds_the_parsed_answer(tmp_path):
    image = _image(tmp_path)
    vision.review(
        image, _pass(), ask=lambda data: '{"error": false}',
        cache_dir=tmp_path / "cache",
    )
    files = list((tmp_path / "cache").glob("*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text())["error"] is False


def test_read_text_caches_remote_answer(tmp_path):
    image = _image(tmp_path)
    calls = []

    def ask(data):
        calls.append(1)
        return "  hello world  "

    first = vision.read_text(image, ask=ask, cache_dir=tmp_path / "cache")
    second = vision.read_text(image, ask=ask, cache_dir=tmp_path / "cache")
    assert first == "hello world"
    assert second == "hello world"
    assert len(calls) == 1


def test_read_text_is_off_without_provider(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTONOMOUS_IA_VISION", raising=False)
    image = _image(tmp_path)
    assert vision.read_text(image, cache_dir=tmp_path / "cache") is None


def test_pick_button_returns_only_an_allowed_name(tmp_path):
    image = _image(tmp_path)
    choice = vision.pick_button(
        image, ["OK", "Close"], ask=lambda data: "Close", cache_dir=tmp_path / "c"
    )
    assert choice == "Close"
    none = vision.pick_button(
        image, ["OK", "Close"], ask=lambda data: "Delete", cache_dir=tmp_path / "c2"
    )
    assert none is None


def test_provider_error_keeps_the_verdict(tmp_path):
    def ask(image):
        raise ConnectionError("endpoint down")

    result = vision.review(
        _image(tmp_path), _pass(), ask=ask, cache_dir=tmp_path / "cache"
    )
    assert result.status == "pass"
