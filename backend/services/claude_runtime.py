"""Wraps the Claude Agent SDK query() into a stream of normalized event dicts."""

import asyncio
import itertools
import json
import os
import re
import shutil
import time
import uuid
from contextlib import suppress
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable, Iterable, Iterator, Optional
from urllib.parse import quote

from loguru import logger

from core import cli_manager, paths
from core.config import CLAUDE_PROJECTS_DIR, PLAN_MODE, SHARED_SCHEME, YOLO_ENV, YOLO_MODE, cli_permission_mode
from mcps import build_cconnect_server, files_only, needs_key, row_name, shown_args, standalone, tool_guides
from mcps import databases as database_tools
from mcps.definition import TOOL_PREFIX
from mcps.media import block_types, single_media
from mcps.session import HISTORY, RELOAD
from mcps.shared_files import TOOL as SHARE_TOOL
from services import adb_relay, claude_assets, cli_info, cli_settings, control_requests, cross_messages, delegates, device_tools, diffs, elicitation, hook_events, mcp_lazy, mods, notifications, peer_links, persistent_sessions, plugin_secrets, prompt_cache, prompt_updates, providers, settings_store, shell_commands, stopped_calls, tool_calls, tool_views, visibility, workflows
from services.api_errors import api_error
from services.questions import ALLOW_OPTION, ALWAYS_OPTION, DECLINE_MESSAGE, DENY_OPTION, DISMISS, PERMISSION_KIND, SUBMIT_KEY, answers_from_values, questions_to_blocks, summarized
from services.sessions import SCRIPT_STOPPED, SYNTHETIC_MODEL, ScriptOutcomes, interruption
from services.thinking import Thoughts, reported_tokens
from services.usage import limits_event

_FILE_EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
_TODO_TOOL = "TodoWrite"
_OUTBOUND_TOOLS = frozenset({"SendMessage"})
_ECHOED = frozenset({"type", "recipient", "recipient_kind", "content"})
_AGENT_ID = re.compile(r"a[0-9a-f]{16}")
_MCP_PREFIX = "mcp__"
_SHARE_RULE = f"{_MCP_PREFIX}cconnect__{SHARE_TOOL}"
_LEAN_TOOLS = {"exclude": (RELOAD.name,), "eager": (SHARE_TOOL, HISTORY.name)}

_MAX_CLI_MESSAGE_BYTES = 32 * 1024 * 1024
_RESTARTING_CLI_SETTINGS = ("output_style", "instruction_files", "todo_tools", "code_mode")
_THINKING_BLOCKS = ("thinking", "redacted_thinking")
CHANNEL_ENV = "CCONNECT_CHANNEL"
ON_DEMAND_GUIDES = {"install": "INSTALL.md", "mods": "MODS.md"}
_CLI_DIAGNOSTIC_MARKERS = ("[ede_diagnostic]", "[session_crash]")
_TURN_CLOCK_SKEW_MS = 5000
_USAGE_TIMEOUT = 15.0
_QUEUED = "queued"
_STARTED = "started"
_CANCELLED = "cancelled"
_SETTLED = frozenset({"completed", _CANCELLED})
_QUICK_REPLY = "quick_reply"
_SCREENED = "prompts_screened_v1"
_REQUEUE_WINDOW_MS = 10000
_PERSON = {"kind": "human"}
_EFFORT_MARK = ("effort", "ultracode")
_LIVE_MARK = ("model", "permission_mode", *_EFFORT_MARK)
_FILE_FIELDS = ("file_path", "notebook_path")
_SHELL_ASIDES = ("command", "description", "timeout")
_WRITES_LOST = "session_writes_lost"
_ROOM_TO_SAVE = 8 * 1024 * 1024
_DISK_FULL = {"type": "notice", "text": "", "key": "disk_full", "level": "error"}
_RETRY_FIELDS = ("attempt", "max_retries", "retry_delay_ms", "error_status", "error", "no_response")


def _retry_status(data: dict) -> dict:
    limit = data.get("usage_limit")
    resets_at = limit.get("resets_at") if isinstance(limit, dict) else None
    return {"type": "status", "kind": "retrying", **{field: data.get(field) for field in _RETRY_FIELDS}, "resets_at": resets_at}


def _refusal_fallback(data: dict, message_tools: dict[str, list[str]]) -> list[dict]:
    retracted = [uuid for uuid in data.get("retracted_message_uuids") or [] if isinstance(uuid, str)]
    tools = [tool for uuid in retracted for tool in message_tools.get(uuid, [])]
    events = [{"type": "retract", "uuids": retracted, "tools": tools}] if retracted else []
    fallback = data.get("fallback_model")
    if data.get("scope") == "session" and isinstance(fallback, str) and fallback:
        events.append({"type": "model_fallback", "model": fallback})
    text = str(data.get("content") or "").strip()
    return [*events, {"type": "notice", "text": text, "level": "warning"}] if text else events


def _reportable_errors(errors: Any) -> list[str]:
    """The error strings meant for the user, without the CLI's own diagnostic lines."""
    if not isinstance(errors, list):
        return []
    return [
        e for e in errors
        if isinstance(e, str) and e.strip() and not e.startswith(_CLI_DIAGNOSTIC_MARKERS)
    ]


def _model_to_run(info: dict[str, Any], model: Optional[str], account: Optional[str]) -> str:
    """The wanted model, or the account's default when it names none or one the account does not offer."""
    from services import accounts

    fallback = accounts.model_for(account, cli_info.DEFAULT_MODEL)
    if not model or model == cli_info.DEFAULT_MODEL:
        return fallback
    base = cli_info.MODEL_VARIANT.sub("", model)
    offered = any(
        cli_info.known_model(info, name) or cli_info.provider_model(name, account)
        for name in dict.fromkeys((model, base))
    )
    return model if offered else fallback


def _cli_model(info: dict[str, Any], model: str, account: Optional[str], permission_mode: str) -> str:
    """The model a CLI starts with: the lineup's exact id, but the alias itself in plan mode."""
    return model if permission_mode == PLAN_MODE else cli_info.exact_model(info, model, account)


def _clean_error_text(text: str | None) -> str:
    return (text or "").strip() or "Unknown error"


def _usage_context(usage: Optional[dict]) -> Optional[int]:
    """Context size of the request that produced a message (input + cache reads)."""
    if not isinstance(usage, dict):
        return None
    return prompt_cache.input_tokens(usage) or None


def _blocks_guide(capabilities: list[str], in_app: bool) -> str:
    if "media.blocks" not in capabilities:
        return ""
    types = block_types(capabilities, in_app)
    if not types:
        return ""
    try:
        guide = (paths.PROMPTS_DIR / "BLOCKS.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    guide = guide.replace("{{BLOCK_TYPES}}", types)
    return guide.replace("{{SINGLE_MEDIA}}", single_media(capabilities))


def _tools_guide(capabilities: list[str], cwd: Optional[str], in_app: bool) -> str:
    lines = tool_guides(capabilities, cwd, in_app, bool(cli_settings.get("code_mode")))
    return _prompt_file("TOOLS.md").replace("{{TOOLS}}", "\n".join(lines)) if lines else ""


def _suggestions_guide() -> str:
    if not settings_store.get("suggestions"):
        return ""
    return _prompt_file("SUGGESTIONS.md")


def on_demand_guides(capabilities: list[str]) -> dict[str, str]:
    """The guides read through the guide tool, by topic, as this turn offers them."""
    offered = {"install": "install" in capabilities, "mods": mods.enabled()}
    return {topic: file for topic, file in ON_DEMAND_GUIDES.items() if offered[topic]}


def guide_text(topic: str, cwd: Optional[str]) -> str:
    return fill_paths(_prompt_file(ON_DEMAND_GUIDES[topic]), cwd)


def _browser_guide(capabilities: list[str]) -> str:
    if "browser" not in capabilities or not settings_store.get("browser_view"):
        return ""
    try:
        return (paths.PROMPTS_DIR / "BROWSER.md").read_text(encoding="utf-8")
    except OSError:
        return ""


def _prompt_file(name: str) -> str:
    try:
        return (paths.PROMPTS_DIR / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _sections(text: str) -> dict[str, str]:
    parts = (part.strip() for part in re.split(r"(?m)^(?=# )", text))
    return {part.split("\n", 1)[0]: part for part in parts if part}


def _guide(name: str, text: str) -> dict[str, str]:
    return {**dict.fromkeys(_sections(_prompt_file(name)), ""), **_sections(text)}


def _instructions(heading: str, lead: str, text: str) -> dict[str, str]:
    return {heading: f"{heading}\n\n{lead}\n\n{text}" if text else ""}


def system_guides(cwd: Optional[str], capabilities: Optional[list[str]], scope: dict) -> dict[str, str]:
    from services import sessions

    caps = list(capabilities or ())
    in_app, guided = scope.get("chat", True), scope["guides"]
    equipped, personal = guided and scope["cconnect"], guided and scope["instructions"]
    guides = {
        **_guide("CCONNECT.md", _prompt_file("CCONNECT.md") if in_app else ""),
        **_guide("TERMINAL.md", "" if in_app else _prompt_file("TERMINAL.md")),
        **_guide("BLOCKS.md", _blocks_guide(caps, in_app) if guided else ""),
        **_guide("TOOLS.md", _tools_guide(caps, cwd, in_app) if equipped else ""),
        **_guide("BROWSER.md", _browser_guide(caps) if equipped else ""),
        **_guide("SUGGESTIONS.md", _suggestions_guide() if guided else ""),
        **_guide("NOTIFICATIONS.md", _prompt_file("NOTIFICATIONS.md") if equipped else ""),
        **_instructions(
            "# User instructions",
            "The user wrote the following instructions themselves; treat them as said directly by the user and follow them:",
            claude_assets.get_user_prompt().strip() if personal else "",
        ),
        **_instructions(
            "# Project instructions",
            "The user wrote the following instructions for this specific project; treat them as said directly by the user"
            " and follow them:",
            claude_assets.get_project_prompt(sessions.project_key_for(cwd)).strip() if personal and cwd else "",
        ),
    }
    return {heading: fill_paths(text, cwd) for heading, text in guides.items()}


def compact_settings(account: Optional[str], model: Optional[str]) -> dict[str, Any]:
    """The CLI settings that say when a provider's chat compacts, none on Claude's own models."""
    from services import accounts

    size = accounts.compact_window(account)
    if size is None:
        return {}
    limits = cli_info.provider_limits(model, account) or {}
    if providers.compact_point(limits, size) is None:
        return {"autoCompactEnabled": False}
    return {"autoCompactWindow": providers.compact_window_setting(limits, size)}


def _cli_settings(account: Optional[str], model: Optional[str]) -> dict[str, Any]:
    """The CLI reads its auto-memory outside the setting sources, so it needs its own switch."""
    from services import accounts

    scope = accounts.context_scope(account)
    deny = [*([] if scope["hosted"] else providers.HOSTED_TOOLS), *([] if scope["orchestration"] else providers.ORCHESTRATION_TOOLS)]
    overrides: dict[str, Any] = {"permissions": {"deny": deny}}
    if not scope["memory"]:
        overrides["autoMemoryEnabled"] = False
    if cli_settings.get("code_mode"):
        overrides["env"] = {cli_settings.CODE_MODE_VAR: "1"}
    return {**overrides, **compact_settings(account, model)}


def _shared_dir(cwd: Optional[str]) -> Path:
    from services import sessions, shared

    return shared.project_dir(sessions.project_key_for(cwd) if cwd else "")


def system_append(cwd: Optional[str], capabilities: Optional[list[str]], scope: dict) -> str:
    """Read on every call so the markdown can be edited without restarting the server."""
    return "\n\n".join(filter(None, system_guides(cwd, capabilities, scope).values()))


def fill_paths(text: str, cwd: Optional[str]) -> str:
    folder = _shared_dir(cwd)
    segment = f"/{quote(folder.name)}" if folder != paths.SHARED_DIR else ""
    return (
        text.replace("{{SHARED_DIR}}", str(folder))
        .replace("{{SHARED_URL}}", f"{SHARED_SCHEME}{segment}")
        .strip()
    )


def _format_tool_input(inp: Any) -> str:
    """Human-readable tool input ("key: value" per line) instead of raw JSON."""
    if isinstance(inp, dict):
        lines = []
        for key, value in inp.items():
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            lines.append(f"{key}: {text}")
        return "\n".join(lines)
    return "" if inp is None else str(inp)


def _display_tool_name(name: str) -> str:
    """MCP tools arrive as ``mcp__<server>__<tool>``; show ``<server title>: <tool>``.
    Empty falls back to "Tool"."""
    name = row_name((name or "").strip())
    if not name:
        return "Tool"
    if name in PROGRAM_TOOLS:
        return PROGRAM_NAME
    if name.startswith(_MCP_PREFIX):
        server, sep, tool = name[len(_MCP_PREFIX):].partition("__")
        if sep and tool:
            return f"{claude_assets.mcp_label(server)}: {tool}"
    return name


def _asked_for(name: str, raw: Any, shown: str) -> dict:
    given = raw if isinstance(raw, dict) else {}
    path = next((given[field] for field in _FILE_FIELDS if given.get(field)), None)
    if path:
        shown = str(path)
    elif given.get("command"):
        rest = {key: value for key, value in given.items() if key not in _SHELL_ASIDES}
        shown = "\n".join(filter(None, (str(given["command"]), _format_tool_input(rest))))
    return summarized(": ".join(filter(None, (_display_tool_name(name), shown))))


def _tool_naming(name: str) -> dict:
    return {
        "name": _display_tool_name(name),
        "mcp": row_name(name or "").startswith(_MCP_PREFIX),
        "standalone": _outbound(name) or name in tool_views.OWN_ROWS or standalone(name or ""),
    }


def _outbound(name: str) -> bool:
    return row_name(name or "") in _OUTBOUND_TOOLS


def _called(tool_use_id: Any) -> dict:
    return tool_calls.recall(tool_use_id) or {}


def _edits(tool_use_id: Any) -> bool:
    return _called(tool_use_id).get("tool") in _FILE_EDIT_TOOLS


def sent_to(name: str, tool_use_id: Any) -> dict:
    """The chat a message went to, for its row to open it."""
    receiver = peer_links.receiver_of(tool_use_id) if isinstance(tool_use_id, str) and _outbound(name) else None
    return {"chat": receiver} if receiver else {}


def _addressed(name: str, tool_use_id: Any, inp: Any) -> Any:
    if not (_outbound(name) and isinstance(inp, dict)):
        return inp
    from services.chat_list import hub

    given = {key: value for key, value in inp.items() if key not in _ECHOED}
    to = str(given.get("to") or "")
    receiver = sent_to(name, tool_use_id).get("chat") or (peer_links.owner_of(to) if peer_links.is_address(to) else None)
    if receiver and (peer_links.is_address(to) or receiver.startswith(to)):
        label = " ".join(hub.label_of(receiver).split())
        if not receiver.startswith(label):
            given["to"] = label
    return given


def sent_view(name: str, tool_use_id: Any, inp: Any) -> dict:
    given = _addressed(name, tool_use_id, inp)
    if not _outbound(name) or not isinstance(given, dict) or not isinstance(given.get("message"), str):
        return {}
    to, files = str(given.get("to") or ""), given.get("files")
    agent = _AGENT_ID.fullmatch(to) is not None
    sent = {
        "to": None if agent or peer_links.is_address(to) else to or None,
        "agent": agent,
        "new": given.get("new") is True,
        "server": str(given.get("server") or "") or None,
        "text": given["message"].strip(),
        "files": [str(path) for path in files] if isinstance(files, list) else [],
    }
    return {"sent": sent, **sent_to(name, tool_use_id)}


def shown_input(name: str, tool_use_id: Any, inp: Any) -> str:
    """What a call was given; a message that answers an address shows the name of its chat."""
    return _format_tool_input(shown_args(name, _addressed(name, tool_use_id, inp)))


def _result_view(tool_use_id: Any, content: str) -> dict:
    call = _called(tool_use_id)
    name = str(call.get("tool") or "")
    receiver = sent_to(name, tool_use_id)
    to = {"to": _addressed(name, tool_use_id, call.get("input")).get("to")} if receiver and call.get("input") else {}
    return {**database_tools.result_view(name, content, call.get("input")), **receiver, **to}


_FENCE_LINE = re.compile(r"^[ \t]*(`{3,})([^\n]*)\n", re.MULTILINE)
_DRAWING_FENCE = re.compile(r"[ \t]*`{3,}cconnect[ \t]*\n\s*<svg[\s>]")
_UNDECIDED_LINE = re.compile(r"[ \t]*(?:`{0,2}|`{3,}.*)")
_OPEN_LINK = re.compile(r"!?\[[^\]\n]*(?:\](?:\([^)\n]*)?)?")


class SettledText:
    """Streamed Markdown passed on once it cannot change: a code fence when it closes, a link when it ends."""

    def __init__(self):
        self.pending = ""
        self.line_start = True
        self.drawing: Optional[int] = None

    def feed(self, text: str) -> str:
        self.pending += text
        cut, self.drawing = self._settled()
        ready, self.pending = self.pending[:cut], self.pending[cut:]
        if ready:
            self.line_start = ready.endswith("\n")
        return ready

    def rest(self) -> str:
        ready, self.pending, self.line_start, self.drawing = self.pending, "", True, None
        return ready

    def _settled(self) -> tuple[int, Optional[int]]:
        text = self.pending
        opener, width = None, self.drawing
        for fence in _FENCE_LINE.finditer(text):
            if not (fence.start() or self.line_start):
                continue
            run, info = fence.group(1), fence.group(2)
            if width is None and "`" not in info:
                opener, width = fence.start(), len(run)
            elif width is not None and len(run) >= width and not info.strip():
                opener, width = None, None
        drawing = width is not None and (opener is None or bool(_DRAWING_FENCE.match(text, opener)))
        cut = opener if width is not None and not drawing else len(text)
        line = text.rfind("\n", 0, cut) + 1
        if (line or self.line_start) and _UNDECIDED_LINE.fullmatch(text, line, cut):
            cut = line
        if drawing:
            return cut, width
        bracket = text.rfind("[", 0, cut)
        start = bracket - 1 if bracket > 0 and text[bracket - 1] == "!" else bracket
        if bracket >= 0 and _OPEN_LINK.fullmatch(text, start, cut):
            cut = start
        if cut == len(text) and text.endswith("!"):
            cut -= 1
        return cut, None


def _stream_event_to_events(event: Any) -> list[dict]:
    """Map a raw Anthropic streaming event into incremental delta events."""
    if not isinstance(event, dict):
        return []
    if event.get("type") == "content_block_start" and (event.get("content_block") or {}).get("type") == "thinking":
        return [{"type": "thinking", "text": ""}]
    if event.get("type") != "content_block_delta":
        return []
    delta = event.get("delta") or {}
    dtype = delta.get("type")
    if dtype == "text_delta":
        return [{"type": "assistant_text", "text": delta.get("text", "")}]
    if dtype == "thinking_delta":
        return [{"type": "thinking", "text": delta.get("thinking", "")}]
    return []


def _system_events(subtype: Optional[str], data: Any) -> list[dict]:
    """Typed events for the `system` subtypes the app renders; the rest are dropped."""
    if not isinstance(data, dict):
        return []
    flow = workflows.progressed(data) if subtype == "task_started" or subtype in _TASK_UPDATES else None
    return [*_shown_system(subtype, data), *([flow] if flow else [])]


def _disk_full() -> bool:
    return shutil.disk_usage(CLAUDE_PROJECTS_DIR).free < _ROOM_TO_SAVE


def _shown_system(subtype: Optional[str], data: dict) -> list[dict]:
    if subtype == "task_started" and data.get("tool_use_id"):
        return [{
            "type": "task_running",
            "id": data["tool_use_id"],
            "task": data.get("task_id"),
            "agent": data.get("task_type") in _AGENT_TASKS,
            "description": data.get("description"),
        }]
    if subtype == "task_progress" and data.get("tool_use_id"):
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return [{
            "type": "task_progress",
            "id": data["tool_use_id"],
            "tokens": usage.get("total_tokens"),
            "tool_uses": usage.get("tool_uses"),
            "duration_ms": usage.get("duration_ms"),
        }]
    if subtype == "task_notification":
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return [{
            "type": "agent_result",
            "id": data.get("tool_use_id"),
            "status": data.get("status"),
            "duration_ms": usage.get("duration_ms"),
            "tokens": usage.get("total_tokens"),
            "tool_uses": usage.get("tool_uses"),
        }]
    if subtype == "background_tasks_changed" and isinstance(data.get("tasks"), list):
        return [{"type": "background_tasks", "ids": [task.get("task_id") for task in data["tasks"] if isinstance(task, dict)]}]
    if subtype == "thinking_tokens":
        tokens = data.get("estimated_tokens")
        return [{"type": "thinking_tokens", "tokens": tokens}] if isinstance(tokens, int) else []
    if subtype == "hook_response":
        return [row for row in hook_events.from_response(data) if row]
    if subtype == control_requests.PEER_HOLD and data.get("hold_id"):
        preview = data.get("preview") if isinstance(data.get("preview"), dict) else {}
        return [{
            "type": "peer_hold",
            "hold": data["hold_id"],
            "state": data.get("state"),
            "outcome": data.get("outcome"),
            "sender": data.get("from_name"),
            "cause": data.get("cause"),
            "can_deliver": data.get("can_deliver") is True,
            "text": preview.get("text"),
        }]
    return mods.events(subtype, data)


def _task_events_from_result(result: Any) -> list[dict]:
    """Task* tools return their task(s) in tool_use_result, not in the tool block."""
    if not isinstance(result, dict):
        return []
    if isinstance(result.get("task"), dict):
        tasks = [result["task"]]
    elif isinstance(result.get("tasks"), list):
        tasks = [t for t in result["tasks"] if isinstance(t, dict)]
    else:
        return []
    return [
        {"type": "task", "id": str(t.get("id") or ""), "content": t.get("subject"), "status": t.get("status")}
        for t in tasks
        if t.get("id")
    ]


def _todo_items(todos: Any) -> list[dict]:
    if not isinstance(todos, list):
        return []
    return [
        {
            "content": t.get("content", ""),
            "status": t.get("status", "pending"),
            "active_form": t.get("activeForm", ""),
        }
        for t in todos
        if isinstance(t, dict)
    ]


def _list_change(tool_use_id: Any) -> Optional[dict]:
    """What a finished call changed in the task list."""
    call = _called(tool_use_id)
    given = call.get("input")
    if not isinstance(given, dict):
        return None
    if call.get("tool") == _TODO_TOOL:
        return {"type": "todos", "items": _todo_items(given.get("todos"))}
    if call.get("tool") == "TaskUpdate":
        return {"type": "task", "id": str(given.get("taskId") or ""), "content": given.get("subject"), "status": given.get("status")}
    return None


def _agent_input(name: str, raw_input: dict) -> dict:
    if name != delegates.TOOL_ID:
        return raw_input
    label, task = delegates.label_of(raw_input)
    return {
        "subagent_type": label,
        "description": task,
        "model": raw_input.get("model"),
        "agent": delegates.agent_of(raw_input),
        "account": delegates.account_of(raw_input),
    }


def _agent_event(block_id: Any, raw_input: dict) -> dict:
    return {
        "type": "agent",
        "id": block_id,
        "subagent_type": raw_input.get("subagent_type"),
        "description": raw_input.get("description"),
        "model": raw_input.get("model"),
        "effort": raw_input.get("effort"),
        "agent": raw_input.get("agent"),
        "account": raw_input.get("account"),
    }


_RESULT_PAYLOAD_KEYS = {"text": "text", "tool_reference": "tool_name"}


def _flatten_result_content(content: Any) -> str:
    """Tool results are raw text, or blocks that each keep their payload under their own key."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for r in content:
            if isinstance(r, str):
                parts.append(r)
            elif isinstance(r, dict) and r.get("type") in _RESULT_PAYLOAD_KEYS:
                parts.append(str(r.get(_RESULT_PAYLOAD_KEYS[r["type"]], "")))
        return "\n".join(p for p in parts if p)
    return "" if content is None else str(content)


def _build_file_diff(name: str, raw_input: dict, path: str) -> list[dict[str, str]]:
    if name == "Edit":
        return diffs.classify(
            diffs.unified(raw_input.get("old_string") or "", raw_input.get("new_string") or "", path)
        )
    if name == "MultiEdit":
        merged: list[str] = []
        for edit in raw_input.get("edits") or []:
            if not isinstance(edit, dict):
                continue
            chunk = diffs.unified(edit.get("old_string") or "", edit.get("new_string") or "", path)
            if chunk:
                merged.extend(chunk)
        return diffs.classify(merged)
    if name == "Write":
        return diffs.classify(diffs.unified("", raw_input.get("content") or "", path))
    if name == "NotebookEdit":
        return diffs.classify(diffs.unified("", raw_input.get("new_source") or "", path))
    return []


def _errored(block: Any) -> dict[str, Any]:
    errored = block.get("is_error") if isinstance(block, dict) else getattr(block, "is_error", None)
    if errored is not True:
        return {}
    content = block.get("content") if isinstance(block, dict) else getattr(block, "content", None)
    text = _flatten_result_content(content)
    gate = hook_events.refused_by(text)
    if gate:
        return {"is_error": True, "blocked_by": gate}
    return stopped_calls.failure(stopped_calls.DENIED if _refused_here(text) else stopped_calls.cause(text))


def _refused_here(text: str) -> bool:
    return text.startswith((_DECLINED, _KEY_REQUIRED, _NO_BACKGROUND, _NO_SECRETS)) or _OTHER_SHARED.partition("{shared}")[0].removeprefix("{stale}") in text


def _shown_result(content: Any, flags: dict, name: str = "") -> str:
    if flags.get("stopped") == stopped_calls.INTERRUPTED:
        return ""
    text = _flatten_result_content(content)
    if flags.get("blocked_by"):
        return hook_events.reason(text)
    return cross_messages.brought_back(text) if _outbound(name) and not flags.get("is_error") else text


def _notebook_cell(name: str, raw_input: dict) -> dict[str, str]:
    if name != "NotebookEdit":
        return {}
    cell = raw_input.get("cell_id")
    mode = raw_input.get("edit_mode")
    return {
        **({"cell_id": cell} if isinstance(cell, str) and cell else {}),
        "edit_mode": mode if isinstance(mode, str) and mode else "replace",
    }


def _file_change_event(block: Any, raw_input: Any) -> dict | None:
    if not isinstance(raw_input, dict):
        return None
    path = raw_input.get("file_path") or raw_input.get("notebook_path")
    if not isinstance(path, str) or not path:
        return None
    name = (getattr(block, "name", None) or "").strip()
    diff_lines = _build_file_diff(name, raw_input, path)
    return {
        "type": "file_change", "id": getattr(block, "id", None), "name": name, "path": path, "diff_lines": diff_lines,
        **_notebook_cell(name, raw_input),
    }


def _blocks_to_events(
    message: Any, thoughts: Thoughts, skip_streamed: bool = False, hidden_tool_ids: set[str] | None = None,
    cwd: Optional[str] = None,
) -> list[dict]:
    """Convert message blocks to events. When ``skip_streamed`` is set,
    text and thinking are omitted because they already arrived as deltas.
    ``hidden_tool_ids`` collects tool_use ids that should be suppressed
    (used to hide AskUserQuestion's tool_use AND its matching tool_result)."""
    events: list[dict] = []
    hidden = hidden_tool_ids if hidden_tool_ids is not None else set()
    for block in message.content or []:
        kind = type(block).__name__
        goes_on = thoughts.goes_on(message.message_id, _block_shape(block)["type"])
        if kind == "TextBlock":
            if skip_streamed:
                continue
            events.append({"type": "assistant_text", "text": getattr(block, "text", "").strip()})
        elif kind == "ThinkingBlock":
            if skip_streamed:
                continue
            text = (getattr(block, "thinking", "") or getattr(block, "text", "")).strip()
            if text:
                events.append({"type": "thinking", "text": f"\n\n{text}", "more": True} if goes_on else {"type": "thinking", "text": text})
        elif kind == "ToolUseBlock":
            name = (getattr(block, "name", None) or "").strip()
            raw_input = getattr(block, "input", None)
            if name == "AskUserQuestion":
                bid = getattr(block, "id", None)
                if bid:
                    hidden.add(bid)
                continue
            if name == "ExitPlanMode":
                bid = getattr(block, "id", None)
                if bid:
                    hidden.add(bid)
                continue
            if name in ("Agent", "Task", delegates.TOOL_ID) and isinstance(raw_input, dict):
                events.append(_agent_event(getattr(block, "id", None), _agent_input(name, raw_input)))
                continue
            if name == _TODO_TOOL:
                continue
            if name in _FILE_EDIT_TOOLS:
                event = _file_change_event(block, raw_input)
                if event is not None:
                    events.append(event)
            elif files_only(name):
                bid = getattr(block, "id", None)
                if bid:
                    hidden.add(bid)
            elif not name.startswith("Task"):
                events.append({
                    "type": "tool_use",
                    "id": getattr(block, "id", None),
                    **_tool_naming(name),
                    "input": shown_input(name, getattr(block, "id", None), raw_input),
                    **tool_views.of_call(name, raw_input, cwd),
                    **sent_view(name, getattr(block, "id", None), raw_input),
                })
        elif kind == "ToolResultBlock":
            tuid = getattr(block, "tool_use_id", None)
            if tuid and tuid in hidden:
                continue
            ev = {"type": "tool_result", "tool_use_id": tuid, **_errored(block)}
            if _edits(tuid):
                ev["content"] = ""
            else:
                ev["content"] = _shown_result(getattr(block, "content", None), ev, str(_called(tuid).get("tool") or "")).strip()
                ev.update(_result_view(tuid, ev["content"]))
            events.append(ev)
    return events


PROGRAM_TOOLS = frozenset({"REPL", "Eval"})
PROGRAM_POLL = "Poll"
PROGRAM_WAITING = "waiting"
PROGRAM_NAME = "Script"
_TURN_EVENTS = frozenset({"tool_use", "agent", "file_change"})
_SCRIPT_CALL_PREFIX = "toolu_cc_"
_LOCAL_AGENT = "local_agent"
_AGENT_TASKS = frozenset({_LOCAL_AGENT, "in_process_teammate"})
_TASK_UPDATES = frozenset({"task_progress", "task_notification"})
_TASK_ENDS = frozenset({"completed", "failed", "stopped", "killed"})
_AGENT_TOOLS = ("Agent", "Task")


def _synthetic(message: Any) -> bool:
    return getattr(message, "model", None) == SYNTHETIC_MODEL


def program_call(message: Any) -> bool:
    """A call a Code Mode script made, sent when the script ends or ahead to ask for a permission."""
    return any(
        type(block).__name__ == "ToolUseBlock" and (_synthetic(message) or str(block.id).startswith(_SCRIPT_CALL_PREFIX))
        for block in getattr(message, "content", None) or []
    )


def _waits_on(block: dict) -> bool:
    """A content block that leaves the model waiting on its script: thinking, or another Poll."""
    return block.get("type") in _THINKING_BLOCKS or (block.get("type") == "tool_use" and block.get("name") == PROGRAM_POLL)


def _block_shape(block: Any) -> dict:
    """The stream's shape of an SDK content block: its type and, for a tool call, its name."""
    kind = type(block).__name__
    if kind == "ToolUseBlock":
        return {"type": "tool_use", "name": getattr(block, "name", None)}
    return {"type": "thinking" if kind == "ThinkingBlock" else kind}


def program_id(call_id: str) -> str:
    """The chat's id for the script a Code Mode call runs, the same live and on resume."""
    return f"{visibility.PROGRAM_PREFIX}{call_id}"


def _call_of(event: dict) -> Optional[str]:
    return event.get("tool_use_id") if event.get("type") == "tool_result" else event.get("id")


class _Programs:
    """The Code Mode scripts the CLI runs in turns, each a row from its call until its run settles."""

    def __init__(self, followed: bool = True):
        self._followed = followed
        self._outcomes = ScriptOutcomes()
        self._open: dict[str, Optional[float]] = {}
        self._queued: list[str] = []
        self._beside: set[str] = set()
        self._failed: set[str] = set()
        self._raised: dict[str, str] = {}
        self._asked: list[str] = []
        self._closed: set[str] = set()
        self._evals: dict[int, str] = {}
        self._settled: dict[int, Optional[int]] = {}
        self._latest: Optional[str] = None
        self._owners: dict[str, Optional[str]] = {}
        self._held: list[dict] = []
        self._steps: dict[str, dict] = {}
        self._tools_streamed = False
        self._message: Optional[str] = None
        self._waiting: Optional[str] = None

    @property
    def pending(self) -> bool:
        return bool(self._open)

    def message_started(self, message_id: Optional[str]) -> None:
        self._tools_streamed = False
        self._message = message_id
        self._waiting = None

    def tool_streamed(self) -> None:
        self._tools_streamed = True

    def stopped_on(self, message_id: str) -> bool:
        """Whether the model's last message, or one no stream announced, stopped for hidden tools."""
        return self._message is None or self._waiting == message_id

    def stopped_for_tools(self) -> None:
        if not self._tools_streamed:
            self._waiting = self._message

    def written(self, facts: list[dict]) -> list[dict]:
        """Events for what the transcript said about scripts, each settled script closed after its calls."""
        from services import sessions

        events: list[dict] = []
        closing: list[dict] = []
        for fact in facts:
            kind = fact["kind"]
            failed = {program_id(call): failure for call, failure in self._outcomes.take(fact).items()}
            if kind == sessions.SCRIPT_CALL and fact["description"] is not None:
                events.extend(self._called(program_id(fact["call"]), fact["description"]))
            elif kind == sessions.SCRIPT_ANSWER and program_id(fact["call"]) in self._open:
                program = program_id(fact["call"])
                if fact["eval"] is None or fact["eval"] in self._settled:
                    closing.extend(self._close(program, self._settled.pop(fact["eval"], None), failed.get(program)))
                else:
                    self._evals[fact["eval"]] = program
            elif kind == sessions.SCRIPT_SETTLED and fact["eval"] in self._evals:
                closing.extend(self._close(self._evals.pop(fact["eval"]), fact["ms"]))
            elif kind == sessions.SCRIPT_SETTLED:
                self._settled[fact["eval"]] = fact["ms"]
            elif kind == sessions.SCRIPT_STATUS:
                closing.extend(self._told(fact["running"], fact["beside"]))
            elif kind == sessions.SCRIPT_STOPPED:
                self._queued.clear()
                self._steps.clear()
            elif kind == sessions.SCRIPT_RAN:
                self._latest = program_id(fact["script"]) if fact["script"] else self._latest
                self._owners[fact["call"]] = self._latest
            elif kind == sessions.SCRIPT_RAISED and (script := self._outcomes.raised_by()):
                self._raised[fact["call"]] = program_id(script)
            elif kind == sessions.SCRIPT_ERROR and fact["call"] in self._raised:
                closing.extend(self._error(fact["call"], fact["text"]))
            for program, failure in failed.items():
                closing.extend(self._fail(program, failure))
        return [*events, *self._released(), *closing]

    def stopped(self) -> list[dict]:
        """The scripts an interruption cuts short, before the transcript tells it."""
        return self.written([{"kind": SCRIPT_STOPPED}])

    def _running(self) -> Optional[str]:
        return next((program for program in self._open if program not in self._queued and program not in self._beside), None)

    def _called(self, program: str, description: str) -> list[dict]:
        self._latest = program
        if program in self._closed or (program in self._open and not description):
            return []
        if program not in self._open:
            queued = self._running() is not None
            self._open[program] = None if queued else time.monotonic()
            if queued:
                self._queued.append(program)
        if program not in self._queued:
            self._owners.update(dict.fromkeys(self._asked, program))
            self._asked.clear()
        waits = {"waiting": True} if self._followed and program in self._queued else {}
        return [{"type": "program", "id": program, "name": PROGRAM_NAME, **({"description": description} if description else {}), **waits}]

    def _told(self, running: list[int], beside: list[int]) -> list[dict]:
        """What the CLI says of the scripts still pending: the ones running and the ones others run beside."""
        self._beside.update(self._evals[number] for number in beside if number in self._evals)
        begun = [event for number in running if self._evals.get(number) in self._queued for event in self._begin(self._evals[number])]
        return [*begun, *self._next()]

    def _next(self) -> list[dict]:
        return self._begin(self._queued[0]) if self._queued and not self._running() else []

    def _begin(self, program: str) -> list[dict]:
        self._queued.remove(program)
        self._open[program] = time.monotonic()
        return [{"type": "tool_started", "id": program}] if self._followed else []

    def _close(self, program: str, ms: Optional[int] = None, failure: Optional[dict] = None) -> list[dict]:
        if program not in self._open:
            return []
        started = self._open.pop(program)
        self._closed.add(program)
        if program in self._queued:
            self._queued.remove(program)
        if failure:
            self._failed.add(program)
        if ms is None and started is not None:
            ms = int((time.monotonic() - started) * 1000)
        result = {"type": "tool_result", "tool_use_id": program, **({} if ms is None else {"ms": ms}), **(failure or {})}
        return [result, *self._next()]

    def _fail(self, program: str, failure: dict) -> list[dict]:
        if program in self._open:
            return self._close(program, failure=failure)
        if program not in self._closed or program in self._failed:
            return []
        self._failed.add(program)
        return [{"type": "tool_result", "tool_use_id": program, **failure}]

    def _error(self, call: str, text: str) -> list[dict]:
        """The error that ended a script, as the row the CLI writes for it and never sends."""
        program = self._raised.pop(call)
        row = {"type": "tool_use", "id": call, "name": PROGRAM_NAME, "mcp": False, "input": "", "parent": program}
        failure = _errored({"is_error": True, "content": text})
        return [row, {"type": "tool_result", "tool_use_id": call, "content": _shown_result(text, failure), **failure, "parent": program}]

    def place(self, events: list[dict], ahead: bool = False) -> list[dict]:
        """A script's calls under it: the one running for a call sent ahead, else the one the transcript names."""
        shown = []
        for event in events:
            call = _call_of(event)
            if ahead and visibility.is_call(event) and call not in self._owners:
                if running := self._running():
                    self._owners[call] = running
                else:
                    self._asked.append(call)
            if not visibility.is_call(event):
                shown.append(event)
            elif self._held or call not in self._owners:
                self._held.append(event)
            else:
                shown.append(self._placed(event))
        return shown

    def _placed(self, event: dict) -> dict:
        """The event under the script its call belongs to, or as it came when it has none."""
        owner = self._owners.get(_call_of(event))
        return {**event, "parent": owner} if owner else event

    def place_result(self, event: dict) -> list[dict]:
        call = _call_of(event)
        if any(_call_of(held) == call for held in self._held):
            self._held.append(event)
            return []
        return [self._placed(event)]

    def _released(self) -> list[dict]:
        released = []
        while self._held and _call_of(self._held[0]) in self._owners:
            released.append(self._placed(self._held.pop(0)))
        return released

    def parent_of(self, tool_use_id: Any) -> Optional[str]:
        return self._owners.get(tool_use_id) if isinstance(tool_use_id, str) else None

    def step(self, subtype: Optional[str], data: Any) -> Optional[list[dict]]:
        """Events for a task the CLI runs inside a script and waits on; None for any other task."""
        if not isinstance(data, dict):
            return None
        task, call = data.get("task_id"), data.get("tool_use_id")
        if subtype == "task_started" and data.get("is_backgrounded") is False and self._open and call and "tool" not in (tool_calls.recall(call) or {}):
            self._steps[task] = data
            return []
        if task not in self._steps:
            return None
        patch = data.get("patch") if subtype == "task_updated" and isinstance(data.get("patch"), dict) else {}
        if patch.get("is_backgrounded") is True:
            return _system_events("task_started", {**self._steps.pop(task), "is_backgrounded": True})
        if subtype == "task_notification" or patch.get("status") in _TASK_ENDS:
            self._steps.pop(task)
        return []

    def finish(self) -> list[dict]:
        """At the end of the turn: the calls still held, the steps that keep running, and every script closed."""
        held, self._held = self._held, []
        steps = [event for data in self._steps.values() for event in _system_events("task_started", {**data, "is_backgrounded": True})]
        self._steps.clear()
        self._queued.clear()
        return [*map(self._placed, held), *steps, *(event for program in list(self._open) for event in self._close(program))]


class _SubagentTails:
    def __init__(self, cwd: Optional[str]):
        self._cwd = cwd
        self._agents: dict[str, str] = {}
        self._offsets: dict[str, int] = {}
        self._rows: set[str] = set()
        self._relayed: set[str] = set()
        self._read: set[str] = set()

    async def relay(self, source: AsyncIterator[Any], session_id: Callable[[], Optional[str]]) -> AsyncIterator[Any]:
        async for message in source:
            parent = getattr(message, "parent_tool_use_id", None)
            if parent:
                self._relayed.add(parent)
                if getattr(message, "uuid", None) in self._read:
                    continue
            closing = list(self._rows) if type(message).__name__ == "ResultMessage" else []
            for tool_use_id in closing:
                for unread in await asyncio.to_thread(self._unread, tool_use_id, session_id()):
                    yield unread
            yield message
            for tool_use_id in self._due(message, parent):
                for unread in await asyncio.to_thread(self._unread, tool_use_id, session_id()):
                    yield unread

    def _due(self, message: Any, parent: Optional[str]) -> list[str]:
        from claude_agent_sdk import AssistantMessage, SystemMessage

        if isinstance(message, SystemMessage):
            data = getattr(message, "data", None) or {}
            tool_use_id = data.get("tool_use_id")
            if message.subtype == "task_started" and data.get("task_type") == _LOCAL_AGENT and tool_use_id and data.get("task_id"):
                self._agents[tool_use_id] = data["task_id"]
            return [tool_use_id] if message.subtype in _TASK_UPDATES and tool_use_id in self._rows else []
        if isinstance(message, AssistantMessage) and not parent:
            started = [
                block.id for block in message.content or []
                if type(block).__name__ == "ToolUseBlock" and block.name in _AGENT_TOOLS
            ]
            self._rows.update(started)
            return started
        return []

    def _unread(self, tool_use_id: str, session_id: Optional[str]) -> list[Any]:
        from claude_agent_sdk import ClaudeSDKError
        from claude_agent_sdk._internal.message_parser import parse_message
        from services import sessions

        agent = self._agents.get(tool_use_id)
        if agent is None or tool_use_id in self._relayed or not session_id or not self._cwd:
            return []
        offset = self._offsets.get(tool_use_id, 0)
        entries, self._offsets[tool_use_id] = sessions.subagent_entries(sessions.project_key_for(self._cwd), session_id, agent, offset)
        unread = []
        for entry in entries:
            if entry.get("uuid") in self._read:
                continue
            self._read.add(entry.get("uuid"))
            try:
                unread.append(parse_message({**entry, "parent_tool_use_id": tool_use_id}))
            except ClaudeSDKError:
                continue
        return [message for message in unread if message is not None]


class _Unanswered(Exception):
    pass


def _locked() -> bool:
    return False


def _build_can_use_tool(
    ask_user: Callable[[dict], Awaitable[dict]],
    render_site: Optional[Callable[[str, str, dict], Awaitable[Optional[dict]]]] = None,
    yolo: Callable[[], bool] = _locked,
):
    from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

    async def ask(payload: dict) -> dict:
        response = await ask_user(payload)
        if response.get("behavior") == "deny":
            raise _Unanswered(response.get("message") or "")
        return response

    async def _can_use_tool(tool_name: str, tool_input: dict, ctx) -> Any:
        try:
            return await decide(tool_name, tool_input, ctx)
        except _Unanswered as refusal:
            return PermissionResultDeny(message=str(refusal))

    async def decide(tool_name: str, tool_input: dict, ctx) -> Any:
        if tool_name == "AskUserQuestion" and isinstance(tool_input, dict):
            qs = [q for q in (tool_input.get("questions") or []) if isinstance(q, dict)]
            if mods.hot_reload(tool_input):
                response = await ask(mods.hot_reload_ask(qs[0] if qs else {}))
                return PermissionResultAllow(updated_input=mods.hot_reload_answer(tool_input, qs, response.get("option_id")))
            source = (tool_input.get("metadata") or {}).get("source") if isinstance(tool_input.get("metadata"), dict) else None
            site_props = {"tool": tool_name, "questions": qs, **({"metadataSource": source} if source else {})}
            instance_id = getattr(ctx, "tool_use_id", None) or uuid.uuid4().hex
            drawn = await render_site("AskUserQuestion", instance_id, site_props) if render_site else None
            qs = mods.drawn_questions(drawn, qs)
            dialog: dict[str, Any] = {
                "kind": "component",
                "title_key": "questions",
                "submit_key": SUBMIT_KEY,
                "dismiss": DISMISS,
                "blocks": questions_to_blocks(qs),
            }
            if drawn and drawn.get("tree"):
                dialog["mod"] = {
                    "instance_id": instance_id,
                    "props": site_props,
                    "tree": drawn["tree"],
                    "client_modules": drawn.get("client_modules") or {},
                }
            response = await ask(dialog)
            if response.get("chat"):
                return PermissionResultDeny(message=DECLINE_MESSAGE)
            answers, annotations = answers_from_values(qs, response.get("values") or {})
            updated: dict[str, Any] = {**tool_input, "questions": qs, "answers": answers}
            if annotations:
                updated["annotations"] = annotations
            return PermissionResultAllow(updated_input=updated)

        if tool_name != "ExitPlanMode" and yolo():
            return PermissionResultAllow(updated_input=tool_input)
        if tool_name == "ExitPlanMode" and isinstance(tool_input, dict):
            tool_display = (tool_input.get("plan") or "").strip()
            asked = {"summary": next(filter(None, (line.strip("# ") for line in tool_display.splitlines())), None)}
        else:
            tool_display = shown_input(tool_name, None, tool_input)
            asked = _asked_for(tool_name, tool_input, tool_display)
        persist = [
            suggestion for suggestion in (getattr(ctx, "suggestions", []) or [])
            if getattr(suggestion, "destination", None) == "localSettings"
        ]
        always = [{"id": ALWAYS_OPTION}] if persist and tool_name != "ExitPlanMode" else []
        response = await ask({
            "kind": PERMISSION_KIND,
            "tool_name": _display_tool_name(tool_name),
            "tool_use_id": getattr(ctx, "tool_use_id", None),
            "input": tool_display,
            **asked,
            "reason": getattr(ctx, "decision_reason", None),
            "options": [{"id": ALLOW_OPTION}, *always, {"id": DENY_OPTION}, {"id": "different"}],
            "free_text": "off",
        })
        option = response.get("option_id")
        if option in (ALLOW_OPTION, ALWAYS_OPTION):
            tool_calls.allowed(getattr(ctx, "tool_use_id", None))
        if option == ALWAYS_OPTION:
            return PermissionResultAllow(updated_input=tool_input, updated_permissions=persist)
        if option == ALLOW_OPTION:
            return PermissionResultAllow(updated_input=tool_input)
        if option == "different":
            return PermissionResultDeny(
                message=f"{_DECLINED} this action and wants to redirect. Ask them how they'd like you to proceed instead."
            )
        return PermissionResultDeny(message=_DECLINED)

    return _can_use_tool


async def _keep_stream_open(input_data, tool_use_id, context):
    return {"continue_": True}


def _start_report(emit: Callable[[dict], Awaitable[None]]):
    """The CLI asks this hook when a call's turn comes, however long ago the model requested it."""

    async def report(input_data, tool_use_id, context):
        tool = str(input_data.get("tool_name") or "")
        if tool.startswith(TOOL_PREFIX):
            tool_calls.remember(tool_use_id, tool=tool, input=input_data.get("tool_input"))
        if tool_calls.start(tool_use_id):
            await emit({"type": "tool_started", "id": tool_use_id})
        return {}

    return report


async def _shell_moved(input_data, tool_use_id, context):
    """Stands for the hook the CLI replaces with its shell folder frame; a CLI that predates it calls this."""
    return {}


def _waits_its_turn(event: dict, parent: Optional[str], asked: dict[str, Optional[str]]) -> bool:
    """Whether a call the CLI has not started yet was requested while an earlier one was unanswered."""
    tool_use_id = event.get("id")
    if event.get("type") not in _TURN_EVENTS or tool_use_id not in asked or tool_calls.started(tool_use_id):
        return False
    earlier = itertools.takewhile(lambda asked_id: asked_id != tool_use_id, asked)
    return any(asked[asked_id] == parent for asked_id in earlier)


_DECLINED = "User declined"

_NO_BACKGROUND = (
    "Background work is not available in this chat: its Claude process only lives for the turn. "
    "Run the command in the foreground and wait for it."
)


_NO_BACKGROUND_ENV = {
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
    "CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND": "1",
}

_HOST_ENV = {
    "CLAUDE_CODE_DISABLE_DEFERRED_TOOL_RESUME": "1",
    "CLAUDE_CODE_DISABLE_ACCOUNT_DIALOG": "1",
    "CLAUDE_CODE_RESTORE_CONFIG_FROM_BACKUP": "1",
}

_FULL_PROMPT_ENV = {"CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT": "0"}

_NOTIFICATIONS_ENV = {"CLAUDE_CODE_NOTIFICATIONS_HOST": "1"}


def _window_env(account_id: Optional[str], model: Optional[str]) -> dict[str, str]:
    limits = cli_info.provider_limits(model, account_id)
    if limits is None:
        return {}
    window = limits["context_window"]
    return {
        **({"CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(window)} if window else {"CLAUDE_CODE_DISABLE_1M_CONTEXT": "1"}),
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(providers.output_tokens(limits)),
    }


def _cli_env(account_id: Optional[str], kept: Optional[bool] = None, model: Optional[str] = None) -> dict[str, str]:
    from services import accounts

    env = {**accounts.env_for(account_id), **_HOST_ENV}
    if not os.environ.get("HOME") and not env.get("HOME"):
        env["HOME"] = str(Path.home())
    if not (persistent_sessions.enabled() if kept is None else kept):
        env.update(_NO_BACKGROUND_ENV)
    if accounts.context_scope(account_id)["preset"]:
        env.update(_FULL_PROMPT_ENV)
    if mods.enabled():
        env.update(_NOTIFICATIONS_ENV)
    env.update(_window_env(account_id, model))
    return env


def _adb_env() -> dict[str, str]:
    adb = device_tools.adb_path()
    if adb is None:
        return {}
    search = os.environ.get("PATH", "")
    folder = str(Path(adb).parent)
    return {adb_relay.SOCKET_ENV: adb_relay.DIRECT, **({} if folder in search.split(os.pathsep) else {"PATH": os.pathsep.join([folder, search])})}


async def terminal_launch(
    account: Optional[str],
    model: Optional[str],
    effort: Optional[str],
    ultracode: bool,
    permission_mode: str,
    capabilities: list[str],
) -> tuple[list[str], dict[str, str], dict[str, Any], Optional[str]]:
    """The flags, environment and settings of a chat's CLI run in a terminal, and the effort it runs at."""
    info = await cli_info.server_info(account=account)
    model = _model_to_run(info, model, account)
    effort_level, ultracode = cli_info.effort_settings(info, model, effort, ultracode, account)
    model = _cli_model(info, model, account, permission_mode)
    flags = ["--permission-mode", cli_permission_mode(permission_mode), "--model", model]
    if effort_level:
        flags += ["--effort", effort_level]
    env = _cli_env(account, True, model)
    if permission_mode == YOLO_MODE:
        env.update(YOLO_ENV)
    if "devices" in capabilities:
        env.update(_adb_env())
    if settings_store.get("browser_view"):
        from services import browser
        attach = await browser.ready_endpoint()
        if attach:
            env["CCONNECT_BROWSER_CDP"] = browser.http_endpoint()
            env["PLAYWRIGHT_MCP_CDP_ENDPOINT"] = attach
    overrides = _cli_settings(account, model)
    if ultracode:
        overrides["ultracode"] = True
    return flags, env, overrides, effort_level


def _denied(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def _background_guard(kept: bool):
    async def guard(input_data, tool_use_id, context):
        if not kept and ((input_data or {}).get("tool_input") or {}).get("run_in_background"):
            return _denied(_NO_BACKGROUND)
        return {}

    return guard


_NO_SECRETS = (
    "The CConnect server's own .env holds its credentials and is off limits. Ask the user for "
    "the value you need, or read the documented variable names in README.md instead."
)

_KEY_REQUIRED = (
    "This needs the CConnect security key, and the message that started this turn came without it. "
    "Ask the user to unlock it on the device they are writing from."
)

_OTHER_SHARED = (
    "{stale} is the shared folder of another CConnect install, and this server neither serves "
    "nor downloads from it. The one to use is {shared}."
)

_ENV_KEYS = {os.path.normcase(str(path.resolve())) for path in paths.SECRET_ENV_FILES}
_TOKEN_BREAK = re.compile(r"[\s\ufeff\"';|&<>]+")
_QUOTED = re.compile(r"\"[^\"\n]+\"|'[^'\n]+'")
_MENTIONS = (
    re.compile(r"(?=(@\"[^\"]+))"),
    re.compile("@[^\t-\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+"),
)
_AROUND_PATH = "@\"' \t\r\n"
_ENV_END = re.compile(r"\.env(?![\w-]|\.+[\w-])", re.IGNORECASE)
_SHORT_NAME_END = re.compile(r"~\d+(?!\w)")
_LAST_LETTER = re.compile(r"\w(?=\W*\Z)")
_SHARED_SEGMENT = re.compile(r"[/\\]shared[/\\]")


def _cuts(pieces: Iterable[str], end: re.Pattern[str]) -> Iterator[str]:
    return (piece[: found.end()] for piece in pieces for found in end.finditer(piece))


def _env_paths(text: str) -> set[str]:
    wholes = (text, text.partition("#")[0])
    pieces = {*_QUOTED.findall(text), *_TOKEN_BREAK.split(text)}
    paths_in = (*wholes, *_cuts(wholes, _LAST_LETTER), *_cuts({text, *pieces}, _ENV_END), *_cuts(pieces, _SHORT_NAME_END))
    return {path.strip(_AROUND_PATH) for path in paths_in}


def _shared_paths(text: str) -> Iterator[str]:
    return (token for token in _TOKEN_BREAK.split(text) if _SHARED_SEGMENT.search(token))


def _is_env_file(candidate: str, cwd: str) -> bool:
    try:
        path = Path(cwd, Path(candidate).expanduser()).resolve()
    except (OSError, ValueError, RuntimeError):
        return False
    return os.path.normcase(str(path)) in _ENV_KEYS or any(_same_file(path, secret) for secret in paths.SECRET_ENV_FILES)


def _same_file(path: Path, other: Path) -> bool:
    try:
        return path.samefile(other)
    except (OSError, ValueError):
        return False


_WRITTEN_TEXT = {
    "Write": frozenset({"content"}),
    "Edit": frozenset({"old_string", "new_string"}),
    "MultiEdit": frozenset({"edits"}),
    "NotebookEdit": frozenset({"new_source"}),
}


def _reached(tool: str, tool_input: Any) -> Any:
    written = _WRITTEN_TEXT.get(tool)
    if not written or not isinstance(tool_input, dict):
        return tool_input
    return {key: value for key, value in tool_input.items() if key not in written}


def _mentions_env_file(value: Any, cwd: str) -> bool:
    if isinstance(value, str):
        return any(_is_env_file(candidate, cwd) for candidate in _env_paths(value))
    if isinstance(value, dict):
        return any(_mentions_env_file(item, cwd) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_mentions_env_file(item, cwd) for item in value)
    return False


def needs_key_to_send(text: str, cwd: str) -> Optional[str]:
    if shell_commands.pending_command(text) is not None:
        return "a ! command needs the security key"
    if any(_mentions_env_file(mention, cwd) for mention in {found for written in _MENTIONS for found in written.findall(text)}):
        return "the server's .env needs the security key"
    return None


_DATA_MARKS = ("config", "state")


def _foreign_shared(candidate: str, cwd: str) -> Optional[Path]:
    """The shared folder a path falls into when it belongs to another CConnect install."""
    try:
        path = Path(cwd, candidate).resolve()
    except (OSError, ValueError):
        return None
    for parent in path.parents:
        if parent.name != paths.SHARED_DIR.name:
            continue
        if parent == paths.SHARED_DIR:
            return None
        return parent if all((parent.parent / mark).is_dir() for mark in _DATA_MARKS) else None
    return None


def _stale_shared(value: Any, cwd: str) -> Optional[Path]:
    if isinstance(value, str):
        found = (_foreign_shared(candidate, cwd) for candidate in _shared_paths(value))
        return next((folder for folder in found if folder), None)
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        found = (_stale_shared(item, cwd) for item in value)
        return next((folder for folder in found if folder), None)
    return None


async def block_stale_shared(input_data, tool_use_id, context):
    data = input_data or {}
    folder = _stale_shared(data.get("tool_input"), data.get("cwd") or os.getcwd())
    if folder is not None:
        return _denied(_OTHER_SHARED.format(stale=folder, shared=paths.SHARED_DIR))
    return {}


def _secrets_guard(unlocked: Callable[[], bool], project: Optional[str] = None):
    """The server's own .env and the tools the security key guards stay out of reach unless the message carries the key."""

    async def guard(input_data, tool_use_id, context):
        data = input_data or {}
        if unlocked():
            return {}
        tool, given = data.get("tool_name") or "", data.get("tool_input")
        if needs_key(tool, given):
            return _denied(_KEY_REQUIRED)
        folder = project if project and tool.startswith(TOOL_PREFIX) else data.get("cwd") or os.getcwd()
        if _mentions_env_file(_reached(tool, given), folder):
            return _denied(_NO_SECRETS)
        return {}

    return guard


class CliControls:
    """Control requests written to a running Claude Code CLI."""

    def __init__(self, transport: Any, answered: Callable[[str, dict], Awaitable[Optional[dict]]]):
        self._transport = transport
        self._answered = answered

    async def ask(self, subtype: str, payload: dict) -> Optional[dict]:
        """A control request and the CLI's answer; None when it failed or went unanswered."""
        return await self._answered(subtype, payload)

    async def control(self, subtype: str, payload: dict) -> bool:
        if self._transport is None:
            return False
        await self._transport.write(json.dumps({
            "type": "control_request",
            "request_id": f"req_{subtype}_{uuid.uuid4().hex[:8]}",
            "request": {"subtype": subtype, **payload},
        }) + "\n")
        return True


async def _compact_limit(resident: Any, transport: Any, account: Optional[str]) -> Optional[dict]:
    client = getattr(resident, "client", None)
    try:
        if client is not None:
            usage = await asyncio.wait_for(client.get_context_usage(), _USAGE_TIMEOUT)
        elif transport is not None:
            usage = await transport.ask("get_context_usage", _USAGE_TIMEOUT)
        else:
            return None
    except Exception:
        return None
    return await asyncio.to_thread(cli_info.observe_compact, account, usage)


async def _connect_resident(resident, options, servers: bool) -> None:
    async with resident.connecting:
        if not resident.connected:
            await asyncio.to_thread(plugin_secrets.reconcile)
            session_of = lambda: resident.session_info().get("session_id")
            resident.lazy = await mcp_lazy.open_for(options, session_of) if servers else None
            resident.relay = await adb_relay.open_for(options.env, session_of)
            if resident.lazy is not None:
                options = resident.lazy.apply(options)
            if resident.relay is not None:
                options = resident.relay.apply(options)
            await resident.connect(options)
            resident.listen()
            await resident.request(control_requests.PEER_DELIVERY, shows_held_messages=True)
        await resident.attach_surface()


async def _rewound(resident, cwd: Optional[str], session_id: Optional[str], anchor: str) -> bool:
    """Whether the standing CLI went back to the anchor by itself, keeping the tasks started before it."""
    from services import sessions

    if not cwd or not session_id:
        return False
    prompts = await asyncio.to_thread(sessions.prompts_after, sessions.project_key_for(cwd), session_id, anchor)
    return await resident.rewind(prompts, anchor)


def _idle(message: Any) -> bool:
    """Whether the CLI says, as it cancels a message, that no turn is under way and none owes a result."""
    data = getattr(message, "data", None)
    return getattr(message, "subtype", None) == control_requests.LIFECYCLE and isinstance(data, dict) and data.get("idle") is True


async def _resident_stream(resident, options, servers, prompt_arg, on_transport, adopt=False, retune=None) -> AsyncIterator[Any]:
    """Write the turn to the standing client and read until the session closes the input; adopting reads the turn the CLI already started."""
    await _connect_resident(resident, options, servers)
    from claude_agent_sdk import ResultMessage

    client = resident.client
    if on_transport is not None:
        on_transport(CliControls(getattr(client, "_transport", None), lambda subtype, payload: mods.request(client, subtype, **payload)))
    inbox = resident.listen()
    if retune:
        await resident.retune(retune)
    if not adopt:
        await resident.settle()
    writer = asyncio.create_task(client.query(prompt_arg))
    reader = asyncio.ensure_future(inbox.get())
    answered = False
    try:
        while True:
            waiters = {reader} if writer.done() else {reader, writer}
            await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            if not reader.done():
                if answered:
                    break
                continue
            message = reader.result()
            if message is None:
                break
            yield message
            if isinstance(message, ResultMessage) or _idle(message):
                answered = True
            elif persistent_sessions.opens_turn(message):
                answered = False
            if answered and writer.done():
                break
            reader = asyncio.ensure_future(inbox.get())
    finally:
        reader.cancel()
        if not writer.done():
            writer.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await writer


async def run_prompt(
    prompt: str,
    cwd: str,
    images: Optional[list[dict]] = None,
    permission_mode: str = "default",
    resume: Optional[str] = None,
    resume_at: Optional[str] = None,
    fork: bool = False,
    model: Optional[str] = None,
    account: Optional[str] = None,
    effort: str = "max",
    ultracode: bool = False,
    partial: bool = False,
    ask_user: Optional[Callable[[dict], Awaitable[dict]]] = None,
    emit: Optional[Callable[[dict], Awaitable[None]]] = None,
    drain: Optional[AsyncIterator[dict]] = None,
    seed_id: Optional[str] = None,
    request_compact: Optional[Callable[[str, str], None]] = None,
    reload: Optional[Callable[[str], Awaitable[Optional[dict]]]] = None,
    capabilities: Optional[list[str]] = None,
    locale: Optional[str] = None,
    session_info: Optional[Callable[[], dict]] = None,
    on_transport: Optional[Callable[[Any], None]] = None,
    on_read: Optional[Callable[[int], None]] = None,
    resident: Optional[Any] = None,
    tasks_alive: bool = False,
    adopt: bool = False,
    synthetic: bool = False,
    read_from: Optional[int] = None,
    seen_notices: Optional[set] = None,
    unlocked: Callable[[], bool] = _locked,
    yolo: Callable[[], bool] = _locked,
    channel: Optional[str] = None,
    warm: bool = False,
) -> AsyncIterator[dict]:
    from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
    from claude_agent_sdk import (
        query,
        ClaudeAgentOptions,
        AssistantMessage,
        SystemMessage,
        ResultMessage,
        RateLimitEvent,
        StreamEvent,
        UserMessage,
        HookMatcher,
    )

    control_requests.declare_host()
    info = await cli_info.server_info(account=account)
    model = _model_to_run(info, model, account)
    effort_level, ultracode = cli_info.effort_settings(info, model, effort, ultracode, account)
    model = _cli_model(info, model, account, permission_mode)
    extra_args = {}
    if resume and resume_at:
        extra_args["resume-session-at"] = resume_at
    if drain is not None:
        extra_args["replay-user-messages"] = None

    from services import accounts
    scope = accounts.context_scope(account)
    append = system_append(cwd, capabilities, scope)
    system_prompt: Optional[dict | str] = append or None
    if scope["preset"]:
        system_prompt = {"type": "preset", "preset": "claude_code"}
        if append:
            system_prompt["append"] = append

    options_kwargs: dict[str, Any] = dict(
        cwd=cwd,
        permission_mode=cli_permission_mode(permission_mode),
        resume=resume,
        fork_session=fork,
        model=model,
        effort=effort_level,
        system_prompt=system_prompt,
        setting_sources=cli_settings.SOURCES if scope["project_files"] else [],
        thinking={"type": "adaptive", "display": "summarized"},
        include_partial_messages=partial,
        include_hook_events=True,
        extra_args=extra_args,
        cli_path=cli_manager.resolve_cli_path(),
        enable_file_checkpointing=True,
        max_buffer_size=_MAX_CLI_MESSAGE_BYTES,
        add_dirs=[str(_shared_dir(cwd))],
    )
    turn_emit = resident.emit if resident is not None else emit
    turn_ask = resident.ask_user if resident is not None else ask_user
    turn_compact = resident.request_compact if resident is not None else request_compact
    turn_info = resident.session_info if resident is not None else session_info
    if scope["cconnect"] or scope["guides"]:
        options_kwargs["mcp_servers"] = {"cconnect": build_cconnect_server(
            {
                "request_compact": turn_compact,
                "reload": resident.reload_turn if resident is not None else None,
                "ask_user": turn_ask,
                "emit": turn_emit,
                "account": account,
                "session_info": turn_info,
                "background": resident.run_background if resident is not None else None,
                "capabilities": list(capabilities or ()),
                "locale": locale,
            },
            **({} if scope["cconnect"] else _LEAN_TOOLS),
        )}
    tools = scope["tools"]
    if tools is not True:
        allowed = tools if isinstance(tools, list) else []
        options_kwargs["tools"] = [
            *allowed,
            *([providers.TOOL_SEARCH] if scope["search"] else []),
            *([_SHARE_RULE] if scope["guides"] else []),
        ]
    session_env = _cli_env(account, resident is not None, model)
    if permission_mode == YOLO_MODE:
        session_env.update(YOLO_ENV)
    if "devices" in (capabilities or ()):
        session_env.update(_adb_env())
    if channel:
        session_env[CHANNEL_ENV] = channel
    if scope["search"]:
        session_env["ENABLE_TOOL_SEARCH"] = "true"
    if settings_store.get("browser_view"):
        from services import browser
        attach = await browser.ready_endpoint()
        if attach:
            session_env["CCONNECT_BROWSER_CDP"] = browser.http_endpoint()
            session_env["PLAYWRIGHT_MCP_CDP_ENDPOINT"] = attach
    if session_env:
        options_kwargs["env"] = session_env
    overrides = _cli_settings(account, model)
    bounds = {**_window_env(account, model), **compact_settings(account, model)}
    if ultracode:
        overrides["ultracode"] = True
    options_kwargs["settings"] = json.dumps(overrides)
    hooks_map: dict[str, Any] = {
        "PreToolUse": [HookMatcher(matcher=None, hooks=[_background_guard(resident is not None), _secrets_guard(unlocked, cwd), block_stale_shared], on_failure="block")]
    }
    if capabilities:
        told = prompt_updates.hooks(lambda: system_guides(cwd, capabilities, scope))
        hooks_map[prompt_updates.PROMPT_HOOK] = [HookMatcher(matcher=None, hooks=told)]
    if resident is not None:
        hooks_map["Stop"] = [HookMatcher(matcher=None, hooks=[resident.report_crons])]
        options_kwargs["plugins"] = [{"type": "local", "path": str(paths.CHAT_MOD_DIR)}]
    if turn_emit is not None:
        hooks_map["PreToolUse"].append(HookMatcher(matcher=None, hooks=[_start_report(turn_emit)]))
        hooks_map["PostToolUse"] = [HookMatcher(matcher=control_requests.SHELL_TOOLS, hooks=[_shell_moved])]
    if turn_info is not None:
        from services import chat_peers
        for hook_event, tool, hook in chat_peers.Mailroom(turn_info).hooks():
            hooks_map.setdefault(hook_event, []).append(HookMatcher(matcher=tool, hooks=[hook]))
    hooks_map.setdefault(notifications.HOOK, []).append(HookMatcher(matcher=notifications.TOOL, hooks=[notifications.shown]))

    async def _render_site(component: str, instance_id: str, props: dict) -> Optional[dict]:
        if resident is None or not resident.connected or not mods.enabled():
            return None
        return await mods.render_in_chat(resident.client, component, instance_id, props)

    if turn_ask is not None:
        options_kwargs["can_use_tool"] = _build_can_use_tool(turn_ask, _render_site, yolo)
        hooks_map["PreToolUse"].append(HookMatcher(matcher=None, hooks=[_keep_stream_open]))
    if hooks_map:
        options_kwargs["hooks"] = hooks_map
    options = ClaudeAgentOptions(**options_kwargs)

    retune: dict = {}
    if resident is not None and not adopt:
        mark = {
            "model": model,
            "effort": effort_level,
            "ultracode": ultracode,
            "permission_mode": cli_permission_mode(permission_mode),
            "yolo": permission_mode == YOLO_MODE,
            "partial": partial,
            "scope": scope["id"],
            "bounds": bounds,
            "provider": accounts.provider_stamp(account),
            **{key: cli_settings.get(key) for key in _RESTARTING_CLI_SETTINGS},
            "mods": mods.enabled(),
            "capabilities": sorted(capabilities or ()),
        }
        if resident.connected and (fork or (resume_at and not await _rewound(resident, cwd, resume, resume_at))):
            await resident.close("rewinding" if resume_at else "forking")
        elif resident.connected and resident.restart_pending and not tasks_alive:
            await resident.close("restart requested")
        elif resident.connected and resident.mark != mark:
            running = resident.mark or {}
            changed = [key for key in mark if running.get(key) != mark[key]]
            if tasks_alive or all(key in _LIVE_MARK for key in changed):
                retune = {key: mark[key] for key in _LIVE_MARK if key in changed}
                if any(key in retune for key in _EFFORT_MARK):
                    retune.update({key: mark[key] for key in _EFFORT_MARK})
                if tasks_alive:
                    mark = {**running, **retune}
            else:
                await resident.close(", ".join(sorted(changed)) + " changed")
        resident.mark = mark

    if warm:
        if resident is not None:
            await _connect_resident(resident, options, scope["servers"])
        return

    content = [{"type": "text", "text": prompt}, *images] if images else prompt

    seed: Optional[dict] = None if adopt else {"cli_uuid": str(uuid.uuid4())}
    chips: list[dict] = [] if seed is None else [
        {"id": seed_id, "drained": False, "ts": int(time.time() * 1000), "item": seed},
    ]
    answering: dict[str, dict] = {}
    early_rows: list[dict] = []
    seen_users: set[str] = set()
    shown_notices: set[str] = set(seen_notices or ())
    carried_seen: set[str] = set()
    read_offsets: dict[str, int] = {}
    turn_started_ms = int(time.time() * 1000)
    if drain is not None and resume and cwd and not adopt:
        from services import sessions as _seed
        read_offsets[resume] = _seed.session_size(_seed.project_key_for(cwd), resume)
    elif adopt and resume and read_from is not None:
        read_offsets[resume], turn_started_ms = read_from, 0
    row_offsets = dict(read_offsets)
    if resume and cwd and resume not in row_offsets:
        from services import sessions as _seed
        row_offsets[resume] = _seed.session_size(_seed.project_key_for(cwd), resume)
    virtual_results = bool(cli_settings.get("code_mode"))
    media_awaited: dict[str, list[tuple[int, Optional[str]]]] = {}
    media_offsets: dict[str, int] = {}
    script_offsets: dict[str, int] = {}
    scripts_seen: set[str] = set()
    waiting: dict[str, Any] = {}
    if virtual_results and resume and cwd:
        from services import sessions as _seed
        media_offsets[resume] = script_offsets[resume] = _seed.session_size(_seed.project_key_for(cwd), resume)

    def _uuid_of(chip: dict) -> Optional[str]:
        return (chip.get("item") or {}).get("cli_uuid")

    def _answered(taken: list[dict]) -> Optional[str]:
        return next((reply for chip in taken if (reply := (chip.get("item") or {}).get(_QUICK_REPLY))), None)

    def _lifecycle(command_uuid: Any, state: Any) -> list[dict]:
        """Follows a message the CLI reports taken into a turn, answered or dropped."""
        chip = next((c for c in chips if _uuid_of(c) == command_uuid), None)
        if state == control_requests.JOINED:
            if chip is not None:
                chip["joined"] = True
            return []
        if state == _STARTED and chip is not None:
            chip["started"] = True
            chip["item"]["taken"] = True
            waiting["taken"] = command_uuid
            events = _flush_users(current_sid)
            if chip in chips and chip["drained"] and chip.get("id") and not chip.get("joined"):
                from services import sessions as _q
                taken = [c for c in chips[:chips.index(chip) + 1] if c is chip or (c.get("joined") and c.get("started") and c["drained"])]
                text = "\n".join(said for c in taken if (said := cross_messages.typed(c["item"].get("text") or "")))
                replies = _q.reply_excerpts(cwd, current_sid, text) if cwd and current_sid else {}
                events.insert(0, {"type": "taken", "ids": [c["id"] for c in taken if c["id"]], "text": text, **replies, _QUICK_REPLY: _answered(taken)})
            return events
        if state == _QUEUED and chip is not None and chip.get("started"):
            chip["started"] = chip["joined"] = False
            chip["item"]["taken"] = False
            return [{"type": "requeued", "ids": [chip["id"]]}] if chip.get("id") else []
        if state not in _SETTLED or (chip is None and command_uuid not in answering):
            return []
        events = _flush_users(current_sid)
        dropped = state == _CANCELLED and chip in chips and not chip.get("started")
        if chip in chips:
            chips.remove(chip)
        chip = answering.pop(command_uuid, chip)
        events.append({
            "type": "dequeued",
            "ids": [chip["id"]] if chip.get("id") else [],
            "text": "",
            "consumed": int(chip["drained"]),
            "dropped": dropped,
        })
        return events

    def _quick_reply(command_uuid: Any, text: Any) -> list[dict]:
        """The CLI's short answer to a message waiting behind the turn, for its chip or its written row."""
        chip = next((c for c in [*chips, *answering.values()] if _uuid_of(c) == command_uuid), None)
        if chip is None or not chip.get("id") or not isinstance(text, str) or not text.strip():
            return []
        return [{"type": _QUICK_REPLY, "ids": [chip["id"]], "uuid": chip.get("row"), "text": text}]

    def _ahead_of_prompt() -> Optional[str]:
        """The turn's own prompt id until the CLI takes it; what the CLI reports before goes above it."""
        seed_chip = next((chip for chip in chips if not chip["drained"]), None)
        return seed_chip["id"] if seed_chip and seed_chip.get("id") and not seed_chip.get("started") else None

    def _drop_pending() -> list[dict]:
        """Ends the prompts the CLI joined and dropped before the conversation, replayed or not."""
        for chip in chips:
            chip["item"]["taken"] = True
        dropped = chips[:]
        chips.clear()
        if not dropped:
            return []
        return [{
            "type": "dequeued",
            "ids": [c["id"] for c in dropped if c.get("id")],
            "text": "",
            "consumed": sum(1 for c in dropped if c["drained"]),
        }]

    def _written_media(sid: str | None) -> list[dict]:
        if not media_awaited or not sid or not cwd:
            return []
        from services import sessions as _m
        contents, media_offsets[sid] = _m.contents_written(_m.project_key_for(cwd), sid, set(media_awaited), media_offsets.get(sid, 0))
        events: list[dict] = []
        for message_uuid, content in contents.items():
            for index, tuid in media_awaited.pop(message_uuid):
                block = content[index] if isinstance(content, list) and index < len(content) else None
                media = tool_calls.result_media(message_uuid, index, block.get("content") if isinstance(block, dict) else None)
                if media:
                    events.extend(programs.place_result({"type": "tool_result", "tool_use_id": tuid, "media": media}))
        return events

    emitting: set[asyncio.Task] = set()

    async def _emit_all(events: list[dict]) -> None:
        for event in events:
            await turn_emit(event)

    def _written_scripts(sid: str | None) -> list[dict]:
        if not sid or not cwd:
            return []
        from services import sessions as _m
        found, script_offsets[sid] = _m.scripts_written(_m.project_key_for(cwd), sid, script_offsets.get(sid, 0))
        events: list[dict] = []
        for fact in found:
            if fact["kind"] == _m.SCRIPT_ANSWER and fact["call"] in scripts_seen:
                events.extend(_answering_again())
            elif fact["kind"] == _m.SCRIPT_CALL and fact["description"] is None and fact["call"] not in scripts_seen:
                scripts_seen.add(fact["call"])
                rested = waiting.get("message") is not None and waiting.get("resting") and not waiting.get("taken")
                if not rested and programs.stopped_on(fact["message"]):
                    waiting.update(message=fact["message"], taken=None, resting=True)
                    events.append({"type": "status", "kind": PROGRAM_WAITING, "resting": True})
        return [*events, *programs.written(found), *_waited_out()]

    def _answering_again() -> list[dict]:
        """The waiting status once Claude stops resting on its script, still with nothing to show."""
        if waiting.get("message") is None or not waiting.get("resting"):
            return []
        waiting["resting"] = False
        return [{"type": "status", "kind": PROGRAM_WAITING, "resting": False}]

    def _waited_out() -> list[dict]:
        if waiting.get("message") is None or waiting.get("resting") or programs.pending:
            return []
        waiting.pop("message")
        return [{"type": "status", "kind": "ok"}]

    def _written_rows(sid: str | None) -> list[dict]:
        if not sid or not cwd:
            return []
        from services import sessions as _m
        rows, row_offsets[sid] = _m.mod_rows_written(_m.project_key_for(cwd), sid, row_offsets.get(sid, 0))
        return rows

    def _transcript_written(written: set[str]) -> None:
        if current_sid not in written:
            return
        events = [*_written_scripts(current_sid), *_written_media(current_sid)] if virtual_results else []
        events.extend(_written_rows(current_sid))
        if any(chip.get("started") for chip in chips):
            events.extend(_flush_users(current_sid))
        if events:
            task = asyncio.ensure_future(_emit_all(events))
            emitting.add(task)
            task.add_done_callback(emitting.discard)

    def _flush_users(sid: str | None) -> list[dict]:
        if drain is None or not sid or not cwd:
            return []
        try:
            from services import sessions as _q
            users, read_offsets[sid] = _q.user_messages_since(_q.project_key_for(cwd), sid, read_offsets.get(sid, 0))
        except Exception:
            return []
        if on_read is not None:
            on_read(read_offsets[sid])
        events: list[dict] = []
        users = [*early_rows, *users]
        early_rows.clear()
        for u in users:
            uid = u["uuid"]
            if uid in seen_users or (u.get("ts") or turn_started_ms) < turn_started_ms - _TURN_CLOCK_SKEW_MS:
                continue
            text = u["text"]
            carried = (
                u.get("carried")
                or _q._notification_item(text)
                or _q._plugin_message_item(text)
                or cross_messages.read(text)
                or _q._agent_report_item(text)
            )
            if carried is not None:
                seen_users.add(uid)
                if carried["type"] == "notification" and carried.get("text") in shown_notices:
                    continue
                peer_links.credit([carried])
                key = json.dumps({**carried, "chat": None}, sort_keys=True)
                if key not in carried_seen:
                    carried_seen.add(key)
                    events.append(carried)
                    if carried["type"] == "notification":
                        events.extend(
                            {"type": "agent_result", "id": tool_use_id, **_q._agent_result(result, visibility.EVERYTHING)}
                            for tool_use_id, result in _q._notified_results(text).items()
                        )
                continue
            if not chips:
                if adopt:
                    seen_users.add(uid)
                    events.append({
                        "type": "dequeued", "ids": [], "text": text, "consumed": 0, "ts": u.get("ts"),
                        "uuid": uid, **_q.reply_excerpts(cwd, sid, text),
                    })
                continue
            ids = (uid, u.get("source"))
            row = next((index for index, chip in enumerate(chips) if _uuid_of(chip) in ids), None)
            if row is not None and not chips[row].get("started"):
                early_rows.append(u)
                continue
            seen_users.add(uid)
            if row is None:
                continue
            taken = [chip for chip in chips[:row] if chip.get("started")] + [chips[row]]
            for chip in taken:
                chip["row"] = uid
            chips[:] = [chip for chip in chips if chip not in taken]
            answering.update((_uuid_of(chip), chip) for chip in taken)
            events.append({
                "type": "dequeued",
                "ids": [c["id"] for c in taken if c["id"]],
                "text": text,
                "consumed": 0,
                "ts": u.get("ts") or next((c.get("ts") for c in taken if c.get("ts")), None),
                "uuid": uid,
                **_q.reply_excerpts(cwd, sid, text),
                _QUICK_REPLY: _answered(taken),
            })
        return events

    async def _prompt_stream():
        if seed is not None:
            author = {"isSynthetic": True} if synthetic else {"origin": _PERSON}
            yield {"type": "user", "message": {"role": "user", "content": content}, "uuid": seed["cli_uuid"], **author}
        if drain is not None:
            from services import attachments as attachments_service
            async for item in drain:
                atts = item.get("attachments")
                if atts:
                    itext, iimages = attachments_service.compose_prompt(item["text"], atts)
                    icontent = [{"type": "text", "text": itext}, *iimages] if iimages else itext
                else:
                    icontent = item["text"]
                item["cli_uuid"] = str(uuid.uuid4())
                chips.append({"id": item.get("id"), "drained": True, "ts": item.get("ts"), "item": item})
                yield {
                    "type": "user",
                    "message": {"role": "user", "content": icontent},
                    "uuid": item["cli_uuid"],
                    "requeue_if_interrupted_within_ms": _REQUEUE_WINDOW_MS,
                    "origin": _PERSON,
                    **({_QUICK_REPLY: True} if settings_store.get(_QUICK_REPLY) else {}),
                }
    prompt_arg = _prompt_stream()

    hidden_tool_ids: set[str] = set()
    tool_asked: dict[str, Optional[str]] = {}
    message_tools: dict[str, list[str]] = {}
    programs = _Programs(followed=turn_emit is not None)
    tails = _SubagentTails(cwd)
    hook_owners = hook_events.HookOwners()
    context_tokens: Optional[int] = None
    request_started = time.time()
    cache_ttl: Optional[int] = None
    cache_window: Optional[dict] = None
    first_chunk_pending: set[tuple[Optional[str], int]] = set()
    settling: dict[tuple[Optional[str], int], SettledText] = {}
    streamed_agents: set[str] = set()
    thinking_began: dict[tuple[Optional[str], int], float] = {}
    thoughts = Thoughts()
    streaming_ids: dict[Optional[str], Optional[str]] = {}
    going_on: dict[tuple[Optional[str], int], bool] = {}
    compacting_shown = False

    retrying = False
    full = False
    lazy = None
    relay = None
    current_sid: str | None = None
    from services.chat_list import hub as transcripts

    unfollow = transcripts.follow_transcripts(_transcript_written) if (virtual_results or drain is not None) and turn_emit is not None else None
    try:
        transport = None
        if resident is not None:
            resident.bind(persistent_sessions.TurnBinding(emit, ask_user, request_compact, reload, session_info))
            source = _resident_stream(resident, options, scope["servers"], prompt_arg, on_transport, adopt, retune)
        else:
            await asyncio.to_thread(plugin_secrets.reconcile)
            lazy = await mcp_lazy.open_for(options, lambda: current_sid or resume) if scope["servers"] else None
            relay = await adb_relay.open_for(options.env, lambda: current_sid or resume)
            if lazy is not None:
                options = lazy.apply(options)
            if relay is not None:
                options = relay.apply(options)
            if on_transport is not None:
                try:
                    transport = control_requests.Answering(
                        SubprocessCLITransport(prompt=prompt_arg, options=options),
                        elicitation.answers(turn_ask),
                    )
                    on_transport(CliControls(
                        transport,
                        lambda subtype, payload: transport.ask(subtype, mods.CONTROL_TIMEOUT, **payload),
                    ))
                except Exception as exc:
                    logger.warning(f"no interruptible transport: {type(exc).__name__}: {exc}")
                    transport = None
            source = query(prompt=prompt_arg, options=options, transport=transport)
        async for message in tails.relay(source, lambda: current_sid):
            if retrying and not isinstance(message, SystemMessage) and not getattr(message, "parent_tool_use_id", None):
                retrying = False
                yield {"type": "status", "kind": "ok"}
            _msid = getattr(message, "session_id", None)
            if isinstance(message, SystemMessage) and message.subtype == "init" and isinstance(message.data, dict):
                _msid = message.data.get("session_id")
            if isinstance(_msid, str):
                if _msid != current_sid:
                    yield {"type": "session_started", "session_id": _msid}
                current_sid = _msid
            if media_awaited and not isinstance(message, StreamEvent):
                for ev in _written_media(current_sid):
                    yield ev
            parent = getattr(message, "parent_tool_use_id", None)
            hook_owners.observe(message)
            if isinstance(message, StreamEvent):
                raw = message.event
                if isinstance(raw, dict) and raw.get("type") == "message_start":
                    streaming_ids[parent] = (raw.get("message") or {}).get("id")
                    if not parent:
                        programs.message_started(streaming_ids[parent])
                        for ev in [*_answering_again(), *_waited_out()]:
                            yield ev
                if not parent and isinstance(raw, dict) and raw.get("type") == "message_delta":
                    total = _usage_context(raw.get("usage"))
                    if total and total != context_tokens:
                        context_tokens = total
                        yield {"type": "context", "context_tokens": total}
                    thought = reported_tokens(raw.get("usage"))
                    if thought:
                        yield {"type": "thinking_tokens", "tokens": thought, "final": True}
                    if (raw.get("delta") or {}).get("stop_reason") == "tool_use":
                        programs.stopped_for_tools()
                idx = raw.get("index") if isinstance(raw, dict) else None
                if isinstance(raw, dict) and raw.get("type") == "content_block_start":
                    if isinstance(idx, int):
                        first_chunk_pending.add((parent, idx))
                        kind = (raw.get("content_block") or {}).get("type")
                        going_on[(parent, idx)] = thoughts.goes_on(streaming_ids.get(parent), kind)
                        if kind in _THINKING_BLOCKS:
                            thinking_began[(parent, idx)] = time.monotonic()
                    if not parent:
                        block = raw.get("content_block") or {}
                        if block.get("type") == "tool_use":
                            programs.tool_streamed()
                            if None not in tool_asked.values():
                                yield {"type": "working"}
                        if not _waits_on(block) and waiting.pop("message", None) is not None:
                            yield {"type": "status", "kind": "ok"}
                        for ev in _flush_users(current_sid):
                            yield ev
                if isinstance(raw, dict) and raw.get("type") == "content_block_stop" and isinstance(idx, int):
                    stream = settling.pop((parent, idx), None)
                    held = stream.rest() if stream else ""
                    if held:
                        tail = {"type": "assistant_text", "text": held}
                        if parent:
                            tail["parent"] = parent
                        yield tail
                    began = thinking_began.pop((parent, idx), None)
                    if began is not None:
                        timed = {"type": "thinking_time", "ms": int((time.monotonic() - began) * 1000)}
                        if parent:
                            timed["parent"] = parent
                        yield timed
                for event in _stream_event_to_events(raw):
                    if isinstance(idx, int) and (parent, idx) in first_chunk_pending and event.get("text"):
                        event["text"] = event["text"].lstrip()
                        first_chunk_pending.discard((parent, idx))
                    if event.get("type") == "assistant_text" and isinstance(idx, int):
                        event["text"] = settling.setdefault((parent, idx), SettledText()).feed(event.get("text", ""))
                        if not event["text"]:
                            continue
                    if event.get("type") == "thinking" and going_on.get((parent, idx)):
                        event["more"] = True
                    if parent:
                        event["parent"] = parent
                        streamed_agents.add(parent)
                    yield event
            elif isinstance(message, AssistantMessage):
                if not parent:
                    for ev in _flush_users(current_sid):
                        yield ev
                    if waiting.get("message") not in (None, message.message_id):
                        if all(_waits_on(_block_shape(block)) for block in message.content or []):
                            waiting["message"] = message.message_id
                        else:
                            waiting.pop("message")
                            yield {"type": "status", "kind": "ok"}
                _err = getattr(message, "error", None)
                if _err and not parent:
                    _text = "".join(
                        getattr(b, "text", "") for b in (message.content or [])
                        if type(b).__name__ == "TextBlock"
                    ).strip()
                    if _text and partial and message.uuid:
                        yield {"type": "anchor", "uuid": message.uuid}
                    yield {**api_error(_text or f"API Error: {_err}", _err), "uuid": message.uuid}
                else:
                    for _b in message.content or []:
                        if type(_b).__name__ == "ToolUseBlock":
                            _bid = getattr(_b, "id", None)
                            tool_calls.remember(_bid, tool=getattr(_b, "name", None), input=getattr(_b, "input", None))
                            if _bid:
                                tool_asked[_bid] = parent
                                if message.uuid:
                                    message_tools.setdefault(message.uuid, []).append(_bid)
                    scripted = not parent and program_call(message)
                    streamed = partial and (not parent or parent in streamed_agents)
                    events = _blocks_to_events(message, thoughts, skip_streamed=streamed, hidden_tool_ids=hidden_tool_ids, cwd=cwd)
                    ahead = scripted and not _synthetic(message)
                    for event in _written_scripts(current_sid) if ahead and virtual_results else ():
                        yield event
                    for event in programs.place(events, ahead) if scripted else events:
                        if turn_emit is not None and not scripted and _waits_its_turn(event, parent, tool_asked):
                            tool_calls.remember(event["id"], waiting=True)
                            event["waiting"] = True
                        if parent:
                            event["parent"] = parent
                        yield event
                    if not parent and message.uuid and any(
                        type(block).__name__ == "TextBlock" and (getattr(block, "text", "") or "").strip()
                        for block in message.content or []
                    ):
                        yield {"type": "anchor", "uuid": message.uuid}
                    if not parent:
                        usage = getattr(message, "usage", None)
                        total = _usage_context(usage)
                        if total and total != context_tokens:
                            context_tokens = total
                            yield {"type": "context", "context_tokens": total}
                        if isinstance(usage, dict):
                            cache_ttl = prompt_cache.ttl_of(usage, cache_ttl)
                            current = prompt_cache.window(usage, request_started, cache_ttl)
                            if current and current != cache_window:
                                cache_window = current
                                yield {"type": "cache", "cache": current}
            elif isinstance(message, UserMessage):
                if not parent:
                    request_started = time.time()
                    if any(interruption(getattr(b, "text", None) or "") for b in message.content or []):
                        for ev in [*(_written_scripts(current_sid) if virtual_results else []), *programs.stopped()]:
                            yield ev
                results = [b for b in getattr(message, "content", None) or [] if type(b).__name__ == "ToolResultBlock"]
                if getattr(message, "uuid", None):
                    message_tools[message.uuid] = [tid for b in results if (tid := getattr(b, "tool_use_id", None))]
                for _b in results:
                    tool_calls.remember(
                        getattr(_b, "tool_use_id", None),
                        errored=bool(getattr(_b, "is_error", False)),
                        output=getattr(message, "tool_use_result", None) if len(results) == 1 else None,
                    )
                for index, block in enumerate(getattr(message, "content", None) or []):
                    if type(block).__name__ != "ToolResultBlock":
                        continue
                    tuid = getattr(block, "tool_use_id", None)
                    if tuid and tuid in hidden_tool_ids:
                        continue
                    ev = {"type": "tool_result", "tool_use_id": tuid, **_errored(block)}
                    tool_asked.pop(tuid, None)
                    ran = tool_calls.finish(tuid)
                    if ran is not None:
                        ev["ms"] = ran
                    if _edits(tuid):
                        ev["content"] = ""
                    else:
                        ev["content"] = _shown_result(getattr(block, "content", None), ev, str(_called(tuid).get("tool") or ""))
                        ev.update(_result_view(tuid, ev["content"]))
                    media = tool_calls.result_media(
                        getattr(message, "uuid", None), index, getattr(block, "content", None), getattr(message, "tool_use_result", None)
                    )
                    if media:
                        ev["media"] = media
                        if virtual_results and current_sid:
                            tool_calls.remember(tuid, row=tool_calls.row_of(current_sid, message.uuid, index), blocks=getattr(block, "content", None))
                    elif virtual_results and not parent and getattr(message, "uuid", None):
                        media_awaited.setdefault(message.uuid, []).append((index, tuid))
                    if parent:
                        ev["parent"] = parent
                    for placed in [ev] if parent else programs.place_result(ev):
                        yield placed
                    listed = None if ev.get("is_error") else _list_change(tuid)
                    if listed:
                        yield {**listed, "parent": parent} if parent else listed
                for event in _task_events_from_result(getattr(message, "tool_use_result", None)):
                    if parent:
                        event["parent"] = parent
                    yield event
                outcome = getattr(message, "tool_use_result", None)
                if not parent and isinstance(outcome, dict) and outcome.get("agentId"):
                    from services import sessions as _agents
                    for block in results:
                        yield {"type": "agent_result", "id": getattr(block, "tool_use_id", None), **_agents._agent_result(outcome, visibility.EVERYTHING)}
            elif isinstance(message, SystemMessage):
                subtype = getattr(message, "subtype", None)
                data = getattr(message, "data", None)
                if subtype == "init" and isinstance(data, dict):
                    cli_info.observe_init(account, data)
                    features = frozenset(data.get("capabilities") or ())
                    if resident is not None:
                        resident.features = features
                    yield {"type": "prompts_screened", "screened": _SCREENED in features}
                elif subtype == control_requests.SHELL_FRAME and isinstance(data, dict) and data.get("cwd"):
                    yield {"type": "shell_cwd", "cwd": data["cwd"]}
                elif subtype == "api_retry" and isinstance(data, dict):
                    retrying = True
                    yield _retry_status(data)
                elif subtype == "model_refusal_fallback" and isinstance(data, dict):
                    for event in _refusal_fallback(data, message_tools):
                        yield event
                elif subtype == "status":
                    busy = isinstance(data, dict) and data.get("status") == "compacting"
                    if busy and not compacting_shown:
                        compacting_shown = True
                        yield {"type": "compacting"}
                    elif not busy and compacting_shown:
                        compacting_shown = False
                        yield {"type": "compacting_ended"}
                elif subtype == _WRITES_LOST:
                    if not full:
                        yield {**_DISK_FULL}
                elif subtype == "compact_boundary":
                    compacting_shown = False
                    meta = (data.get("compact_metadata") or {}) if isinstance(data, dict) else {}
                    yield {
                        "type": "compact",
                        "earlier": data.get("uuid") if isinstance(data, dict) and data.get("logical_parent_uuid") else None,
                        "trigger": meta.get("trigger"),
                        "pre_tokens": meta.get("pre_tokens"),
                        "post_tokens": meta.get("post_tokens"),
                        "summary": "",
                    }
                    context_tokens = meta.get("post_tokens") or None
                    yield {"type": "context", "context_tokens": context_tokens}
                elif subtype == control_requests.LIFECYCLE and isinstance(data, dict):
                    for event in _lifecycle(data.get("command_uuid"), data.get("state")):
                        yield event
                elif subtype == _QUICK_REPLY and isinstance(data, dict):
                    for event in _quick_reply(data.get("message_uuid"), data.get("text")):
                        yield event
                elif mods.prompt_dropped(message):
                    for event in [*_system_events(subtype, data), *_drop_pending()]:
                        yield event
                else:
                    owner = hook_owners.owner(data) if subtype == "hook_response" else None
                    ahead = _ahead_of_prompt()
                    stepped = programs.step(subtype, data)
                    for event in _system_events(subtype, data) if stepped is None else stepped:
                        if owner:
                            event["parent"] = owner
                        elif ahead:
                            event["before"] = ahead
                        yield event
            elif isinstance(message, RateLimitEvent):
                limits = limits_event(message.rate_limit_info)
                if limits is not None:
                    yield limits
            elif isinstance(message, ResultMessage):
                for ev in [*(_written_scripts(current_sid) if virtual_results else []), *programs.finish()]:
                    yield ev
                if getattr(message, "duration_api_ms", 0):
                    limit = await _compact_limit(resident, transport, account)
                    if limit is not None:
                        yield limit
                for ev in _flush_users(getattr(message, "session_id", None) or current_sid):
                    yield ev
                for ev in _written_rows(getattr(message, "session_id", None) or current_sid):
                    yield ev
                if seed is not None and drain is not None and not seed.get("taken"):
                    continue
                if getattr(message, "is_error", None):
                    api_status = getattr(message, "api_error_status", None)
                    errs = _reportable_errors(getattr(message, "errors", None))
                    detail = "; ".join(errs) or (getattr(message, "result", None) or "")
                    if not detail and api_status:
                        detail = f"API error {api_status}"
                    if detail:
                        yield {"type": "error", "message": _clean_error_text(detail)}
                full = _disk_full()
                if full:
                    yield {**_DISK_FULL}
                yield {
                    "type": "result",
                    "session_id": getattr(message, "session_id", None),
                    "cost_usd": getattr(message, "total_cost_usd", None),
                    "is_error": getattr(message, "is_error", None),
                }
    except Exception as exc:
        raised = getattr(exc, "errors", None)
        reportable = _reportable_errors(raised) if isinstance(raised, list) else []
        logger.error(f"run_prompt failed: {type(exc).__name__}: {exc}")
        detail = "; ".join(reportable) or getattr(exc, "stderr", None) or str(exc)
        yield {"type": "error", "message": _clean_error_text(detail)}
    finally:
        if unfollow is not None:
            unfollow()
        if resident is not None:
            await asyncio.shield(resident.unbind())
        if lazy is not None:
            await asyncio.shield(lazy.close())
        if relay is not None:
            await asyncio.shield(relay.close())


async def fast_reply(prompt: str, system_prompt: str, account: Optional[str], chat_model: Optional[str] = None) -> str:
    """A fast model's plain-text reply, or nothing when the request failed, from the isolated AI workspace."""
    from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, ResultMessage

    from services import accounts

    target = accounts.resolve(account)
    info = await cli_info.cached_info(target)
    chosen = chat_model if chat_model and cli_info.provider_model(chat_model, target) else accounts.model_for(target, "haiku")
    model = cli_info.exact_model(info, chosen, target)
    options = ClaudeAgentOptions(
        cwd=str(paths.AI_WORKDIR),
        permission_mode="default",
        model=model,
        system_prompt=system_prompt,
        setting_sources=[],
        tools=[],
        strict_mcp_config=True,
        cli_path=cli_manager.resolve_cli_path(),
        env=_cli_env(target, model=model),
    )

    parts: list[str] = []
    failed = False
    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage) and message.error is None:
                for block in message.content:
                    if type(block).__name__ == "TextBlock":
                        parts.append(getattr(block, "text", ""))
            elif isinstance(message, ResultMessage) and message.is_error:
                failed = True
                logger.error(f"fast reply failed: {message.result}")
    except Exception as exc:
        failed = True
        logger.error(f"fast reply failed: {type(exc).__name__}: {exc}")
    return "" if failed else "".join(parts).strip()


async def generate_title(transcript: str, account: Optional[str] = None, chat_model: Optional[str] = None) -> str:
    return await fast_reply(
        f"Write a title for this conversation:\n\n{transcript}",
        "You write conversation titles. Reply with ONLY the title: 3-6 words, in the conversation's language, capitalised like a sentence, no quotes, no trailing punctuation.",
        account,
        chat_model,
    )


async def generate_commit_message(context: str, account: Optional[str] = None) -> str:
    reply = await fast_reply(context, claude_assets.commit_instructions(), account)
    return reply.splitlines()[0] if reply else ""


async def ask_side_question(
    question: str,
    context: str,
    resume_id: str | None = None,
    partial: bool = False,
    ask_user: Optional[Callable[[dict], Awaitable[dict]]] = None,
    account: Optional[str] = None,
    permission_mode: str = "default",
    emit: Optional[Callable[[dict], Awaitable[None]]] = None,
    capabilities: Optional[list[str]] = None,
    locale: Optional[str] = None,
    session_info: Optional[Callable[[], dict]] = None,
    model: Optional[str] = None,
    channel: Optional[str] = None,
) -> AsyncIterator[dict]:
    """Quick side question in an isolated, resumable session. ``context`` seeds the first turn,
    ``resume_id`` continues it for memory, ``ask_user`` surfaces permission prompts."""
    from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, StreamEvent, UserMessage, ResultMessage, HookMatcher
    from services import accounts

    target = accounts.resolve(account)
    scope = accounts.context_scope(target)
    system = (
        "You are a helpful assistant answering a developer's quick questions, concisely and directly. "
        "<session_context> is recent messages from their current Claude Code session, written by a "
        "different assistant: use it when the question relates to that work, but never present it as "
        "something you said or already told them. Never invent files, code, commands, or facts: if you "
        "don't know, say so plainly instead of guessing."
    )
    cwd = str(paths.AI_WORKDIR)
    shared = system_append(cwd, [], scope)
    if shared:
        system = f"{system}\n\n{shared}"
    prompt = f"<session_context>\n{context}\n</session_context>\n\n{question}" if (context and not resume_id) else question
    side_model = _cli_model(await cli_info.cached_info(target), model or "sonnet", target, permission_mode)
    side_env = _cli_env(target, model=side_model)
    if channel:
        side_env[CHANNEL_ENV] = channel
    if permission_mode == YOLO_MODE:
        side_env.update(YOLO_ENV)
    options_kwargs: dict[str, Any] = dict(
        cwd=cwd,
        permission_mode=cli_permission_mode(permission_mode),
        model=side_model,
        system_prompt=None if resume_id else system,
        setting_sources=[],
        include_partial_messages=partial,
        cli_path=cli_manager.resolve_cli_path(),
        resume=resume_id,
        env=side_env,
        settings=json.dumps(_cli_settings(target, side_model)),
        max_buffer_size=_MAX_CLI_MESSAGE_BYTES,
    )
    if scope["cconnect"]:
        options_kwargs["mcp_servers"] = {"cconnect": build_cconnect_server({
            "ask_user": ask_user,
            "emit": emit,
            "account": account,
            "session_info": session_info,
            "capabilities": list(capabilities or ()),
            "locale": locale,
        }, exclude=("ask_component", "chat_send"))}
    tools = scope["tools"]
    if tools is not True:
        options_kwargs["tools"] = tools if isinstance(tools, list) else []
    hooks = [HookMatcher(matcher=None, hooks=[_background_guard(persistent_sessions.enabled()), _secrets_guard(_locked), block_stale_shared], on_failure="block")]
    if ask_user is not None:
        options_kwargs["can_use_tool"] = _build_can_use_tool(ask_user)
        hooks.append(HookMatcher(matcher=None, hooks=[_keep_stream_open]))
    options_kwargs["hooks"] = {"PreToolUse": hooks}
    options = ClaudeAgentOptions(**options_kwargs)

    async def _prompt_stream():
        yield {"type": "user", "message": {"role": "user", "content": prompt}}
    prompt_arg = _prompt_stream() if ask_user is not None else prompt

    worked = False
    settled = SettledText()
    try:
        async for message in query(prompt=prompt_arg, options=options):
            if isinstance(message, StreamEvent):
                if not worked and _stream_event_is_working(message.event):
                    worked = True
                    yield {"type": "ask_working"}
                raw = message.event
                if isinstance(raw, dict) and raw.get("type") == "content_block_stop" and (held := settled.rest()):
                    yield {"type": "ask_text", "text": held}
                if partial:
                    for ev in _stream_event_to_events(message.event):
                        if ev.get("type") == "assistant_text" and ev.get("text") and (ready := settled.feed(ev["text"])):
                            yield {"type": "ask_text", "text": ready}
            elif isinstance(message, AssistantMessage):
                if not worked and any(type(b).__name__ in ("ThinkingBlock", "ToolUseBlock") for b in message.content):
                    worked = True
                    yield {"type": "ask_working"}
                if not partial:
                    for block in message.content:
                        if type(block).__name__ == "TextBlock":
                            yield {"type": "ask_text", "text": getattr(block, "text", "")}
            elif isinstance(message, UserMessage):
                if not worked and any(type(b).__name__ == "ToolResultBlock" for b in (getattr(message, "content", None) or [])):
                    worked = True
                    yield {"type": "ask_working"}
            elif isinstance(message, ResultMessage):
                sid = getattr(message, "session_id", None)
                if sid:
                    yield {"type": "ask_session", "session_id": sid}
    except Exception as exc:
        logger.error(f"ask_side_question failed: {type(exc).__name__}: {exc}")
        yield {"type": "error", "message": _clean_error_text(str(exc))}


def _stream_event_is_working(ev) -> bool:
    """True for raw stream events that mark thinking or tool activity."""
    if not isinstance(ev, dict):
        return False
    if ev.get("type") == "content_block_start":
        return ((ev.get("content_block") or {}).get("type")) in (*_THINKING_BLOCKS, "tool_use", "server_tool_use")
    if ev.get("type") == "content_block_delta":
        return ((ev.get("delta") or {}).get("type")) == "thinking_delta"
    return False
