import json
from types import SimpleNamespace

import pytest

from core import db
from services import agent_sessions, chat_list, chat_turns, projects
from services.sessions import project_key_for

FOLDER = "/work/shop"
KEY = project_key_for(FOLDER)


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


@pytest.fixture
def hub(tmp_path, monkeypatch):
    folder = tmp_path / KEY
    folder.mkdir()
    row = {"type": "user", "uuid": "one", "cwd": FOLDER, "entrypoint": "cli", "sessionId": "chat", "message": {"role": "user", "content": "Hello"}}
    (folder / "chat.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    monkeypatch.setattr(chat_list, "CLAUDE_PROJECTS_DIR", str(tmp_path))
    yield chat_list.ChatListHub()
    projects.forget(KEY)


async def _listed(hub) -> tuple[list[str], list[str]]:
    await hub.resync()
    return [item["project_key"] for item in hub.projects()], [item["session_id"] for item in hub.sessions()]


async def test_a_removed_project_leaves_the_list_and_its_chats_stay(hub):
    assert await _listed(hub) == ([KEY], ["chat"])
    projects.remove(KEY, FOLDER)
    assert await _listed(hub) == ([], ["chat"])


async def test_adding_a_removed_project_again_brings_it_back_with_its_name(hub):
    projects.rename(KEY, "The shop", FOLDER)
    projects.remove(KEY, FOLDER)
    projects.register(FOLDER)
    await hub.resync()
    assert [item["name"] for item in hub.projects()] == ["The shop"]


async def test_a_turn_in_a_removed_project_lists_it_again(hub, monkeypatch):
    monkeypatch.setattr(chat_turns.chat_list, "hub", hub)
    monkeypatch.setattr(agent_sessions, "runner", lambda *args: None)
    chat = SimpleNamespace(state=SimpleNamespace(cwd=FOLDER), agent=object(), start=lambda *args, **kwargs: True)
    projects.remove(KEY, FOLDER)
    assert await chat_turns.start_turn(chat, None, "Hello", None)
    assert projects.removed_keys() == set()
    assert await _listed(hub) == ([KEY], ["chat"])


async def test_deleting_an_agents_folder_spares_the_chats_of_an_unknown_one(monkeypatch):
    asked = []
    listed = [{"sessionId": "here", "cwd": FOLDER}, {"sessionId": "elsewhere", "cwd": "/work/other"}, {"sessionId": "unknown"}]

    async def call(method, params):
        asked.append((method, params.get("sessionId")))
        return {"sessions": listed} if method == "session/list" else {}

    async def take(*_):
        return SimpleNamespace(session_capabilities={"list": {}, "delete": {}}, capabilities={}, call=call)

    monkeypatch.setattr(agent_sessions, "pool", SimpleNamespace(take=take, give=lambda _connection: None))
    monkeypatch.setattr(agent_sessions, "watch", SimpleNamespace(changed=lambda *_: None))
    assert await agent_sessions.forget_folder("echo", FOLDER) == ["here"]
    assert asked == [("session/list", None), ("session/delete", "here")]
