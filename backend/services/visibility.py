"""Per-connection chat visibility: what each socket asked to be sent."""

import uuid
from collections.abc import Callable
from typing import Any

from services import hook_events, settings_store, workflows
from services.event_rows import HISTORY_PAGE, notice_hidden, page_start, visible_rows

TYPES = ("thinking", "tool_use", "file_change", "hooks", "notices", "compact")

_MODES = ("off", "label", "full")

_SIMPLE = {"thinking": "off", "tool_use": "off", "hooks": "off", "compact": "label"}

_STAMPS = ("seq", "channel", "parent")

_FILE_CHANGE_KEEP = ("type", "id", "path")

WORKING_PREFIX = "working-"

PROGRAM_PREFIX = "program-"

_CALLS = frozenset({"tool_use", "file_change", "tool_result"})

EVERYTHING = {**dict.fromkeys(TYPES, "full"), "simple": False, "tokens": True, "timings": True}

THINKING = {"thinking": True}

_AGENT = "Agent"

_DESCRIPTION = "description: "

_TIMINGS = {"tool_result": "ms", "agent_result": "duration_ms", "task_running": "duration_ms", "task_progress": "duration_ms"}
_TOKENS = frozenset({"agent_result", "task_running", "task_progress"})

_CLOSERS = frozenset({
    "assistant_text", "user", "interaction_request", "plan", "command", "notification",
    "summary", "compact", "compact_summary", "api_error", "done", "interrupted",
})


def is_call(event: dict) -> bool:
    """Whether a row is a tool call or its result, the only rows a script holds."""
    return event.get("type") in _CALLS


def whole(event: dict) -> bool:
    return any(event.get(key) is not None for key in ("query", "statements", "findings"))


def defaults() -> dict:
    return resolve(None)


def resolve(prefs: dict | None) -> dict:
    out = {name: settings_store.visibility_mode(name) for name in TYPES}
    out["simple"] = bool(settings_store.get("simple_mode"))
    out["tokens"] = bool(settings_store.get("show_tokens"))
    out["timings"] = bool(settings_store.get("show_timings"))
    for key, value in (prefs or {}).items():
        if key in ("simple", "tokens", "timings"):
            if value is not None:
                out[key] = bool(value)
        elif key in TYPES and value in _MODES:
            out[key] = value
    return _applied(out)


def _applied(prefs: dict) -> dict:
    return {**prefs, **_SIMPLE} if prefs.get("simple") else prefs


def new_carry() -> dict:
    return {"working": None, "thinking": False, "edits": set(), "activity": {}, "held": set(), "steps": {}}


def _step(tool: Any, given: Any) -> dict:
    return {"tool": tool, "input": given} if isinstance(tool, str) and tool else {}


def _described(description: Any) -> str:
    return f"{_DESCRIPTION}{description.strip()}" if isinstance(description, str) and description.strip() else ""


def activity(event: dict) -> dict | None:
    """What the working marker says while this event's call runs; None leaves it as it is."""
    kind = event.get("type")
    if kind == "working":
        return {key: event[key] for key in ("tool", "input", "thinking") if event.get(key)}
    if kind == "thinking":
        return THINKING
    if kind == "tool_use":
        return _step(event.get("name"), event.get("input") or "")
    if kind == "file_change":
        return _step(event.get("name"), f"file_path: {event.get('path') or ''}")
    if kind == "agent":
        return _step(event.get("subagent_type") or _AGENT, _described(event.get("description")))
    if kind == "program":
        return _step(event.get("name"), _described(event.get("description")))
    return None


def shrink(event: dict, prefs: dict, carry: dict) -> dict | list[dict] | None:
    """Cut one event down to what this socket wants, or drop it entirely.
    In simple mode a dropped event becomes a single ``working`` marker per batch."""
    kind = event.get("type")

    if kind == "history":
        rows = visible_rows(event.get("items") or [], prefs)
        start = page_start(rows, len(rows), HISTORY_PAGE)
        return {**event, "items": rows[start:], "start_index": start, "has_more": start > 0}

    if notice_hidden(event, prefs):
        return None

    if kind == "tail":
        return {**event, "items": [item for item in event.get("items") or [] if not notice_hidden(item, prefs)]}

    if kind in ("thinking_time", "thinking_tokens") and prefs["thinking"] == "off":
        return None

    parent = event.get("parent")
    if parent and prefs["tool_use"] == "off":
        if parent.startswith(PROGRAM_PREFIX):
            event = {key: value for key, value in event.items() if key != "parent"}
        elif kind != "file_change" or not prefs.get("simple"):
            return None

    if not prefs.get("tokens"):
        if kind == "thinking_tokens":
            return None
        if kind in _TOKENS:
            event = {key: value for key, value in event.items() if key != "tokens"}

    if not prefs.get("timings") and kind in _TIMINGS:
        event = {key: value for key, value in event.items() if key != _TIMINGS[kind]}

    if kind == "tool_result" and event.get("tool_use_id") in carry["edits"]:
        carry["edits"].discard(event["tool_use_id"])
        return event

    if kind == "calls":
        return [event, *_begun(event, prefs, carry)]

    simple = prefs.get("simple")
    if kind == "working":
        return _working(event, prefs, carry)

    if kind == "thinking":
        mode = prefs["thinking"]
        if mode == "off":
            return _working(event, prefs, carry)
        if mode == "label":
            if carry["thinking"]:
                return None
            carry["thinking"] = True
            return {"type": "thinking", "label": True, **_stamps(event)}
        carry["thinking"] = True
        return event

    if kind in ("tool_use", "tool_result") and whole(event):
        _reset(carry)
        return event

    if kind == "workflow":
        return None if prefs["tool_use"] == "off" else {**event, "run": workflows.trimmed(event["run"], prefs)}

    if kind in ("tool_use", "tool_result", "agent", "program"):
        mode = prefs["tool_use"]
        if mode == "off":
            return None if kind == "tool_result" else _working(event, prefs, carry)
        _reset(carry)
        if kind == "tool_result" and mode != "full":
            return {key: value for key, value in event.items() if key != "content"}
        return event

    if kind == "file_change":
        mode = prefs["file_change"]
        if mode == "off":
            return _working(event, prefs, carry)
        if event.get("id"):
            carry["edits"].add(event["id"])
        kept = {key: value for key, value in event.items() if key in _FILE_CHANGE_KEEP}
        shown = {**kept, "label": True, **_stamps(event)} if mode == "label" else event
        if not simple:
            _reset(carry)
            return shown
        opened = _working(event, prefs, carry, numbered=False)
        inside = {**shown, "parent": carry["working"]}
        return [opened, inside] if opened else inside

    if kind == "hook":
        if prefs["hooks"] == "off":
            return None
        _reset(carry)
        return hook_events.shown(event, prefs["hooks"])

    if kind in ("compact", "compact_summary") and prefs["compact"] == "label":
        _reset(carry)
        return {**event, "summary": ""}

    if kind in _CLOSERS:
        _reset(carry)
    return event


def _begun(event: dict, prefs: dict, carry: dict) -> list[dict]:
    """The working markers of the held calls whose turn came."""
    carry["held"] = set(event["waiting"])
    freed = {call: step for call, step in carry["steps"].items() if call not in carry["held"]}
    markers = []
    for call, step in freed.items():
        del carry["steps"][call]
        if call in event["running"]:
            markers.append(_working({**_stamps(event), **step, "type": "working"}, prefs, carry))
    return [marker for marker in markers if marker]


def _working(event: dict, prefs: dict, carry: dict, numbered: bool = True) -> dict | None:
    if not prefs.get("simple"):
        return None
    now = activity(event)
    if event.get("id") in carry["held"]:
        carry["steps"][event["id"]], now = now or {}, None
    stamps = {key: value for key, value in _stamps(event).items() if key != "parent" and (numbered or key != "seq")}
    if carry["working"]:
        if now is None or now == carry["activity"]:
            return None
        carry["activity"] = now
        return {"type": "working", "id": carry["working"], **now, **stamps}
    if now == THINKING:
        return None
    carry["working"] = f"{WORKING_PREFIX}{uuid.uuid4().hex}"
    carry["thinking"] = False
    carry["activity"] = now or {}
    return {"type": "working", "id": carry["working"], **carry["activity"], **stamps}


def _reset(carry: dict) -> None:
    carry["working"] = None
    carry["thinking"] = False


def _stamps(event: dict) -> dict:
    return {key: event[key] for key in _STAMPS if key in event}


def sink_for(send: Callable, holder: dict) -> Callable:
    """Wrap a socket's send with its own visibility, so filtering happens per
    connection instead of once for everyone attached to the session."""
    carry = new_carry()

    async def filtered(payload: dict) -> Any:
        out = shrink(payload, holder["prefs"], carry)
        for item in out if isinstance(out, list) else [out] if out is not None else []:
            await send(item)

    return filtered
