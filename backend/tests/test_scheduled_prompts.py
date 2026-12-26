import asyncio
import time
from types import SimpleNamespace

import pytest

from services import chat_terminal, live_sessions, persistent_sessions, scheduled_prompts
from services.chat_list import hub

EVERY = {"id": "a", "schedule": "*/5 * * * *", "recurring": True, "prompt": "look at the mail", "next_fire_at": 3000.5}
PACED = {"id": "b", "schedule": "11 13 * * *", "recurring": False, "prompt": "/loop is the deploy done?", "loop": True, "next_fire_at": 2000}
ONCE = {"id": "c", "schedule": "37 15 22 12 *", "recurring": False, "prompt": "send the invoice", "next_fire_at": 4000}
LATER = (time.time() + 3600) * 1000
SHORT = 0.02
SETTLE = 0.08


def _ahead(cron: dict) -> dict:
    return {**cron, "next_fire_at": LATER}


class _Cli:
    """A standing CLI that connects and closes without a process."""

    def __init__(self, chat):
        self.chat = chat
        self.connected = True
        self.restart_pending = False
        self.unread = False
        self.closes = 0
        chat._resident = self
        chat.warmer = self.open

    async def open(self):
        self.connected = True
        self.chat._resident_changed()

    async def close(self, reason):
        self.closes += 1
        self.connected = False
        self.chat._resident_changed()


@pytest.fixture
def make(monkeypatch):
    shown = {}
    monkeypatch.setattr(hub, "set_activity", lambda chat, activity, resident=None, awaiting=None, kept=None, request=None: shown.update({chat: kept}))
    monkeypatch.setattr(live_sessions.accounts, "resolve", lambda account: account)
    monkeypatch.setattr(persistent_sessions, "grace", lambda: SHORT)
    monkeypatch.setattr(scheduled_prompts, "_last", {})
    registry = live_sessions.SessionRegistry(grace=0)

    def chat(name="chat"):
        made = live_sessions.LiveSession(name, SimpleNamespace(session_id=name, cwd=None, account=None, agent=None))
        monkeypatch.setattr(made, "_watch_transcript", lambda: None)
        registry._sessions[name] = made
        return made, _Cli(made)

    chat.registry = registry
    chat.kept = shown
    return chat


def test_the_next_one_comes_first_and_says_how_it_repeats():
    assert scheduled_prompts.shown([EVERY, ONCE, PACED]) == [
        {"id": "b", "text": "is the deploy done?", "at": 2000, "repeats": True, "paced": True},
        {"id": "a", "text": "look at the mail", "at": 3000, "repeats": True, "paced": False},
        {"id": "c", "text": "send the invoice", "at": 4000, "repeats": False, "paced": False},
    ]


@pytest.mark.parametrize("prompt", ["<<autonomous-loop-dynamic>>", "<<loop.md>>", "/loop"])
def test_a_loop_on_the_instructions_of_the_cli_has_no_text(prompt):
    assert scheduled_prompts.shown([{**PACED, "prompt": prompt}])[0]["text"] == ""


def test_a_list_from_an_older_cli_has_no_time():
    assert scheduled_prompts.shown([{"id": "a", "prompt": "x", "recurring": True}])[0]["at"] is None


def test_what_already_fired_goes_and_what_repeats_waits_for_its_next_time():
    left = scheduled_prompts.past(scheduled_prompts.shown([EVERY, PACED, ONCE]), 3000)
    assert [(item["id"], item["at"]) for item in left] == [("c", 4000), ("a", None)]


async def test_every_socket_hears_of_a_change_once_and_a_new_one_at_once(make):
    chat, _ = make()
    heard, late = [], []

    def sink(into):
        async def take(event):
            if event["type"] == "scheduled":
                into.append([item["id"] for item in event["items"]])

        return take

    await chat.attach(sink(heard))
    for _ in range(2):
        await chat._emit({"type": "session_crons", "crons": [ONCE]})
    await asyncio.sleep(0)
    await chat.attach(sink(late))
    assert heard == [[], ["c"]] and late == [["c"]]
    assert chat.keeps_process and make.kept["chat"]
    await chat.release_resident("test")
    await asyncio.sleep(0)
    assert heard[-1] == [] and not chat.keeps_process and not make.kept["chat"]


async def test_a_restart_brings_back_what_the_cli_does(make):
    chat, cli = make()
    await chat._emit({"type": "session_crons", "crons": [_ahead(ONCE), EVERY]})
    await chat.restart()
    assert cli.closes == 1
    assert [(item["id"], item["at"]) for item in chat.scheduled_tasks] == [("c", int(LATER)), ("a", None)]
    await asyncio.sleep(SETTLE)
    assert chat.resident_alive


async def test_a_loop_that_sets_its_own_pace_puts_a_restart_off_until_it_ends(make):
    chat, cli = make()
    await chat._emit({"type": "session_crons", "crons": [_ahead(PACED)]})
    assert (await chat.restart())["pending"] and cli.closes == 0
    await chat._emit({"type": "session_crons", "crons": []})
    chat._restart_when_due()
    await asyncio.sleep(0)
    assert cli.closes == 1


@pytest.mark.parametrize(("drawn", "left"), [("gone", ["a"]), ("kept", ["a", "c"]), (None, ["a", "c"])])
async def test_a_cancelled_prompt_leaves_the_list_only_when_the_cli_let_go_of_it(make, monkeypatch, drawn, left):
    asked = []

    async def request(client, subtype, /, **payload):
        asked.append((subtype, payload["instance_id"], payload["props"]["title"]))
        return {"hooked": True, "tree": {"type": "Text", "children": [drawn]}} if drawn else None

    monkeypatch.setattr(live_sessions.mods, "request", request)
    chat, cli = make()
    cli.client = object()
    await chat._emit({"type": "session_crons", "crons": [_ahead(EVERY), _ahead(ONCE)]})
    assert await chat.unschedule("c") is (drawn == "gone")
    assert asked == [("ui_render", "cconnect-unschedule", "c")]
    assert [item["id"] for item in chat.scheduled_tasks] == left
    assert [item["id"] for item in scheduled_prompts.resumed("chat")] == left


async def test_cancelling_the_last_one_lets_an_unwatched_chat_close(make, monkeypatch):
    async def cancelled(client, prompt_id):
        return True

    monkeypatch.setattr(live_sessions.mods, "unschedule", cancelled)
    chat, cli = make()
    cli.client = object()
    await chat._emit({"type": "session_crons", "crons": [_ahead(EVERY)]})
    await chat.unschedule("a")
    await asyncio.sleep(SETTLE)
    assert not chat.resident_alive


async def test_nobody_looking_a_restarted_chat_still_closes_when_nothing_is_scheduled(make):
    chat, _ = make()
    await chat.restart()
    await asyncio.sleep(SETTLE)
    assert not chat.resident_alive


async def test_nothing_closes_a_chat_with_something_scheduled(make, monkeypatch):
    monkeypatch.setattr(persistent_sessions, "limit", lambda: 1)
    monkeypatch.setattr(persistent_sessions, "memory_short", lambda: True)
    monkeypatch.setattr(live_sessions.mcp_lazy, "release_idle", lambda short: asyncio.sleep(0))
    (planned, _), (idle, _) = make("planned"), make("idle")
    await planned._emit({"type": "session_crons", "crons": [_ahead(EVERY)]})
    planned._schedule_cooldown()
    make.registry._sweep()
    await make.registry.trim("another")
    await make.registry.relieve()
    assert await make.registry.quiet("planned")
    await asyncio.sleep(SETTLE)
    assert planned.resident_alive and "planned" in make.registry._sessions
    assert not idle.resident_alive


@pytest.fixture
def terminal_chat(monkeypatch):
    closed = []
    held = SimpleNamespace(id="term", alive=True, unwatched=asyncio.Event(), unwatched_at=0.0, output_at=0.0)
    held.unwatched.set()
    monkeypatch.setattr(persistent_sessions, "grace", lambda: SHORT)
    monkeypatch.setattr(scheduled_prompts, "_last", {})
    monkeypatch.setattr(chat_terminal.terminal, "close", closed.append)
    chat = chat_terminal._Chat("chat", None, lambda *_: None)
    monkeypatch.setattr(chat_terminal, "_chats", {chat})
    chat.move(chat_terminal.IDLE, None)
    return chat, held, closed


@pytest.mark.parametrize("waiting", [{"session_crons": [EVERY]}, {"background_tasks": [{"id": "x", "type": "shell"}]}])
async def test_a_terminal_chat_nobody_looks_at_stays_open_while_something_waits(terminal_chat, waiting):
    chat, held, closed = terminal_chat
    chat_terminal.hook_event(chat.token, {"hook_event_name": "Stop", **waiting}, ("", 0))
    watch = asyncio.create_task(chat_terminal._close_unwatched(held, chat))
    await asyncio.sleep(SETTLE)
    assert closed == [] and chat_terminal.state_of("chat") == (chat_terminal.IDLE, None, True)
    chat_terminal.hook_event(chat.token, {"hook_event_name": "UserPromptSubmit"}, ("", 0))
    chat_terminal.hook_event(chat.token, {"hook_event_name": "Stop"}, ("", 0))
    await asyncio.wait_for(watch, 1)
    assert closed == ["term"]


async def test_a_chat_opened_in_a_terminal_knows_what_the_app_left_scheduled(make):
    chat, _ = make()
    await chat._emit({"type": "session_crons", "crons": [_ahead(EVERY), _ahead(PACED)]})
    await chat.release_resident("opened in a terminal")
    assert [item["id"] for item in scheduled_prompts.resumed("chat")] == ["a"]
