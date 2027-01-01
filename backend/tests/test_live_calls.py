import asyncio
from types import SimpleNamespace

import pytest

from schemas.chat_events import CHAT_EVENT
from services import accounts, claude_runtime, live_sessions, settings_store, tool_calls, visibility
from services.chat_list import hub
from services.live_calls import LiveCalls

SIMPLE = {
    "simple": True, "thinking": "off", "tool_use": "off", "file_change": "off",
    "hooks": "off", "notices": "off", "compact": "full", "tokens": False, "timings": False,
}


def _call(call: str, parent: str | None = None, kind: str = "tool_use", **fields) -> dict:
    return {"type": kind, "id": call, **({"parent": parent} if parent else {}), **fields}


def _result(call: str, parent: str | None = None) -> dict:
    return {"type": "tool_result", "tool_use_id": call, **({"parent": parent} if parent else {})}


def _shown(calls: LiveCalls) -> tuple[list[str], list[str]]:
    event = calls.event()
    return event["running"], event["waiting"]


def test_a_call_runs_from_its_start_to_its_result():
    calls = LiveCalls()
    assert calls.follow(_call("a"), False, ()) is True
    assert calls.follow(_call("b"), True, ()) is True
    assert _shown(calls) == (["a"], ["b"])
    assert calls.follow({"type": "assistant_text", "text": "x"}, False, ()) is False
    assert calls.follow(_result("a"), False, ()) is True
    assert calls.started("b") is True
    assert calls.started("b") is False
    assert _shown(calls) == (["b"], [])
    assert calls.follow(_result("unknown"), False, ()) is False


def test_the_end_of_the_turn_leaves_nothing_behind():
    for end in ("done", "interrupted"):
        calls = LiveCalls()
        calls.follow(_call("a"), False, ())
        calls.follow(_call("b"), True, ())
        assert calls.follow({"type": end}, False, ()) is True
        assert _shown(calls) == ([], [])


def test_an_agent_takes_its_own_calls_with_it():
    calls = LiveCalls()
    calls.follow(_call("agent", kind="agent"), False, ())
    calls.follow(_call("inner", "agent", kind="agent"), False, ())
    calls.follow(_call("deep", "inner"), False, ())
    calls.follow(_call("other"), False, ())
    calls.follow(_result("agent"), False, ())
    assert _shown(calls) == (["other"], [])


def test_a_background_agent_keeps_its_calls_past_the_turn():
    calls, background = LiveCalls(), {"agent": {}}
    calls.follow(_call("agent", kind="agent"), False, background)
    calls.follow(_call("inner", "agent"), False, background)
    calls.follow(_call("mine"), False, background)
    calls.follow(_result("agent"), False, background)
    calls.follow({"type": "agent_result", "id": "agent", "status": "async_launched"}, False, background)
    calls.follow({"type": "done"}, False, background)
    assert _shown(calls) == (["inner"], [])
    calls.follow(_call("next", "agent"), False, background)
    calls.follow({"type": "agent_result", "id": "agent", "status": "completed"}, False, background)
    assert _shown(calls) == ([], [])


def test_a_script_described_after_it_ended_does_not_run_again():
    calls = LiveCalls()
    calls.follow(_call("script", kind="program", name="Script"), False, ())
    calls.follow(_result("script"), False, ())
    assert calls.follow(_call("script", kind="program", name="Script", description="late"), False, ()) is False
    assert _shown(calls) == ([], [])


@pytest.mark.parametrize(
    ("account", "screened", "answered"),
    [(None, False, True), ("custom", False, False), (None, True, False)],
)
def test_claude_answers_queued_messages_unless_a_provider_or_a_mod_prevents_it(monkeypatch, account, screened, answered):
    monkeypatch.setattr(settings_store, "get", lambda key: key == "quick_reply")
    monkeypatch.setattr(accounts, "resolve", lambda found: found or "primary")
    monkeypatch.setattr(accounts, "provider_for", lambda found: {"base_url": "https://models.example"} if found == "custom" else {})
    chat = live_sessions.LiveSession("channel", SimpleNamespace(session_id=None, cwd=None, account=account, agent=None, media=None))
    chat._prompts_screened = screened
    assert chat.quick_replies is answered


@pytest.fixture
async def session(monkeypatch):
    monkeypatch.setattr(accounts, "resolve", lambda account: account)
    monkeypatch.setattr(hub, "set_activity", lambda *args: None)
    live = live_sessions.LiveSession("channel", SimpleNamespace(session_id=None, cwd=None, account=None, agent=None))
    live._worker = asyncio.create_task(asyncio.Event().wait())
    yield live
    live._worker.cancel()


def _sink(received: list[dict]):
    async def sink(event: dict) -> None:
        CHAT_EVENT.validate_python(event)
        received.append(event)

    return sink


def _told(received: list[dict]) -> list[tuple[list[str], list[str]]]:
    return [(event["running"], event["waiting"]) for event in received if event["type"] == "calls"]


async def _held(session, call: str, **fields) -> None:
    tool_calls.remember(call, waiting=True)
    await session._emit(_call(call, waiting=True, **fields))


async def _turn_comes(session, call: str) -> None:
    await claude_runtime._start_report(session._emit)({}, call, None)


async def test_every_socket_is_told_only_when_the_calls_change(session):
    received: list[dict] = []
    await session.attach(_sink(received))
    await session._emit(_call("a", name="Bash", input="ls"))
    await _held(session, "b", name="Bash", input="pwd")
    await session._emit({"type": "assistant_text", "text": "meanwhile"})
    await session._emit(_result("a"))
    await _turn_comes(session, "b")
    await _turn_comes(session, "b")
    await session._emit(_result("b"))
    assert _told(received) == [([], []), (["a"], []), (["a"], ["b"]), ([], ["b"]), (["b"], []), ([], [])]
    kinds = [event["type"] for event in received]
    assert kinds.index("tool_use") == kinds.index("calls", kinds.index("calls") + 1) + 1
    assert "tool_started" not in kinds
    assert not any("waiting" in event for event in received if event["type"] == "tool_use")


async def test_an_edit_waits_runs_and_ends_like_any_other_call(session):
    received: list[dict] = []
    await session.attach(_sink(received))
    await session._emit(_call("a", name="Bash", input="ls"))
    await _held(session, "b", kind="file_change", name="Write", path="/x")
    await session._emit(_result("a"))
    await _turn_comes(session, "b")
    await session._emit(_result("b"))
    assert _told(received) == [([], []), (["a"], []), (["a"], ["b"]), ([], ["b"]), (["b"], []), ([], [])]


async def test_a_call_whose_output_still_grows_keeps_running(session):
    received: list[dict] = []
    await session.attach(_sink(received))
    await session._emit(_call("a", name="Execute", input="make"))
    await session._emit({**_result("a"), "content": "one", "partial": True})
    await session._emit({**_result("a"), "content": "one two"})
    assert _told(received) == [([], []), (["a"], []), ([], [])]
    assert not any("partial" in event for event in received)


def _runs(call: str, agent: bool = False) -> dict:
    return {"type": "task_running", "id": call, "task": f"task-{call}", "agent": agent, "description": call}


async def _listed(session, *calls: str) -> None:
    await session._emit({"type": "background_tasks", "ids": [f"task-{call}" for call in calls]})


async def test_a_command_keeps_running_when_a_background_one_ends(session):
    received: list[dict] = []
    await session._emit(_call("back", name="Bash", input="sleep 9"))
    await session._emit(_runs("back"))
    await _listed(session, "back")
    await session._emit(_result("back"))
    await session.attach(_sink(received))
    await session._emit(_call("front", name="Bash", input="make"))
    await session._emit(_runs("front"))
    await _listed(session)
    assert _told(received) == [([], []), (["front"], [])]
    assert list(session._background) == ["front"]
    await session._emit(_result("front"))
    await _listed(session)
    assert _told(received)[-1] == ([], [])
    assert session._background == {}


async def test_an_agent_that_is_gone_takes_what_it_was_running_along(session):
    await session._emit(_call("agent", kind="agent", description="look"))
    await session._emit(_runs("agent", agent=True))
    await session._emit(_result("agent"))
    await session._emit(_call("inner", parent="agent", name="Bash", input="make"))
    await session._emit(_runs("inner"))
    await _listed(session, "agent")
    assert list(session._background) == ["agent", "inner"]
    await _listed(session)
    assert session._background == {}
    assert _shown(session._calls) == ([], [])


async def test_a_chat_opened_mid_call_knows_what_runs(session):
    await session._emit(_call("a", name="Bash", input="du -sh"))
    await _held(session, "b", name="Bash", input="ls")
    for last_seq, by_session in ((0, True), (2, False), (99, False)):
        received: list[dict] = []
        await session.attach(_sink(received), last_seq=last_seq, since_committed=by_session)
        assert _told(received) == [(["a"], ["b"])]
        assert received[0]["type"] == "calls"


async def test_a_message_removed_from_the_queue_is_told_apart_from_a_sent_one(session):
    received: list[dict] = []
    await session.attach(_sink(received))
    await session.enqueue("message", "look at this", ["shared/photo.png"])
    assert await session.cancel_queued("message")
    [gone] = [event for event in received if event["type"] == "dequeued"]
    assert (gone["ids"], gone["text"], gone["dropped"]) == (["message"], "", True)
    assert session.queued_items() == []


async def test_simple_mode_names_a_held_call_when_its_turn_comes(session):
    received: list[dict] = []
    await session.attach(visibility.sink_for(_sink(received), {"prefs": SIMPLE}), prefs={"prefs": SIMPLE})
    await session._emit(_call("a", name="Bash", input="command: ls"))
    await _held(session, "c", name="Read", input="file_path: /x")
    assert [event.get("tool") for event in received if event["type"] == "working"] == ["Bash"]
    await session._emit(_result("a"))
    await _turn_comes(session, "c")
    working = [event for event in received if event["type"] == "working"]
    assert [event.get("tool") for event in working] == ["Bash", "Read"]
    assert len({event["id"] for event in working}) == 1
