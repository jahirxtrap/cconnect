import json
from pathlib import Path

import pytest

from services import sessions

QUOTED = "11111111-1111-4111-8111-111111111111"
LATER = "22222222-2222-4222-8222-222222222222"
COMMAND = "33333333-3333-4333-8333-333333333333"


def _entry(uuid: str, role: str, text: str, parent: str | None = None) -> dict:
    content = [{"type": "text", "text": text}] if role == "assistant" else text
    return {"type": role, "uuid": uuid, "parentUuid": parent, "timestamp": "2026-01-01T00:00:00Z", "message": {"role": role, "content": content}}


def _write(file: Path, *entries: dict) -> None:
    with file.open("a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries)


@pytest.fixture
def transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "_MESSAGE_BLOCK", 64)
    monkeypatch.setattr(sessions, "_LINE_BLOCK", 32)
    sessions._quoted.clear()
    return tmp_path / "session.jsonl"


def test_a_quote_is_the_message_itself_and_not_one_that_names_it(transcript):
    _write(
        transcript,
        _entry("a", "user", "before"),
        _entry(QUOTED, "assistant", "the answer " * 40, "a"),
        _entry("b", "user", f'<reply-to id="{QUOTED}"/>\nabout this', QUOTED),
    )
    excerpt = sessions._excerpt_in(transcript, QUOTED)
    assert excerpt["role"] == "assistant"
    assert excerpt["text"] == ("the answer " * 40).strip()[: sessions.REPLY_EXCERPT]


def test_a_quoted_command_reads_as_it_was_typed(transcript):
    _write(transcript, _entry(COMMAND, "user", "<command-name>/compact</command-name>\n<command-args>keep names</command-args>"))
    assert sessions._excerpt_in(transcript, COMMAND)["text"] == "/compact keep names"


def test_messages_the_cli_joins_keep_the_quote_of_each(transcript):
    first, second = f'<reply-to id="{QUOTED}">part</reply-to>\n\nabout this', f'<reply-to id="{LATER}"/>\n\nabout that'
    _write(transcript, _entry(QUOTED, "assistant", "one"), _entry(LATER, "assistant", "two"))
    rows = [{"type": "text", "role": "user", "text": text} for text in (f"{first}\n{second}", f"plain\n{second}", second, "plain")]
    both, later, alone, plain = sessions._with_replies(rows, transcript)
    assert (both["reply"]["text"], [reply["text"] for reply in both["joined_replies"]]) == ("one", ["two"])
    assert later["reply"]["text"] == alone["reply"]["text"] == "two"
    assert "joined_replies" not in later and "reply" not in plain
    assert sessions.shown_prompt(both["text"]) == "about this\nabout that"


def test_a_quoted_message_shows_what_it_says_and_not_what_it_quotes(transcript):
    _write(transcript, _entry(LATER, "user", f'<reply-to id="{QUOTED}">{"part " * 100}</reply-to>\n\nmy question'))
    assert sessions._excerpt_in(transcript, LATER)["text"] == "my question"


def test_a_missing_message_is_looked_for_only_in_what_the_file_gains(transcript, monkeypatch):
    _write(transcript, *(_entry(f"m{number}", "user", "filler") for number in range(20)))
    assert sessions._excerpt_in(transcript, LATER) is None
    read = transcript.stat().st_size
    starts = []
    find = sessions._find_message
    monkeypatch.setattr(sessions, "_find_message", lambda fh, uuid, start, end: starts.append(start) or find(fh, uuid, start, end))
    _write(transcript, _entry(LATER, "assistant", "here now"))
    assert sessions._excerpt_in(transcript, LATER)["text"] == "here now"
    assert sessions._excerpt_in(transcript, LATER)["text"] == "here now"
    assert starts == [read]


def test_a_transcript_written_again_is_read_whole(transcript):
    _write(transcript, *(_entry(f"m{number}", "user", "filler") for number in range(20)))
    assert sessions._excerpt_in(transcript, QUOTED) is None
    transcript.unlink()
    _write(transcript, _entry(QUOTED, "assistant", "short"))
    assert sessions._excerpt_in(transcript, QUOTED)["text"] == "short"
