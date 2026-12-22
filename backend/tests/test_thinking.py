import json
from types import SimpleNamespace

import pytest

from core import db
from services import sessions, visibility
from services.claude_runtime import _blocks_to_events, _stream_event_to_events
from services.event_rows import rows_of
from services.thinking import Thoughts

SUMMARY = "I'm checking the totals.\n\n"
NOTE = "The formula only adds the tax, so I fix it.\n\n"
WHOLE = f"{SUMMARY.strip()}\n\n{NOTE.strip()}"


class ThinkingBlock(SimpleNamespace):
    pass


def _entry(message_id, block, ms=None):
    usage = {"output_tokens_details": {"thinking_tokens": 218}}
    message = {"id": message_id, "role": "assistant", "content": [block], "usage": usage}
    return {"type": "assistant", "uuid": f"{message_id}-{block['type']}-{ms}", "message": message, **({"thinkingDurationMs": ms} if ms is not None else {})}


def _thinking(text):
    return {"type": "thinking", "thinking": text}


def _tool(name):
    return {"type": "tool_use", "id": name, "name": "Read", "input": {"file_path": name}}


@pytest.fixture
def read(tmp_path, monkeypatch):
    db.init_db()

    def written(entries, **prefs):
        previous = None
        lines = []
        for entry in entries:
            lines.append(json.dumps({**entry, "parentUuid": previous}))
            previous = entry["uuid"]
        file = tmp_path / "chat.jsonl"
        file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        monkeypatch.setattr(sessions, "_session_file", lambda *_: file)
        return [row for row in sessions.get_session_messages("project", "chat", {**visibility.EVERYTHING, **prefs}) if row["type"] == "thinking"]

    return written


def test_only_a_thinking_right_after_another_of_its_message_goes_on():
    thoughts = Thoughts()
    assert [thoughts.goes_on("a", kind) for kind in ("thinking", "thinking", "tool_use", "thinking")] == [False, True, False, False]
    assert thoughts.goes_on("b", "thinking") is False


def test_a_block_announces_its_thinking_as_it_starts():
    start = {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}}
    assert _stream_event_to_events(start) == [{"type": "thinking", "text": ""}]
    assert _stream_event_to_events({**start, "content_block": {"type": "text", "text": ""}}) == []


def test_blocks_that_arrive_whole_read_as_one_thinking():
    thoughts = Thoughts()
    events = [
        event
        for block in (ThinkingBlock(thinking=SUMMARY), ThinkingBlock(thinking=NOTE), ThinkingBlock(thinking=""))
        for event in _blocks_to_events(SimpleNamespace(content=[block], message_id="a"), thoughts)
    ]
    assert [event.get("more") for event in events] == [None, True]
    assert rows_of(events) == [{"type": "thinking", "text": WHOLE}]


def test_the_history_joins_what_one_message_thought(read):
    entries = [_entry("a", _thinking(SUMMARY), 2600), _entry("a", _thinking(NOTE), 11), _entry("a", _tool("x")), _entry("b", _thinking(NOTE), 900)]
    joined, alone = read(entries)
    assert (joined["text"], joined["ms"], joined["tokens"]) == (WHOLE, 2611, 218)
    assert (alone["text"], alone["ms"]) == (NOTE.strip(), 900)


def test_the_label_mode_shows_one_row_per_thinking(read):
    rows = read([_entry("a", _thinking(SUMMARY), 2600), _entry("a", _thinking(NOTE), 11)], thinking="label")
    assert [(row.get("label"), row["ms"]) for row in rows] == [(True, 2611)]


def test_thinking_without_text_stays_only_when_it_was_timed(read):
    assert [row["ms"] for row in read([_entry("a", _thinking(""), 700), _entry("a", _tool("x")), _entry("b", _thinking(""))])] == [700]
