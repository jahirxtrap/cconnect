import pytest

from services.acp_events import UpdateReader


async def _share(*_):
    return None


@pytest.fixture
def reader():
    return UpdateReader(_share, lambda *_: None, lambda: "project")


def _diff(path: str) -> dict:
    return {"type": "diff", "path": path, "oldText": "one\n", "newText": f"one\n{path}\n"}


def _edit(status: str, **fields) -> dict:
    return {"sessionUpdate": "tool_call_update", "toolCallId": "e", "kind": "edit", "status": status, **fields}


def _told(events: list[dict]) -> list[tuple]:
    return [(event["type"], event.get("id") or event.get("tool_use_id"), event.get("is_error")) for event in events]


@pytest.mark.parametrize(("status", "failed"), [("completed", None), ("failed", True)])
async def test_every_file_of_an_agents_edit_ends_with_its_call(reader, status, failed):
    asked = await reader.events(_edit("pending", content=[_diff("/a"), _diff("/b")]), False)
    assert _told(asked) == [("file_change", "e", None), ("file_change", "e-1", None)]
    assert await reader.events(_edit("in_progress"), False) == []
    assert _told(await reader.events(_edit(status), False)) == [("tool_result", "e", failed), ("tool_result", "e-1", failed)]


def test_a_file_written_through_the_app_is_done_as_it_shows(reader):
    change, ended = reader.written("/a", "one\n", "two\n")
    assert (change["type"], ended["type"], ended["tool_use_id"]) == ("file_change", "tool_result", change["id"])
