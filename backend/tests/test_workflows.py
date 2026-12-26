import json

import pytest

from schemas.chat_events import CHAT_EVENT
from services import tool_views, visibility, workflows

SHOWN = {**visibility.defaults(), "tool_use": "full", "tokens": True, "timings": True}
PHASES = [{"type": "workflow_phase", "index": 1, "title": "Read"}, {"type": "workflow_phase", "index": 2, "title": "Join"}]


@pytest.fixture(autouse=True)
def no_runs():
    workflows._runs.clear()


def _agent(index: int, phase: int, **fields) -> dict:
    return {"type": "workflow_agent", "index": index, "label": f"agent {index}", "phaseIndex": phase, "model": "haiku", **fields}


def _started() -> dict:
    return {"tool_use_id": "call", "task_type": workflows.TASK, "workflow_name": "review", "description": "Review the change"}


def _progress(*agents: dict, **fields) -> dict:
    return {"tool_use_id": "call", "usage": {"duration_ms": 900}, "workflow_progress": [*PHASES, *agents], **fields}


def test_only_the_agents_that_changed_travel():
    workflows.progressed(_started())
    first = workflows.progressed(_progress(_agent(1, 1, state="start", startedAt=1), _agent(2, 1, state="start")))
    assert [(agent["index"], agent["state"]) for agent in first["run"]["agents"]] == [(1, "running"), (2, "waiting")]
    second = workflows.progressed(_progress(
        _agent(1, 1, state="done", startedAt=1, tokens=40, durationMs=700, resultPreview="ok"), _agent(2, 1, state="start"),
    ))
    assert [(agent["index"], agent["state"], agent["result"]) for agent in second["run"]["agents"]] == [(1, "done", "ok")]
    assert [phase["title"] for phase in second["run"]["phases"]] == ["Read", "Join"]
    CHAT_EVENT.validate_python(second)


def test_an_unchanged_run_says_nothing():
    workflows.progressed(_started())
    assert workflows.progressed(_progress(_agent(1, 1, state="start"))) is not None
    assert workflows.progressed(_progress(_agent(1, 1, state="start"))) is None


def test_other_tasks_are_not_runs():
    assert workflows.progressed({"tool_use_id": "call", "task_type": "local_agent"}) is None


def test_a_failed_agent_keeps_its_error():
    workflows.progressed(_started())
    event = workflows.progressed(_progress(_agent(1, 1, state="error", startedAt=1, error="no access")))
    assert [(agent["state"], agent["result"]) for agent in event["run"]["agents"]] == [("failed", "no access")]


def test_a_reopened_chat_reads_the_run_the_cli_saved(tmp_path):
    (tmp_path / "workflows").mkdir()
    saved = {"status": "completed", "durationMs": 1200, "workflowProgress": [*PHASES, _agent(1, 1, state="done", tokens=40, durationMs=700, resultPreview="ok")]}
    (tmp_path / "workflows" / "wf_ab-1.json").write_text(json.dumps(saved), encoding="utf-8")
    outcome = {"taskType": workflows.TASK, "runId": "wf_ab-1", "workflowName": "review", "summary": "Review the change"}
    run = workflows.written(tmp_path, "call", outcome, SHOWN)["workflow"]
    assert (run["name"], run["status"], run["duration_ms"], run["agents"][0]["tokens"]) == ("review", "completed", 1200, 40)
    hidden = workflows.written(tmp_path, "call", outcome, {**SHOWN, "tokens": False, "timings": False})["workflow"]
    assert (hidden["duration_ms"], hidden["agents"][0]["tokens"], hidden["agents"][0]["duration_ms"]) == (None, None, None)


def test_a_run_never_leaves_its_folder(tmp_path):
    (tmp_path / "other.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    assert workflows.written(tmp_path, "call", {"runId": "../other"}, SHOWN) == {}


def test_a_run_shows_as_much_as_the_tools():
    event = {"type": "workflow", "id": "call", "run": {"name": None, "duration_ms": 1, "phases": [], "agents": [{"tokens": 3, "result": "ok"}]}}
    results = {mode: visibility.shrink(event, {**SHOWN, "tool_use": mode}, {}) for mode in ("full", "label", "off")}
    assert results["full"]["run"]["agents"] == [{"tokens": 3, "result": "ok"}]
    assert results["label"]["run"]["agents"] == [{"tokens": 3, "result": None}]
    assert results["off"] is None


def test_the_findings_of_a_review_always_arrive_whole():
    raw = {"findings": [{"file": "a.py", "line": 3, "summary": "Wrong sum", "failure_scenario": "Empty list", "verdict": "CONFIRMED"}, "noise"]}
    view = tool_views.of_call(tool_views.FINDINGS, raw, None)
    assert [(item["file"], item["line"], item["verdict"], item["severity"]) for item in view["findings"]] == [("a.py", 3, "CONFIRMED", None)]
    event = {"type": "tool_use", "id": "call", "name": tool_views.FINDINGS, **view}
    assert visibility.shrink(event, {**SHOWN, "tool_use": "off"}, {}) == event
    CHAT_EVENT.validate_python(event)


@pytest.fixture
def workspace(tmp_path):
    for path in ("app/src/main.py", "app/src/util.py", "app/docs/guide.md", "site/src/main.py"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("x")
    for repo in ("app", "site"):
        (tmp_path / repo / ".git").mkdir()
    return tmp_path


@pytest.mark.parametrize("chat, files, found", [
    ("", ["src/main.py", "src/util.py"], ["app/src/main.py", "app/src/util.py"]),
    ("", ["app/src/main.py"], ["app/src/main.py"]),
    ("app", ["src/util.py", "src/gone.py"], ["app/src/util.py", "app/src/gone.py"]),
    ("app/src", ["docs/guide.md"], ["app/docs/guide.md"]),
])
def test_a_finding_names_its_file_from_its_repository(workspace, chat, files, found):
    raw = {"findings": [{"file": path, "summary": "Wrong"} for path in files]}
    view = tool_views.of_call(tool_views.FINDINGS, raw, str(workspace / chat))
    assert [item["file"] for item in view["findings"]] == [str(workspace / path) for path in found]


@pytest.mark.parametrize("path", ["src/main.py", "src/nowhere.py"])
def test_a_file_two_repositories_have_or_none_stays_as_written(workspace, path):
    view = tool_views.of_call(tool_views.FINDINGS, {"findings": [{"file": path, "summary": "Wrong"}]}, str(workspace))
    assert view["findings"][0]["file"] == path


def test_a_finding_with_its_whole_path_keeps_it(workspace):
    whole = str(workspace / "app" / "src" / "main.py")
    view = tool_views.of_call(tool_views.FINDINGS, {"findings": [{"file": whole, "summary": "Wrong"}, {"file": "docs/guide.md"}]}, str(workspace))
    assert [item["file"] for item in view["findings"]] == [whole, str(workspace / "app" / "docs" / "guide.md")]
