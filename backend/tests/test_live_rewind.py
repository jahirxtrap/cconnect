import json

import pytest

from services import sessions
from services.persistent_sessions import REWIND, PersistentSession

FEATURE = "rewind_replaces_restart_v2"
SESSION = "11111111-2222-4333-8444-555555555555"


class Resident(PersistentSession):
    def __init__(self, answers):
        super().__init__({"scope": "chat"})
        self.features = frozenset({FEATURE})
        self.answers = answers
        self.asked = []

    async def request(self, subtype, **payload):
        assert subtype == REWIND and payload["replaces_restart"] is True
        self.asked.append(payload["target_message_uuid"])
        return self.answers.get(payload["target_message_uuid"])


def _cut(before):
    return {"rewound": True, "precedingAssistantUuid": before}


@pytest.mark.parametrize(("answers", "done"), [
    ({"p3": _cut("a2"), "p2": _cut("a1")}, True),
    ({"p3": {"rewound": False, "reason": "target_not_found"}, "p2": _cut("a1")}, True),
    ({"p3": _cut("a2"), "p2": {"rewound": False, "reason": "delivered_poll_events_in_range"}}, False),
    ({}, False),
])
async def test_a_standing_cli_rewinds_only_when_it_lands_on_the_anchor(answers, done):
    resident = Resident(answers)
    assert await resident.rewind(["p3", "p2"], "a1") is done
    assert resident.asked == ["p3", "p2"]


async def test_a_cli_that_would_keep_the_removed_tasks_is_not_asked():
    resident = Resident({"p2": _cut("a1")})
    resident.features = frozenset({"rewind_replaces_restart_v1"})
    assert await resident.rewind(["p2"], "a1") is False
    assert resident.asked == []


def _row(kind, uuid, parent, content, **extra):
    return {"type": kind, "uuid": uuid, "parentUuid": parent, "message": {"role": kind, "content": content}, **extra}


ROWS = [
    _row("user", "p1", None, "first"),
    _row("assistant", "a1", "p1", [{"type": "text", "text": "one"}]),
    _row("user", "gone", "a1", "rewound before"),
    _row("assistant", "gone-a", "gone", [{"type": "text", "text": "dropped"}]),
    _row("user", "p2", "a1", "second"),
    _row("assistant", "a2", "p2", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]),
    _row("user", "r2", "a2", [{"type": "tool_result", "tool_use_id": "t1", "content": "done"}]),
    _row("assistant", "a3", "r2", [{"type": "text", "text": "two"}]),
    _row("user", "side", "a3", "to a subagent", isSidechain=True),
    _row("user", "p3", "a3", [{"type": "text", "text": "third"}]),
    _row("assistant", "a4", "p3", [{"type": "text", "text": "three"}]),
]


@pytest.mark.parametrize(("anchor", "prompts"), [("a1", ["p3", "p2"]), ("a3", ["p3"]), ("a4", []), ("unknown", [])])
def test_the_prompts_to_drop_follow_the_active_branch(monkeypatch, tmp_path, anchor, prompts):
    file = tmp_path / f"{SESSION}.jsonl"
    file.write_text("".join(json.dumps(row) + "\n" for row in ROWS), encoding="utf-8")
    monkeypatch.setattr(sessions, "_session_file", lambda project, session, trashed=False: file)
    assert sessions.prompts_after("project", SESSION, anchor) == prompts
