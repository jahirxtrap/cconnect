"""How Agent Client Protocol traffic reads as the chat's own events, permission prompts and forms."""

import base64
import hashlib
import json
from typing import Any, Awaitable, Callable, Optional

import mcps
from mcps import databases as database_tools
from services import diffs, stopped_calls
from services.claude_runtime import _format_tool_input, _tool_naming
from services.questions import ALLOW_OPTION, ALWAYS_OPTION, DENY_OPTION, summarized

TOOL_NAMES = {
    "read": "Read",
    "edit": "Edit",
    "delete": "Delete",
    "move": "Move",
    "search": "Search",
    "execute": "Execute",
    "think": "Think",
    "fetch": "Fetch",
}
DEFERRED_KINDS = ("edit", "delete", "move")
FILE_KINDS = ("read", *DEFERRED_KINDS)
USER_AUDIENCE = "user"
TOOL_FAILED = "failed"
FINISHED = ("completed", TOOL_FAILED)
COMPACTION_DONE = "completed"
COMPACTION_RUNNING = "in_progress"
PERMISSION_IDS = {"allow_once": ALLOW_OPTION, "allow_always": ALWAYS_OPTION, "reject_once": DENY_OPTION, "reject_always": DENY_OPTION}

Share = Callable[[bytes, str, str], Awaitable[Optional[dict]]]
Watch = Callable[[str, str], None]


def _tool_names(update: dict) -> list[str]:
    meta = update.get("_meta") if isinstance(update.get("_meta"), dict) else {}
    named = [value.get("toolName") for value in meta.values() if isinstance(value, dict)]
    return [name for name in (update.get("name"), *named) if isinstance(name, str) and name]


def own_tool(update: dict) -> Optional[str]:
    """The cconnect tool an agent's call runs, whatever name, title or metadata the agent gives it."""
    return mcps.named_tool(*_tool_names(update), update.get("title"))


def _located(locations: Any) -> list[str]:
    return [
        f"path: {item['path']}" + (f":{item['line']}" if isinstance(item.get("line"), int) else "")
        for item in locations or []
        if isinstance(item, dict) and item.get("path")
    ]


def tool_input(title: str, raw: Any, kind: str = "other", locations: Any = None) -> str:
    paths = _located(locations)
    body = _format_tool_input(raw) if isinstance(raw, dict) and raw else json.dumps(raw) if raw else ""
    lines = [*paths, title, body] if kind in FILE_KINDS else [title, *paths, body]
    return "\n".join(line for line in lines if line)


def _for_user(content: Any) -> bool:
    audience = (content.get("annotations") or {}).get("audience") if isinstance(content, dict) else None
    return not isinstance(audience, list) or not audience or USER_AUDIENCE in audience


def _text_of(content: Any) -> str:
    if isinstance(content, dict) and content.get("type") == "text" and _for_user(content):
        return str(content.get("text") or "")
    return ""


def _raw_output(record: dict) -> str:
    raw = record.get("raw_output")
    return raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False) if raw else ""


class UpdateReader:
    def __init__(self, share: Share, watch: Watch, project: Callable[[], str], cancelled: Callable[[], bool] = lambda: False):
        self._share = share
        self._watch = watch
        self._project = project
        self._cancelled = cancelled
        self.tools: dict[str, dict] = {}
        self._diffs: set[str] = set()
        self._summaries: dict[str, list[str]] = {}

    async def events(self, update: dict, replaying: bool) -> list[dict]:
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            return await self._content(update.get("content"))
        if kind == "agent_thought_chunk":
            text = _text_of(update.get("content"))
            return [{"type": "thinking", "text": text}] if text else []
        if kind == "user_message_chunk":
            text = _text_of(update.get("content"))
            return [{"type": "user_text", "text": text}] if replaying and text else []
        if kind in ("tool_call", "tool_call_update"):
            return await self._tool(update)
        if kind == "plan":
            return [self._plan(update.get("entries") or [])]
        if kind == "compaction_update":
            return self._compaction(update)
        if kind == "compaction_summary_chunk":
            text = _text_of(update.get("content"))
            if text:
                self._summaries.setdefault(str(update.get("compactionId")), []).append(text)
            return []
        if kind == "notice":
            return [{
                "type": "notice",
                "name": str(update.get("title") or ""),
                "text": str(update.get("description") or ""),
                "level": str(update.get("severity") or "info"),
            }]
        return []

    async def _content(self, content: Any) -> list[dict]:
        if not isinstance(content, dict) or not _for_user(content):
            return []
        kind = content.get("type")
        if kind == "text":
            return [{"type": "assistant_text", "text": str(content.get("text") or "")}]
        if kind == "resource_link":
            label = content.get("title") or content.get("name") or content.get("uri")
            return [{"type": "assistant_text", "text": f"[{label}]({content.get('uri')})"}]
        if kind == "resource":
            resource = content.get("resource") or {}
            if "text" in resource:
                return [{"type": "assistant_text", "text": f"\n```\n{resource['text']}\n```\n"}]
            return await self._media(resource.get("blob"), resource.get("mimeType") or "", resource.get("uri") or "")
        if kind in ("image", "audio"):
            return await self._media(content.get("data"), content.get("mimeType") or "", content.get("uri") or "")
        return []

    async def _media(self, data: Any, mime: str, uri: str) -> list[dict]:
        if not isinstance(data, str) or not data:
            return []
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            return []
        shared = await self._share(raw, mime, uri)
        return [{"type": "shared", "files": [shared]}] if shared else []

    def _record(self, update: dict) -> dict:
        ident = str(update.get("toolCallId") or "")
        record = self.tools.setdefault(ident, {
            "id": ident,
            "kind": "other",
            "name": None,
            "own": None,
            "title": "",
            "status": "pending",
            "content": [],
            "locations": [],
            "raw_input": None,
            "raw_output": None,
            "shown": False,
            "file": False,
            "changes": [],
            "done": False,
            "denied": False,
            "terminals": set(),
        })
        for field in ("kind", "title", "status"):
            if update.get(field):
                record[field] = update[field]
        record["name"] = record["name"] or next(iter(_tool_names(update)), None)
        for field in ("content", "locations"):
            if isinstance(update.get(field), list):
                record[field] = [item for item in update[field] if isinstance(item, dict)]
        if update.get("rawInput") is not None:
            record["raw_input"] = update["rawInput"]
        if update.get("rawOutput") is not None:
            record["raw_output"] = update["rawOutput"]
        record["own"] = record["own"] or own_tool(update)
        return record

    async def _output(self, record: dict) -> tuple[str, list[dict]]:
        texts: list[str] = []
        media: list[dict] = []
        for item in record["content"]:
            if item.get("type") != "content":
                continue
            for event in await self._content(item.get("content")):
                if event["type"] == "assistant_text":
                    texts.append(event["text"])
                else:
                    media.append(event)
        return "\n".join(text for text in texts if text) or _raw_output(record), media

    async def _tool(self, update: dict) -> list[dict]:
        record = self._record(update)
        events: list[dict] = []
        for index, item in enumerate(record["content"]):
            if item.get("type") == "diff":
                events.extend(self._diff(record, item, index))
            elif item.get("type") == "terminal" and item.get("terminalId") and item["terminalId"] not in record["terminals"]:
                record["terminals"].add(item["terminalId"])
                self._watch(record["id"], item["terminalId"])
        own = record["own"]
        args = record["raw_input"] if isinstance(record["raw_input"], dict) else {}
        row = not (own and mcps.files_only(own))
        finished = record["status"] in FINISHED
        waiting = record["kind"] in DEFERRED_KINDS and not finished
        if not record["file"] and not record["shown"] and not waiting:
            record["shown"] = True
            if own and row:
                events.append({"type": "tool_use", "id": record["id"], **_tool_naming(own), "input": _format_tool_input(args), **database_tools.query_view(own, args)})
            elif row:
                named = bool(record["name"] and args)
                naming = _tool_naming(record["name"]) if record["name"] else {"name": TOOL_NAMES.get(record["kind"]), "mcp": False}
                events.append({
                    "type": "tool_use",
                    "id": record["id"],
                    **naming,
                    "input": _format_tool_input(args) if named else tool_input(record["title"], record["raw_input"], record["kind"], record["locations"]),
                })
        if finished and not record["done"]:
            record["done"] = True
            failed = stopped_calls.failure(self._stopped(record)) if record["status"] == TOOL_FAILED else {}
            if record["file"]:
                events.extend({"type": "tool_result", "tool_use_id": change, "content": "", **failed} for change in record["changes"])
            elif not record["terminals"]:
                text, media = await self._output(record)
                if row:
                    view = database_tools.result_view(own, text, args) if own else {}
                    events.append({"type": "tool_result", "tool_use_id": record["id"], "content": text, **failed, **view})
                    events.extend(media)
                handed = mcps.handed_files(own, args, text, self._project()) if own and not failed else []
                if handed:
                    events.append({"type": "shared", "files": handed, "id": record["id"]})
            elif failed:
                events.append({"type": "tool_result", "tool_use_id": record["id"], **failed})
        return events

    def _stopped(self, record: dict) -> Optional[str]:
        if record["denied"]:
            return stopped_calls.DENIED
        if self._cancelled():
            return stopped_calls.INTERRUPTED
        return next(filter(None, (stopped_calls.cause(_text_of(item.get("content"))) for item in record["content"])), None)

    def cut_short(self) -> list[dict]:
        cut = [record for record in self.tools.values() if not record["done"] and (record["shown"] or record["file"])]
        for record in cut:
            record["done"] = True
        return [
            {"type": "tool_result", "tool_use_id": ident, **stopped_calls.failure(self._stopped(record))}
            for record in cut
            for ident in (record["changes"] if record["file"] else [record["id"]])
        ]

    def _diff(self, record: dict, item: dict, index: int) -> list[dict]:
        path = str(item.get("path") or "")
        new = str(item.get("newText") or "")
        key = f"{path}\0{hashlib.sha256(new.encode('utf-8')).hexdigest()}"
        record["file"] = True
        if not path or key in self._diffs:
            return []
        self._diffs.add(key)
        change = record["id"] if index == 0 else f"{record['id']}-{index}"
        record["changes"].append(change)
        return [self.file_change(change, record["name"] or TOOL_NAMES.get(record["kind"]) or TOOL_NAMES["edit"], path, item.get("oldText") or "", new)]

    def file_change(self, ident: str, name: str, path: str, old: str, new: str) -> dict:
        return {"type": "file_change", "id": ident, "name": name, "path": path, "diff_lines": diffs.classify(diffs.unified(old, new, path))}

    def written(self, path: str, old: str, new: str) -> list[dict]:
        """A file the agent wrote through the client, shown unless a tool already showed that change."""
        key = f"{path}\0{hashlib.sha256(new.encode('utf-8')).hexdigest()}"
        if key in self._diffs or old == new:
            return []
        self._diffs.add(key)
        change = f"write-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]}"
        return [self.file_change(change, TOOL_NAMES["edit"], path, old, new), {"type": "tool_result", "tool_use_id": change, "content": ""}]

    def _plan(self, entries: list) -> dict:
        items = [
            {"content": str(entry.get("content") or ""), "status": str(entry.get("status") or "pending"), "active_form": str(entry.get("content") or "")}
            for entry in entries
            if isinstance(entry, dict)
        ]
        return {"type": "todos", "items": items}

    def _compaction(self, update: dict) -> list[dict]:
        status = update.get("status")
        ident = str(update.get("compactionId"))
        if status == COMPACTION_RUNNING:
            return [{"type": "compacting"}]
        chunks = self._summaries.pop(ident, [])
        if status != COMPACTION_DONE:
            return [{"type": "compacting_ended"}]
        listed = update.get("summary")
        summary = "".join(_text_of(item) for item in listed) if isinstance(listed, list) else "".join(chunks)
        return [{"type": "compact", "trigger": "auto", "pre_tokens": None, "post_tokens": None, "summary": summary}]


def permission(params: dict, tools: dict[str, dict]) -> dict:
    call = params.get("toolCall") or {}
    record = tools.get(str(call.get("toolCallId") or "")) or {}
    kind = call.get("kind") or record.get("kind") or "other"
    title = call.get("title") or record.get("title") or ""
    raw = call.get("rawInput") if call.get("rawInput") is not None else record.get("raw_input")
    locations = call.get("locations") if isinstance(call.get("locations"), list) else record.get("locations")
    content = call.get("content") if isinstance(call.get("content"), list) else record.get("content") or []
    previews = [
        line
        for item in content
        if isinstance(item, dict) and item.get("type") == "diff" and item.get("path")
        for line in diffs.unified(str(item.get("oldText") or ""), str(item.get("newText") or ""), str(item["path"]))
    ]
    shown = tool_input(title, raw, kind, locations)
    return {
        "kind": "permission",
        "tool_name": next(iter(_tool_names(call)), None) or record.get("name") or TOOL_NAMES.get(kind) or title,
        "tool_kind": kind,
        "tool_use_id": call.get("toolCallId"),
        "input": "\n".join([title, *previews]) if previews else shown,
        **summarized(title if previews else shown),
        "options": [
            {"id": str(option.get("optionId")), "label": str(option.get("name") or ""), "kind": option.get("kind")}
            for option in params.get("options") or []
            if isinstance(option, dict) and option.get("optionId")
        ],
        "free_text": "off",
    }


def permission_outcome(answer: dict, params: dict) -> dict:
    chosen = answer.get("option_id")
    known = {str(option.get("optionId")) for option in params.get("options") or [] if isinstance(option, dict)}
    if chosen in known:
        return {"outcome": {"outcome": "selected", "optionId": chosen}}
    return {"outcome": {"outcome": "cancelled"}}


def deny(params: dict, resolved: Optional[str], tools: dict[str, dict]) -> None:
    record = tools.get(str((params.get("toolCall") or {}).get("toolCallId")))
    if record is not None and resolved == DENY_OPTION:
        record["denied"] = True


def resolved_id(option_id: Optional[str], options: list) -> Optional[str]:
    kind = next((option.get("kind") for option in options if isinstance(option, dict) and option.get("id") == option_id), None)
    return PERMISSION_IDS.get(kind or "", option_id)
