import asyncio
from types import SimpleNamespace

import pytest

from services import chat_terminal, claude_runtime, clients, live_sessions, notifications, questions
from services.chat_list import hub

CHAT = "11111111-0000-4000-8000-000000000000"


def _client(app: str, project: str | None = None) -> dict:
    return {"id": app, "project": project}


@pytest.fixture
def devices(monkeypatch):
    connected: dict[int, dict] = {}
    sent: list[dict] = []
    monkeypatch.setattr(clients, "_connected", connected)
    monkeypatch.setattr(hub, "publish", sent.extend)
    monkeypatch.setattr(hub, "label_of", lambda _session: "Build")
    notifications._held.clear()
    return SimpleNamespace(connected=connected, sent=sent)


def _call(text: str = "build failed", project: str = "home") -> dict:
    body = {
        "session_id": CHAT,
        "transcript_path": f"/claude/projects/{project}/{CHAT}.jsonl",
        "tool_input": {"message": text},
        "tool_response": {"message": text, "pushSent": False, "localSent": False, "disabledReason": "no_transport", "sentAt": "now"},
    }
    return asyncio.run(notifications.shown(body)).get("hookSpecificOutput") or {}


def test_it_reaches_every_app_once_and_tells_claude(devices):
    devices.connected.update({1: _client("desktop"), 2: _client("desktop"), 3: _client("phone")})
    answer = _call()
    assert devices.sent == [{"type": "notification", "session_id": CHAT, "project_key": "home", "title": "Build", "text": "build failed"}]
    assert answer["updatedToolOutput"] == {"message": "build failed", "pushSent": True, "localSent": False, "sentAt": "now"}
    assert "2 connected devices" in answer["additionalContext"]


def test_an_app_locked_to_another_project_never_sees_it(devices):
    devices.connected.update({1: _client("desktop", "home"), 2: _client("phone", "away")})
    assert "1 connected device " in _call()["additionalContext"]
    event = devices.sent[0]
    assert clients.seen_by(1, event) == event
    assert clients.seen_by(2, event) is None


def test_one_nobody_could_see_waits_for_the_first_device_that_may_open_it(devices):
    answer = _call()
    assert devices.sent == [] and answer["updatedToolOutput"]["pushSent"] is False
    devices.connected.update({1: _client("phone", "away"), 2: _client("desktop")})
    assert notifications.missed(1) == []
    assert [event["text"] for event in notifications.missed(2)] == ["build failed"]
    assert notifications.missed(2) == []


def test_a_call_without_a_message_sends_nothing(devices):
    devices.connected[1] = _client("desktop")
    assert _call(" ") == {}
    assert devices.sent == []


async def test_a_permission_goes_with_its_chat_until_somebody_answers(devices, monkeypatch):
    told = []
    monkeypatch.setattr(hub, "set_activity", lambda _chat, activity, _resident, awaiting, _kept, request: told.append((activity, awaiting, request)))
    monkeypatch.setattr(live_sessions.accounts, "resolve", lambda account: account)
    chat = live_sessions.LiveSession("channel", SimpleNamespace(session_id=CHAT, cwd=None, account=None, agent=None))
    asking = [asyncio.create_task(chat._ask({"kind": "permission", "summary": "Bash: make", "summary_whole": True, "options": [{"id": "allow"}, {"id": "deny", "label": "No", "kind": "reject_once"}]}, rid)) for rid in ("one", "two")]
    await asyncio.sleep(0)
    assert told[-1] == ("waiting", "permission", {"id": "two", "summary": "Bash: make", "options": [{"id": "allow", "label": None}, {"id": "deny", "label": "No"}]})
    chat.resolve("two", {"option_id": "allow"})
    await asyncio.sleep(0.01)
    assert told[-1][2]["id"] == "one" and devices.sent == []
    chat.resolve("one", {"option_id": "deny"})
    await asyncio.gather(*asking)
    assert told[-1] == (None, None, None)
    assert devices.sent == [{"type": notifications.READ, "session_id": CHAT}]


@pytest.mark.parametrize("name, given, told, whole", [
    ("Bash", {"description": "Clean up", "command": "echo ok\nrm  -rf build"}, "Bash: echo ok rm -rf build", True),
    ("Bash", {"command": "make", "dangerouslyDisableSandbox": True}, "Bash: make dangerouslyDisableSandbox: true", True),
    ("Write", {"file_path": "/x/note.txt", "content": "hi"}, "Write: /x/note.txt", True),
    ("Grep", {"pattern": "todo", "path": "/x"}, "Grep: pattern: todo path: /x", True),
    ("Bash", {"command": "a" * 400}, f"Bash: {'a' * 294}…", False),
])
def test_a_permission_says_what_it_would_do(name, given, told, whole):
    shown = claude_runtime.shown_input(name, None, given)
    assert claude_runtime._asked_for(name, given, shown) == {"summary": told, "summary_whole": whole}


@pytest.mark.parametrize("told, offered", [
    ({"summary": "Bash: make", "summary_whole": True}, ["allow", "deny", "no"]),
    ({"summary": "Bash: aaa…", "summary_whole": False}, ["deny", "no"]),
    ({"summary": None}, []),
])
def test_a_notification_allows_only_what_it_shows_whole(told, offered):
    options = [{"id": "allow"}, {"id": "allow_always"}, {"id": "keep", "kind": "allow_always"}, {"id": "deny"}, {"id": "no", "kind": "reject_once"}]
    assert [option["id"] for option in questions.with_quick({**told, "options": options}) if option["quick"]] == offered


async def test_a_question_has_no_answers_to_offer(monkeypatch, devices):
    chat = live_sessions.LiveSession("channel", SimpleNamespace(session_id=CHAT, cwd=None, account=None, agent=None))
    monkeypatch.setattr(live_sessions.accounts, "resolve", lambda account: account)
    asked = asyncio.create_task(chat._ask({"kind": "component", "title_key": "questions"}, "one"))
    await asyncio.sleep(0)
    assert (chat.awaiting, chat.request) == ("question", None)
    chat.resolve("one", {})
    await asked


def test_a_terminal_chat_is_read_when_its_person_answers(devices, monkeypatch):
    chat = chat_terminal._Chat(CHAT, None, lambda *_: None)
    monkeypatch.setattr(chat_terminal, "_chats", {chat})

    def reports(event: str, **body) -> int:
        devices.sent.clear()
        chat_terminal.hook_event(chat.token, {"hook_event_name": event, **body}, ("", 0))
        return len(devices.sent)

    assert reports("UserPromptSubmit", source="user") == 1
    assert reports("PermissionRequest") == 0
    assert reports("PostToolUse") == 1
    assert reports("Stop") == 0
    assert reports("UserPromptSubmit", source="schedule_wakeup") == 0


def test_a_terminal_chat_reports_it_through_its_own_hook():
    hooks = chat_terminal._hooks("http://127.0.0.1/hook", False)[notifications.HOOK]
    assert [entry["hooks"][0]["url"] for entry in hooks if entry.get("matcher") == notifications.TOOL] == ["http://127.0.0.1/hook/notification"]
    assert asyncio.run(chat_terminal.notification("unknown", {})) is None
