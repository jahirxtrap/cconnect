import asyncio
from types import SimpleNamespace

import pytest

from services import chat_delivery, chat_peers, chat_terminal, chat_turns
from services.chat_delivery import NotDelivered, Order, deliver
from services.chat_list import hub
from services.chat_turns import ChatState

CHAT = "22222222-0000-4000-8000-000000000000"
TWIN = "33333333-0000-4000-8000-000000000000"
HOME = {"project_key": "home-key", "path": "/home/fruit", "name": "fruit", "custom_name": "Fruit shop"}
AWAY = {"project_key": "away-key", "path": "/away/fruit", "name": "fruit", "custom_name": None}


def _peer(session_id: str, name: str) -> chat_peers.Peer:
    return chat_peers.Peer(session_id=session_id, name=name, folder="/home/fruit", running=False, used_at=1.0)


class _Session:
    """A chat that answers a prompt with the events it is given."""

    def __init__(self, events: list[dict], running: bool = False):
        self.state = ChatState()
        self.state.session_id, self.state.cwd = CHAT, "/home/fruit"
        self.events, self.running, self.attached = events, running, False
        self.unlocked, self.capabilities, self.sent = False, [], []
        self.sinks: list = []

    async def attach(self, sink) -> None:
        self.sinks.append(sink)

    async def detach(self, sink) -> None:
        self.sinks.remove(sink)

    async def answer(self, message_id: str, text: str) -> bool:
        self.sent.append(text)
        for event in [{"type": "dequeued", "ids": [message_id]}, *self.events]:
            for sink in self.sinks:
                await sink(event)
        return True

    enqueue = answer


@pytest.fixture
def office(monkeypatch):
    peers = [_peer(CHAT, "Pear")]
    session = _Session([{"type": "done"}])

    async def opened(session_id, like=None):
        return session

    async def started(live, message_id, text, attachments, capabilities):
        return await live.answer(message_id, text)

    monkeypatch.setattr(hub, "projects", lambda locked=None: [HOME, AWAY])
    monkeypatch.setattr(hub, "label_of", lambda session_id: "Pear")
    monkeypatch.setattr(chat_peers, "peers", lambda project=None: peers)
    monkeypatch.setattr(chat_peers, "about", lambda peer: {"first": f"about {peer.name}"})
    monkeypatch.setattr(chat_peers, "open_chat", opened)
    monkeypatch.setattr(chat_terminal, "holds", lambda session_id: False)
    monkeypatch.setattr(chat_turns, "equip", lambda live, capabilities: None)
    monkeypatch.setattr(chat_turns, "start_turn", started)
    monkeypatch.setattr(chat_delivery.registry, "get_by_session", lambda session_id: None)
    monkeypatch.setattr(chat_delivery.sessions_service, "conversation", lambda cwd, session_id: [
        {"role": "user", "text": "hello"}, {"role": "assistant", "text": "two pears"},
    ])
    return SimpleNamespace(peers=peers, session=session)


def _deliver(wait: bool = True, **order) -> dict:
    return asyncio.run(deliver(Order(**{"text": "hello", "chat": "Pear", **order}), False, wait))


def test_a_message_comes_back_with_the_answer(office):
    result = _deliver()
    assert (result["status"], result["answer"], result["name"]) == (chat_delivery.ANSWERED, "two pears", "Pear")
    assert office.session.sent == ["hello"] and not office.session.sinks


def test_the_chat_that_writes_signs_the_message(office):
    _deliver(sender='The "boss"')
    assert office.session.sent == ["<cross-session-message from-name=\"The 'boss'\">\nhello\n</cross-session-message>"]


def test_a_question_and_a_failure_are_told_instead_of_waited_for(office):
    office.session.events = [{"type": "interaction_request", "title": "Run it?", "tool_name": "Bash"}]
    asked = _deliver()
    assert (asked["status"], asked["detail"]) == (chat_delivery.ASKING, "Run it? Bash")
    office.session.events = [{"type": "api_error", "message": "overloaded"}, {"type": "done"}]
    failed = _deliver()
    assert (failed["status"], failed["detail"]) == (chat_delivery.FAILED, "overloaded")


def test_nobody_waits_when_told_not_to(office):
    office.session.events = [{"type": "text"}]
    assert _deliver(wait=False)["status"] == chat_delivery.SENT


@pytest.mark.parametrize(
    ("order", "status", "choices"),
    [
        ({"text": "  "}, 400, 0),
        ({"chat": "Nobody"}, 404, 1),
        ({"chat": None}, 400, 0),
        ({"project": "fruit"}, 409, 2),
        ({"project": "nowhere"}, 404, 2),
        ({"permission_mode": "anything"}, 400, None),
    ],
)
def test_what_cannot_be_delivered_says_why_and_offers_the_rest(office, order, status, choices):
    with pytest.raises(NotDelivered) as refused:
        _deliver(**order)
    assert refused.value.status == status
    assert choices is None or len(refused.value.choices) == choices


def test_two_chats_with_one_name_are_offered_with_what_they_are_about(office):
    office.peers.append(_peer(TWIN, "Pear"))
    with pytest.raises(NotDelivered) as refused:
        _deliver()
    assert refused.value.status == 409
    assert [choice["id"] for choice in refused.value.choices] == [CHAT, TWIN]
    assert refused.value.choices[0]["first"] == "about Pear"


def test_a_project_goes_by_its_name_key_or_folder(office, tmp_path):
    assert chat_delivery.project_named("fruit SHOP") == HOME
    assert chat_delivery.project_named("away-key") == AWAY
    assert chat_delivery.project_named("/away/fruit/") == AWAY
    assert chat_delivery.project_named(str(tmp_path))["path"] == str(tmp_path)


def test_a_chat_opened_by_another_runs_the_way_that_one_does():
    writer = ChatState()
    writer.account, writer.model, writer.effort, writer.permission_mode = "work", "opus", "high", "yolo"
    writer.locked_project, writer.chosen = "home-key", {"model"}
    opened = ChatState()
    opened.inherit(writer)
    assert (opened.account, opened.model, opened.effort, opened.permission_mode) == ("work", "opus", "high", "yolo")
    assert opened.locked_project == "home-key"
    opened.chosen.add("effort")
    assert writer.chosen == {"model"}
