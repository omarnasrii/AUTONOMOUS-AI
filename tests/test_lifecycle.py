from autonomous_ia import lifecycle


def test_adapter_app_uses_distrobox_for_a_container():
    launcher = lifecycle.adapter_app({
        "container": "pt", "binary": "/opt/pt/packettracer",
        "project_path": "/tmp/tp.pkt", "app_name": "Cisco Packet Tracer",
    })
    argv = launcher.argv()
    assert argv[:4] == ["distrobox-enter", "-n", "pt", "--"]
    assert argv[-1] == "/tmp/tp.pkt"


def test_adapter_app_known_mysql_app():
    launcher = lifecycle.adapter_app({"app_name": "mysql-workbench", "cdp_port": 9222})
    assert launcher.argv() == ["mysql-workbench", "--remote-debugging-port=9222"]


def test_adapter_app_unknown_returns_none(monkeypatch):
    monkeypatch.setattr(lifecycle.shutil, "which", lambda name: None)
    assert lifecycle.adapter_app({"app_name": "unknown-app"}) is None


def test_app_is_open_uses_atspi(monkeypatch):
    monkeypatch.setattr(lifecycle.atspi, "available", lambda: True)
    monkeypatch.setattr(lifecycle.atspi, "find_window", lambda name: object())
    assert lifecycle.app_is_open({"app_name": "App"}) is True


def test_ensure_open_reuses_an_open_app(monkeypatch):
    monkeypatch.setattr(lifecycle, "app_is_open", lambda config: True)
    assert lifecycle.ensure_open({"app_name": "App"}, "figures", log=None) == (None, None)
