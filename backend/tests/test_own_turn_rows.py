import asyncio
import json
import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from claude_agent_sdk import ResultMessage, StreamEvent

from core import db
from services import chat_turns, claude_runtime, delegate_runs, delegates, live_sessions, persistent_sessions, sessions, visibility
from services.chat_list import hub
from tests.stand_ins import quiet_cli

CHAT = "11111111-0000-4000-8000-000000000000"
SETTLE = 0.1


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


def _entry(kind: str, uuid: str, content, ago: float = 0, **fields) -> dict:
    written = datetime.fromtimestamp(time.time() - ago, UTC).isoformat().replace("+00:00", "Z")
    return {"type": kind, "uuid": uuid, "timestamp": written, "sessionId": CHAT, "message": {"role": kind, "content": content}, **fields}


def _from_peer(text: str, uuid: str = "peer", ago: float = 0, parent: str = "answer") -> dict:
    origin = {"kind": "peer", "name": "Pear", "body": text}
    return _entry("user", uuid, f"Another Claude session sent a message:\n{text}", ago, isMeta=True, origin=origin, parentUuid=parent)


def _last_seq(shown: list[dict]) -> int:
    return max((item.get("seq") or 0 for item in shown), default=0)


async def _unbound() -> None:
    return None


class Chat:
    """A resting chat with its transcript, whose CLI starts a turn of its own."""

    def __init__(self, folder, prefs: dict):
        self.prefs = prefs
        self.file = folder / f"{CHAT}.jsonl"
        self.gate = asyncio.Event()
        state = chat_turns.ChatState()
        state.cwd, state.session_id = str(folder), CHAT
        self.session = live_sessions.LiveSession("channel", state)
        self.session._resident = SimpleNamespace(
            connected=True, restart_pending=False, unread=False, emit=None, ask_user=None, request_compact=None,
            session_info=None, report_crons=None, bind=lambda turn: None, unbind=_unbound,
        )
        self.session.resident = self._resident

    async def _resident(self, keep=False):
        return self.session._resident

    def write(self, *entries: dict) -> None:
        with self.file.open("a", encoding="utf-8", newline="\n") as lines:
            lines.write("".join(json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries))

    async def said(self, *entries: dict) -> None:
        self.write(*entries)
        for written in list(hub._followers):
            written({CHAT})
        await asyncio.sleep(SETTLE)

    async def open(self) -> list[dict]:
        """What a client that opens the chat now shows: the transcript up to the turn, then the turn."""
        items = sessions.get_session_messages("project", CHAT, self.prefs)
        if self.session.running:
            items = items[:chat_turns.committed_index(self.session, self.prefs)]
        return await self._attached(list(items), since_committed=True)

    async def come_back(self, shown: list[dict]) -> list[dict]:
        """What a client that lost its connection shows once it is back, on top of what it had."""
        return await self._attached(shown, last_seq=_last_seq(shown))

    async def _attached(self, shown: list[dict], **how) -> list[dict]:
        async def sink(event: dict) -> None:
            shown.extend([{**item, "seq": event.get("seq")} for item in event["items"]] if event["type"] == "tail" else [event])

        self.sink = sink
        await self.session.attach(sink, prefs={"prefs": self.prefs}, **how)
        await asyncio.sleep(SETTLE)
        return shown

    async def leave(self) -> None:
        await self.session.detach(self.sink)
        await asyncio.sleep(SETTLE)

    async def turn(self) -> None:
        await chat_turns._adopt_turn(self.session)
        await asyncio.sleep(SETTLE)

    async def stream(self, *args, **kwargs):
        yield StreamEvent("event", CHAT, {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}, None)
        await self.gate.wait()
        yield ResultMessage("success", 1, 0, False, 1, CHAT)


@pytest.fixture(params=[False, True], ids=["detailed", "simple"])
async def chat(monkeypatch, tmp_path, request):
    quiet_cli(monkeypatch, tmp_path)
    found = Chat(tmp_path, {**visibility.defaults(), "simple": request.param})
    found.write(_entry("user", "question", "hello", 60), _entry("assistant", "answer", [{"type": "text", "text": "hi"}], 50, parentUuid="question"))
    monkeypatch.setattr(sessions, "_session_file", lambda *_: found.file)
    monkeypatch.setattr(claude_runtime, "_resident_stream", found.stream)
    monkeypatch.setattr(hub, "set_activity", lambda *args, **kwargs: None)
    monkeypatch.setattr(persistent_sessions, "grace", lambda: 60.0)
    yield found
    found.gate.set()
    await asyncio.sleep(SETTLE)
    found.session._tail.cancel()


def _told(shown: list[dict]) -> list[str]:
    return [item["text"] for item in shown if item.get("type") == "session_message"]


async def test_rows_after_a_delegation_show_once_while_its_steps_grow(chat):
    steps = delegate_runs.follow(CHAT, "handed")
    chat.write(
        _entry("assistant", "call", [{"type": "tool_use", "id": "handed", "name": delegates.TOOL_ID, "input": {"task": "look"}}], 40, parentUuid="answer"),
        _entry("user", "moved", [{"type": "tool_result", "tool_use_id": "handed", "content": "moved"}], 35, parentUuid="call"),
        _entry("assistant", "after", [{"type": "text", "text": "it goes on"}], 30, parentUuid="moved"),
    )
    live = await chat.open()
    steps.extend({"type": "tool_use", "id": step, "name": "Read", "input": step, "parent": "handed"} for step in ("one", "two"))
    await chat.said(_from_peer("look at this", parent="after"))
    delegate_runs.forget(CHAT)
    assert [item["text"] for item in live if item.get("type") == "text"] == ["hello", "hi", "it goes on"]
    assert _told(live) == ["look at this"]


async def test_a_message_that_opens_a_turn_shows_once_live_and_on_reopening(chat):
    live = await chat.open()
    await chat.said(_from_peer("look at this"))
    await chat.turn()
    assert _told(live) == ["look at this"]
    assert _told(await chat.open()) == ["look at this"]


async def test_a_message_written_while_the_transcript_is_read_shows_once(chat, monkeypatch):
    live = await chat.open()
    stamp = sessions.transcript_stamp
    late = [_from_peer("look at this")]

    def stamped(*args):
        found = stamp(*args)
        while late:
            chat.write(late.pop())
        return found

    monkeypatch.setattr(sessions, "transcript_stamp", stamped)
    await chat.said({"type": "queue-operation", "operation": "enqueue", "sessionId": CHAT})
    await chat.turn()
    assert _told(live) == ["look at this"]
    assert _told(await chat.open()) == ["look at this"]


async def test_a_message_nobody_was_looking_at_shows_once_on_opening(chat):
    chat.write(_from_peer("look at this"))
    await chat.turn()
    assert _told(await chat.open()) == ["look at this"]


async def test_a_client_that_was_away_gets_the_message_when_it_comes_back(chat):
    live = await chat.open()
    await chat.leave()
    chat.write(_from_peer("look at this"))
    await chat.turn()
    assert _told(await chat.come_back(live)) == ["look at this"]
    assert _told(await chat.open()) == ["look at this"]


async def test_devices_that_show_different_things_all_get_the_message(chat):
    first = await chat.open()
    chat.prefs = {**chat.prefs, "tokens": not chat.prefs["tokens"]}
    second = await chat.open()
    await chat.said(_from_peer("look at this"))
    await chat.turn()
    assert _told(first) == _told(second) == ["look at this"]
    assert not any(item.get("role") == "assistant" for item in second[2:])


async def test_a_client_that_missed_what_another_one_saw_reads_the_chat_again(chat):
    away = await chat.open()
    await chat.leave()
    live = await chat.open()
    await chat.said(_from_peer("look at this"))
    assert _told(live) == ["look at this"]
    assert not chat.session.covers(_last_seq(away))
    assert chat.session.covers(_last_seq(live))
    await chat.turn()
    assert not chat.session.covers(_last_seq(away))


async def test_a_turn_slow_to_start_still_shows_the_message_that_opened_it(chat):
    live = await chat.open()
    chat.write(_from_peer("look at this", ago=30))
    await chat.turn()
    assert _told(live) == ["look at this"]
    assert _told(await chat.open()) == ["look at this"]


async def test_an_answer_written_after_its_turn_ended_stays_in_the_history(chat):
    live = await chat.open()
    await chat.said(_from_peer("look at this"))
    await chat.turn()
    chat.gate.set()
    await asyncio.sleep(SETTLE)
    chat.gate.clear()
    chat.write(
        _entry("assistant", "late", [{"type": "text", "text": "looked"}], parentUuid="peer"),
        _from_peer("and this", "second", parent="late"),
    )
    await chat.turn()
    assert _told(live) == ["look at this", "and this"]
    reopened = await chat.open()
    assert _told(reopened) == ["look at this", "and this"]
    assert [item["text"] for item in reopened if item.get("type") == "text" and item.get("role") == "assistant"] == ["hi", "looked"]


async def test_a_message_the_cli_writes_during_its_turn_shows_once(chat):
    live = await chat.open()
    await chat.said(_from_peer("look at this"))
    await chat.turn()
    chat.write(_from_peer("and this", "second", parent="peer"))
    chat.gate.set()
    await asyncio.sleep(SETTLE)
    assert _told(live) == ["look at this", "and this"]
    assert _told(await chat.open()) == ["look at this", "and this"]
