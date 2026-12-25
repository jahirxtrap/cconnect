import claude_agent_sdk
from claude_agent_sdk import ResultMessage
from claude_agent_sdk._internal.message_parser import parse_message

from services import claude_runtime, control_requests
from tests.stand_ins import quiet_cli

SESSION = "11111111-0000-4000-8000-000000000000"
WRITTEN = "2026-01-01T00:00:00.000Z"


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

    monkeypatch.setattr(claude_agent_sdk, "query", answering)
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


async def test_a_joined_message_put_back_in_the_queue_can_go_alone(monkeypatch, tmp_path):
    def back(waiting):
        first, second = waiting
        taken = [_echo(first, "one"), _state(first, "started"), _state(second, "started")]
        return [*taken, _state(first, "queued"), _state(second, "queued"), _state(first, "started")]

    assert await _taken(monkeypatch, tmp_path, ["one", "two"], back) == [(["1", "2"], "one\ntwo"), (["1"], "one")]
