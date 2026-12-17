import json

import pytest

from autonomous_ia import providers


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self.data).encode("utf-8")


def test_config_from_env_requires_all_three(monkeypatch):
    for key in ("VISION_API_URL", "VISION_API_KEY", "VISION_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert providers.config_from_env("VISION") is None
    monkeypatch.setenv("VISION_API_URL", "http://x/v1/")
    monkeypatch.setenv("VISION_API_KEY", "secret-key-123")
    monkeypatch.setenv("VISION_MODEL", "m")
    assert providers.config_from_env("VISION") == providers.Config(
        "http://x/v1", "secret-key-123", "m"
    )


def test_chat_sends_prompt_and_image(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["headers"] = {k.lower(): v for k, v in request.header_items()}
        seen["body"] = json.loads(request.data)
        return FakeResponse({"choices": [{"message": {"content": "hi"}}]})

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    config = providers.Config("http://x/v1", "k", "m")
    answer = providers.chat(config, "look", b"png")
    assert answer == "hi"
    assert seen["url"] == "http://x/v1/chat/completions"
    assert seen["headers"]["authorization"] == "Bearer k"
    content = seen["body"]["messages"][0]["content"]
    assert content[0]["text"] == "look"
    assert content[1]["type"] == "image_url"


def test_chat_sends_a_plain_string_without_an_image(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["body"] = json.loads(request.data)
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    providers.chat(providers.Config("http://x/v1", "k", "m"), "hello")
    assert seen["body"]["messages"][0]["content"] == "hello"


@pytest.mark.parametrize("url", ["file:///etc/passwd", "x/v1", "ftp://host/v1"])
def test_chat_rejects_a_non_http_url(monkeypatch, url):
    def no_call(*args, **kwargs):
        raise AssertionError("urlopen must not run for a rejected URL")

    monkeypatch.setattr(providers.urllib.request, "urlopen", no_call)
    with pytest.raises(RuntimeError, match="http:// or https://"):
        providers.chat(providers.Config(url, "k", "m"), "hi")


def test_chat_redacts_the_key_from_an_error(monkeypatch):
    monkeypatch.setenv("VISION_API_KEY", "super-secret-key-xyz")

    def boom(request, timeout):
        raise RuntimeError("failed with super-secret-key-xyz")

    monkeypatch.setattr(providers.urllib.request, "urlopen", boom)
    config = providers.Config("http://x/v1", "super-secret-key-xyz", "m")
    with pytest.raises(RuntimeError) as caught:
        providers.chat(config, "hi")
    assert "super-secret-key-xyz" not in str(caught.value)
    assert "[redacted]" in str(caught.value)
