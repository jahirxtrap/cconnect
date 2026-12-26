import asyncio
from types import SimpleNamespace

import pytest

from core import db
from services import chat_peers, claude_runtime, cross_messages, peer_links, persistent_sessions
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
    monkeypatch.setattr(peer_links, "running", lambda: dict(running))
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


def test_a_chat_is_found_by_its_title_while_its_process_goes_by_another_name(rooms):
    rooms.running[FRUIT] = {"name": "home-1a", "sessionId": FRUIT}
    assert _send("Pear")["updatedInput"]["to"] == "home-1a"
    assert not rooms.woken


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


def test_an_answer_to_an_address_shows_and_opens_the_chat_behind_it(rooms, monkeypatch):
    monkeypatch.setattr(hub, "label_of", lambda session_id: next(item["title"] for item in rooms.chats if item["session_id"] == session_id))
    rooms.running[FRUIT] = {"name": "Pear", "sessionId": FRUIT, "messagingSocketPath": "/run/pear.sock"}
    given = {"to": "uds:/run/pear.sock", "message": "hello"}
    assert claude_runtime.shown_input("SendMessage", "call-answer", given) == "to: Pear\nmessage: hello"
    assert _send(given["to"], call="call-answer") == {}
    assert not rooms.woken
    rooms.running.clear()
    assert claude_runtime.sent_to("SendMessage", "call-answer") == {"chat": FRUIT}
    assert claude_runtime.shown_input("SendMessage", "call-answer", given) == "to: Pear\nmessage: hello"
    assert claude_runtime.shown_input("SendMessage", "another", given) == "to: uds:/run/pear.sock\nmessage: hello"


def _received(message_id: str | None = None, address: str | None = None) -> dict:
    row = cross_messages.received("Pear", "hello", message_id, address)
    peer_links.credit([row])
    return row


def test_a_received_message_opens_the_chat_that_wrote_it_also_once_it_closed(rooms):
    rooms.running[FRUIT] = {"name": "Pear", "sessionId": FRUIT, "messagingSocketPath": "/run/pear.sock"}
    assert _received("early", "uds:/run/pear.sock") == {"type": "session_message", "name": "Pear", "text": "hello", "chat": FRUIT}
    mail = Mailroom(lambda: {"session_id": FRUIT})
    asyncio.run(mail.posted({"tool_response": {"success": True, "msg_id": "note"}}, "call", None))
    asyncio.run(mail.posted({"tool_response": "no id"}, "call", None))
    rooms.running.clear()
    assert _received("note", "uds:/run/pear.sock")["chat"] == FRUIT
    assert "chat" not in _received("early", "uds:/run/pear.sock") and "chat" not in _received()
    peer_links.forget(FRUIT)
    assert "chat" not in _received("note")


def test_a_sent_message_is_shown_without_what_the_cli_adds(rooms, monkeypatch):
    monkeypatch.setattr(hub, "label_of", lambda session_id: next(item["title"] for item in rooms.chats if item["session_id"] == session_id))
    echoed = {"type": "message", "recipient": "Pear", "recipient_kind": "session", "content": "hel…"}
    given = {"to": "Pear", "summary": "greets", "message": " hello\n", **echoed}
    assert claude_runtime.sent_view("SendMessage", "unknown", given) == {
        "sent": {"to": "Pear", "agent": False, "new": False, "server": None, "text": "hello", "files": []},
    }
    assert claude_runtime.shown_input("SendMessage", "unknown", given) == "to: Pear\nsummary: greets\nmessage:  hello\n"
    peer_links.record("call-new", OWN, FRUIT)
    opened = claude_runtime.sent_view("mcp__cconnect__chat_send", "call-new", {"new": True, "message": "hello", "files": ["a.txt"], "server": "far"})
    assert opened == {"sent": {"to": "Pear", "agent": False, "new": True, "server": "far", "text": "hello", "files": ["a.txt"]}, "chat": FRUIT}
    monkeypatch.setattr(hub, "label_of", lambda session_id: session_id[:8])
    assert claude_runtime.sent_view("mcp__cconnect__chat_send", "call-new", {"new": True, "message": "hello"})["sent"]["to"] is None
    assert claude_runtime.sent_view("SendMessage", "unknown", {"to": "uds:/run/gone.sock", "message": "hello"})["sent"]["to"] is None
    assert claude_runtime.sent_view("SendMessage", "unknown", {"to": "a6befa59bc79840ea", "message": "go on"})["sent"]["agent"]
    assert claude_runtime.sent_view("SendMessage", "unknown", {"to": "Pear", "message": {"type": "shutdown_request"}}) == {}
    assert claude_runtime.sent_view("Bash", "unknown", {"command": "ls"}) == {}


def test_a_locked_project_reaches_only_its_own_chats(rooms):
    assert LOCKED in _send("Far", locked="home")["permissionDecisionReason"]
    assert not rooms.woken
    assert "updatedInput" not in _send("Far")
    assert rooms.woken == [OTHER]
    rooms.running[OTHER]["messagingSocketPath"] = "/run/far.sock"
    rooms.running[FRUIT] = {"name": "Pear", "sessionId": FRUIT, "messagingSocketPath": "/run/pear.sock"}
    for near in ("uds:/run/pear.sock", "/run/pear.sock", "Pear [3fa9c1]", "a1b2c3-agent"):
        assert _send(near, locked="home") == {}
    for far in ("uds:/run/far.sock", "UDS:/run/far.sock", "/run/far.sock", "\\\\.\\pipe\\far", "uds:/run/gone.sock", "bridge:far", "Far [3fa9c1]"):
        assert _send(far) == {}
        assert LOCKED in _send(far, locked="home")["permissionDecisionReason"]


def test_a_title_that_looks_like_an_address_is_still_a_name(rooms):
    rooms.chats[1] = _listed(FRUIT, "fix: pears")
    assert "updatedInput" not in _send("fix: pears", locked="home")
    assert rooms.woken == [FRUIT]


def test_the_chats_own_agents_and_unknown_names_are_left_to_claude_code(rooms):
    assert _send("Pear", agents=("Pear",)) == {}
    assert _send("main") == {}
    assert _send("Nobody") == {}
    assert _send("Pear", message="") == {}
    assert not rooms.woken


def test_a_message_to_a_chat_that_asks_for_less_is_asked_to_the_user(rooms, monkeypatch):
    live = SimpleNamespace(attached=True, running=False, state=SimpleNamespace(session_id=FRUIT, permission_mode="bypassPermissions"))
    monkeypatch.setattr(chat_peers.registry, "get_by_session", lambda session_id: live if session_id == FRUIT else None)
    monkeypatch.setattr(peer_links, "allowed", lambda sender, receiver: rooms.allowed)
    rooms.allowed = False

    def asks(mode: str, **given) -> bool:
        mail = Mailroom(lambda: {"session_id": OWN, "locked_project": None, "permission_mode": mode})
        told = asyncio.run(mail.handed({"tool_input": given}, None, None)).get("hookSpecificOutput") or {}
        return told.get("permissionDecision") == "ask"

    assert asks("default", to="Pear") and not asks("bypassPermissions", to="Pear") and not asks("default", to="Player")
    assert asks("default", new=True, permission_mode="bypassPermissions") and not asks("default", new=True)
    rooms.allowed = True
    assert not asks("default", to="Pear")


def test_the_roster_names_the_stopped_chats_and_describes_the_ones_that_share_a_name(rooms):
    text = chat_peers._roster(OWN, None)
    assert '"Player"' in text and '"Far"' in text and "Writer" not in text
    assert '"Far"' not in chat_peers._roster(OWN, "home")
    rooms.chats.append(_listed("55555555-0000-4000-8000-000000000000", "Pear", preview="another one"))
    text = chat_peers._roster(OWN, None)
    assert 'Several chats are called "Pear"' in text and "buy fruit" in text and "another one" in text
    refused = _send("Pear")["permissionDecisionReason"]
    assert "nothing was sent" in refused and chat_peers._WHICH in refused and chat_peers._WHICH in text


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
