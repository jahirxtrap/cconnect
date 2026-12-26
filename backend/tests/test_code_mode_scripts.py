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


def _dispatched(call: str, number: int) -> dict:
    return _fact(sessions.SCRIPT_ANSWER, call=call, eval=number, failed=False)


def _answered(call: str, failed: bool = False) -> dict:
    return _fact(sessions.SCRIPT_ANSWER, call=call, eval=None, failed=failed)


def _delivered(number: int, failed: bool = False, call: str = "toolu_poll") -> dict:
    return _fact(sessions.SCRIPT_DELIVERED, call=call, eval=number, failed=failed)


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
    ended = programs.written([_answered(REPL_LONG)])
    assert [event["tool_use_id"] for event in ended] == [LONG]
    assert programs.written([_answered("toolu_poll")]) == []


def test_scripts_asked_for_together_run_in_turns():
    programs = claude_runtime._Programs()
    shown = programs.written([_call(REPL_LONG, "First"), _dispatched(REPL_LONG, 1), _call(REPL_SHORT, "Second"), _dispatched(REPL_SHORT, 2)])
    assert [(event["id"], event.get("waiting")) for event in shown] == [(LONG, None), (SHORT, True)]
    ended = programs.written([_fact(sessions.SCRIPT_SETTLED, eval=1, ms=9)])
    assert ended == [{"type": "tool_result", "tool_use_id": LONG, "ms": 9}, {"type": "tool_started", "id": SHORT}]


def test_a_script_runs_beside_one_the_cli_let_go():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _dispatched(REPL_LONG, 1), _call(REPL_SHORT), _dispatched(REPL_SHORT, 2)])
    assert programs.written([_fact(sessions.SCRIPT_STATUS, running=[1], beside=[])]) == []
    assert programs.written([_fact(sessions.SCRIPT_STATUS, running=[1, 2], beside=[1])]) == [{"type": "tool_started", "id": SHORT}]
    programs.written([_fact(sessions.SCRIPT_SETTLED, eval=2, ms=5)])
    assert "waiting" not in programs.written([_call("toolu_third")])[0]


def test_nobody_is_told_of_turns_when_no_chat_follows_them():
    programs = claude_runtime._Programs(followed=False)
    shown = programs.written([_call(REPL_LONG), _dispatched(REPL_LONG, 1), _call(REPL_SHORT), _dispatched(REPL_SHORT, 2)])
    assert not any("waiting" in event for event in shown)
    assert [event["type"] for event in programs.written([_fact(sessions.SCRIPT_SETTLED, eval=1, ms=9)])] == ["tool_result"]


def test_an_interruption_cuts_short_every_script_claude_has_not_heard_from():
    programs = claude_runtime._Programs()
    programs.written([_call("toolu_read"), _dispatched("toolu_read", 1), _call(REPL_LONG), _dispatched(REPL_LONG, 2), _call(REPL_SHORT), _dispatched(REPL_SHORT, 3)])
    programs.written([_fact(sessions.SCRIPT_SETTLED, eval=1, ms=5), _call("toolu_poll", None), _delivered(1), _fact(sessions.SCRIPT_SETTLED, eval=2, ms=7)])
    cut = programs.stopped()
    assert [(event["tool_use_id"], event["stopped"]) for event in cut] == [(LONG, "interrupted"), (SHORT, "interrupted")]
    assert programs.written([_fact(sessions.SCRIPT_STOPPED), _fact(sessions.SCRIPT_SETTLED, eval=3, ms=None)]) == []
    assert programs.finish() == []


def test_a_script_that_failed_says_so_with_its_error_inside():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _dispatched(REPL_LONG, 1), _call(REPL_SHORT), _dispatched(REPL_SHORT, 2), _call("toolu_poll", None)])
    programs.written([_fact(sessions.SCRIPT_SETTLED, eval=1, ms=5)])
    told = programs.written([_delivered(1, failed=True), _fact(sessions.SCRIPT_RAISED, call="repl-error-1"), _fact(sessions.SCRIPT_ERROR, call="repl-error-1", text="Error: gone")])
    assert told == [
        {"type": "tool_result", "tool_use_id": LONG, "is_error": True},
        {"type": "tool_use", "id": "repl-error-1", "name": "Script", "mcp": False, "input": "", "parent": LONG},
        {"type": "tool_result", "tool_use_id": "repl-error-1", "content": "Error: gone", "is_error": True, "parent": LONG},
    ]


def test_a_script_answered_with_its_error_fails_as_it_ends():
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG)])
    ended = programs.written([_answered(REPL_LONG, failed=True)])
    assert [(event["tool_use_id"], event["is_error"]) for event in ended] == [(LONG, True)]


def test_a_call_that_asks_for_a_permission_shows_under_the_script_running():
    write = {"type": "file_change", "id": "toolu_cc_a"}
    programs = claude_runtime._Programs()
    programs.written([_call(REPL_LONG), _dispatched(REPL_LONG, 1), _call(REPL_SHORT), _dispatched(REPL_SHORT, 2)])
    assert programs.place([write], ahead=True) == [{**write, "parent": LONG}]
    assert programs.place_result(_result("toolu_cc_a")) == [{**_result("toolu_cc_a"), "parent": LONG}]
    early = claude_runtime._Programs()
    assert early.place([write], ahead=True) == []
    assert early.written([_call(REPL_LONG)])[1:] == [{**write, "parent": LONG}]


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
        ("tool_use", LONG), ("tool_result", LONG), ("tool_use", LONG), ("tool_result", None), ("tool_started", None),
    ]
    assert (shown[-2]["tool_use_id"], shown[-1]["id"]) == (LONG, SHORT)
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
        _dispatched(REPL_LONG, 3),
        _fact(sessions.SCRIPT_CALL, call="toolu_poll", message="m1", description=None),
        _fact(sessions.SCRIPT_SETTLED, eval=3, ms=51151),
        _fact(sessions.SCRIPT_SETTLED, eval=4, ms=None),
        _fact(sessions.SCRIPT_RAN, call="toolu_cc_a", script=REPL_LONG),
        _fact(sessions.SCRIPT_RAN, call="repl_b", script=None),
    ]
    assert sessions.scripts_written("project", "session", offset) == ([], offset)


def test_a_text_that_only_looks_like_a_script_result_is_left_alone():
    looks = [
        '<event kind="repl-eval" eval="\u00b2" ms="\u00b2">x</event>',
        f'<event kind="repl-eval" eval="{"9" * 5000}">x</event>',
        '<event kind="repl-eval" eval="1">never closed',
        '<event kind="repl-eval" ' * 20_000,
        '<event kind="repl-eval" eval="1">' * 20_000,
        f"(dispatched #{'9' * 5000})",
    ]
    for text in looks:
        answer = _answer("r1", None, "toolu_poll", text)
        queued = {"type": "queue-operation", "operation": "enqueue", "content": text}
        facts = sessions._script_facts(answer, frozenset({"Poll"}), "Poll") + sessions._script_facts(queued, frozenset(), "Poll")
        assert [fact for fact in facts if fact["kind"] == sessions.SCRIPT_DELIVERED] == []
        assert all(fact.get("eval") in (None, 1) for fact in facts)


def test_a_script_result_is_found_among_other_events():
    text = '<event kind="note">a <event kind="repl-eval" eval="7" status="lost">b</event> <event kind="repl-eval" eval="8">c</event>'
    assert sessions._script_deliveries(text, "toolu_poll") == [_delivered(7, failed=True), _delivered(8)]


def test_the_transcript_tells_what_waits_what_was_heard_and_what_failed(tmp_path, monkeypatch):
    status = (
        '<event kind="repl-status" at="2026-12-23T15:46:33.128Z" pending="3">no output yet: 3 evals pending: #25 running for 30s '
        "(detached: later evals run beside it); #27 running for 0s, and its Bash call hasn&#39;t started after 0s; #28 waiting for its turn.</event>"
    )
    failed = '<event nonce="n" kind="repl-eval" at="x" eval="1" ms="9" status="settled">\n<log>one</log>\n<error>Error: gone\n</error></event>'
    heard = '<event nonce="n" kind="repl-eval" at="x" eval="2" ms="9" status="settled">\n<log>&lt;error&gt; in a log</log></event>'
    lines = [
        {"type": "queue-operation", "operation": "enqueue", "content": status},
        _answer("r1", None, "toolu_poll", f"{failed}\n{heard}"),
        {"type": "attachment", "attachment": {"type": "poll_events", "envelopes": ['<event nonce="n" kind="repl-eval" eval="3" status="lost"></event>']}},
        _ran("v1", None, "repl-error-1", "REPL", None),
        _answer("v2", "v1", "repl-error-1", "Error: gone", isVirtual=True, flags={"is_error": True}),
        _entry("u2", None, "user", [{"type": "text", "text": "[Request interrupted by user for tool use]"}]),
    ]
    file = tmp_path / "session.jsonl"
    file.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda project_key, session_id: file)
    assert sessions.scripts_written("project", "session", 0)[0] == [
        _fact(sessions.SCRIPT_STATUS, running=[25, 27], beside=[25]),
        _answered("toolu_poll"),
        _delivered(1, failed=True),
        _delivered(2),
        _delivered(3, failed=True, call=None),
        _fact(sessions.SCRIPT_RAISED, call="repl-error-1"),
        _fact(sessions.SCRIPT_ERROR, call="repl-error-1", text="Error: gone"),
        _fact(sessions.SCRIPT_STOPPED),
    ]


def _entry(uuid, parent, role, content, **fields):
    return {"type": role, "uuid": uuid, "parentUuid": parent, "message": {"role": role, "id": fields.pop("message", None), "content": content}, **fields}


def _ran(uuid, parent, call, name, script=REPL_SHORT):
    return _entry(uuid, parent, "assistant", [{"type": "tool_use", "id": call, "name": name, "input": {}}], isVirtual=True, **({"ranByToolUseId": script} if script else {}))


def _answer(uuid, parent, call, content="", **fields):
    return _entry(uuid, parent, "user", [{"type": "tool_result", "tool_use_id": call, "content": content, **fields.pop("flags", {})}], **fields)


def _script(uuid, parent, call, description):
    return _entry(uuid, parent, "assistant", [{"type": "tool_use", "id": call, "name": "REPL", "input": {"code": "x", "description": description}}], message=f"m-{call}")


def _reopened(tmp_path, monkeypatch, lines) -> list[dict]:
    db.init_db()
    file = tmp_path / "session.jsonl"
    file.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda *_: file)
    return sessions.get_session_messages("project", "session", visibility.EVERYTHING)


def test_a_reopened_chat_marks_the_script_that_failed_and_not_the_one_beside_it(tmp_path, monkeypatch):
    delivered = '<event nonce="n" kind="repl-eval" eval="1" ms="9" status="settled">\n<error>Error: gone</error></event>'
    rows = _reopened(tmp_path, monkeypatch, [
        _entry("u1", None, "user", "Go"),
        _script("a1", "u1", REPL_LONG, "First"),
        _answer("r1", "a1", REPL_LONG, "(dispatched #1)"),
        _script("a2", "r1", REPL_SHORT, "Second"),
        _answer("r2", "a2", REPL_SHORT, "(dispatched #2)"),
        _entry("a3", "r2", "assistant", [{"type": "tool_use", "id": "toolu_poll", "name": "Poll", "input": {}}], message="m3"),
        _answer("r3", "a3", "toolu_poll", delivered),
        _ran("v1", "r3", "repl-error-1", "REPL", None),
        _answer("v2", "v1", "repl-error-1", "Error: gone", isVirtual=True, flags={"is_error": True}),
        _entry("a4", "v2", "assistant", [{"type": "text", "text": "Done"}], message="m4"),
    ])
    assert [(row["description"], row.get("is_error")) for row in rows if row["type"] == "program"] == [("First", True), ("Second", None)]
    assert [(row["parent"], row["result"]) for row in rows if row["type"] == "tool_use"] == [(LONG, "Error: gone")]


def test_a_reopened_chat_marks_every_script_an_interruption_cut_short(tmp_path, monkeypatch):
    rows = _reopened(tmp_path, monkeypatch, [
        _entry("u1", None, "user", "Go"),
        _script("a1", "u1", REPL_LONG, "First"),
        _answer("r1", "a1", REPL_LONG, "(dispatched #1)"),
        _entry("u2", "r1", "user", [{"type": "text", "text": "[Request interrupted by user for tool use]"}]),
        _entry("u3", "u2", "user", "Again"),
        _script("a2", "u3", REPL_SHORT, "Second"),
        _answer("r2", "a2", REPL_SHORT, "<repl-output>ok</repl-output>"),
        _entry("a3", "r2", "assistant", [{"type": "text", "text": "Done"}], message="m3"),
    ])
    assert [(row["description"], row.get("stopped")) for row in rows if row["type"] == "program"] == [("First", "interrupted"), ("Second", None)]


def test_a_script_whose_error_is_the_interruption_was_cut_short():
    programs = claude_runtime._Programs()
    delivered = '<event nonce="n" kind="repl-eval" eval="1" ms="9" status="settled">\n<error>Interrupted\nat x</error></event>'
    programs.written([_call(REPL_LONG), _dispatched(REPL_LONG, 1), _call("toolu_poll", None), _fact(sessions.SCRIPT_SETTLED, eval=1, ms=9)])
    told = programs.written([
        *sessions._script_deliveries(delivered, "toolu_poll"),
        _fact(sessions.SCRIPT_RAISED, call="repl-error-1"),
        _fact(sessions.SCRIPT_ERROR, call="repl-error-1", text="Interrupted"),
    ])
    assert [(event["tool_use_id"], event["stopped"]) for event in told if event["type"] == "tool_result"] == [(LONG, "interrupted"), ("repl-error-1", "interrupted")]


def test_a_reopened_chat_shows_every_call_of_a_script_that_ran_beside_another(tmp_path, monkeypatch):
    rows = _reopened(tmp_path, monkeypatch, [
        _entry("u1", None, "user", "Go"),
        _entry("a1", "u1", "assistant", [{"type": "tool_use", "id": REPL_SHORT, "name": "REPL", "input": {"code": "x"}}], message="m1"),
        _entry("a2", "a1", "assistant", [{"type": "tool_use", "id": "toolu_poll", "name": "Poll", "input": {}}], message="m1"),
        _answer("r1", "a1", REPL_SHORT, "(dispatched #1)"),
        _ran("v1", "r1", "toolu_cc_a", "Bash"),
        _answer("v2", "v1", "toolu_cc_a", "one", isVirtual=True),
        _ran("v3", "v2", "repl_lookup", "describeTool", None),
        _answer("v4", "v3", "repl_lookup", isVirtual=True),
        _ran("v5", "v4", "repl_failed", "REPL", None),
        _answer("v6", "v5", "repl_failed", "Error: gone", isVirtual=True, flags={"is_error": True}),
        _answer("r2", "a2", "toolu_poll"),
        _entry("a3", "r2", "assistant", [{"type": "text", "text": "Done"}], message="m2"),
    ])
    assert [row["name"] for row in rows if row["type"] == "program"] == ["Script"]
    assert [(row["name"], row["parent"]) for row in rows if row["type"] == "tool_use"] == [("Bash", SHORT), ("describeTool", SHORT), ("Script", SHORT)]
    assert next(row for row in rows if row.get("id") == "repl_failed")["result"] == "Error: gone"
