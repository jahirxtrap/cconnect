import asyncio
from types import SimpleNamespace

import pytest

from services import agent_sessions, live_sessions, persistent_sessions
from services.agent_sessions import READY, AgentSession

SHORT = 0.03
SETTLE = 0.1
CAPABILITIES = {"promptCapabilities": {"image": True}, "loadSession": True, "sessionCapabilities": {"list": {}}}


class Connection:
    def __init__(self):
        self.alive, self.capabilities = True, CAPABILITIES
        self.session_capabilities = CAPABILITIES["sessionCapabilities"]
        self.info, self.accounts, self.watchers, self.receivers = {}, [], set(), {}
        self.auth_required, self.asked = False, []

    async def needs_sign_in(self):
        return False

    def bind(self, session_id, receiver):
        self.receivers[session_id] = receiver

    def unbind(self, session_id):
        self.receivers.pop(session_id, None)

    async def call(self, method, params, *_):
        self.asked.append(method)
        if method == "session/load":
            await self.receivers[params["sessionId"]].received({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "earlier"}})
        if method == "session/prompt":
            await self.receivers[params["sessionId"]].received({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "answer"}})
            return {"stopReason": "end_turn"}
        return {}

    async def notify(self, *_):
        return None


@pytest.fixture
def room(monkeypatch):
    started: list[Connection] = []

    async def take(*_):
        started.append(Connection())
        return started[-1]

    pool = SimpleNamespace(take=take, find=lambda *_: None, give=lambda connection, linger=True: setattr(connection, "alive", False))
    monkeypatch.setattr(agent_sessions, "pool", pool)
    monkeypatch.setattr(agent_sessions, "_defaults", lambda _agent: None)
    monkeypatch.setattr(agent_sessions, "_titles", lambda _agent: {})
    monkeypatch.setattr(agent_sessions.projects, "removed_keys", set)
    monkeypatch.setattr(agent_sessions, "watch", SimpleNamespace(changed=lambda *_: None, activity=lambda *_: None, refresh=lambda *_: None))
    monkeypatch.setattr(live_sessions, "_in_terminal", lambda *_: False)
    monkeypatch.setattr(persistent_sessions, "grace", lambda: SHORT)
    monkeypatch.setattr(persistent_sessions, "memory_short", lambda: False)
    state = SimpleNamespace(session_id="talk", cwd="/home", account=None, agent="echo", locked_project=None, media=None)
    chat = live_sessions.LiveSession("channel-talk", state)
    chat.bind_agent(AgentSession("echo", "/home", "home", "talk"))
    chat.agent.released = True
    return SimpleNamespace(chat=chat, started=started, heard=[])


async def _open(room, shown: bool = True) -> dict:
    device = {"prefs": None, "shown": shown}

    async def sink(event):
        room.heard.append(event)

    device["sink"] = sink
    await room.chat.attach(sink, prefs=device)
    room.chat.wake_agent()
    await asyncio.sleep(0)
    async with asyncio.timeout(2):
        while room.chat.agent.status != READY:
            await asyncio.sleep(0)
    return device


async def test_an_agent_out_of_view_ends_after_the_grace_and_one_in_view_does_not(room):
    device = await _open(room)
    assert room.chat.activity == "persistent"
    await asyncio.sleep(SETTLE)
    assert room.chat.holds_process
    device["shown"] = False
    room.chat.rest()
    assert room.chat.holds_process
    await asyncio.sleep(SETTLE)
    assert not room.chat.holds_process and room.chat.activity is None


async def test_a_rested_agent_keeps_its_conversation_and_does_not_start_to_be_looked_at(room):
    await _open(room)
    await room.chat.release_process("closed from the app")
    room.heard.clear()
    room.chat.wake_agent()
    await asyncio.sleep(SETTLE)
    assert len(room.started) == 1
    assert [row["text"] for row in room.chat.agent.rows] == ["earlier"]
    shown = room.chat.agent.snapshot()
    assert shown["status"] == READY and shown["prompt"]["image"] and shown["sessions"]["load"]
    assert not any(event["type"] == "history" for event in room.heard)


async def test_writing_to_a_rested_agent_starts_it_and_goes_on_with_the_same_conversation(room):
    await _open(room)
    await room.chat.release_process("closed from the app")
    room.heard.clear()
    await room.chat.agent.prompt("hello", [])
    assert len(room.started) == 2 and room.started[1].asked == ["session/load", "session/prompt"]
    assert [event["text"] for event in room.heard if event["type"] == "assistant_text"] == ["answer"]
    assert not any(event["type"] == "history" for event in room.heard)
    assert room.chat.agent.session_id == "talk"


async def test_an_agent_that_starts_again_keeps_the_model_the_chat_had(room, monkeypatch):
    def told(model):
        return {"configOptions": [{"id": "model", "name": "Model", "type": "select", "currentValue": model, "options": [{"value": "fast", "name": "Fast"}, {"value": "deep", "name": "Deep"}]}]}

    async def call(self, method, params, *_):
        self.asked.append((method, params.get("value")))
        return told(params["value"] if method == "session/set_config_option" else "fast")

    monkeypatch.setattr(Connection, "call", call)
    monkeypatch.setattr(agent_sessions, "_remember", lambda *_, **__: None)
    await _open(room)
    await room.chat.choose_option("model", "deep")
    await room.chat.release_process("closed from the app")
    await room.chat.agent.prompt("hello", [])
    assert room.started[1].asked == [("session/load", None), ("session/set_config_option", "deep"), ("session/prompt", None)]
    assert room.chat.agent.options[0]["current"] == "deep"


async def test_the_list_of_a_rested_agent_is_the_last_one_it_told(room, monkeypatch):
    monkeypatch.setattr(agent_sessions, "_told", {})
    monkeypatch.setattr(agent_sessions, "_activity", lambda *_: None)
    monkeypatch.setattr(agent_sessions, "_in_terminal", lambda *_: False)
    monkeypatch.setattr(Connection, "call", lambda self, method, params, *_: _listing(method))
    first = await agent_sessions.all_sessions("echo", "/home")
    assert len(room.started) == 1 and [item["session_id"] for item in first[0]] == ["talk"]
    monkeypatch.setattr(agent_sessions, "_titles", lambda _agent: {"talk": "Renamed"})
    again = await agent_sessions.all_sessions("echo", "/home")
    assert len(room.started) == 1 and again[0][0]["title"] == "Renamed"


async def _listing(method: str) -> dict:
    return {"sessions": [{"sessionId": "talk", "cwd": "/home", "title": "Talk"}]} if method == "session/list" else {}


async def test_a_conversation_that_went_on_in_a_terminal_is_read_again(room):
    await _open(room)
    await room.chat.release_process("opened in a terminal")
    room.chat.agent.outdate()
    room.chat.wake_agent()
    await asyncio.sleep(SETTLE)
    assert len(room.started) == 2 and room.started[1].asked == ["session/load"]
