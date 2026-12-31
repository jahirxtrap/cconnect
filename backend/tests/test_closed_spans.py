import random

import pytest

from services import sessions

LINE = b'{"type":"user","message":{"content":"line %d"}}\n'
MARK = b'{"type":"system","subtype":"compact_boundary","uuid":"%d"}\n'
QUOTED = b'{"type":"user","toolUseResult":{"subtype":"compact_boundary"},"uuid":"%d"}\n'


@pytest.fixture(autouse=True)
def small_blocks(monkeypatch):
    monkeypatch.setattr(sessions, "_MESSAGE_BLOCK", 64)
    monkeypatch.setattr(sessions, "_LINE_BLOCK", 32)


def _reference(data: bytes) -> dict[str, tuple[int, int]]:
    spans, start, at = {}, 0, 0
    for raw in data.splitlines(keepends=True):
        if raw.endswith(b"\n") and raw.startswith(b'{"type":"system"'):
            spans[raw.split(b'"')[-2].decode()] = (start, at)
            start = at
        at += len(raw)
    return spans


def test_the_first_stretch_starts_with_the_transcript(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 7 + LINE % 2)
    assert sessions._closed_span(path, "7") == (0, len(LINE % 1))


def test_an_unknown_compaction_has_no_stretch(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 7 + LINE % 2)
    assert sessions._closed_span(path, "8") is None


def test_a_line_that_only_quotes_a_compaction_ends_nothing(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 7 + QUOTED % 8 + LINE % 2 + MARK % 9 + QUOTED % 10)
    assert sessions._closed_span(path, "9") == _reference(path.read_bytes())["9"]
    assert sessions._closed_span(path, "8") is None


def test_a_rewritten_file_is_read_again(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 7 + LINE % 2 + MARK % 9)
    assert sessions._closed_span(path, "9") == _reference(path.read_bytes())["9"]
    path.write_bytes(LINE % 1 + LINE % 2 + LINE % 3 + MARK % 9)
    assert sessions._closed_span(path, "9") == (0, len(LINE % 1) * 3)


def test_matches_a_full_read_in_any_order_while_the_file_grows(tmp_path):
    draw = random.Random(7)
    for round_ in range(40):
        path = tmp_path / f"chat-{round_}.jsonl"
        path.write_bytes(b"")
        for index in range(draw.randint(1, 60)):
            with path.open("ab") as fh:
                fh.write(draw.choice((LINE, LINE, QUOTED, MARK)) % index)
            spans = _reference(path.read_bytes())
            for uuid in draw.sample(sorted(spans), min(3, len(spans))):
                assert sessions._closed_span(path, uuid) == spans[uuid]
