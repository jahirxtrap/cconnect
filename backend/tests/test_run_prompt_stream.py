import claude_agent_sdk
from claude_agent_sdk import AssistantMessage, ResultMessage, StreamEvent, TextBlock

from core import cli_manager
from services import accounts, adb_relay, claude_runtime, cli_info, cli_settings, plugin_secrets, settings_store

SCOPE = {
    "id": "test", "preset": True, "project_files": False, "cconnect": False,
    "guides": False, "tools": True, "search": False, "servers": False,
}


def _edge(kind: str, index: int, parent: str | None = None) -> StreamEvent:
    block = {"content_block": {"type": "text", "text": ""}} if kind == "content_block_start" else {}
    return StreamEvent("event", "session", {"type": kind, "index": index, **block}, parent)


def _delta(index: int, text: str, parent: str | None = None) -> StreamEvent:
    return StreamEvent("event", "session", {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": text}}, parent)


TURN = [
    _edge("content_block_start", 0),
    _delta(0, "First ``"),
    _delta(0, "`py\nx = 1\n```\n"),
    _edge("content_block_stop", 0),
    AssistantMessage([TextBlock("First ```py\nx = 1\n```\n")], "model"),
    _edge("content_block_start", 0, "agent"),
    _edge("content_block_start", 1),
    _delta(0, "Agent [", "agent"),
    _delta(1, "Second "),
    _delta(0, "a] says", "agent"),
    _delta(1, "reply"),
    _edge("content_block_stop", 0, "agent"),
    _edge("content_block_stop", 1),
    AssistantMessage([TextBlock("Second reply")], "model"),
    ResultMessage("success", 1, 1, False, 1, "session"),
]


async def _none(*args, **kwargs):
    return None


async def _no_info(*args, **kwargs):
    return {}


def _settings(*args, **kwargs):
    return None


async def test_text_streams_past_each_reply_and_keeps_agents_apart(monkeypatch, tmp_path):
    async def query(**kwargs):
        for message in TURN:
            yield message

    monkeypatch.setattr(claude_agent_sdk, "query", query)
    monkeypatch.setattr(cli_info, "server_info", _no_info)
    monkeypatch.setattr(cli_info, "effort_settings", lambda *args: ("high", False))
    monkeypatch.setattr(accounts, "context_scope", lambda account: SCOPE)
    monkeypatch.setattr(settings_store, "get", _settings)
    monkeypatch.setattr(cli_settings, "get", _settings)
    monkeypatch.setattr(cli_manager, "resolve_cli_path", lambda: "claude")
    monkeypatch.setattr(plugin_secrets, "reconcile", lambda: None)
    monkeypatch.setattr(adb_relay, "open_for", _none)
    monkeypatch.setattr(claude_runtime, "_model_to_run", lambda info, model, account: "model")
    monkeypatch.setattr(claude_runtime, "system_append", lambda *args: "")
    monkeypatch.setattr(claude_runtime, "_cli_env", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_cli_settings", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_window_env", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "compact_settings", lambda *args: {})
    monkeypatch.setattr(claude_runtime, "_shared_dir", lambda cwd: tmp_path)

    events = [event async for event in claude_runtime.run_prompt("hi", str(tmp_path), partial=True)]

    texts: dict[str | None, str] = {}
    for event in events:
        if event["type"] == "assistant_text":
            texts[event.get("parent")] = texts.get(event.get("parent"), "") + event["text"]
    assert [event for event in events if event["type"] == "error"] == []
    assert texts == {None: "First ```py\nx = 1\n```\nSecond reply", "agent": "Agent [a] says"}
