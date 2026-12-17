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


def test_adapter_app_sets_accessibility_env_for_a_host_launcher():
    launcher = lifecycle.adapter_app({
        "app_name": "smoke", "launch_argv": ["python3", "app.py"],
    })
    assert launcher.env["NO_AT_BRIDGE"] == "0"
    assert launcher.env["QT_LINUX_ACCESSIBILITY_ALWAYS_ON"] == "1"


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


def test_window_matches_ignores_class_punctuation():
    windows = [{"app": "cisco packet tracer", "title": "TP1"}]
    assert lifecycle.window_matches("PacketTracer", windows)
    assert not lifecycle.window_matches("mysql-workbench", windows)


def test_window_problem_lists_open_windows():
    windows = [{"app": "firefox", "title": "Docs"}]
    problem = lifecycle.window_problem(
        {"window_match": "PacketTracer", "app_name": "x"}, windows
    )
    assert problem and "firefox: Docs" in problem


def test_missing_facts_reports_window_and_launch(monkeypatch):
    monkeypatch.setattr(lifecycle.shutil, "which", lambda name: None)
    missing = lifecycle.missing_facts({"name": "mystery", "app_name": "mystery"})
    assert any("window_match" in fact for fact in missing)
    assert any("launch config" in fact for fact in missing)


def test_preflight_window_titles_finds_a_mismatch(monkeypatch):
    monkeypatch.setattr(lifecycle.atspi, "available", lambda: True)
    monkeypatch.setattr(
        lifecycle.atspi, "list_windows",
        lambda: [{"app": "firefox", "title": "Docs"}],
    )
    monkeypatch.setattr(lifecycle, "app_is_open", lambda config: True)
    problem = lifecycle.preflight_window_titles(
        {"app": {"window_match": "PacketTracer", "app_name": "x"}}
    )
    assert problem and "PacketTracer" in problem
