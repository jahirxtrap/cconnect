import asyncio
from types import SimpleNamespace

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

from services import accounts, claude_runtime, live_sessions, persistent_sessions
from services.chat_list import hub

SETTLE = 0.05


def _said(text: str, parent: str | None = None) -> AssistantMessage:
    return AssistantMessage(content=[TextBlock(text=text)], model="model", parent_tool_use_id=parent)


def _result() -> ResultMessage:
    return ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="chat")


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setattr(accounts, "resolve", lambda account: account)
    monkeypatch.setattr(hub, "set_activity", lambda *args: None)
    session = live_sessions.LiveSession("channel", SimpleNamespace(session_id="chat", cwd=None, account=None, agent=None))
    session._resident = SimpleNamespace(connected=True, restart_pending=False, unread=False)
    return session


async def _seen(chat) -> list[dict]:
    events = []

    async def sink(event):
        events.append(event)

    await chat.attach(sink)
    return events


async def test_stop_leaves_a_resting_chat_with_a_background_subagent_as_it_is(chat):
    events = await _seen(chat)
    gate = asyncio.Event()

    async def run(ask, emit):
        await gate.wait()
        yield {"type": "result"}

    chat._aside = True
    chat.start(run)
    await asyncio.wait_for(chat.interrupt(), SETTLE)
    assert chat.running and chat.activity == "background"
    assert not [event for event in events if event["type"] == "interrupted"]
    gate.set()
    await asyncio.sleep(SETTLE)
    assert not chat.running


async def test_stop_declines_what_a_background_subagent_asks(chat):
    events = await _seen(chat)
    answers = []

    async def run(ask, emit):
        answers.append(await ask({"kind": "permission", "tool_name": "Bash"}))
        yield {"type": "result"}

    chat._aside = True
    chat.start(run)
    await asyncio.sleep(SETTLE)
    assert chat.activity == "waiting"
    await chat.interrupt()
    await asyncio.sleep(SETTLE)
    assert answers == [{"option_id": "deny"}]
    assert [event["option_id"] for event in events if event["type"] == "interaction_resolved"] == ["deny"]


async def test_a_subagent_that_keeps_talking_does_not_hold_the_finished_turn_open():
    inbox = asyncio.Queue()
    for message in (_said("done"), _result(), _said("still at it", "agent"), _said("and more", "agent")):
        inbox.put_nowait(message)

    async def query(prompt):
        await asyncio.sleep(SETTLE)

    async def settled():
        return None

    resident = SimpleNamespace(
        client=SimpleNamespace(query=query),
        connected=True,
        connecting=asyncio.Lock(),
        listen=lambda: inbox,
        settle=settled,
        attach_surface=settled,
    )
    read = []

    async def turn():
        async for message in claude_runtime._resident_stream(resident, None, False, None, None):
            read.append(message)

    await asyncio.wait_for(turn(), 1)
    assert [type(message).__name__ for message in read[:2]] == ["AssistantMessage", "ResultMessage"]


@pytest.mark.parametrize("message, opens", [(_said("hi"), True), (_said("hi", "agent"), False), (_result(), False)])
def test_only_the_main_conversation_opens_a_turn(message, opens):
    assert persistent_sessions.opens_turn(message) is opens
