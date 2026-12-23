import json

from services import sessions

NOISE = {"type": "api-request-blob", "blob": "x" * 60_000}
CACHED = {"input_tokens": 2, "cache_read_input_tokens": 160_000, "cache_creation_input_tokens": 8_000}
WRITTEN = {**CACHED, "cache_creation": {"ephemeral_1h_input_tokens": 8_000}}


def _answer(usage: dict, **fields) -> dict:
    return {"type": "assistant", "timestamp": "2026-12-05T21:09:01Z", "message": {"usage": usage}, **fields}


def _question() -> dict:
    return {"type": "user", "timestamp": "2026-12-05T21:00:00Z", "message": {"content": "hello"}}


def _closing(tmp_path, monkeypatch, rows: list[dict]):
    file = tmp_path / "session.jsonl"
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda *_: file)
    return sessions.closing_usage("project", "session")


def test_the_last_answer_counts_however_much_the_cli_wrote_after_it(tmp_path, monkeypatch):
    context, cache = _closing(tmp_path, monkeypatch, [_question(), _answer(WRITTEN), *[NOISE] * 20])
    assert context == 168_002
    assert cache["ttl"] == 3600


def test_the_cache_lifetime_comes_from_the_answer_that_wrote_it(tmp_path, monkeypatch):
    context, cache = _closing(tmp_path, monkeypatch, [_question(), _answer(WRITTEN), *[NOISE] * 5, _answer(CACHED)])
    assert (context, cache["ttl"]) == (168_002, 3600)


def test_an_answer_without_tokens_does_not_empty_the_context(tmp_path, monkeypatch):
    context, _ = _closing(tmp_path, monkeypatch, [_question(), _answer(WRITTEN), _answer({"input_tokens": 0})])
    assert context == 168_002


def test_a_compaction_leaves_its_own_context_and_no_cache(tmp_path, monkeypatch):
    boundary = {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"preTokens": 900_000, "postTokens": 18_000}}
    assert _closing(tmp_path, monkeypatch, [_question(), _answer(WRITTEN), boundary, *[NOISE] * 5]) == (18_000, None)


def test_a_chat_without_cache_is_not_read_further_back(tmp_path, monkeypatch):
    read = []
    lines = sessions._iter_lines
    monkeypatch.setattr(sessions, "_iter_lines", lambda *span: read.append(span) or lines(*span))
    plain = _answer({"input_tokens": 500})
    assert _closing(tmp_path, monkeypatch, [_question(), *[NOISE] * 20, plain]) == (500, None)
    assert len(read) == 1
