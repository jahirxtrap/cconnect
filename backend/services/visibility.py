"""Per-connection chat visibility: what each socket asked to be sent."""

import uuid
from typing import Any, Callable, Iterable

from services import hook_events, settings_store
from services.event_rows import HISTORY_PAGE, notice_hidden, page_start, visible_rows

TYPES = ("thinking", "tool_use", "file_change", "hooks", "notices", "compact")

_RANK = {"off": 0, "label": 1, "full": 2}

_SIMPLE = {"thinking": "off", "tool_use": "off", "hooks": "off", "compact": "label"}

_STAMPS = ("seq", "channel", "parent")

_FILE_CHANGE_KEEP = ("type", "id", "path")

WORKING_PREFIX = "working-"

_TIMINGS = {"tool_result": "ms", "agent_result": "duration_ms"}

_CLOSERS = frozenset({
    "assistant_text", "user", "interaction_request", "plan", "command", "notification",
    "summary", "compact", "compact_summary", "api_error", "done", "interrupted",
})


def defaults() -> dict:
    return resolve(None)


def resolve(prefs: dict | None) -> dict:
    out = {name: settings_store.visibility_mode(name) for name in TYPES}
    out["simple"] = bool(settings_store.get("simple_mode"))
    out["tokens"] = bool(settings_store.get("show_tokens"))
    out["timings"] = bool(settings_store.get("show_tool_time"))
    for key, value in (prefs or {}).items():
        if key in ("simple", "tokens", "timings"):
            if value is not None:
                out[key] = bool(value)
        elif key in TYPES and value in _RANK:
            out[key] = value
    return _applied(out)


def _applied(prefs: dict) -> dict:
    return {**prefs, **_SIMPLE} if prefs.get("simple") else prefs


def ceiling(everyone: Iterable[dict]) -> dict:
    """The most detail any attached socket asked for, so the turn never produces
    (nor buffers for replay) content nobody wants."""
    listed = [p for p in everyone if p]
    if not listed:
        return defaults()
    out = {name: "off" for name in TYPES}
    for prefs in listed:
        for name in TYPES:
            if _RANK[prefs.get(name, "off")] > _RANK[out[name]]:
                out[name] = prefs[name]
    out["simple"] = all(p.get("simple") for p in listed)
    out["tokens"] = any(p.get("tokens") for p in listed)
    out["timings"] = any(p.get("timings") for p in listed)
    return out


def new_carry() -> dict:
    return {"working": None, "thinking": False}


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
        items = [item for item in event.get("items") or [] if not notice_hidden(item, prefs)]
        return {**event, "items": items} if items else None

    if not prefs.get("tokens"):
        if kind == "thinking_tokens":
            return None
        if kind == "agent_result":
            event = {key: value for key, value in event.items() if key != "tokens"}

    if not prefs.get("timings") and kind in _TIMINGS:
        event = {key: value for key, value in event.items() if key != _TIMINGS[kind]}

    simple = prefs.get("simple")
    if kind == "working" or (simple and event.get("parent") and kind != "file_change"):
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

    if kind in ("tool_use", "tool_result") and (event.get("query") or event.get("statements") is not None):
        _reset(carry)
        return event

    if kind in ("tool_use", "tool_result", "agent", "program"):
        mode = prefs["tool_use"]
        if mode == "off":
            return _working(event, prefs, carry)
        _reset(carry)
        if kind == "tool_result" and mode != "full":
            return {key: value for key, value in event.items() if key != "content"}
        return event

    if kind == "file_change":
        mode = prefs["file_change"]
        if mode == "off":
            return _working(event, prefs, carry)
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
            return _working(event, prefs, carry)
        _reset(carry)
        return hook_events.shown(event, prefs["hooks"])

    if kind in ("compact", "compact_summary") and prefs["compact"] == "label":
        _reset(carry)
        return {**event, "summary": ""}

    if kind in _CLOSERS:
        _reset(carry)
    return event


def _working(event: dict, prefs: dict, carry: dict, numbered: bool = True) -> dict | None:
    if not prefs.get("simple") or carry["working"]:
        return None
    carry["working"] = f"{WORKING_PREFIX}{uuid.uuid4().hex}"
    carry["thinking"] = False
    stamps = {key: value for key, value in _stamps(event).items() if key != "parent" and (numbered or key != "seq")}
    return {"type": "working", "id": carry["working"], **stamps}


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
