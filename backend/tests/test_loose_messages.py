import asyncio
from types import SimpleNamespace

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage, TextBlock

from services import claude_runtime, control_requests, persistent_sessions

TURN = persistent_sessions.TurnBinding(None, None, None, None, None)


def _news(name: str) -> SystemMessage:
    return SystemMessage("task_progress", {"name": name})


def _result() -> ResultMessage:
    return ResultMessage("success", 1, 1, False, 1, "session")


@pytest.fixture
def session():
    made = persistent_sessions.PersistentSession({"scope": "chat"})
    made.inbox = asyncio.Queue()
    made.heard = []

    async def listener(event):
        await asyncio.sleep(0)
        if event["type"] == "loose_system":
            made.heard.append(event["data"]["name"])

    made.listener = listener
    return made


async def test_what_a_turn_left_unread_goes_out_before_what_comes_next(session, monkeypatch):
    ended = asyncio.Event()

    async def messages(_client):
        yield _result()
        yield _news("one")
        yield _news("two")
        ended.set()
        await asyncio.sleep(0)
        yield _news("three")

    monkeypatch.setattr(control_requests, "messages", messages)
    session.bind(TURN)
    pump = asyncio.create_task(session._pump(None, session.inbox, asyncio.Event()))
    await ended.wait()
    session.inbox.get_nowait()
    await session.unbind()
    await pump
    assert session.heard == ["one", "two", "three"]


async def test_a_turn_the_cli_started_meanwhile_keeps_its_messages(session):
    reply = AssistantMessage([TextBlock("hi")], "model")
    session.bind(TURN)
    for message in (_news("one"), reply, _news("two")):
        session.inbox.put_nowait(message)
    await session.unbind()
    assert session.heard == ["one"]
    assert [session.inbox.get_nowait() for _ in range(session.inbox.qsize())][0] is reply


async def test_reading_a_turn_takes_nothing_past_its_end():
    inbox = asyncio.Queue()
    for message in (_result(), _news("after")):
        inbox.put_nowait(message)

    async def nothing(*_args):
        return None

    resident = SimpleNamespace(client=SimpleNamespace(query=nothing), connected=True, connecting=asyncio.Lock(), listen=lambda: inbox, settle=nothing, attach_surface=nothing)
    read = []
    async for message in claude_runtime._resident_stream(resident, None, False, None, None):
        read.append(type(message).__name__)
        await asyncio.sleep(0.01)
    assert read == ["ResultMessage"]
    assert inbox.get_nowait().data == {"name": "after"}
