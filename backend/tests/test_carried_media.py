import json

import pytest

from services import sessions

IMAGE = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "x" * 200}}
WEIGHT = len(json.dumps(IMAGE, separators=(",", ":")))


def _entry(kind, content, **extra):
    return {"type": kind, "uuid": "a", "message": {"role": kind, "content": content}, **extra}


@pytest.fixture
def weigh(tmp_path, monkeypatch):
    file = tmp_path / "chat.jsonl"
    file.touch()
    monkeypatch.setattr(sessions, "_session_file", lambda *_: file)

    def written(*entries):
        with file.open("a", encoding="utf-8") as lines:
            lines.writelines(json.dumps(entry) + "\n" for entry in entries)
        return sessions.carried_media("project", "chat")

    return written


def test_media_counts_from_messages_and_results_but_not_text(weigh):
    assert weigh(_entry("user", "hello"), _entry("assistant", [{"type": "text", "text": "hi"}])) == 0
    assert weigh(_entry("user", [IMAGE, {"type": "text", "text": "look"}])) == WEIGHT
    assert weigh(_entry("user", [{"type": "tool_result", "content": [IMAGE]}])) == 2 * WEIGHT
    assert weigh(_entry("user", [IMAGE], isSidechain=True)) == 2 * WEIGHT


def test_media_never_passes_what_the_cli_sends_and_a_compaction_clears_it(weigh, monkeypatch):
    monkeypatch.setattr(sessions, "MEDIA_LIMIT_BYTES", WEIGHT + 1)
    assert weigh(_entry("user", [IMAGE])) == WEIGHT
    assert weigh(_entry("user", [IMAGE])) == WEIGHT + 1
    assert weigh({"type": "system", "subtype": "compact_boundary", "uuid": "b", "compactMetadata": {}}) == 0
