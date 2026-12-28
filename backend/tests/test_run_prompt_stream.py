import asyncio
from types import SimpleNamespace

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, StreamEvent, SystemMessage, TextBlock, ThinkingBlock, ToolResultBlock, ToolUseBlock, UserMessage

from services import claude_runtime, cli_settings, sessions
from services.chat_list import hub
from tests.stand_ins import quiet_cli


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


def _raw(kind: str, **fields) -> StreamEvent:
    return StreamEvent("event", "session", {"type": kind, **fields}, None)


def _thinks(index: int, text: str) -> list[StreamEvent]:
    return [
        _raw("content_block_start", index=index, content_block={"type": "thinking", "thinking": ""}),
        *(_raw("content_block_delta", index=index, delta={"type": "thinking_delta", "thinking": part}) for part in ("", text)),
        _edge("content_block_stop", index),
    ]


THOUGHT = [
    _raw("message_start", message={"id": "one"}),
    *_thinks(0, "Checking the totals."),
    AssistantMessage([ThinkingBlock("Checking the totals.", "")], "model", message_id="one"),
    *_thinks(1, "I fix the formula."),
    AssistantMessage([ThinkingBlock("I fix the formula.", "")], "model", message_id="one"),
    _raw("message_delta", delta={"stop_reason": "end_turn"}, usage={"output_tokens_details": {"thinking_tokens": 69}}),
    _raw("message_start", message={"id": "two"}),
    *_thinks(0, "Another thought."),
    ResultMessage("success", 1, 1, False, 1, "session"),
]


POLLED = [
    _raw("message_start", message={"id": "one"}),
    _raw("message_delta", delta={"stop_reason": "tool_use"}),
    [{"kind": sessions.SCRIPT_CALL, "call": "poll_one", "message": "one", "description": None}],
    [{"kind": sessions.SCRIPT_ANSWER, "call": "poll_one", "eval": None}],
    _raw("message_start", message={"id": "two"}),
    *_thinks(0, "Still running."),
    AssistantMessage([ThinkingBlock("Still running.", "")], "model", message_id="two"),
    _raw("message_delta", delta={"stop_reason": "tool_use"}),
    [{"kind": sessions.SCRIPT_CALL, "call": "poll_two", "message": "two", "description": None}],
    _raw("message_start", message={"id": "three"}),
    _edge("content_block_start", 0),
    _delta(0, "Done."),
    ResultMessage("success", 1, 1, False, 1, "session"),
]


SCRIPTED = [
    _raw("message_start", message={"id": "one"}),
    _raw("message_delta", delta={"stop_reason": "tool_use"}),
    [
        {"kind": sessions.SCRIPT_CALL, "call": "script", "message": "one", "description": "Read the notes"},
        {"kind": sessions.SCRIPT_ANSWER, "call": "script", "eval": 1, "failed": False},
        {"kind": sessions.SCRIPT_CALL, "call": "poll", "message": "one", "description": None},
        {"kind": sessions.SCRIPT_ANSWER, "call": "poll", "eval": None, "failed": False},
    ],
    _raw("message_start", message={"id": "two"}),
    *_thinks(0, "Still running."),
    [{"kind": sessions.SCRIPT_SETTLED, "eval": 1, "ms": 5}],
    *_thinks(1, "Now it is over."),
    _edge("content_block_start", 2),
    _delta(2, "Done."),
    ResultMessage("success", 1, 1, False, 1, "session"),
]


@pytest.fixture
def ask(monkeypatch, tmp_path):
    turn = []
    facts = []

    async def query(**kwargs):
        for message in turn:
            if isinstance(message, list):
                facts[:] = message
                for written in list(hub._followers):
                    written({"session"})
                await asyncio.sleep(0)
            else:
                yield message

    def scripts_written(project_key, session_id, offset):
        found = facts[:]
        facts.clear()
        return found, offset

    monkeypatch.setattr(sessions, "scripts_written", scripts_written)
    monkeypatch.setattr(claude_runtime, "query", query)
    quiet_cli(monkeypatch, tmp_path)

    async def asked(messages: list) -> list[dict]:
        turn[:] = messages
        events: list[dict] = []

        async def emit(event: dict) -> None:
            events.append(event)

        async for event in claude_runtime.run_prompt("hi", str(tmp_path), partial=True, emit=emit):
            events.append(event)
        assert [event for event in events if event["type"] == "error"] == []
        return events

    return asked


async def test_thinking_starts_with_its_block_and_says_when_it_goes_on(ask):
    told = [
        {key: value for key, value in event.items() if key != "type"}
        for event in await ask(THOUGHT)
        if event["type"] in ("thinking", "thinking_tokens")
    ]
    assert told == [
        {"text": ""}, {"text": ""}, {"text": "Checking the totals."},
        {"text": "", "more": True}, {"text": "", "more": True}, {"text": "I fix the formula.", "more": True},
        {"tokens": 69, "final": True},
        {"text": ""}, {"text": ""}, {"text": "Another thought."},
    ]


async def test_waiting_says_whether_claude_rests_on_its_script_or_already_answers(ask, monkeypatch):
    monkeypatch.setattr(cli_settings, "get", lambda key: key == "code_mode")
    told = [(event["kind"], event.get("resting")) for event in await ask(POLLED) if event["type"] == "status"]
    assert told == [("waiting", True), ("waiting", False), ("ok", None), ("waiting", True), ("waiting", False), ("ok", None)]


async def test_waiting_lasts_while_a_script_runs_and_ends_with_it_while_claude_thinks(ask, monkeypatch):
    monkeypatch.setattr(cli_settings, "get", lambda key: key == "code_mode")
    told = [
        event["kind"] if event["type"] == "status" else event["type"]
        for event in await ask(SCRIPTED)
        if event["type"] in ("status", "program", "tool_result", "thinking_time", "assistant_text")
    ]
    assert told == ["waiting", "waiting", "program", "thinking_time", "tool_result", "ok", "thinking_time", "assistant_text"]


async def test_the_task_list_changes_when_its_call_ends_and_only_if_it_worked(ask):
    done = [{"content": "Fix it", "status": "completed", "activeForm": "Fixing it"}]
    turn = [
        AssistantMessage([ToolUseBlock("slow", "Bash", {"command": "make"}), ToolUseBlock("list", "TodoWrite", {"todos": done})], "model", message_id="one"),
        AssistantMessage([ToolUseBlock("good", "TaskUpdate", {"taskId": "1", "status": "completed"})], "model", message_id="one"),
        AssistantMessage([ToolUseBlock("bad", "TaskUpdate", {"taskId": "2", "status": "completed"})], "model", message_id="one"),
        UserMessage([ToolResultBlock("slow", "ok")]),
        UserMessage([ToolResultBlock("list", "ok")]),
        UserMessage([ToolResultBlock("good", "ok")]),
        UserMessage([ToolResultBlock("bad", "gone", True)]),
        ResultMessage("success", 1, 1, False, 1, "session"),
    ]
    told = [(event["type"], event.get("tool_use_id") or event.get("id")) for event in await ask(turn) if event["type"] in ("tool_result", "todos", "task")]
    assert told == [("tool_result", "slow"), ("tool_result", "list"), ("todos", None), ("tool_result", "good"), ("task", "1"), ("tool_result", "bad")]


async def test_a_script_that_asks_for_a_permission_shows_its_call_inside_and_an_interruption_ends_it(ask, monkeypatch):
    monkeypatch.setattr(cli_settings, "get", lambda key: key == "code_mode")
    call = {"kind": sessions.SCRIPT_CALL, "call": "script", "message": "one", "description": "Write it"}
    turn = [
        _raw("message_start", message={"id": "one"}),
        AssistantMessage([ToolUseBlock("toolu_cc_a", "Write", {"file_path": "/x", "content": "one"})], "claude-opus", message_id="one"),
        [call],
        UserMessage([TextBlock("[Request interrupted by user for tool use]")]),
        ResultMessage("error_during_execution", 1, 1, True, 1, "session"),
    ]
    told = [event for event in await ask(turn) if event["type"] in ("program", "file_change", "tool_result")]
    script = claude_runtime.program_id("script")
    assert [(event["type"], event.get("parent")) for event in told] == [("program", None), ("file_change", script), ("tool_result", None)]
    assert (told[-1]["tool_use_id"], told[-1]["is_error"]) == (script, True)


@pytest.mark.parametrize("free, lost, told", [(0, True, 1), (1 << 40, True, 1), (0, False, 1), (1 << 40, False, 0)])
async def test_a_full_disk_is_told_once(ask, monkeypatch, free, lost, told):
    monkeypatch.setattr(claude_runtime.shutil, "disk_usage", lambda _path: SimpleNamespace(free=free))
    left = SystemMessage("session_writes_lost", {"error_code": "ENOSPC", "lost": ["transcript"]})
    events = await ask([*TURN, *([left] if lost else [])])
    assert [event["key"] for event in events if event["type"] == "notice"] == ["disk_full"] * told


async def test_a_turn_ends_well_before_claude_has_its_projects_folder(ask, monkeypatch, tmp_path):
    monkeypatch.setattr(claude_runtime, "CLAUDE_PROJECTS_DIR", str(tmp_path / "home" / "projects"))
    assert (await ask(TURN))[-1]["type"] == "result"


async def test_text_streams_past_each_reply_and_keeps_agents_apart(ask):
    texts: dict[str | None, str] = {}
    for event in await ask(TURN):
        if event["type"] == "assistant_text":
            texts[event.get("parent")] = texts.get(event.get("parent"), "") + event["text"]
    assert texts =={None: "First ```py\nx = 1\n```\nSecond reply", "agent": "Agent [a] says"}
