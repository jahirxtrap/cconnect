import pytest

from services import claude_assets

LIMIT = {"lines": 200, "characters": 25_000}


@pytest.mark.parametrize(("text", "limit"), [
    ("- entry\n" * 200, None),
    ("- entry\n" * 201, LIMIT),
    ("x" * 25_000 + "\n", None),
    ("x" * 25_001, LIMIT),
    ("\u2014" * 25_000, None),
])
def test_only_an_index_past_what_the_cli_loads_carries_the_limit(monkeypatch, tmp_path, text, limit):
    folder = tmp_path / "project" / "memory"
    folder.mkdir(parents=True)
    (folder / "MEMORY.md").write_text(text, encoding="utf-8")
    (folder / "note.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(claude_assets, "CLAUDE_PROJECTS_DIR", str(tmp_path))
    monkeypatch.setattr(claude_assets, "_project_path", lambda key: None)
    listed = {memory["name"]: memory["limit"] for memory in claude_assets.list_memories("project")["project"]}
    assert listed == {"MEMORY.md": limit, "note.md": None}
