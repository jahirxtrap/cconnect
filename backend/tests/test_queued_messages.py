import json
from datetime import UTC, datetime

import pytest
from claude_agent_sdk import ResultMessage
from claude_agent_sdk._internal.message_parser import parse_message

from core import db
from services import claude_runtime, control_requests, sessions
from tests.stand_ins import quiet_cli

SESSION = "11111111-0000-4000-8000-000000000000"
WRITTEN = "2026-01-01T00:00:00.000Z"


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


def _state(uuid: str, state: str) -> dict:
    return {"type": "command_lifecycle", "command_uuid": uuid, "state": state, "session_id": SESSION}


def _echo(uuid: str, text: str, **told) -> dict:
    return {"type": "user", "uuid": uuid, "isReplay": True, "session_id": SESSION, "message": {"role": "user", "content": text}, **told}


async def _taken(monkeypatch, tmp_path, queued: list[str], frames) -> list[tuple[list[str], str]]:
    """The messages a chat shows as taken when the CLI, given the queue, answers with these frames."""
    quiet_cli(monkeypatch, tmp_path)

    async def answering(*, prompt, **_options):
        _seed, *waiting = [frame["uuid"] async for frame in prompt]
        for frame in frames(waiting):
            yield parse_message(control_requests.lifted(frame))
        yield ResultMessage("success", 1, 0, False, 1, SESSION)

    async def drain():
        for index, text in enumerate(queued, 1):
            yield {"id": str(index), "text": text}

    monkeypatch.setattr(claude_runtime, "query", answering)
    events = [event async for event in claude_runtime.run_prompt("first", str(tmp_path), drain=drain(), seed_id="0")]
    return [(event["ids"], event["text"]) for event in events if event["type"] == "taken"]


async def test_messages_the_cli_joins_are_taken_as_the_one_they_become(monkeypatch, tmp_path):
    def joined(waiting):
        return [_echo(waiting[0], "one"), _echo(waiting[1], "two"), *(_state(uuid, "started") for uuid in waiting)]

    assert await _taken(monkeypatch, tmp_path, ["one", "two", "three"], joined) == [(["1", "2", "3"], "one\ntwo\nthree")]


async def test_messages_the_cli_takes_apart_are_shown_apart(monkeypatch, tmp_path):
    def apart(waiting):
        return [*(_echo(uuid, "said", timestamp=WRITTEN) for uuid in waiting), *(_state(uuid, "started") for uuid in waiting)]

    assert await _taken(monkeypatch, tmp_path, ["one", "two"], apart) == [(["1"], "one"), (["2"], "two")]


@pytest.mark.parametrize("told_apart", [True, False])
async def test_a_message_sent_again_joined_to_the_next_is_shown_once(monkeypatch, tmp_path, told_apart):
    quiet_cli(monkeypatch, tmp_path)
    monkeypatch.setattr(sessions, "_project_dir", lambda _key: tmp_path)
    transcript = tmp_path / f"{SESSION}.jsonl"
    transcript.touch()

    def write(row: dict) -> None:
        with transcript.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"timestamp": datetime.now(UTC).isoformat(), "sessionId": SESSION, **row}, separators=(",", ":")) + "\n")

    async def answering(*, prompt, **_options):
        _seed, first, second = [frame["uuid"] async for frame in prompt]

        def told(frame):
            return parse_message(control_requests.lifted(frame))

        yield told({"type": "system", "subtype": "init", "session_id": SESSION})
        yield told(_state(first, "started"))
        write({"type": "attachment", "uuid": "alone", "attachment": {"type": "queued_command", "prompt": "one", "source_uuid": first}})
        yield told(_state(first, "queued"))
        if told_apart:
            yield told(_echo(first, "one"))
        yield told(_state(first, "started"))
        yield told(_state(second, "started"))
        write({"type": "user", "uuid": second, "mergedSendUuids": [first], "message": {"role": "user", "content": "one\ntwo"}})
        yield told(_state(second, "completed"))
        yield ResultMessage("success", 1, 0, False, 1, SESSION)

    async def drain():
        yield {"id": "1", "text": "one"}
        yield {"id": "2", "text": "two"}

    monkeypatch.setattr(claude_runtime, "query", answering)
    shown: dict[str, str] = {}
    async for event in claude_runtime.run_prompt("first", str(tmp_path), resume=SESSION, drain=drain(), seed_id="0"):
        for row in event.get("replaced", ()):
            shown.pop(row, None)
        if event["type"] == "dequeued" and event.get("uuid"):
            shown[event["uuid"]] = event["text"]
    assert list(shown.values()) == ["one\ntwo"]


def _queued(uuid: str, text: str, source: str | None = None) -> dict:
    return {"type": "attachment", "uuid": uuid, "attachment": {"type": "queued_command", "prompt": text, "source_uuid": source or uuid}}


def _typed(uuid: str, text: str, **told) -> dict:
    return {"type": "user", "uuid": uuid, "message": {"role": "user", "content": text}, **told}


@pytest.mark.parametrize(("rows", "shown"), [
    ([_typed("a", "hurry"), _queued("b", "hurry")], ["hurry", "hurry"]),
    ([_queued("a", "hurry", "sent"), _typed("sent", "hurry")], ["hurry"]),
    ([_queued("a", "one", "sent"), _typed("b", "one\ntwo", mergedSendUuids=["sent"])], ["one\ntwo"]),
])
def test_a_queued_message_leaves_the_history_only_when_it_was_sent_again(monkeypatch, tmp_path, rows, shown):
    monkeypatch.setattr(sessions, "_project_dir", lambda _key: tmp_path)
    written = [{"timestamp": WRITTEN, "sessionId": SESSION, **row} for row in rows]
    (tmp_path / f"{SESSION}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in written), encoding="utf-8")
    assert [row["text"] for row in sessions.get_session_messages("project", SESSION)] == shown


async def test_a_joined_message_put_back_in_the_queue_can_go_alone(monkeypatch, tmp_path):
    def back(waiting):
        first, second = waiting
        taken = [_echo(first, "one"), _state(first, "started"), _state(second, "started")]
        return [*taken, _state(first, "queued"), _state(second, "queued"), _state(first, "started")]

    assert await _taken(monkeypatch, tmp_path, ["one", "two"], back) == [(["1", "2"], "one\ntwo"), (["1"], "one")]
