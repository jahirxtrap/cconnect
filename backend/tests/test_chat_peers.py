import asyncio
from types import SimpleNamespace

import pytest

from core import db
from services import chat_peers, peer_links, persistent_sessions
from services.chat_list import LOCKED, hub
from services.chat_peers import Mailroom, Peer

OWN = "11111111-0000-4000-8000-000000000000"
FRUIT = "22222222-0000-4000-8000-000000000000"
PLAYER = "33333333-0000-4000-8000-000000000000"
OTHER = "44444444-0000-4000-8000-000000000000"


def _listed(session_id: str, title: str, project: str = "home", preview: str = "") -> dict:
    return {"session_id": session_id, "title": title, "project_key": project, "path": f"/{project}", "preview": preview, "last_active": 1.0}


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


@pytest.fixture
def rooms(monkeypatch):
    chats = [_listed(OWN, "Writer"), _listed(FRUIT, "Pear", preview="buy fruit"), _listed(PLAYER, "Player"), _listed(OTHER, "Far", "away")]
    running: dict[str, dict] = {OWN: {"name": "Writer", "sessionId": OWN}}
    woken: list[str] = []

    async def wake(session_id, like=None):
        woken.append(session_id)
        running[session_id] = {"name": next(item["title"] for item in chats if item["session_id"] == session_id), "sessionId": session_id}

    monkeypatch.setattr(hub, "sessions", lambda locked=None: [item for item in chats if locked in (None, item["project_key"])])
    monkeypatch.setattr(chat_peers, "_running", lambda: dict(running))
    monkeypatch.setattr(chat_peers, "wake", wake)
    monkeypatch.setattr(chat_peers.sessions_service, "last_entry", lambda *_: None)
    monkeypatch.setattr(persistent_sessions, "enabled", lambda: True)
    chat_peers._sent.clear()
    return SimpleNamespace(chats=chats, running=running, woken=woken)


def _send(to: str, message: str = "hello", locked=None, call: str = "call-1", agents: tuple[str, ...] = ()) -> dict:
    async def run():
        mail = Mailroom(lambda: {"session_id": OWN, "locked_project": locked})
        for name in agents:
            await mail.spawned({"tool_input": {"name": name}}, None, None)
        return (await mail.send({"tool_input": {"to": to, "message": message}}, call, None)).get("hookSpecificOutput") or {}

    return asyncio.run(run())


def test_a_message_starts_the_chat_it_names_and_remembers_where_it_went(rooms):
    assert _send("pear", call="call-pear")["updatedInput"]["to"] == "Pear"
    assert rooms.woken == [FRUIT]
    assert peer_links.receiver_of("call-pear") == FRUIT
    assert chat_peers.sender_of(FRUIT, "hello") == OWN
    assert _send("Pear") == {}
    assert rooms.woken == [FRUIT]


def test_two_chats_with_one_name_are_told_apart_and_reached_by_id(rooms):
    rooms.chats[2] = _listed(PLAYER, "Pear", preview="fix the player")
    refused = _send("Pear")
    assert refused["permissionDecision"] == "deny"
    assert "buy fruit" in refused["permissionDecisionReason"] and "fix the player" in refused["permissionDecisionReason"]
    assert not rooms.woken
    assert _send(PLAYER[:8])["updatedInput"]["to"] == "Pear"
    assert rooms.woken == [PLAYER]
    rooms.running[FRUIT] = {"name": "Pear", "sessionId": FRUIT}
    assert "reference" in _send(PLAYER)["permissionDecisionReason"]


def test_a_locked_project_reaches_only_its_own_chats(rooms):
    assert LOCKED in _send("Far", locked="home")["permissionDecisionReason"]
    assert not rooms.woken
    assert "updatedInput" not in _send("Far")
    assert rooms.woken == [OTHER]


def test_the_chats_own_agents_and_unknown_names_are_left_to_claude_code(rooms):
    assert _send("Pear", agents=("Pear",)) == {}
    assert _send("main") == {}
    assert _send("Nobody") == {}
    assert _send("Pear", message="") == {}
    assert not rooms.woken


def test_the_roster_names_the_stopped_chats_and_describes_the_ones_that_share_a_name(rooms):
    text = chat_peers._roster(OWN, None)
    assert '"Player"' in text and '"Far"' in text and "Writer" not in text
    assert '"Far"' not in chat_peers._roster(OWN, "home")
    rooms.chats.append(_listed("55555555-0000-4000-8000-000000000000", "Pear", preview="another one"))
    text = chat_peers._roster(OWN, None)
    assert 'Several chats are called "Pear"' in text and "buy fruit" in text and "another one" in text


def test_ids_and_names_are_matched_whole():
    known = [Peer(FRUIT, "Pear"), Peer(PLAYER, "Player")]
    assert chat_peers.matching(" PEAR ", known) == [known[0]]
    assert chat_peers.matching(PLAYER, known) == [known[1]]
    assert chat_peers.matching("Pea", known) == []
    assert chat_peers.matching("3333", known) == []


def test_a_grant_lasts_until_it_is_withdrawn_or_a_chat_goes():
    peer_links.allow(OWN, FRUIT)
    peer_links.allow(OWN, PLAYER)
    assert peer_links.allowed(OWN, FRUIT) and not peer_links.allowed(FRUIT, OWN)
    assert peer_links.withdraw(OWN, FRUIT) and not peer_links.withdraw(OWN, FRUIT)
    peer_links.record("call-2", OWN, PLAYER)
    peer_links.forget(PLAYER)
    assert (OWN, PLAYER) not in peer_links.granted()
    assert peer_links.receiver_of("call-2") is None
