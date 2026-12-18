import io
import json
from contextlib import nullcontext
from types import SimpleNamespace

from autonomous_ia import mcp_server, planner
from autonomous_ia.backends.base import Action, Observation


def test_initialize_and_list_tools():
    init = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"] == {"name": "autonomous-ia", "version": "0.1.0"}
    assert init["result"]["capabilities"]["tools"] == {"listChanged": False}
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    listed = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert names == {"observe", "run_goal", "status", "stop", "save_plan"}
    assert mcp_server.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"})["result"] == {}


def test_unknown_method_and_tool_return_errors():
    missing = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "bogus"})
    assert missing["error"]["code"] == -32601
    unknown = mcp_server.handle({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "ghost"},
    })
    assert unknown["error"]["code"] == -32602
    invalid = mcp_server.handle({"jsonrpc": "2.0", "id": 3})
    assert invalid["error"]["code"] == -32600


def test_status_and_stop_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTONOMOUS_IA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AUTONOMOUS_IA_STOP_FILE", str(tmp_path / "stop"))
    response = mcp_server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "status", "arguments": {}},
    })
    assert response["result"]["isError"] is False
    stop = mcp_server.handle({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "stop", "arguments": {"reason": "enough"}},
    })
    payload = json.loads(stop["result"]["content"][0]["text"])
    assert payload["stopped"] is True
    assert (tmp_path / "stop").read_text(encoding="utf-8") == "enough"
    assert payload["reason"] == "enough"


def test_observe_tool_reads_the_backend(tmp_path, monkeypatch):
    class FakeSession:
        def __init__(self, backends, out_dir=None):
            self.closed = False

        def observe(self, required):
            return Observation(app="browser", window="CDP", text="hello")

        def cleanup(self):
            self.closed = True

    monkeypatch.setattr(mcp_server, "get_app_config", lambda name: {})
    monkeypatch.setattr(mcp_server, "build_backends", lambda config, out: [])
    monkeypatch.setattr(mcp_server, "Session", FakeSession)
    response = mcp_server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "observe", "arguments": {"app": "browser"}},
    })
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload == {
        "app": "browser", "window": "CDP", "text": "hello", "screenshot": None,
    }
    missing = mcp_server.handle({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "observe", "arguments": {}},
    })
    assert missing["result"]["isError"] is True


def test_run_goal_tool_stores_the_last_run(tmp_path, monkeypatch):
    class DummySession:
        def __init__(self, backends, out_dir=None):
            self.guard = SimpleNamespace(reset=lambda: None)

        def cleanup(self):
            pass

    monkeypatch.setattr(mcp_server, "_LAST", {})
    monkeypatch.setattr(mcp_server, "get_app_config", lambda name: {})
    monkeypatch.setattr(mcp_server, "build_backends", lambda config, out: [])
    monkeypatch.setattr(mcp_server, "Session", DummySession)
    monkeypatch.setattr(mcp_server, "desktop_lock", lambda name: nullcontext())
    monkeypatch.setattr(planner, "provider_from_env", lambda prefix="PLANNER": (lambda prompt, image: "done"))
    monkeypatch.setattr(
        planner, "run_goal",
        lambda *args, **kwargs: planner.PlanResult(success=True, summary="ok"),
    )
    response = mcp_server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "run_goal", "arguments": {"goal": "open it", "app": "browser"}},
    })
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["success"] is True
    assert mcp_server._LAST["goal"] == "open it"
    assert mcp_server._LAST["app"] == "browser"


def test_save_plan_tool_uses_the_last_run(tmp_path, monkeypatch):
    result = planner.PlanResult(
        success=True,
        summary="ok",
        recorded=[Action("focus", target="Win"), Action("capture", value="fig")],
    )
    monkeypatch.setattr(
        mcp_server, "_LAST", {"goal": "capture it", "app": "browser", "result": result}
    )
    response = mcp_server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "save_plan", "arguments": {"path": str(tmp_path / "saved")}},
    })
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["plan"].endswith("plan.json")
    assert (tmp_path / "saved" / "plan.json").is_file()
    assert (tmp_path / "saved" / "run.json").is_file()
    failed = planner.PlanResult(success=False, reason="stopped")
    monkeypatch.setattr(mcp_server, "_LAST", {"goal": "g", "app": "a", "result": failed})
    refused = mcp_server.handle({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "save_plan", "arguments": {"path": str(tmp_path / "again")}},
    })
    assert refused["result"]["isError"] is True


def test_serve_reads_lines_and_writes_responses():
    source = io.StringIO('{"jsonrpc":"2.0","id":1,"method":"ping"}\n\nnot json\n')
    target = io.StringIO()
    mcp_server.serve(source, target)
    lines = [json.loads(line) for line in target.getvalue().splitlines()]
    assert lines[0]["result"] == {}
    assert lines[1]["error"]["code"] == -32700
