import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from services import sessions

PROJECT = "C--work"
CHAT = "11111111-1111-4111-8111-111111111111"


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / f"{CHAT}.jsonl"
    path.touch()
    monkeypatch.setattr(sessions, "_session_file", lambda *_args: path)
    return path


def _millis(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp() * 1000)


def _add(path, *entries: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries)


def _said(at: str, kind: str = "user", **extra) -> dict:
    return {"type": kind, "message": {"content": "hello"}, "timestamp": at, **extra}


def _times() -> list[int]:
    return sessions.message_times(PROJECT, CHAT)


def test_keeps_the_first_message_of_each_quarter_of_an_hour(chat):
    _add(chat, _said("2026-12-29T10:01:00Z"), _said("2026-12-29T10:14:59Z", "assistant"), _said("2026-12-29T10:15:00Z"))
    assert _times() == [_millis("2026-12-29T10:01:00Z"), _millis("2026-12-29T10:15:00Z")]


@pytest.mark.parametrize("offset", [-600, -210, 0, 345, 330, 765])
def test_every_time_zone_finds_all_its_days(chat, offset):
    start = datetime(2026, 12, 27, 0, 7, tzinfo=UTC)
    written = [start + timedelta(minutes=37 * step) for step in range(140)]
    _add(chat, *(_said(at.isoformat()) for at in written))
    zone = timezone(timedelta(minutes=offset))
    found = {datetime.fromtimestamp(at / 1000, zone).date() for at in _times()}
    assert found == {at.astimezone(zone).date() for at in written}


def test_follows_what_the_chat_gains(chat):
    _add(chat, _said("2026-12-29T10:00:00Z"))
    assert len(_times()) == 1
    _add(chat, _said("2026-12-30T10:00:00Z", "assistant"))
    assert _times() == [_millis("2026-12-29T10:00:00Z"), _millis("2026-12-30T10:00:00Z")]


def test_leaves_out_what_the_chat_does_not_show(chat):
    _add(
        chat,
        _said("2026-12-26T10:00:00Z", isSidechain=True),
        _said("2026-12-27T10:00:00Z", isMeta=True),
        {"type": "file-history-snapshot", "snapshot": {"timestamp": "2026-12-28T10:00:00Z"}},
        _said("2026-12-29T10:00:00Z", toolUseResult={"timestamp": "2020-01-01T00:00:00Z"}),
        _said("2026-12-30T10:00:00Z", message={"content": 'quoted {"timestamp":"2021-01-01T00:00:00Z"}'}),
    )
    assert _times() == [_millis("2026-12-29T10:00:00Z"), _millis("2026-12-30T10:00:00Z")]


def test_crosses_a_compaction_only_when_what_came_before_can_be_opened(chat):
    boundary = {"type": "system", "subtype": "compact_boundary", "uuid": "b", "timestamp": "2026-12-29T11:00:00Z"}
    _add(chat, _said("2026-12-28T10:00:00Z"), {**boundary, "logicalParentUuid": "a"}, _said("2026-12-29T12:00:00Z"))
    assert _times() == [_millis("2026-12-28T10:00:00Z"), _millis("2026-12-29T12:00:00Z")]
    _add(chat, boundary, _said("2026-12-30T10:00:00Z"))
    assert _times() == [_millis("2026-12-30T10:00:00Z")]


def test_a_chat_without_a_transcript_has_no_times(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "_session_file", lambda *_args: tmp_path / "missing.jsonl")
    assert _times() == []
