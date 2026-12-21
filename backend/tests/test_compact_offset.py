import os
import random

from services import sessions

LINE = b'{"type":"user","message":{"content":"line %d"}}\n'
MARK = b'{"type":"system","subtype":"compact_boundary","uuid":"%d"}\n'


def _reference(data: bytes) -> int:
    offset = position = 0
    for raw in data.split(b"\n"):
        if sessions._COMPACT_MARK in raw:
            offset = position
        position += len(raw) + 1
    return offset


def _append(path, data: bytes) -> None:
    with path.open("ab") as fh:
        fh.write(data)


def test_follows_what_the_file_gains(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + LINE % 2)
    assert sessions._last_compact_offset(path) == 0
    _append(path, MARK % 1)
    assert sessions._last_compact_offset(path) == len(LINE % 1 + LINE % 2)
    _append(path, LINE % 3)
    assert sessions._last_compact_offset(path) == len(LINE % 1 + LINE % 2)
    _append(path, MARK % 2 + LINE % 4)
    assert sessions._last_compact_offset(path) == _reference(path.read_bytes())


def test_a_mark_still_being_written_is_found_and_read_again(tmp_path):
    path = tmp_path / "chat.jsonl"
    head = LINE % 1
    path.write_bytes(head + (MARK % 1)[:-10])
    assert sessions._last_compact_offset(path) == len(head)
    _append(path, (MARK % 1)[-10:] + LINE % 2)
    assert sessions._last_compact_offset(path) == len(head)
    _append(path, (MARK % 2)[:20])
    assert sessions._last_compact_offset(path) == len(head)
    _append(path, (MARK % 2)[20:])
    assert sessions._last_compact_offset(path) == len(head + MARK % 1 + LINE % 2)


def test_a_shorter_file_is_read_again(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 1 + LINE % 2)
    assert sessions._last_compact_offset(path) == len(LINE % 1)
    path.write_bytes(LINE % 3)
    assert sessions._last_compact_offset(path) == 0


def test_a_rewritten_file_is_read_again(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + MARK % 1)
    assert sessions._last_compact_offset(path) == len(LINE % 1)
    rewritten = LINE % 10 + LINE % 11 + MARK % 2 + LINE % 12
    path.write_bytes(rewritten)
    assert sessions._last_compact_offset(path) == _reference(rewritten)


def test_a_replaced_file_is_read_again(tmp_path):
    path = tmp_path / "chat.jsonl"
    path.write_bytes(LINE % 1 + LINE % 2)
    assert sessions._last_compact_offset(path) == 0
    other = tmp_path / "other.jsonl"
    replaced = LINE % 3 + MARK % 1 + LINE % 4 + LINE % 5
    other.write_bytes(replaced)
    os.replace(other, path)
    assert sessions._last_compact_offset(path) == _reference(replaced)


def test_a_mark_far_into_a_long_line_starts_at_that_line(tmp_path):
    path = tmp_path / "chat.jsonl"
    head = LINE % 1
    path.write_bytes(head + b'{"padding":"' + b"x" * 50 + b'","subtype":"compact_boundary"}\n' + LINE % 2)
    assert sessions._last_compact_offset(path, block=8) == len(head)


def test_matches_a_full_read_under_random_appends(tmp_path):
    draw = random.Random(7)
    for round_ in range(40):
        path = tmp_path / f"chat-{round_}.jsonl"
        path.write_bytes(b"")
        pending = b"".join(draw.choice((LINE, LINE, LINE, MARK)) % index for index in range(draw.randint(1, 40)))
        block = draw.choice((3, 8, 64, 1 << 20))
        while pending:
            size = draw.randint(1, 90)
            _append(path, pending[:size])
            pending = pending[size:]
            assert sessions._last_compact_offset(path, block=block) == _reference(path.read_bytes())
