import json

from autonomous_ia import registry


def test_registry_lists_tools(capsys):
    registry.main(["tools"])
    data = json.loads(capsys.readouterr().out)
    names = {tool["name"] for tool in data}
    assert {"doctor", "task", "status", "validate", "build", "plan"} <= names


def test_registry_help_mentions_the_conductor(capsys):
    registry.main([])
    out = capsys.readouterr().out
    assert "Usage: autonomous <tool>" in out
    assert "doctor" in out


def test_overlay_qml_exists():
    from autonomous_ia import overlay

    assert overlay.qml_path().is_file()
    text = overlay.qml_path().read_text(encoding="utf-8")
    assert "org.kde.layershell" in text
    assert "WindowTransparentForInput" in text
