from types import SimpleNamespace

import pytest

from schemas.chat_events import CHAT_EVENT
from services import acp_events, claude_runtime, event_rows, sessions, stopped_calls

REJECTED = (
    "The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, the new_string "
    "was NOT written to the file). STOP what you are doing and wait for the user to tell you how to proceed."
)
CUT = {"is_error": True, "stopped": "interrupted"}
DENIED = {"is_error": True, "stopped": "denied"}


def _failure(text: str) -> dict:
    return claude_runtime._errored({"is_error": True, "content": text})


@pytest.mark.parametrize("text", [
    REJECTED,
    "The user doesn't want to take this action right now. STOP what you are doing and wait for the user to tell you how to proceed.",
    "Still running when the code stopped, so it gave no result. It may have run in part or in full.",
    "[Tool call interrupted: the session ended before this call's result was recorded, so its outcome is unknown.]",
    "Interrupted",
])
def test_a_call_cut_short_is_no_failure_and_shows_no_text_meant_for_claude(text):
    assert _failure(text) == CUT
    assert claude_runtime._shown_result(text, CUT) == ""


@pytest.mark.parametrize("text", [
    f"{REJECTED.split(' STOP')[0]} To tell you how to proceed, the user said:\nuse the other file",
    "User declined",
    "Permission to use Bash with command rm has been denied.",
    "Permission for this action was denied by the Claude Code auto mode classifier. Reason: risky",
    claude_runtime._KEY_REQUIRED,
    claude_runtime._OTHER_SHARED.format(stale="/a/shared", shared="/b/shared"),
])
def test_a_call_nobody_let_run_is_denied_and_keeps_its_reason(text):
    assert _failure(text) == DENIED
    assert claude_runtime._shown_result(text, DENIED) == text


@pytest.mark.parametrize("text", ["Exit code 1\nInterrupted", "Error: Interrupted system call", "Permission denied (publickey).", ""])
def test_a_call_that_failed_still_fails(text):
    assert _failure(text) == {"is_error": True}


def test_a_hook_that_refused_is_told_apart():
    assert _failure("PreToolUse:Bash hook error: not here") == {"is_error": True, "blocked_by": "PreToolUse"}


def test_a_call_reads_the_same_live_and_in_the_rows_kept_of_a_turn():
    block = type("ToolResultBlock", (), {})()
    block.tool_use_id, block.content, block.is_error = "call", REJECTED, True
    event = claude_runtime._blocks_to_events(SimpleNamespace(content=[block], message_id="m"), sessions.Thoughts())[0]
    assert {key: event.get(key) for key in CUT} == CUT and event["content"] == ""
    CHAT_EVENT.validate_python(event)
    rows = event_rows.rows_of([{"type": "tool_use", "id": "call", "name": "Bash"}, event])
    assert {key: rows[0].get(key) for key in CUT} == CUT


def _reader(cancelled: bool) -> acp_events.UpdateReader:
    async def share(*_):
        return None

    return acp_events.UpdateReader(share, lambda *_: None, lambda: "project", lambda: cancelled)


def _call(status: str, ident: str = "run", **fields) -> dict:
    return {"sessionUpdate": "tool_call_update", "toolCallId": ident, "kind": "execute", "title": "sleep 9", "status": status, **fields}


async def test_an_agent_told_to_stop_leaves_its_calls_cut_short():
    reader = _reader(True)
    await reader.events(_call("in_progress"), False)
    await reader.events(_call("in_progress", "late"), False)
    assert (await reader.events(_call("failed"), False))[-1] == {"type": "tool_result", "tool_use_id": "run", "content": "", **CUT}
    assert reader.cut_short() == [{"type": "tool_result", "tool_use_id": "late", **CUT}]
    assert reader.cut_short() == []


@pytest.mark.parametrize("option, told", [("reject_once", DENIED), ("allow_once", {"is_error": True})])
async def test_an_agent_refused_a_permission_shows_it_denied(option, told):
    reader = _reader(False)
    await reader.events(_call("pending"), False)
    acp_events.deny({"toolCall": {"toolCallId": "run"}}, acp_events.PERMISSION_IDS[option], reader.tools)
    result = (await reader.events(_call("failed"), False))[-1]
    assert {key: value for key, value in result.items() if key in ("is_error", "stopped")} == told
