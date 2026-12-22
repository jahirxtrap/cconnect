import json

from core import db
from services import claude_runtime, sessions, tool_calls, visibility

REPL_LONG = "toolu_long"
REPL_SHORT = "toolu_short"
LONG = claude_runtime.program_id(REPL_LONG)
SHORT = claude_runtime.program_id(REPL_SHORT)


def _fact(kind: str, **fields) -> dict:
    return {"kind": kind, **fields}


def _call(call: str, description: str | None = "") -> dict:
    return _fact(sessions.SCRIPT_CALL, call=call, message="msg", description=description)


def _use(call: str) -> dict:
    return {"type": "tool_use", "id": call, "name": "Bash", "input": "command: ping"}


def _result(call: str) -> dict:
    return {"type": "tool_result", "tool_use_id": call, "content": ""}


def test_a_script_runs_until_its_eval_settles_however_many_messages_pass():
    programs = claude_runtime._Programs()
    opened = programs.written([_call(REPL_LONG, "Long upload"), _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=1)])
    assert opened == [{"type": "program", "id": LONG, "name": "Script", "description": "Long upload"}]
    programs.message_started("next")
    assert programs.written([_call(REPL_SHORT, "Short listing"), _fact(sessions.SCRIPT_ANSWER, call=REPL_SHORT, eval=2)])[0]["id"] == SHORT
    closed = programs.written([_fact(sessions.SCRIPT_SETTLED, eval=2, ms=485)])
    assert closed == [{"type": "tool_result", "tool_use_id": SHORT, "ms": 485}]
    assert programs.written([_fact(sessions.SCRIPT_SETTLED, eval=1, ms=None)])[0]["tool_use_id"] == LONG
    assert programs.finish() == []


def test_a_script_that_settles_before_its_answer_is_written_ends_all_the_same():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=1)])
    assert programs.written([_fact(sessions.SCRIPT_SETTLED, eval=2, ms=21)]) == []
    shown = programs.written([_call(REPL_SHORT, "Quick look"), _fact(sessions.SCRIPT_ANSWER, call=REPL_SHORT, eval=2)])
    assert [event["type"] for event in shown] == ["program", "tool_result"]
    assert shown[1] == {"type": "tool_result", "tool_use_id": SHORT, "ms": 21}
    assert [event["tool_use_id"] for event in programs.finish()] == [LONG]


def test_a_call_that_never_dispatched_ends_its_script_at_once():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG)])
    ended = programs.written([_fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=None)])
    assert [event["tool_use_id"] for event in ended] == [LONG]
    assert programs.written([_fact(sessions.SCRIPT_ANSWER, call="toolu_poll", eval=None)]) == []


def test_calls_wait_for_the_transcript_to_name_their_script_and_keep_their_order():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=1)])
    programs.written([_call(REPL_SHORT), _fact(sessions.SCRIPT_ANSWER, call=REPL_SHORT, eval=2)])
    assert programs.place([_use("toolu_cc_a")]) == []
    assert programs.place_result(_result("toolu_cc_a")) == []
    assert programs.place([_use("toolu_cc_b")]) == []
    shown = programs.written([
        _fact(sessions.SCRIPT_SETTLED, eval=1, ms=9),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_a", script=REPL_LONG),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_b", script=REPL_LONG),
    ])
    assert [(event["type"], event.get("parent")) for event in shown] == [
        ("tool_use", LONG), ("tool_result", LONG), ("tool_use", LONG), ("tool_result", None),
    ]
    assert shown[-1]["tool_use_id"] == LONG
    assert programs.place_result(_result("toolu_cc_b")) == [{**_result("toolu_cc_b"), "parent": LONG}]
    assert programs.parent_of("toolu_cc_a") == LONG


def test_a_call_the_transcript_names_no_script_for_joins_the_latest_and_holds_nothing_back():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _call(REPL_SHORT)])
    assert programs.place([_use("toolu_cc_a"), _use("toolu_cc_lookup"), _use("toolu_cc_b")]) == []
    shown = programs.written([
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_a", script=REPL_LONG),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_lookup", script=None),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_b", script=REPL_SHORT),
    ])
    assert [(event["id"], event["parent"]) for event in shown] == [("toolu_cc_a", LONG), ("toolu_cc_lookup", LONG), ("toolu_cc_b", SHORT)]


def test_a_call_with_no_script_at_all_shows_as_it_came():
    programs = claude_runtime._Programs()
    programs.place([_use("toolu_cc_lookup")])
    assert programs.written([_fact(sessions.SCRIPT_RAN, call="toolu_cc_lookup", script=None)]) == [_use("toolu_cc_lookup")]


def test_a_script_holds_its_calls_and_edits_and_the_rest_shows_beside_it():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=1), _fact(sessions.SCRIPT_RAN, call="toolu_cc_a", script=REPL_LONG)])
    rows = [_use("toolu_cc_a"), {"type": "file_change", "id": "toolu_cc_a"}, {"type": "agent", "id": "toolu_cc_a"}, {"type": "shared"}]
    assert [event.get("parent") for event in programs.place(rows)] == [LONG, LONG, None, None]


def test_a_reopened_script_holds_the_same_rows():
    rows = sessions._StampedList()
    rows.cur_parent = LONG
    for kind in ("tool_use", "file_change", "tool_result", "agent", "program", "shared"):
        rows.append({"type": kind})
    assert [item.get("parent") for item in rows] == [LONG, LONG, LONG, None, None, None]


def test_a_sent_message_shows_as_a_row_of_its_own():
    assert claude_runtime._tool_naming("SendMessage")["standalone"]
    assert not claude_runtime._tool_naming("Bash")["standalone"]


def test_the_end_of_the_turn_shows_what_was_held_and_closes_every_script():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=1)])
    programs.place([_use("toolu_cc_a")])
    ended = programs.finish()
    assert [event["type"] for event in ended] == ["tool_use", "tool_result"]
    assert "parent" not in ended[0]
    assert ended[1]["tool_use_id"] == LONG


def test_a_step_a_script_waits_on_is_no_background_task_until_it_moves_there():
    programs = claude_runtime._Programs()
    started = {"task_id": "t1", "tool_use_id": "toolu_cc_step", "description": "ping", "is_backgrounded": False}
    assert programs.step("task_started", started) is None
    programs.written([_call(REPL_LONG)])
    assert programs.step("task_started", started) == []
    assert programs.step("task_progress", {"task_id": "t1"}) == []
    moved = programs.step("task_updated", {"task_id": "t1", "patch": {"is_backgrounded": True}})
    assert moved == [{"type": "task_running", "id": "toolu_cc_step", "task": "t1", "agent": False, "description": "ping"}]
    assert programs.step("task_notification", {"task_id": "t1", "tool_use_id": "toolu_cc_step"}) is None


def test_a_step_still_running_when_the_turn_ends_becomes_a_background_task():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG)])
    programs.step("task_started", {"task_id": "t1", "tool_use_id": "toolu_cc_late", "description": "sleep", "is_backgrounded": False})
    programs.step("task_started", {"task_id": "t2", "tool_use_id": "toolu_cc_done", "description": "ls", "is_backgrounded": False})
    assert programs.step("task_updated", {"task_id": "t2", "patch": {"status": "completed"}}) == []
    ended = programs.finish()
    assert [event["type"] for event in ended] == ["task_running", "tool_result"]
    assert ended[0]["id"] == "toolu_cc_late"


def test_shown_calls_and_backgrounded_tasks_stay_tasks():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG)])
    tool_calls.remember("toolu_shown_agent", tool="Agent")
    assert programs.step("task_started", {"task_id": "t1", "tool_use_id": "toolu_shown_agent", "is_backgrounded": False}) is None
    assert programs.step("task_started", {"task_id": "t2", "tool_use_id": "toolu_cc_bg", "is_backgrounded": True}) is None


def test_the_transcript_tells_calls_answers_runs_and_settled_evals(tmp_path, monkeypatch):
    file = tmp_path / "session.jsonl"
    lines = [
        {"type": "assistant", "message": {"id": "m1", "content": [{"type": "tool_use", "id": REPL_LONG, "name": "REPL", "input": {"code": "x", "description": " Long upload "}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": REPL_LONG, "content": "(dispatched #3)"}]}},
        {"type": "assistant", "message": {"id": "m1", "content": [{"type": "tool_use", "id": "toolu_poll", "name": "Poll", "input": {}}]}},
        {"type": "queue-operation", "operation": "enqueue", "content": '<event kind="repl-eval" at="2026-12-21T17:56:31.324Z" eval="3" ms="51151" status="settled"></event>'},
        {"type": "queue-operation", "operation": "enqueue", "content": '<event kind="repl-eval" at="2026-12-21T02:12:02.940Z" eval="4" status="lost">'},
        {"type": "assistant", "isVirtual": True, "ranByToolUseId": REPL_LONG, "message": {"model": "<synthetic>", "content": [{"type": "tool_use", "id": "toolu_cc_a", "name": "Bash", "input": {}}]}},
        {"type": "user", "isVirtual": True, "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_cc_a", "content": ""}]}},
        {"type": "assistant", "isVirtual": True, "hostHiddenToolUseIds": ["repl_b"], "message": {"model": "<synthetic>", "content": [{"type": "tool_use", "id": "repl_b", "name": "describeTool", "input": {}}]}},
    ]
    file.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda project_key, session_id: file)
    facts, offset = sessions.scripts_written("project", "session", 0)
    assert offset == file.stat().st_size
    assert facts == [
        _fact(sessions.SCRIPT_CALL, call=REPL_LONG, message="m1", description="Long upload"),
        _fact(sessions.SCRIPT_ANSWER, call=REPL_LONG, eval=3),
        _fact(sessions.SCRIPT_CALL, call="toolu_poll", message="m1", description=None),
        _fact(sessions.SCRIPT_SETTLED, eval=3, ms=51151),
        _fact(sessions.SCRIPT_SETTLED, eval=4, ms=None),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_a", script=REPL_LONG),
        _fact(sessions.SCRIPT_RAN, call="repl_b", script=None),
    ]
    assert sessions.scripts_written("project", "session", offset) == ([], offset)


def test_a_reopened_chat_shows_every_call_of_a_script_that_ran_beside_another(tmp_path, monkeypatch):
    def entry(uuid, parent, role, content, **fields):
        return {"type": role, "uuid": uuid, "parentUuid": parent, "message": {"role": role, "id": fields.pop("message", None), "content": content}, **fields}

    def ran(uuid, parent, call, name, script=REPL_SHORT):
        return entry(uuid, parent, "assistant", [{"type": "tool_use", "id": call, "name": name, "input": {}}], isVirtual=True, **({"ranByToolUseId": script} if script else {}))

    def answer(uuid, parent, call, content="", **fields):
        return entry(uuid, parent, "user", [{"type": "tool_result", "tool_use_id": call, "content": content, **fields.pop("flags", {})}], **fields)

    lines = [
        entry("u1", None, "user", "Go"),
        entry("a1", "u1", "assistant", [{"type": "tool_use", "id": REPL_SHORT, "name": "REPL", "input": {"code": "x"}}], message="m1"),
        entry("a2", "a1", "assistant", [{"type": "tool_use", "id": "toolu_poll", "name": "Poll", "input": {}}], message="m1"),
        answer("r1", "a1", REPL_SHORT, "(dispatched #1)"),
        ran("v1", "r1", "toolu_cc_a", "Bash"),
        answer("v2", "v1", "toolu_cc_a", "one", isVirtual=True),
        ran("v3", "v2", "repl_lookup", "describeTool", None),
        answer("v4", "v3", "repl_lookup", isVirtual=True),
        ran("v5", "v4", "repl_failed", "REPL", None),
        answer("v6", "v5", "repl_failed", "Error: gone", isVirtual=True, flags={"is_error": True}),
        answer("r2", "a2", "toolu_poll"),
        entry("a3", "r2", "assistant", [{"type": "text", "text": "Done"}], message="m2"),
    ]
    db.init_db()
    file = tmp_path / "session.jsonl"
    file.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda *_: file)
    rows = sessions.get_session_messages("project", "session", visibility.EVERYTHING)
    assert [row["name"] for row in rows if row["type"] == "program"] == ["Script"]
    assert [(row["name"], row["parent"]) for row in rows if row["type"] == "tool_use"] == [("Bash", SHORT), ("describeTool", SHORT), ("Script", SHORT)]
    assert next(row for row in rows if row.get("id") == "repl_failed")["result"] == "Error: gone"
