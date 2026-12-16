import os
import time

import pytest

from autonomous_ia import launcher
from autonomous_ia.errors import ToolError
from autonomous_ia.launcher import DistroboxLauncher, HostLauncher


def _fake_tools(tmp_path, container="pt"):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "distrobox").write_text(
        "#!/usr/bin/env bash\n"
        "echo 'ID | NAME | STATUS | IMAGE'\n"
        f"echo 'abc | {container} | Up | localhost/pt:latest'\n",
        encoding="utf-8",
    )
    (bin_dir / "distrobox-enter").write_text(
        "#!/usr/bin/env bash\necho \"$@\" >> \"${FAKE_LOG:-/dev/null}\"\nexit 0\n",
        encoding="utf-8",
    )
    for name in ("distrobox", "distrobox-enter"):
        (bin_dir / name).chmod(0o755)
    return bin_dir


def test_distrobox_argv_has_no_shell(tmp_path, monkeypatch):
    launcher_cfg = DistroboxLauncher(
        "pt", "/opt/pt/packettracer.AppImage", ["/tmp/a b.pkt"],
        {"QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"},
    )
    argv = launcher_cfg.argv()
    assert argv[:5] == ["distrobox-enter", "-n", "pt", "--", "env"]
    assert "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1" in argv
    assert argv[-1] == "/tmp/a b.pkt"


def test_distrobox_probe_passes(tmp_path, monkeypatch):
    bin_dir = _fake_tools(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("DISPLAY", ":0")
    cfg = DistroboxLauncher("pt", "/opt/pt/packettracer.AppImage")
    assert cfg.probe() is None


def test_distrobox_probe_reports_a_missing_container(tmp_path, monkeypatch):
    bin_dir = _fake_tools(tmp_path, container="other")
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("DISPLAY", ":0")
    cfg = DistroboxLauncher("pt", "/opt/pt/packettracer.AppImage")
    assert "not running" in cfg.probe()


def test_distrobox_probe_reports_a_missing_display(tmp_path, monkeypatch):
    bin_dir = _fake_tools(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    cfg = DistroboxLauncher("pt", "/opt/pt/packettracer.AppImage")
    assert "DISPLAY" in cfg.probe()


def test_cleanup_stops_the_process_group(tmp_path):
    record = HostLauncher("sleep", ["30"]).launch()
    assert record.started is True
    assert launcher.is_alive(record.pid) is True
    HostLauncher("sleep").cleanup(record)
    for _ in range(40):
        if not launcher.is_alive(record.pid):
            break
        time.sleep(0.05)
    assert launcher.is_alive(record.pid) is False


def test_cleanup_ignores_a_foreign_process():
    HostLauncher("sleep").cleanup(launcher.LaunchRecord(["x"], pid=1, started=False))
    # No exception is the assertion.


def test_missing_binary_is_a_clear_error(tmp_path):
    with pytest.raises(ToolError, match="not found"):
        HostLauncher("definitely-not-a-real-binary").launch()


def test_distrobox_cleanup_runs_pkill_inside_the_container(tmp_path, monkeypatch):
    bin_dir = _fake_tools(tmp_path)
    log = tmp_path / "calls.log"
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    cfg = DistroboxLauncher("pt", "/opt/pt/packettracer.AppImage")
    record = launcher.LaunchRecord(argv=cfg.argv(), pid=None, container="pt", started=False)
    record.started = True
    cfg.cleanup(record)
    assert "pkill" in log.read_text(encoding="utf-8")
