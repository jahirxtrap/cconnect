import asyncio
from types import SimpleNamespace

import pytest

from services import accounts, claude_runtime, live_sessions, persistent_sessions
from services.chat_list import hub
from mcps import persistent

TITLES = {"mine": "Player position", "other": "Weekly report", "third": "Report drafts"}
SHORT = 0.02
SETTLE = 0.06


def _chat(session_id: str, holds: bool = True) -> live_sessions.LiveSession:
    chat = live_sessions.LiveSession(f"channel-{session_id}", SimpleNamespace(session_id=session_id, cwd=None, account=None, agent=None, locked_project=None))
    chat._resident = SimpleNamespace(connected=holds, restart_pending=False, unread=False)
    return chat


@pytest.fixture
def chats(monkeypatch):
    monkeypatch.setattr(accounts, "resolve", lambda account: account)
    monkeypatch.setattr(hub, "set_activity", lambda *args: None)
    monkeypatch.setattr(hub, "sessions", lambda: [{"session_id": key, "title": title} for key, title in TITLES.items()])
    monkeypatch.setattr(persistent_sessions, "enabled", lambda: True)
    monkeypatch.setattr(persistent_sessions, "grace", lambda: SHORT)
    found = {key: _chat(key) for key in TITLES}
    monkeypatch.setattr(persistent.registry, "_sessions", {chat.channel: chat for chat in found.values()})
    monkeypatch.setattr(persistent, "_memory", lambda: _measured({"mine": 300 * 1024 * 1024}))
    return found


async def _measured(memory: dict) -> dict:
    return memory


async def _call(own: str = "mine", **args) -> str:
    tool = persistent.make_tools({"session_info": lambda: {"session_id": own}, "reload": lambda kind: None})[0]
    return (await tool.handler(args))["content"][0]["text"]


def _turn(chat, gate: asyncio.Event) -> None:
    async def run(ask, emit):
        await gate.wait()
        yield {"type": "result"}

    chat.start(run)


async def test_this_chat_closes_once_its_turn_ends(chats):
    gate = asyncio.Event()
    _turn(chats["mine"], gate)
    assert "Player position (id mine): closes once its turn ends" in await _call(action="close")
    await asyncio.sleep(SETTLE)
    assert chats["mine"].resident_alive
    gate.set()
    await asyncio.sleep(SETTLE)
    assert not chats["mine"].resident_alive
    assert chats["other"].resident_alive


async def test_a_wait_ends_in_the_middle_of_a_turn_and_the_turn_still_finishes(chats):
    gate = asyncio.Event()
    await _call(action="close", minutes=SHORT / 60)
    _turn(chats["mine"], gate)
    await asyncio.sleep(SETTLE)
    assert chats["mine"].resident_alive
    gate.set()
    await asyncio.sleep(SETTLE)
    assert not chats["mine"].resident_alive


async def test_it_waits_for_the_background_tasks_and_for_what_claude_says_of_them(chats):
    mine = chats["mine"]
    await mine._emit({"type": "task_running", "id": "build", "task": "t1", "description": "build"})
    assert "once its 1 background tasks end" in await _call(action="close")
    await asyncio.sleep(SETTLE)
    assert mine.resident_alive
    gate = asyncio.Event()
    await mine._emit({"type": "agent_result", "id": "build", "status": "completed"})
    _turn(mine, gate)
    await asyncio.sleep(SETTLE)
    assert mine.resident_alive
    gate.set()
    await asyncio.sleep(SETTLE)
    assert not mine.resident_alive


async def test_a_task_claude_says_nothing_of_still_ends_the_wait(chats):
    mine = chats["mine"]
    await mine._emit({"type": "task_running", "id": "build", "task": "t1", "description": "build"})
    await _call(action="close")
    await asyncio.sleep(0)
    await mine._emit({"type": "agent_result", "id": "build", "status": "stopped"})
    assert mine.resident_alive
    await asyncio.sleep(SETTLE)
    assert not mine.resident_alive


async def test_stop_tasks_does_not_wait_for_them(chats):
    await chats["mine"]._emit({"type": "task_running", "id": "server", "task": "t1", "description": "dev server"})
    await _call(action="close", stop_tasks=True)
    await asyncio.sleep(SETTLE)
    assert not chats["mine"].resident_alive


async def test_keep_calls_a_close_off(chats):
    assert "closes in 30 min" in await _call(action="close", minutes=30)
    assert "closes in 30 min" in await _call(action="list")
    assert "stays open" in await _call(action="keep")
    assert chats["mine"].closing is None
    assert await _call(action="keep") == "None of them was set to close."


async def test_it_says_which_scheduled_tasks_end_with_it(chats):
    await chats["mine"]._emit({"type": "session_crons", "crons": [{"id": "a", "prompt": "A"}, {"id": "b", "prompt": "B"}]})
    assert "2 scheduled tasks" in await _call(action="list")
    assert "closes now; its 2 scheduled tasks end with it" in await _call(action="close")


async def test_closing_it_any_other_way_forgets_the_one_that_was_set(chats):
    await _call(action="close", minutes=30)
    await chats["mine"].release_resident("closed from the app")
    assert chats["mine"].closing is None


async def test_others_are_every_chat_but_this_one(chats):
    await _call(action="close", chat="others")
    await asyncio.sleep(SETTLE)
    assert [key for key, chat in chats.items() if chat.resident_alive] == ["mine"]


async def test_a_locked_project_hides_the_chats_of_the_others(chats, monkeypatch):
    monkeypatch.setattr(persistent.sessions, "project_key_for", lambda cwd: cwd)
    chats["mine"].state.locked_project = chats["mine"].state.cwd = chats["other"].state.cwd = "home"
    chats["third"].state.cwd = "away"
    listed = await _call(action="list")
    assert "Weekly report" in listed and "Report drafts" not in listed
    assert "No chat that keeps a process running matches 'drafts'." in await _call(action="close", chat="drafts")


async def test_a_chat_is_named_by_its_id_or_its_title(chats):
    assert "Weekly report (id other): closes now" in await _call(action="close", chat="weekly")
    assert "Several chats match" in await _call(action="close", chat="report")
    assert "No chat that keeps a process running matches 'music'." in await _call(action="close", chat="music")


async def test_the_list_tells_the_memory_and_which_one_is_this(chats):
    listed = await _call(action="list")
    assert "- Player position (id mine): this chat, idle, 300 MB" in listed
    assert "- Weekly report (id other): idle" in listed


@pytest.mark.parametrize(
    ("given", "refused"),
    [
        ({"action": "close"}, False),
        ({"action": "list", "chat": "others"}, False),
        ({"action": "close", "chat": "others"}, True),
        ({"action": "keep", "chat": "weekly"}, True),
    ],
)
async def test_only_other_chats_take_the_key(given, refused, tmp_path):
    call = {"tool_name": "mcp__cconnect__persistent_sessions", "tool_input": given, "cwd": str(tmp_path)}
    assert bool(await claude_runtime._secrets_guard(lambda: False)(call, None, None)) is refused
    assert await claude_runtime._secrets_guard(lambda: True)(call, None, None) == {}


def test_a_chat_with_no_standing_process_is_not_offered_it():
    assert persistent.make_tools({"session_info": lambda: {}, "reload": None}) == []
