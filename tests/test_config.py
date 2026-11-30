from autonomous_ia import config
from autonomous_ia.config import Config


def test_config_path_uses_xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config.config_path() == tmp_path / "autonomous-ia" / "config.yaml"


def test_defaults_when_file_absent(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg = Config.load()
    assert cfg.figures_dir == "figures"
    assert cfg.editor == "code"


def _write(tmp_path, monkeypatch, text):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_load_from_file(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, "figures_dir: images\neditor: kate\n")
    cfg = Config.load()
    assert cfg.figures_dir == "images"
    assert cfg.editor == "kate"


def test_empty_file_uses_defaults(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, "")
    assert Config.load().figures_dir == "figures"


def test_unknown_keys_are_ignored(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, "figures_dir: images\nnonsense: 1\n")
    assert Config.load().figures_dir == "images"
