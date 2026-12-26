import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional

TOOL = "Workflow"
TASK = "local_workflow"
STOPPED = "stopped"
_FAILED = frozenset({"failed", "error"})
_ENDED = frozenset({"done", "completed", *_FAILED, "skipped", STOPPED, "killed"})
_RUN_ID = re.compile(r"wf_[\w-]+")
_PHASE = "workflow_phase"
_AGENT = "workflow_agent"
_TEXT_LIMIT = 4_000
_KEPT_RUNS = 50

_runs: OrderedDict[str, dict] = OrderedDict()


def _text(value: Any) -> Optional[str]:
    return value.strip()[:_TEXT_LIMIT] or None if isinstance(value, str) else None


def _count(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _state(raw: dict) -> str:
    state = str(raw.get("state") or "")
    if state in _FAILED:
        return "failed"
    if state in _ENDED:
        return "done"
    return "running" if raw.get("startedAt") else "waiting"


def _agent(raw: dict) -> dict:
    tool, step = _text(raw.get("lastToolName")), _text(raw.get("lastToolSummary"))
    return {
        "index": raw["index"],
        "label": _text(raw.get("label")) or "",
        "phase": _count(raw.get("phaseIndex")),
        "state": _state(raw),
        "model": _text(raw.get("model")),
        "tokens": _count(raw.get("tokens")),
        "duration_ms": _count(raw.get("durationMs")),
        "step": ": ".join(filter(None, (tool, step))) or None,
        "prompt": _text(raw.get("promptPreview")),
        "result": _text(raw.get("resultPreview")) or _text(raw.get("error")),
    }


def _parts(progress: Any) -> tuple[dict[int, str], dict[int, dict]]:
    items = [item for item in progress if isinstance(item, dict) and _count(item.get("index")) is not None] if isinstance(progress, list) else []
    phases = {item["index"]: _text(item.get("title")) or "" for item in items if item.get("type") == _PHASE}
    return phases, {item["index"]: _agent(item) for item in items if item.get("type") == _AGENT}


def _shape(run: dict, agents: dict[int, dict]) -> dict:
    return {
        **{key: run[key] for key in ("name", "description", "status", "duration_ms")},
        "phases": [{"index": index, "title": title} for index, title in sorted(run["phases"].items())],
        "agents": [agent for _, agent in sorted(agents.items())],
    }


def trimmed(run: dict, vis: dict) -> dict:
    kept = {"tokens": vis.get("tokens"), "duration_ms": vis.get("timings"), "result": vis["tool_use"] == "full"}
    hidden = {key: None for key, shown in kept.items() if not shown}
    if not hidden:
        return run
    return {**run, **{key: None for key in hidden if key in run}, "agents": [{**agent, **hidden} for agent in run["agents"]]}


def progressed(data: dict) -> Optional[dict]:
    call = data.get("tool_use_id")
    if not isinstance(call, str) or not (call in _runs or data.get("task_type") == TASK):
        return None
    run = _runs.setdefault(call, {"name": None, "description": None, "status": None, "duration_ms": None, "phases": {}, "agents": {}})
    while len(_runs) > _KEPT_RUNS:
        _runs.popitem(last=False)
    before = _shape(run, {})
    if data.get("task_type") == TASK:
        run["name"], run["description"] = _text(data.get("workflow_name")), _text(data.get("description"))
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    run["status"] = _text(data.get("status"))
    run["duration_ms"] = _count(usage.get("duration_ms")) or run["duration_ms"]
    phases, agents = _parts(data.get("workflow_progress"))
    run["phases"].update(phases)
    changed = {index: agent for index, agent in agents.items() if run["agents"].get(index) != agent}
    run["agents"].update(changed)
    told = _shape(run, changed)
    return {"type": "workflow", "id": call, "run": told} if changed or told != before else None


def written(session_dir: Path, call: Any, outcome: Any, vis: dict) -> dict:
    if isinstance(call, str) and call in _runs:
        return {"workflow": trimmed(_shape(_runs[call], _runs[call]["agents"]), vis)}
    run_id = outcome.get("runId") if isinstance(outcome, dict) else None
    if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
        return {}
    try:
        saved = json.loads((session_dir / "workflows" / f"{run_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    phases, agents = _parts(saved.get("workflowProgress"))
    run = {
        "name": _text(outcome.get("workflowName")),
        "description": _text(outcome.get("summary")),
        "status": _text(saved.get("status")) or STOPPED,
        "duration_ms": _count(saved.get("durationMs")),
        "phases": phases,
    }
    return {"workflow": trimmed(_shape(run, agents), vis)}
