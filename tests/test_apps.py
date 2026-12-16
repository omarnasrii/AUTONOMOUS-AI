import os

import pytest

from autonomous_ia.apps import mysql, packet_tracer, terminal
from autonomous_ia.errors import ToolError


def _fake_mysql(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv_log = tmp_path / "argv.log"
    script = bin_dir / "mysql"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f"printf '%s\\n' \"$@\" > {argv_log}\n"
        "printf '1\\tDEVSOFT\\n2\\tTP3\\n'\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return bin_dir, argv_log


def test_mysql_query_returns_rows(tmp_path, monkeypatch):
    bin_dir, _ = _fake_mysql(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    connection = mysql.MySqlConnection("127.0.0.1", 3306, "root", "secret", "DEVSOFT")
    assert connection.query("show databases") == [["1", "DEVSOFT"], ["2", "TP3"]]


def test_mysql_password_is_not_in_the_command(tmp_path, monkeypatch):
    bin_dir, argv_log = _fake_mysql(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    connection = mysql.MySqlConnection("127.0.0.1", 3306, "root", "secret", "DEVSOFT")
    connection.query("select 1")
    argv = argv_log.read_text(encoding="utf-8")
    assert "secret" not in argv
    assert "DEVSOFT" in argv


def test_mysql_failure_is_a_tool_error(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "mysql"
    script.write_text("#!/usr/bin/env bash\necho 'ERROR 1045: denied' >&2\nexit 1\n", encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    connection = mysql.MySqlConnection("127.0.0.1", 3306, "root", "bad", "DEVSOFT")
    with pytest.raises(ToolError, match="denied"):
        connection.query("select 1")


def test_mysql_config_needs_the_connection_keys():
    with pytest.raises(ToolError, match="mysql-workbench needs"):
        mysql.MySqlConnection.from_config({"db_host": "127.0.0.1"})


def test_mysql_config_needs_a_password():
    with pytest.raises(ToolError, match="db_password"):
        mysql.MySqlConnection.from_config({
            "db_host": "127.0.0.1", "db_port": 3306, "user": "root",
            "db_password": "",
        })


def test_assert_query_reports_a_mismatch(tmp_path, monkeypatch):
    bin_dir, _ = _fake_mysql(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    workbench = mysql.MySqlWorkbench(
        mysql.MySqlConnection("127.0.0.1", 3306, "root", "secret", "DEVSOFT")
    )
    workbench.assert_query("show databases", "DEVSOFT")
    with pytest.raises(ToolError, match="expected"):
        workbench.assert_query("show databases", "ABSENT")


def test_terminal_run_reads_the_exit_code(tmp_path, monkeypatch):
    marker = tmp_path / "code"

    def fake_type(text):
        marker.write_text("0", encoding="utf-8")

    monkeypatch.setattr(terminal, "type_text", fake_type)
    monkeypatch.setattr(terminal, "focus_window", lambda name: True)
    assert terminal.Terminal("Default").run("echo hi", marker, timeout_s=2) == 0


def test_terminal_run_times_out(tmp_path, monkeypatch):
    monkeypatch.setattr(terminal, "type_text", lambda text: None)
    monkeypatch.setattr(terminal, "focus_window", lambda name: True)
    with pytest.raises(ToolError, match="did not finish"):
        terminal.Terminal("Default").run("sleep 1", tmp_path / "never", timeout_s=0.2)


def test_packet_tracer_config_needs_the_container():
    with pytest.raises(ToolError, match="container"):
        packet_tracer.PacketTracer.from_config({})


def test_packet_tracer_launcher_is_distrobox():
    adapter = packet_tracer.PacketTracer.from_config(
        {"container": "pt", "binary": "/opt/pt/packettracer.AppImage",
         "window_match": "PacketTracer", "project_path": "/tmp/tp.pkt"}
    )
    argv = adapter.launcher().argv()
    assert argv[:5] == ["distrobox-enter", "-n", "pt", "--", "env"]
    assert argv[-1] == "/tmp/tp.pkt"
    assert "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1" in argv


def test_packet_tracer_window_class_is_folded():
    adapter = packet_tracer.PacketTracer.from_config(
        {"container": "pt", "binary": "/bin/pt", "window_match": "PacketTracer"}
    )
    assert adapter.window_class == "packettracer"


def test_packet_tracer_prunes_the_helper_processes(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    enter = bin_dir / "distrobox-enter"
    enter.write_text(
        "#!/usr/bin/env bash\n"
        f"echo \"$@\" >> {log}\n",
        encoding="utf-8",
    )
    enter.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    adapter = packet_tracer.PacketTracer.from_config(
        {"container": "pt", "binary": "/opt/pt/run_pt.sh"}
    )
    adapter.prune_helpers()
    calls = log.read_text(encoding="utf-8")
    assert "pkill" in calls
    assert "progress-bar[-]server" in calls


def test_terminal_run_quotes_the_marker_path(tmp_path, monkeypatch):
    marker = tmp_path / "my code"
    texts = []

    def fake_type(text):
        texts.append(text)
        marker.write_text("0", encoding="utf-8")

    monkeypatch.setattr(terminal, "type_text", fake_type)
    monkeypatch.setattr(terminal, "focus_window", lambda name: True)
    assert terminal.Terminal("Default").run("echo hi", marker, timeout_s=2) == 0
    assert "'" in texts[0]
    assert str(marker) in texts[0]
