import asyncio
from types import SimpleNamespace

import pytest

from services import accounts, claude_runtime, live_sessions, settings_store
from services.api_errors import api_error
from services.chat_list import hub

SETTLE = 0.05


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setattr(accounts, "resolve", lambda account: account)
    monkeypatch.setattr(accounts, "login_ended", lambda account: account == "ended")
    monkeypatch.setattr(accounts, "label_of", lambda account: account.title())
    monkeypatch.setattr(settings_store, "announce", lambda: None)
    monkeypatch.setattr(hub, "set_activity", lambda *args: None)
    return live_sessions.LiveSession("channel", SimpleNamespace(session_id="chat", cwd=None, account="open", agent=None))


async def _rows(chat, run) -> list[dict]:
    events = []

    async def sink(event):
        events.append(event)

    await chat.attach(sink)
    chat.start(run)
    await asyncio.sleep(SETTLE)
    return [event for event in events if event["type"] in ("api_error", "error")]


async def _refused(ask, emit):
    yield {"type": "error", "message": claude_runtime._clean_error_text("Failed to resume session\n")}


async def test_an_error_that_comes_alone_is_told_in_the_chat(chat):
    told = await _rows(chat, _refused)
    assert [event["type"] for event in told] == ["api_error", "error"]
    assert told[0]["text"] == "Failed to resume session" and not told[0].get("signed_out")


async def test_an_error_already_told_is_not_told_twice(chat):
    async def run(ask, emit):
        yield api_error("Overloaded", "overloaded")
        yield {"type": "error", "message": "Overloaded"}

    assert [event["type"] for event in await _rows(chat, run)] == ["api_error", "error"]


async def test_a_worker_that_breaks_says_why(chat):
    async def run(ask, emit):
        raise RuntimeError("no process")
        yield

    assert (await _rows(chat, run))[0]["text"] == "RuntimeError: no process"


async def test_an_account_whose_sign_in_ended_is_named(chat):
    chat.state.account = "ended"
    assert (await _rows(chat, _refused))[0]["signed_out"] == "Ended"


async def test_a_stopped_turn_tells_no_error(chat):
    gate = asyncio.Event()

    async def run(ask, emit):
        await gate.wait()
        yield {"type": "error", "message": "Request was aborted"}

    chat.start(run)
    chat._stopping = True
    gate.set()
    assert await _rows(chat, _refused) == []
