import json
from types import SimpleNamespace

import pytest

import mcps
from core import db
from mcps import components
from mcps.definition import ANSWER, ASKS_FIRST, TOOL_PREFIX
from services import claude_runtime, persistent_sessions

FORM = {"title": "Name", "blocks": [{"type": "input", "id": "name"}, {"type": "notes", "id": "more"}]}
TYPED = {"option_id": None, "values": {"name": "Ada", "more": "soon"}, "chat": None}


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


@pytest.fixture
def person():
    asked = []

    async def ask(payload):
        asked.append(payload)
        return TYPED

    return SimpleNamespace(asked=asked, ask=ask)


async def _filled(person, args: dict) -> dict:
    form = components.make_tools({"ask_user": person.ask, "capabilities": [components.CAPABILITY]})[0]
    return json.loads((await form.handler(args))["content"][0]["text"])


async def test_a_form_is_answered_before_its_call_runs(person):
    allow = claude_runtime._build_can_use_tool(person.ask)
    allowed = await allow(f"{TOOL_PREFIX}ask_component", FORM, SimpleNamespace(tool_use_id="call"))
    assert [(payload["kind"], payload["title"], payload["blocks"]) for payload in person.asked] == [("component", "Name", FORM["blocks"])]
    assert await _filled(person, allowed.updated_input) == {"submitted": True, "values": {"name": "Ada"}, "notes": {"more": "soon"}}
    assert len(person.asked) == 1
    await _filled(person, allowed.updated_input)
    assert len(person.asked) == 2


@pytest.mark.parametrize("made_up", ["token", {"values": {"name": "made up"}}])
async def test_an_answer_the_call_makes_up_is_asked_to_the_person(person, made_up):
    assert (await _filled(person, {**FORM, ANSWER: made_up}))["values"] == {"name": "Ada"}
    assert len(person.asked) == 1


@pytest.mark.parametrize("first", [True, False])
async def test_the_form_says_it_needs_the_person_only_when_the_chat_asks_first(person, monkeypatch, first):
    monkeypatch.setattr(mcps, "disabled_tools", set)
    server = mcps.build_cconnect_server(
        {"ask_user": person.ask, "capabilities": [components.CAPABILITY], ASKS_FIRST: first}, only=("ask_component",)
    )["instance"]
    listed = await server.get_request_handler(mcps.LIST_TOOLS).handler(None, None)
    assert [mcps.NEEDS_PERSON in (tool.meta or {}) for tool in listed.tools] == [first]


async def test_what_runs_past_its_turn_still_reaches_the_chat(person):
    session = persistent_sessions.PersistentSession({"scope": "chat"})
    heard = []

    async def listener(event):
        heard.append(event)

    session.listener, session.asker = listener, person.ask
    session.bind(persistent_sessions.TurnBinding(None, None, None))
    session.turn = None
    await session.emit({"type": "tool_use"})
    assert heard == [{"type": "tool_use"}] and await session.ask_user(FORM) == TYPED


def test_only_a_process_that_outlives_the_turn_sends_calls_to_the_background():
    assert claude_runtime._cli_env(None, True)["CLAUDE_AUTO_BACKGROUND_TASKS"] == "1"
    assert claude_runtime._cli_env(None)["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] == "1"
