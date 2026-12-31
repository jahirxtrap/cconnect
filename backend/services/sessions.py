"""Read Claude Code projects and session transcripts from ~/.claude/projects."""

import asyncio
import json
import os
import re
import shutil
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from textwrap import dedent
from typing import IO, Any

lazy from claude_agent_sdk import fork_session as fork
lazy from claude_agent_sdk import project_key_for_directory

from core import json_codec, paths
from core.config import CLAUDE_PROJECTS_DIR, MEDIA_LIMIT_BYTES
from services import (
    claude_assets,
    cross_messages,
    delegate_runs,
    delegates,
    diffs,
    hook_events,
    mods,
    peer_links,
    prompt_cache,
    rewind,
    stopped_calls,
    tool_calls,
    visibility,
    workflows,
)
from services.api_errors import api_error
from services.event_rows import notice_hidden
from services.questions import DECLINE_MARK, DISMISS, SUBMIT_KEY, questions_to_blocks, values_from_answers
from services.thinking import Thoughts, reported_tokens
lazy import mcps
lazy from mcps import databases as database_tools
lazy from services import categories, media_chats, tool_views, trash
lazy from services.chat_list import hub
lazy from services.claude_runtime import (
    _FILE_EDIT_TOOLS,
    PROGRAM_NAME,
    PROGRAM_POLL,
    PROGRAM_TOOLS,
    _agent_event,
    _agent_input,
    _build_file_diff,
    _errored,
    _flatten_result_content,
    _notebook_cell,
    _shown_result,
    _tool_naming,
    generate_title,
    program_id,
    sent_view,
    shown_input,
)
lazy from services.live_sessions import registry

SYNTHETIC_MODEL = "<synthetic>"

_KEY_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SESSION_RE = re.compile(r"^[A-Za-z0-9._-]+$")

_ASK_ANSWERS_RE = re.compile(r'"([^"]+)"="([^"]*)"')

_COMMAND_META_RE = re.compile(r"<command-(name|message|args)>|<local-command-stdout>")
_UNSELECTABLE_RE = re.compile(r"<(?:local-command-stderr|bash-stdout|bash-stderr|task-notification|tick)>")
_SYSTEM_PROMPT = "system"
_COMMAND_NAME_RE = re.compile(r"<command-name>\s*([^<]+?)\s*</command-name>")
_COMMAND_ARGS_RE = re.compile(r"<command-args>([\s\S]*?)</command-args>")
_SPOKEN_TYPES = frozenset({"user", "assistant", "system"})
_SHELL_INPUT_RE = re.compile(r"^<bash-input>([\s\S]*?)</bash-input>")
_SHELL_INPUT = "<bash-input>"
_SHELL_OUTPUT = "<bash-stdout>"
_SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
_COMPACT_MARK = b'"compact_boundary"'
_INTERRUPT_RE = re.compile(r"^\[Request interrupted by user")
_REMINDER_RE = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
_EXPORT_PROMPT_CHARS = 50
_EXPORT_DROPPED_RE = re.compile(r"[^\w\s-]|_")
_EXPORT_SPACES_RE = re.compile(r"\s+")
_EXPORT_HYPHENS_RE = re.compile(r"-+")

_SDK_ENTRYPOINT_RE = re.compile(rb'"entrypoint":"sdk-[A-Za-z]+"')
_CLI_ENTRYPOINT = b'"entrypoint":"cli"'

_TRAVELLING_TYPES = {"user", "assistant"}
_WORKING_CLOSERS = frozenset({"text", "interaction", "notification", "summary", "compact", "api_error", "interrupted", "hook"})
_SUBAGENT_TYPES = {*_TRAVELLING_TYPES, "attachment"}
_SHOWN_EXTRAS = (("subagents", ".jsonl"), ("workflows", ".json"))
_MEDIA_TYPES = {"image", "document"}
_TASK_TOOLS = (b"TaskCreate", b"TaskUpdate")
_media_totals: dict[str, tuple[int, int]] = {}
_task_scans: dict[str, tuple[int, dict, dict, bool]] = {}
_task_lock = threading.Lock()
_NORMALIZED_KEPT = 8
_normalized: OrderedDict[tuple, tuple[tuple, list[dict], list[str], str | None]] = OrderedDict()
_normalized_lock = threading.Lock()
_normalizing: dict[tuple, tuple[tuple, Future]] = {}
_CONVERSATIONS_KEPT = 2
_FILE_MENTION_RE = re.compile(r'@"[^"\n]*[/\\]([^"/\\\n]+)"|@\S*[/\\]shared[/\\](?:[^\s/\\]+[/\\])*')
_REPLY_RE = re.compile(r'^<reply-to id="([\w-]+)"(?:/>|>[\s\S]*?</reply-to>)\s*', re.MULTILINE)
REPLY_EXCERPT = 300
_MESSAGE_BLOCK = 1 << 24
_LINE_BLOCK = 1 << 16
_QUOTED_KEPT = 512
_quoted: OrderedDict[tuple[str, str], tuple[dict | None, int]] = OrderedDict()
_quoted_lock = threading.Lock()
_conversations: OrderedDict[str, tuple[int, list[dict], list[dict]]] = OrderedDict()
_SCANS_KEPT = 4
_TIME_STEP_MS = 15 * 60 * 1000
_TIMESTAMP_KEY = b'"timestamp":'
_TIMESTAMP_RE = re.compile(rb'\s*"([^"\\]+)"')
_COMPACT_SCANS_KEPT = 64
_compact_scans: OrderedDict[str, tuple[tuple[int, int], int, int]] = OrderedDict()
_compact_lock = threading.Lock()
_compact_spots: OrderedDict[tuple[str, str], tuple[int, int | None]] = OrderedDict()
_spots_lock = threading.Lock()
_conversation_lock = threading.Lock()


def _base() -> Path:
    return Path(CLAUDE_PROJECTS_DIR)


def record_prompt_history(cwd: str, session_id: str, text: str):
    if not session_id:
        return
    path = _base().parent / "history.jsonl"
    entry = {
        "display": shown_prompt(text),
        "pastedContents": {},
        "timestamp": int(time.time() * 1000),
        "project": cwd,
        "sessionId": session_id,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def project_key_for(cwd: str) -> str:
    return project_key_for_directory(cwd) if cwd else ""


_AI_PROJECT_KEYS = {project_key_for(str(paths.AI_WORKDIR))}


def _open_transcript(path: Path, mode: str):
    """Open a transcript so its bytes and line endings survive a rewrite untouched."""
    return path.open(mode, encoding="utf-8", errors="surrogateescape", newline="")


def normalize_session_entrypoint(cwd: str, session_id: str, start: int = 0):
    if not _SESSION_RE.match(session_id or ""):
        return
    normalize_entrypoint(_base() / project_key_for(cwd) / f"{session_id}.jsonl", start)


def normalize_entrypoint(path: Path, start: int = 0):
    """Rewrite the SDK's "sdk-*" entrypoint to "cli" in place, from `start` on; `claude --resume` hides sdk sessions."""
    if not path.is_file():
        return
    with path.open("r+b") as fh:
        fh.seek(start)
        offset = start
        found: list[tuple[int, int]] = []
        for raw in fh:
            if not raw.endswith(b"\n"):
                break
            found.extend((offset + match.start(), match.end() - match.start()) for match in _SDK_ENTRYPOINT_RE.finditer(raw))
            offset += len(raw)
        for at, width in found:
            fh.seek(at)
            fh.write(_CLI_ENTRYPOINT.ljust(width))


def _project_dir(project_key: str) -> Path:
    if not _KEY_RE.match(project_key):
        raise ValueError("invalid project key")
    path = (_base() / project_key).resolve()
    if _base().resolve() not in path.parents and path != _base().resolve():
        raise ValueError("project key escapes the projects directory")
    return path


def _session_file(project_key: str, session_id: str, trashed: bool = False) -> Path:
    if not _SESSION_RE.match(session_id):
        raise ValueError("invalid session id")
    directory = _trash_dir(project_key) if trashed else _project_dir(project_key)
    path = (directory / f"{session_id}.jsonl").resolve()
    if path.parent != directory:
        raise ValueError("session id escapes the project directory")
    return path


def _trash_dir(project_key: str) -> Path:
    if not _KEY_RE.match(project_key):
        raise ValueError("invalid project key")
    root = trash.trash_root()
    path = (root / project_key).resolve()
    if root.resolve() not in path.parents:
        raise ValueError("project key escapes the trash directory")
    return path


def _parse(line: bytes) -> Any:
    try:
        return json_codec.decode(line)
    except ValueError:
        try:
            return json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None


def _located_lines(path: Path, offset: int = 0, end: int | None = None):
    with path.open("rb") as fh:
        if offset:
            fh.seek(offset)
        for raw in fh:
            if end is not None and offset >= end:
                return
            start = offset
            offset += len(raw)
            line = raw.strip()
            if not line:
                continue
            entry = _parse(line)
            if entry is not None:
                yield start, len(raw), entry


def _iter_lines(path: Path, offset: int = 0, end: int | None = None):
    return (entry for _, _, entry in _located_lines(path, offset, end))


def _complete_lines(path: Path, offset: int):
    """Complete lines from offset with the offset past each; a line still being written waits for the next read."""
    with path.open("rb") as fh:
        fh.seek(offset)
        for raw in fh:
            if not raw.endswith(b"\n"):
                return
            offset += len(raw)
            yield raw, offset


def _entries_since(path: Path, offset: int):
    for raw, _ in _complete_lines(path, offset):
        line = raw.strip()
        entry = _parse(line) if line else None
        if isinstance(entry, dict):
            yield entry


def _is_boundary(entry: dict) -> bool:
    return entry.get("type") == "system" and entry.get("subtype") == "compact_boundary"


def _earlier_of(boundary: dict | None) -> str | None:
    return boundary.get("uuid") if boundary and boundary.get("logicalParentUuid") else None


class _GrowingScan[Found]:
    def __init__(self, empty: Callable[[], Found], take: Callable[[Found, bytes, int], None]):
        self._empty = empty
        self._take = take
        self._scans: OrderedDict[str, tuple[int, Found]] = OrderedDict()
        self._lock = threading.Lock()

    def read[Read](self, path: Path, copy: Callable[[Found], Read]) -> Read:
        key = str(path)
        with self._lock:
            offset, found = self._scans.pop(key, (0, self._empty()))
            if offset > path.stat().st_size:
                offset, found = 0, self._empty()
            for raw, end in _complete_lines(path, offset):
                offset = end
                self._take(found, raw, end - len(raw))
            self._scans[key] = (offset, found)
            while len(self._scans) > _SCANS_KEPT:
                self._scans.popitem(last=False)
            return copy(found)


def _boundary_in(raw: bytes) -> dict | None:
    entry = _parse(raw.strip()) if _COMPACT_MARK in raw else None
    return entry if isinstance(entry, dict) and _is_boundary(entry) else None


def _time_step(stamp: str | None) -> tuple[int, int] | None:
    at = _parse_ts(stamp)
    return None if at is None else (at // _TIME_STEP_MS, at)


def _stamps(raw: bytes) -> Iterator[str]:
    at = raw.find(_TIMESTAMP_KEY)
    while at != -1:
        at += len(_TIMESTAMP_KEY)
        if stamp := _TIMESTAMP_RE.match(raw, at):
            yield stamp[1].decode("ascii", "replace")
        at = raw.find(_TIMESTAMP_KEY, at)


def _take_time(found: dict[int, int], raw: bytes, _start: int) -> None:
    boundary = _boundary_in(raw)
    if boundary is not None and _earlier_of(boundary) is None:
        found.clear()
    if all(step is None or step[0] in found for step in map(_time_step, _stamps(raw))):
        return
    entry = _parse(raw.strip())
    if not isinstance(entry, dict) or entry.get("type") not in ("user", "assistant") or entry.get("isSidechain") or entry.get("isMeta"):
        return
    step = _time_step(entry.get("timestamp"))
    if step is not None:
        found.setdefault(*step)


_time_scan: _GrowingScan[dict[int, int]] = _GrowingScan(dict, _take_time)


def message_times(project_key: str, session_id: str, trashed: bool = False) -> list[int]:
    file = _session_file(project_key, session_id, trashed)
    return _time_scan.read(file, lambda found: sorted(found.values())) if file.is_file() else []


def _boundary_at(fh: IO[bytes], offset: int) -> dict:
    fh.seek(offset)
    return _boundary_in(fh.readline()) or {}


def _boundaries_before(fh: IO[bytes], end: int) -> Iterator[tuple[int, dict]]:
    while (mark := _last_index(fh, end, _COMPACT_MARK, _MESSAGE_BLOCK)) is not None:
        end = _line_start(fh, mark, _LINE_BLOCK)
        if boundary := _boundary_at(fh, end):
            yield end, boundary


def _keep_spot(path: Path, uuid: str, end: int, start: int | None) -> None:
    with _spots_lock:
        _compact_spots[(str(path), uuid)] = (end, start)
        _compact_spots.move_to_end((str(path), uuid))
        while len(_compact_spots) > _COMPACT_SCANS_KEPT:
            _compact_spots.popitem(last=False)


def _closed_span(path: Path, until: str) -> tuple[int, int] | None:
    with _spots_lock:
        known = _compact_spots.get((str(path), until))
    end, start = known or (_last_compact_offset(path), None)
    with path.open("rb") as fh:
        if _boundary_at(fh, end).get("uuid") != until:
            spots = _boundaries_before(fh, path.stat().st_size)
            end, start = next((offset for offset, entry in spots if entry.get("uuid") == until), None), None
        if end is None:
            return None
        if start is None:
            start, before = next(_boundaries_before(fh, end), (0, {}))
            if uuid := before.get("uuid"):
                _keep_spot(path, uuid, start, None)
    _keep_spot(path, until, end, start)
    return start, end


def _last_index(fh: IO[bytes], end: int, needle: bytes, block: int, start: int = 0) -> int | None:
    """Where the last `needle` between `start` and `end` starts, read backwards."""
    pos, tail = end, b""
    while pos > start:
        step = min(block, pos - start)
        pos -= step
        fh.seek(pos)
        chunk = fh.read(step) + tail
        found = chunk.rfind(needle)
        if found != -1:
            return pos + found
        tail = chunk[: len(needle)]
    return None


def _line_start(fh: IO[bytes], at: int, block: int) -> int:
    found = _last_index(fh, at, b"\n", block)
    return 0 if found is None else found + 1


def _compact_scan(fh: IO[bytes], size: int, block: int) -> tuple[int, int]:
    """The last compaction mark's line and the end of the last complete line, read backwards."""
    mark = _last_index(fh, size, _COMPACT_MARK, block)
    return (0 if mark is None else _line_start(fh, mark, block)), _line_start(fh, size, block)


def _marks_after(fh: IO[bytes], scanned: int, offset: int) -> tuple[int, int]:
    """The same pair from the lines past `scanned`; a line still being written waits for the next read."""
    fh.seek(scanned)
    for raw in fh:
        if _COMPACT_MARK in raw:
            offset = scanned
        if not raw.endswith(b"\n"):
            break
        scanned += len(raw)
    return offset, scanned


def _still_marked(fh: IO[bytes], offset: int) -> bool:
    if not offset:
        return True
    fh.seek(offset - 1)
    return fh.read(1) == b"\n" and _COMPACT_MARK in fh.readline()


def _last_compact_offset(path: Path, block: int = 1 << 20) -> int:
    """Where the last line holding a compaction mark starts; once read, only what the file gains is read."""
    key = str(path)
    try:
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino)
        with _compact_lock:
            known = _compact_scans.get(key)
        with path.open("rb") as fh:
            if known is not None and known[0] == identity and known[1] <= stat.st_size and _still_marked(fh, known[2]):
                offset, scanned = _marks_after(fh, known[1], known[2])
            else:
                offset, scanned = _compact_scan(fh, stat.st_size, block)
    except OSError:
        return 0
    with _compact_lock:
        _compact_scans[key] = (identity, scanned, offset)
        _compact_scans.move_to_end(key)
        while len(_compact_scans) > _COMPACT_SCANS_KEPT:
            _compact_scans.popitem(last=False)
    return offset


def instructions_told(file: Path, notice: str) -> list[str]:
    recorded, notices = "", []
    marks = (b'"prompt_snapshot"', notice.encode())
    try:
        with file.open("rb") as fh:
            fh.seek(_last_compact_offset(file))
            for raw in fh:
                if not any(mark in raw for mark in marks):
                    continue
                try:
                    attachment = json.loads(raw).get("attachment")
                except ValueError:
                    continue
                kind = attachment.get("type") if isinstance(attachment, dict) else None
                if kind == "prompt_snapshot":
                    recorded = "\n\n".join(part for part in attachment.get("systemPrompt") or [] if isinstance(part, str))
                elif kind == "hook_additional_context":
                    notices += [text for text in attachment.get("content") or [] if isinstance(text, str) and notice in text]
    except OSError:
        return []
    return [recorded, *notices] if recorded else []


def transcript_stamp(project_key: str, session_id: str) -> tuple[int, int] | None:
    try:
        stat = _session_file(project_key, session_id).stat()
    except (ValueError, OSError):
        return None
    return (stat.st_mtime_ns, stat.st_size)


_USAGE_WINDOW = 128 * 1024
_USAGE_LIMIT = 8 << 20


def closing_usage(project_key: str, session_id: str, trashed: bool = False) -> tuple[int | None, dict | None]:
    """The context size and the prompt cache a chat ended with, read back only as far as they take."""
    window = _USAGE_WINDOW
    try:
        file = _session_file(project_key, session_id, trashed)
        floor = _last_compact_offset(file)
        while True:
            start = max(floor, _tail_offset(file, window))
            entries = list(_iter_lines(file, start))
            context, cache = context_tokens_in(entries), prompt_cache.from_entries(entries)
            found = context and (cache or not prompt_cache.used(entries))
            if found or start <= floor or window >= _USAGE_LIMIT:
                return context, cache
            window *= _WINDOW_GROWTH
    except (ValueError, OSError):
        return None, None


def context_tokens_in(entries: list[dict]) -> int | None:
    """The context size of the last answer, or what a compaction left when nothing was said after it."""
    for entry in reversed(entries):
        if _is_boundary(entry):
            return (entry.get("compactMetadata") or {}).get("postTokens")
        tokens = None if entry.get("isSidechain") else _entry_context_tokens(entry)
        if tokens:
            return tokens
    return None


def _block_media_bytes(block: Any) -> int:
    if not isinstance(block, dict):
        return 0
    if block.get("type") in _MEDIA_TYPES:
        return len(json_codec.encode(block))
    if block.get("type") == "tool_result" and isinstance(block.get("content"), list):
        return sum(_block_media_bytes(item) for item in block["content"])
    return 0


def _entry_media_bytes(entry: dict) -> int:
    if entry.get("type") not in _TRAVELLING_TYPES or entry.get("isSidechain"):
        return 0
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return sum(_block_media_bytes(block) for block in content) if isinstance(content, list) else 0


def carried_media(project_key: str, session_id: str, trashed: bool = False) -> int | None:
    """Bytes of media the next request carries: past its limit the CLI leaves the oldest out."""
    try:
        file = _session_file(project_key, session_id, trashed)
    except ValueError:
        return None
    if not file.is_file():
        return None
    key = str(file)
    try:
        cached = _media_totals.get(key)
        if cached is None or cached[0] > file.stat().st_size:
            cached = (_last_compact_offset(file), 0)
        offset, media = cached
        for raw, end in _complete_lines(file, offset):
            offset = end
            entry = _parse(raw)
            if not isinstance(entry, dict):
                continue
            media = 0 if _is_boundary(entry) else media + _entry_media_bytes(entry)
    except OSError:
        return None
    _media_totals[key] = (offset, media)
    return min(media, MEDIA_LIMIT_BYTES)


def session_size(project_key: str, session_id: str) -> int:
    try:
        return _session_file(project_key, session_id).stat().st_size
    except (ValueError, OSError):
        return 0


def subagent_entries(project_key: str, session_id: str, agent_id: str, offset: int) -> tuple[list[dict], int]:
    try:
        sub_file = _subagent_file(_session_file(project_key, session_id).with_suffix(""), agent_id)
    except ValueError:
        return [], offset
    if sub_file is None:
        return [], offset
    entries: list[dict] = []
    for raw, offset in _complete_lines(sub_file, offset):
        entry = _parse(raw)
        if not isinstance(entry, dict):
            continue
        content = (entry.get("message") or {}).get("content")
        replied = isinstance(content, list) and any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content)
        if entry.get("type") == "assistant" or (entry.get("type") == "user" and replied):
            entries.append(entry)
    return entries, offset


def _written_past(project_key: str, session_id: str, offset: int, read: Callable[[bytes], Iterable[Any]]) -> tuple[list[Any], int]:
    """What `read` finds in each complete line past `offset`, rereading a shrunk file, and where they end."""
    found: list[Any] = []
    try:
        file = _session_file(project_key, session_id)
        if offset > file.stat().st_size:
            offset = 0
        for raw, offset in _complete_lines(file, offset):
            found.extend(read(raw))
    except (ValueError, OSError):
        return found, offset
    return found, offset


def contents_written(project_key: str, session_id: str, uuids: set[str], offset: int) -> tuple[dict[str, Any], int]:
    """The content of each of `uuids` in the complete lines past `offset`, and where those lines end."""

    def read(raw: bytes) -> list[tuple[str, Any]]:
        entry = _parse(raw) if any(uuid.encode() in raw for uuid in uuids) else None
        return [(entry["uuid"], _host_content(entry))] if isinstance(entry, dict) and entry.get("uuid") in uuids else []

    found, offset = _written_past(project_key, session_id, offset, read)
    return dict(found), offset


def interruption(text: str) -> bool:
    """Whether a user message is the one the CLI writes when a turn is interrupted."""
    return bool(_INTERRUPT_RE.match(text.strip()))


def _queued_script_facts(text: str) -> list[dict]:
    """What the CLI queues for Claude about its scripts: one that settled, or how the pending ones go."""
    text = text.lstrip()
    told, _ = _event_head(text, 0) if text.startswith(_EVENT_OPEN) else ({}, 0)
    if told.get("kind") == _SCRIPT_PENDING:
        running = [(int(number), bool(beside)) for number, beside in _SCRIPT_RUNNING_RE.findall(text)]
        return [{"kind": SCRIPT_STATUS, "running": [number for number, _ in running], "beside": [number for number, beside in running if beside]}]
    number = _as_int(told.get("eval")) if told.get("kind") == _SCRIPT_RESULT else None
    return [] if number is None else [{"kind": SCRIPT_SETTLED, "eval": number, "ms": _as_int(told.get("ms"))}]


def _event_head(text: str, start: int) -> tuple[dict, int]:
    """The attributes of the event tag opened at `start` and where its body begins."""
    end = text.find(">", start, start + _EVENT_HEAD_LIMIT)
    if end < 0:
        return {}, start + len(_EVENT_OPEN)
    return dict(cross_messages.ATTRIBUTE.findall(text, start, end)), end + 1


def _script_stopped(text: str) -> dict:
    error = _SCRIPT_ERROR_RE.search(text)
    cause = stopped_calls.cause(error.group(1) if error else text)
    return {"stopped": cause} if cause else {}


def _script_deliveries(text: str, call: str | None) -> list[dict]:
    """The script results handed to Claude in an answer or an attachment, and which of them failed."""
    facts = []
    start = text.find(_EVENT_OPEN)
    while start >= 0:
        told, body = _event_head(text, start)
        number = _as_int(told.get("eval")) if told.get("kind") == _SCRIPT_RESULT else None
        if number is not None:
            end = text.find(_EVENT_CLOSE, body)
            if end < 0:
                break
            if told.get("status") != "late":
                failed = told.get("status") in _SCRIPT_CUT_SHORT or bool(_SCRIPT_ERROR_RE.search(text[body:end]))
                facts.append({"kind": SCRIPT_DELIVERED, "call": call, "eval": number, "failed": failed, **_script_stopped(text[body:end])})
            body = end
        start = text.find(_EVENT_OPEN, body)
    return facts


def _ran_facts(entry: dict, blocks: list[dict], watched: frozenset[str]) -> list[dict]:
    """A call a script made, or the row the CLI adds for the error that ended one."""
    facts = []
    for block in blocks:
        if block.get("type") == "tool_use" and block.get("id"):
            raised = block.get("name") in watched
            facts.append({"kind": SCRIPT_RAISED, "call": block["id"]} if raised else {"kind": SCRIPT_RAN, "call": block["id"], "script": entry.get("ranByToolUseId")})
        elif block.get("type") == "tool_result" and block.get("tool_use_id") and block.get("is_error"):
            facts.append({"kind": SCRIPT_ERROR, "call": block["tool_use_id"], "text": _text_from_content(block.get("content"))})
    return facts


def _script_facts(entry: dict, watched: frozenset[str], poll: str) -> list[dict]:
    kind = entry.get("type")
    if kind == "queue-operation":
        return _queued_script_facts(entry.get("content") or "") if entry.get("operation") == "enqueue" else []
    if kind == "attachment":
        return [*_script_deliveries(text, None) for text in (entry.get("attachment") or {}).get("envelopes") or ()]
    if kind not in _TRAVELLING_TYPES or entry.get("isSidechain"):
        return []
    message = entry.get("message") or {}
    content = message.get("content")
    blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
    if entry.get("isVirtual"):
        return _ran_facts(entry, blocks, watched)
    if kind == "user" and interruption(_text_from_content(content)):
        return [{"kind": SCRIPT_STOPPED}]
    facts = []
    for block in blocks:
        if block.get("type") == "tool_use" and block.get("name") in watched and block.get("id") and message.get("id"):
            description = (block.get("input") or {}).get("description")
            said = description.strip() if isinstance(description, str) else ""
            facts.append({"kind": SCRIPT_CALL, "call": block["id"], "message": message["id"], "description": None if block["name"] == poll else said})
        elif block.get("type") == "tool_result" and block.get("tool_use_id"):
            call, text = block["tool_use_id"], _text_from_content(block.get("content"))
            dispatched = _DISPATCHED_RE.fullmatch(text.strip())
            facts.append({
                "kind": SCRIPT_ANSWER, "call": call, "eval": int(dispatched.group(1)) if dispatched else None,
                "failed": block.get("is_error") is True, **_script_stopped(text),
            })
            facts.extend(_script_deliveries(text, call))
    return facts


class ScriptOutcomes:
    """Which scripts failed or were cut short, from what a transcript says of them in its order."""

    def __init__(self):
        self._watched: set[str] = set()
        self._evals: dict[int, str] = {}
        self._unread: dict[str, None] = {}
        self._raised: list[str | None] = []

    def take(self, fact: dict) -> dict[str, dict]:
        """The scripts this fact shows failed, each with how."""
        kind, call = fact["kind"], fact.get("call")
        if kind == SCRIPT_CALL:
            self._watched.add(call)
            if fact["description"] is not None:
                self._unread[call] = None
        elif kind == SCRIPT_ANSWER and fact["eval"] is not None:
            self._evals[fact["eval"]] = call
        elif kind == SCRIPT_ANSWER and call in self._unread:
            return self._read(call, fact)
        elif kind == SCRIPT_DELIVERED and (call is None or call in self._watched):
            return self._read(self._evals.get(fact["eval"]), fact)
        elif kind == SCRIPT_STOPPED:
            cut, self._unread = self._unread, {}
            return dict.fromkeys(cut, stopped_calls.failure(stopped_calls.INTERRUPTED))
        return {}

    def _read(self, script: str | None, fact: dict) -> dict[str, dict]:
        self._unread.pop(script or "", None)
        if not fact["failed"]:
            return {}
        self._raised.append(script)
        return {script: stopped_calls.failure(fact.get("stopped"))} if script else {}

    def raised_by(self) -> str | None:
        """The script the next error row of the CLI belongs to; it writes one for each that failed, in order."""
        return self._raised.pop(0) if self._raised else None


def _script_outcomes(entries: list[dict]) -> tuple[dict[str, dict], dict[str, str]]:
    """The scripts that failed, and the script of each error row the CLI added."""
    outcomes, failed, raised = ScriptOutcomes(), {}, {}
    for entry in entries:
        for fact in _script_facts(entry, PROGRAM_TOOLS | {PROGRAM_POLL}, PROGRAM_POLL):
            failed.update(outcomes.take(fact))
            if fact["kind"] == SCRIPT_RAISED and (script := outcomes.raised_by()):
                raised[fact["call"]] = script
    return failed, raised


def scripts_written(project_key: str, session_id: str, offset: int) -> tuple[list[dict], int]:
    """What the lines past `offset` say about Code Mode scripts, in order, and the offset they end at."""
    watched = PROGRAM_TOOLS | {PROGRAM_POLL}
    marks = (b"repl-eval", b"repl-status", b'"isVirtual"', b'"tool_result"', b"[Request interrupted", *(f'"{name}"'.encode() for name in watched))

    def read(raw: bytes) -> list[dict]:
        return _script_facts(_parse(raw) or {}, watched, PROGRAM_POLL) if any(mark in raw for mark in marks) else []

    return _written_past(project_key, session_id, offset, read)


def mod_rows_written(project_key: str, session_id: str, offset: int) -> tuple[list[dict], int]:
    """The rows mods added to the transcript past `offset`, as the chat shows them, and the new offset."""

    def read(raw: bytes) -> list[dict]:
        entry = (_parse(raw) or {}) if b'"pluginRow"' in raw else {}
        row = mods.kept_notice(entry) if entry.get("type") == "system" and entry.get("subtype") == "informational" else None
        return [row] if row else []

    return _written_past(project_key, session_id, offset, read)


def user_messages_since(project_key: str, session_id: str, offset: int) -> tuple[list[dict], int]:
    """The user rows in the complete lines past `offset`, each `at` its own, and where those lines end."""
    try:
        file = _session_file(project_key, session_id)
        if offset > file.stat().st_size:
            offset = 0
        out: list[dict] = []
        held: tuple[dict, int, int] | None = None
        with file.open("rb") as fh:
            fh.seek(offset)
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break
                start = offset
                offset += len(raw)
                wanted = (b'"type":"user"' in raw or b'"queued_command"' in raw) and b'"type":"tool_result"' not in raw
                if not wanted and held is None:
                    continue
                entry = _parse(raw)
                if not isinstance(entry, dict):
                    continue
                if held is not None and entry.get("type") in _SPOKEN_TYPES:
                    if _opened_turn(held[0], entry) and (row := _user_row(_as_typed(held[0]))) is not None:
                        out.append({**row, "at": held[1]})
                    held = None
                if not wanted:
                    continue
                if _typed_command(entry) is not None:
                    held = (entry, start, len(out))
                elif (row := _user_row(entry)) is not None:
                    out.append({**row, "at": start})
    except (ValueError, OSError):
        return [], offset
    if held is not None:
        return out[: held[2]], held[1]
    return out, offset


def _typed_command(entry: dict) -> str | None:
    """The slash command a command entry stands for, as it was typed."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return None
    text = _text_from_content((entry.get("message") or {}).get("content"))
    name = _COMMAND_NAME_RE.search(text)
    if name is None:
        return None
    args = _COMMAND_ARGS_RE.search(text)
    return f"{name.group(1)} {args.group(1).strip()}".strip() if args else name.group(1)


def _opened_turn(command: dict, following: dict) -> bool:
    return following.get("type") == "user" and bool(following.get("isMeta")) and following.get("parentUuid") == command.get("uuid")


def _as_typed(command: dict) -> dict:
    return {**command, "message": {**(command.get("message") or {}), "content": _typed_command(command)}}


def _typed_commands(entries: Iterable[dict]):
    """The entries, each command that opened a turn rewritten as the prompt it was typed as."""
    held: list[dict] = []
    for entry in entries:
        if held and entry.get("type") in _SPOKEN_TYPES:
            yield _as_typed(held[0]) if _opened_turn(held[0], entry) else held[0]
            yield from held[1:]
            held = []
        if held or _typed_command(entry) is not None:
            held.append(entry)
        else:
            yield entry
    yield from held


def _user_row(entry: dict) -> dict | None:
    etype = entry.get("type")
    source = None
    if etype == "attachment":
        att = entry.get("attachment") or {}
        if att.get("type") != "queued_command":
            return None
        text = _text_from_content(att.get("prompt")).strip()
        source = att.get("source_uuid")
    elif etype == "user" and entry.get("isMeta") and (carried := _carried_meta(entry)) is not None:
        uid = entry.get("uuid")
        return {"uuid": uid, "text": carried["text"], "ts": _parse_ts(entry.get("timestamp")), "source": None, "carried": carried} if uid else None
    elif etype != "user" or entry.get("isMeta") or entry.get("isSidechain") or entry.get("isCompactSummary") or entry.get("isVisibleInTranscriptOnly"):
        return None
    else:
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                return None
            text = "\n".join(
                b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
            ).strip()
        else:
            return None
    uid = entry.get("uuid")
    if not uid or not text or _COMMAND_META_RE.search(text) or _INTERRUPT_RE.match(text):
        return None
    return {"uuid": uid, "text": text, "ts": _parse_ts(entry.get("timestamp")), "source": source, "merged": entry.get("mergedSendUuids") or []}


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text":
                parts.append(block.get("text", ""))
            elif btype == "tool_use":
                parts.append(f"[tool: {block.get('name', '')}]")
            elif btype == "tool_result":
                parts.append("[tool result]")
        return "\n".join(p for p in parts if p)
    return ""


def _read_cwd(path: Path) -> str | None:
    for entry in _iter_lines(path):
        cwd = entry.get("cwd")
        if cwd:
            return cwd
    return None


_META_WINDOW = 256 * 1024
_WINDOW_GROWTH = 4


def _tail_offset(path: Path, window: int) -> int:
    try:
        size = path.stat().st_size
        if size <= window:
            return 0
        with path.open("rb") as fh:
            fh.seek(size - window)
            fh.readline()
            return fh.tell()
    except OSError:
        return 0


def _meta_entries(path: Path):
    size = path.stat().st_size
    with path.open("rb") as fh:
        head = fh.read(_META_WINDOW)
        cut = len(head)
        if len(head) == _META_WINDOW:
            head, _, partial = head.rpartition(b"\n")
            cut -= len(partial)
        tail = b""
        if size > cut:
            start = max(cut, size - _META_WINDOW)
            fh.seek(start)
            tail = fh.read()
            if start > cut:
                tail = tail.partition(b"\n")[2]
    for raw in head.splitlines() + tail.splitlines():
        line = raw.strip()
        entry = _parse(line) if line else None
        if entry is not None:
            yield entry


def _session_meta(path: Path) -> tuple[str | None, str | None, str | None, str | None, str | None, bool]:
    """Single pass over a transcript: (cwd, first-user preview, title, color, entrypoint,
    has_content). Title prefers the user's `custom-title`, falling back to the CLI's
    `ai-title`. Color is the CLI's `agent-color`. has_content is False when the only user
    entries are local-command invocations (e.g. running `/effort` alone), which would
    otherwise list with a `<command-...>` preview and open empty."""
    cwd = preview = title = ai_title = color = entrypoint = None
    has_content = False
    for entry in _typed_commands(_meta_entries(path)):
        etype = entry.get("type")
        if cwd is None and entry.get("cwd"):
            cwd = entry.get("cwd")
        if entrypoint is None and entry.get("entrypoint"):
            entrypoint = entry.get("entrypoint")
        if etype == "custom-title":
            title = entry.get("customTitle") or None
        elif etype == "ai-title" and entry.get("aiTitle"):
            ai_title = entry.get("aiTitle")
        elif etype == "agent-color":
            color = entry.get("agentColor") or None
        elif etype == "user" and not entry.get("isMeta") and not entry.get("isSidechain"):
            text = _text_from_content(entry.get("message", {}).get("content"))
            if not _COMMAND_META_RE.search(text):
                has_content = True
                if preview is None and text:
                    preview = _with_file_names(shown_prompt(text))[:120]
    return cwd, preview, title or ai_title, color, entrypoint, has_content


def _project_name(path: str | None) -> str | None:
    if not path:
        return None
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or None


def _write_title(project_key: str, session_id: str, title: str) -> str | None:
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return None
    safe = title.replace("\n", " ").strip()[:80]
    for etype in _NAME_TYPES:
        _pin_meta(session_id, etype, safe)
        _append_entry(file, _meta_entry(etype, safe, session_id))
    return safe


async def rename_session(project_key: str, session_id: str, title: str) -> bool:
    """Set the session's display title (the `custom-title`/`agent-name` entries the
    CLI uses), so it shows renamed in the picker and the app history."""
    safe = await asyncio.to_thread(_write_title, project_key, session_id, title)
    if safe is None:
        return False
    live = registry.get_by_session(session_id)
    if live is not None:
        await live.rename(safe)
    return True


def _append_entry(file: Path, entry: dict) -> None:
    """Append a metadata entry without moving the transcript's mtime."""
    try:
        stat = file.stat()
    except OSError:
        stat = None
    with file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    if stat is not None:
        os.utime(file, (stat.st_atime, stat.st_mtime))


def append_entries(project_key: str, session_id: str, entries: list[dict]) -> None:
    """Add rows of CConnect's own to a transcript, creating the one of a new chat."""
    file = _session_file(project_key, session_id)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n" for entry in entries)


def _last_where(project_key: str, session_id: str, wanted: Callable[[dict], bool]) -> dict | None:
    file = _session_file(project_key, session_id)
    found = None
    for entry in _meta_entries(file) if file.is_file() else ():
        if wanted(entry):
            found = entry
    return found


def last_entry(project_key: str, session_id: str, etype: str) -> dict | None:
    return _last_where(project_key, session_id, lambda entry: entry.get("type") == etype)


def last_uuid(project_key: str, session_id: str) -> str | None:
    return (_last_where(project_key, session_id, lambda entry: bool(entry.get("uuid"))) or {}).get("uuid")


def set_session_color(project_key: str, session_id: str, color: str) -> bool:
    """Set the conversation accent the CLI shows, via its `agent-color` entry (the
    same one `claude --resume` reads). Empty color clears it."""
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return False
    _pin_meta(session_id, "agent-color", color)
    _append_entry(file, _meta_entry("agent-color", color, session_id))
    return True


_META_FIELD = {"custom-title": "customTitle", "ai-title": "aiTitle", "agent-name": "agentName", "agent-color": "agentColor"}
_PINNED_FIELD = {"custom-title": "title", "agent-color": "color"}
_NAME_TYPES = ("custom-title", "agent-name")
_pinned: dict[str, dict[str, str]] = {}


def _meta_entry(etype: str, value: str, session_id: str) -> dict:
    return {"type": etype, _META_FIELD[etype]: value, "sessionId": session_id}


def _pin_meta(session_id: str, etype: str, value: str) -> None:
    if session_id:
        _pinned.setdefault(session_id, {})[etype] = value


def reassert_meta(project_key: str, session_id: str) -> None:
    pinned = _pinned.get(session_id)
    if not pinned:
        return
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return
    current = _last_meta(file, pinned)
    for etype, value in pinned.items():
        if current.get(etype, "") != value:
            _append_entry(file, _meta_entry(etype, value, session_id))


def _last_meta(file: Path, etypes: Iterable[str]) -> dict[str, str]:
    wanted = set(etypes)
    found: dict[str, str] = {}
    for entry in _meta_entries(file):
        etype = entry.get("type")
        if etype in wanted:
            found[etype] = entry.get(_META_FIELD[etype]) or ""
    return found


def custom_title(session_id: str) -> str | None:
    """The title the user gave a session, wherever its transcript lives."""
    file = newest_copy(session_id)
    return _last_meta(file, ("custom-title",)).get("custom-title") or None if file is not None else None


def with_pinned(session_id: str, meta: dict) -> dict:
    pinned = _pinned.get(session_id)
    if not pinned:
        return meta
    return {**meta, **{_PINNED_FIELD[etype]: value or None for etype, value in pinned.items() if etype in _PINNED_FIELD}}


def forget_pinned(session_id: str) -> None:
    _pinned.pop(session_id, None)



def _transcript_for_title(path: Path, max_chars: int = 2000) -> tuple[str, str | None]:
    """The end of a chat as text, and the model that answered last in it."""
    parts: list[str] = []
    model = None
    for entry in _iter_lines(path, max(_last_compact_offset(path), _tail_offset(path, 1 << 20))):
        if entry.get("type") not in _TRAVELLING_TYPES:
            continue
        message = entry.get("message", {})
        if entry.get("type") == "assistant" and message.get("model") not in (None, SYNTHETIC_MODEL):
            model = message["model"]
        text = _text_from_content(message.get("content"))
        if not text:
            continue
        parts.append(f"{entry.get('type')}: {text[:600]}")
    selected: list[str] = []
    total = 0
    for chunk in reversed(parts):
        if selected and total + len(chunk) > max_chars:
            break
        selected.append(chunk)
        total += len(chunk)
    selected.reverse()
    return "\n".join(selected)[:max_chars], model


async def auto_generate_title(project_key: str, session_id: str, account: str = "") -> str | None:
    """Get a short title from the model, then do the rename ourselves (the model only
    returns the text)."""
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return None
    transcript, model = await asyncio.to_thread(_transcript_for_title, file)
    if not transcript:
        return None
    hub.set_activity(session_id, "renaming")
    try:
        title = _clean_title(await generate_title(transcript, account, model))
        if not title:
            return None
        await rename_session(project_key, session_id, title)
        return title
    finally:
        await hub.settle_activity(session_id)


async def name_untitled(project_key: str, session_id: str, account: str = "") -> None:
    """Write an automatic `ai-title` for a new chat the CLI left untitled; a title the user set is never touched."""
    file = _session_file(project_key, session_id)
    if not file.is_file() or (await asyncio.to_thread(_session_meta, file))[2]:
        return
    transcript, model = await asyncio.to_thread(_transcript_for_title, file)
    if not transcript:
        return
    title = _clean_title(await generate_title(transcript, account, model))
    if not title:
        return
    await asyncio.to_thread(_append_entry, file, _meta_entry("ai-title", title, session_id))
    await hub.resync()


def shown_prompt(text: str) -> str:
    """A prompt as a list shows it: a `!` command is the line that was typed."""
    text = _REPLY_RE.sub("", cross_messages.shown(text))
    found = _SHELL_INPUT_RE.match(text)
    return f"!{found.group(1).strip()}" if found else text


def _with_file_names(text: str) -> str:
    """A prompt with the files attached to it named without their folders."""
    return _FILE_MENTION_RE.sub(lambda mention: mention.group(1) or "", text)


def export_filename(project_key: str, session_id: str) -> str | None:
    """The name Claude Code gives an export, made from the chat's first prompt."""
    file = _session_file(project_key, session_id)
    prompt = (_session_meta(file)[1] or "") if file.is_file() else ""
    line = prompt.strip().split("\n")[0]
    if len(line) > _EXPORT_PROMPT_CHARS:
        line = line[:_EXPORT_PROMPT_CHARS - 1]
    slug = _EXPORT_HYPHENS_RE.sub("-", _EXPORT_SPACES_RE.sub("-", _EXPORT_DROPPED_RE.sub("", line.lower()))).strip("-")
    return f"{datetime.now():%Y-%m-%d-%H%M%S}-{slug}.txt" if slug else None


def _joined_shell_output(messages: list[dict], role: str, text: str) -> bool:
    """Append the output the CLI writes as its own entry to the `!` command just before it."""
    last = messages[-1] if messages else None
    if role != "user" or not text.startswith(_SHELL_OUTPUT) or not last or last.get("role") != "user":
        return False
    previous = last.get("text") or ""
    if not previous.startswith(_SHELL_INPUT) or _SHELL_OUTPUT in previous:
        return False
    last["text"] = previous + text
    return True


def _clean_title(raw: str) -> str:
    return raw.replace("\n", " ").strip().strip("\"'").strip().rstrip(".")[:80]


def forget_records(session_id: str) -> None:
    """Drop what the database keeps of a chat that is gone for good."""
    delegate_runs.forget(session_id)
    peer_links.forget(session_id)


def delete_session(project_key: str, session_id: str) -> bool:
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return False
    if trash.enabled():
        _, preview, title, _, _, _ = _session_meta(file)
        placement = categories.placement_of(session_id) or {}
        trash.store(
            project_key,
            session_id,
            file,
            title or preview,
            _read_cwd(file),
            placement.get("category_id"),
            placement.get("position"),
        )
    else:
        file.unlink()
        extras = file.parent / session_id
        if extras.is_dir():
            shutil.rmtree(extras, ignore_errors=True)
        forget_records(session_id)
    forget_pinned(session_id)
    categories.forget_session(session_id)
    return True


async def discard_sessions(project_key: str, session_ids: list[str]) -> list[str]:
    for session_id in session_ids:
        hub.hide(session_id)
    try:
        await asyncio.gather(*(registry.end_session(session_id) for session_id in session_ids))
        return [
            session_id for session_id in session_ids
            if await asyncio.to_thread(delete_session, project_key, session_id)
        ]
    finally:
        await hub.unhide(*session_ids)


async def discard_session(project_key: str, session_id: str) -> bool:
    return bool(await discard_sessions(project_key, [session_id]))


async def discard_project(project_key: str) -> list[str] | None:
    """Delete a project directory and every chat in it, returning the ids that were removed."""
    directory = _project_dir(project_key)
    if not directory.is_dir():
        return None
    removed = await discard_sessions(project_key, [file.stem for file in directory.glob("*.jsonl")])
    await asyncio.to_thread(shutil.rmtree, directory, True)
    return removed


def _rewrite_cwd(source: Path, target: Path, cwd: str) -> None:
    """Copy a transcript to `target`, rewriting only the cwd of the entries that carry one."""
    with _open_transcript(source, "r") as src, _open_transcript(target, "w") as dst:
        for line in src:
            body = line.rstrip("\r\n")
            ending = line[len(body):]
            if not body.strip():
                dst.write(line)
                continue
            try:
                entry = json.loads(body)
            except (json.JSONDecodeError, UnicodeDecodeError):
                dst.write(line)
                continue
            if isinstance(entry, dict) and entry.get("cwd") and entry["cwd"] != cwd:
                entry["cwd"] = cwd
                dst.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + ending)
            else:
                dst.write(line)


async def move_session(project_key: str, session_id: str, target_cwd: str) -> str | None:
    """Move a session to the project that owns `target_cwd`, returning the new project key."""
    live = registry.get_by_session(session_id)
    if live is not None and live.running:
        raise RuntimeError("a turn is running in this session")
    cwd = (target_cwd or "").strip()
    moved = await asyncio.to_thread(_move_transcript, project_key, session_id, cwd)
    if moved is not None and live is not None:
        live.state.cwd = cwd
        await live.release_resident("chat moved to another project")
    return moved


def _move_transcript(project_key: str, session_id: str, target_cwd: str) -> str | None:
    if not target_cwd:
        raise ValueError("target cwd is required")
    target_key = project_key_for(target_cwd)
    if target_key == project_key:
        raise ValueError("the session is already in that project")
    source = _session_file(project_key, session_id)
    if not source.is_file():
        return None
    target_dir = _project_dir(target_key)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = _session_file(target_key, session_id)
    if target.exists():
        raise ValueError("the target project already has a session with this id")
    source_extras = source.parent / session_id
    target_extras = target_dir / session_id
    if source_extras.is_dir() and target_extras.exists():
        raise ValueError("the target project already has data for this session")
    staged = target_dir / f".{session_id}.jsonl.moving"
    try:
        _rewrite_cwd(source, staged, target_cwd)
        os.replace(staged, target)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    if source_extras.is_dir():
        os.replace(source_extras, target_extras)
    source.unlink()
    return target_key


def newest_copy(session_id: str) -> Path | None:
    """The most recently written transcript with this id across every project folder."""
    if not _SESSION_RE.match(session_id or ""):
        return None
    base = _base()
    if not base.is_dir():
        return None
    newest: tuple[float, Path] | None = None
    for directory in base.iterdir():
        file = directory / f"{session_id}.jsonl"
        try:
            modified = file.stat().st_mtime
        except OSError:
            continue
        if newest is None or modified > newest[0]:
            newest = (modified, file)
    return newest[1] if newest else None


def newest_project_key(session_id: str, project_key: str) -> str:
    file = newest_copy(session_id)
    return file.parent.name if file is not None else project_key


def find_session_cwd(session_id: str) -> str | None:
    """The cwd a transcript records, looked up wherever it lives."""
    file = newest_copy(session_id)
    return _read_cwd(file) if file is not None else None


def session_cwd(project_key: str, session_id: str) -> str | None:
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return None
    return _read_cwd(file)


def fork_session(project_key: str, session_id: str, up_to: str | None, title: str | None) -> dict | None:
    cwd = session_cwd(project_key, session_id)
    if not cwd:
        return None
    forked = fork(session_id, up_to_message_id=up_to or rewind.get_pending(session_id), title=title)
    media_chats.carry(project_key, session_id, forked.session_id)
    return {"session_id": forked.session_id, "project_key": project_key, "path": cwd}


def _parse_ask_result(content: object, qtexts: list[str]) -> dict[str, tuple[str, str]]:
    """Parse an AskUserQuestion tool_result into {question: (answer, note)}."""
    text = _flatten_result_content(content)
    marks = sorted((text.find(f'"{qt}"='), qt) for qt in qtexts if f'"{qt}"=' in text)
    out: dict[str, tuple[str, str]] = {}
    for i, (start, qt) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        seg = text[start:end]
        am = re.match(r'"(?:[^"]*)"=(?:"([^"]*)"|\(no option selected\))', seg)
        answer = (am.group(1) or "") if am else ""
        note = ""
        nm = re.search(r"\bnotes:\s*(.*)", seg, re.DOTALL)
        if nm:
            note = re.sub(r"\.\s*You can now continue.*$", "", nm.group(1), flags=re.DOTALL).strip()
            note = re.sub(r",\s*$", "", note)
        out[qt] = (answer, note)
    return out


def _ran(call_id: object, results: dict, errors: dict) -> bool:
    """A call that answered without an error; the live stream only shows what such a call emitted."""
    return isinstance(call_id, str) and call_id in results and not errors.get(call_id)


def _parse_component_result(content: object) -> dict | None:
    """The answered values of an ask_component tool_result, or None when it never got answered."""
    if content is None:
        return None
    try:
        payload = json.loads(_flatten_result_content(content))
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    values = payload.get("values")
    return {
        "dismissed": not payload.get("submitted"),
        "dismissed_by": payload.get("dismissed_by"),
        "values": values if isinstance(values, dict) and payload.get("submitted") else {},
    }


def _without_reminders(text: str) -> str:
    """Text the CLI writes into the conversation, without the reminders it adds for the model."""
    return _REMINDER_RE.sub("", text).strip()


def _compact_summary_text(entry: dict) -> str:
    """The recap text from an isCompactSummary user entry (string or text blocks)."""
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return _without_reminders(content)
    if isinstance(content, list):
        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        return _without_reminders("\n".join(p for p in parts if p))
    return ""


def _transcript(cwd: str, session_id: str) -> Path | None:
    try:
        file = _session_file(project_key_for(cwd), session_id)
    except ValueError:
        return None
    return file if file.is_file() else None


def compacted_since(cwd: str, session_id: str, offset: int) -> bool:
    """Whether a compaction boundary was written past offset."""
    file = _transcript(cwd, session_id)
    return file is not None and any(_is_boundary(entry) for entry in _entries_since(file, offset))


def local_command_since(cwd: str, session_id: str, offset: int) -> str | None:
    """Markdown body of the latest local-command output written past offset."""
    file = _transcript(cwd, session_id)
    if file is None:
        return None
    raw = None
    for e in _entries_since(file, offset):
        if e.get("type") == "system" and e.get("subtype") == "local_command":
            content = e.get("content")
            if isinstance(content, str) and "<local-command-stdout>" in content:
                raw = content
    if not raw:
        return None
    md = raw.split("<local-command-stdout>", 1)[1].split("</local-command-stdout>", 1)[0].strip()
    return md or None


def session_context(cwd: str, session_id: str, max_chars: int = 4000) -> str:
    """Recent user/assistant text from the live session, as reference context for a side
    question. Returns the tail (most recent), command-meta and sidechain entries excluded."""
    file = _transcript(cwd, session_id) if session_id else None
    if file is None:
        return ""
    window = _META_WINDOW
    while True:
        start = _tail_offset(file, window)
        parts: list[str] = []
        for entry in _iter_lines(file, start):
            if entry.get("type") not in _TRAVELLING_TYPES or entry.get("isMeta") or entry.get("isSidechain"):
                continue
            text = _text_from_content(entry.get("message", {}).get("content"))
            if text and not _COMMAND_META_RE.search(text) and not _INTERRUPT_RE.match(text):
                parts.append(f"{entry.get('type')}: {text}")
        context = "\n".join(parts)
        if start == 0 or len(context) >= max_chars:
            return context[-max_chars:]
        window *= _WINDOW_GROWTH


_BRANCH_KEYS = ("uuid", "parentUuid", "logicalParentUuid", "isSidechain", "type", "subtype", "isCompactSummary")
_CHAIN_TYPES = frozenset({"user", "assistant", "attachment", "system", "progress"})
_READ_TYPES = _CHAIN_TYPES | {"summary", "queue-operation"}


def _readable(entry: dict) -> bool:
    return entry.get("type") in _READ_TYPES or isinstance(entry.get("content"), str)


def _conversation_row(entry: dict) -> dict | None:
    if entry.get("isSidechain"):
        return None
    if entry.get("isCompactSummary"):
        role, text = "summary", _compact_summary_text(entry)
    elif entry.get("type") == "assistant":
        content = (entry.get("message") or {}).get("content")
        blocks = content if isinstance(content, list) else []
        role = "assistant"
        text = "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text").strip()
    else:
        role, text = "user", (_user_row(entry) or {}).get("text") or ""
    return {"role": role, "text": text, "ts": _parse_ts(entry.get("timestamp")), "uuid": entry.get("uuid")} if text else None


def _skeleton(entry: dict) -> dict:
    kept = {key: entry[key] for key in _BRANCH_KEYS if key in entry}
    message = entry.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        blocks = [{"type": b.get("type")} for b in content if isinstance(b, dict)] if isinstance(content, list) else None
        kept["message"] = {"id": message.get("id"), "content": blocks}
    return kept


def _segment_rows(segment: list[dict], session_id: str) -> list[dict]:
    return [skeleton["row"] for skeleton in _active_entries(segment, rewind.get_pending(session_id)) if "row" in skeleton]


def conversation(cwd: str, session_id: str) -> list[dict]:
    return conversation_in(project_key_for(cwd), session_id)


def conversation_in(project_key: str, session_id: str) -> list[dict]:
    try:
        file = _session_file(project_key, session_id)
    except ValueError:
        return []
    return _conversation_rows(file, session_id)


def latest_session(project_key: str, besides: str | None = None) -> str | None:
    directory = _project_dir(project_key)
    if not directory.is_dir():
        return None
    files = sorted(directory.glob("*.jsonl"), key=lambda path: path.stat().st_mtime, reverse=True)
    return next((file.stem for file in files if file.stem != besides), None)


def worked_files(project_key: str, session_id: str) -> list[str]:
    """The files a chat's tools were pointed at, in the order it first used them."""
    try:
        file = _session_file(project_key, session_id)
    except ValueError:
        return []
    if not file.is_file():
        return []
    seen: dict[str, None] = {}
    for entry in _iter_lines(file):
        if entry.get("type") not in _TRAVELLING_TYPES:
            continue
        content = (entry.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            fields = block.get("input") if isinstance(block, dict) and block.get("type") == "tool_use" else None
            path = (fields.get("file_path") or fields.get("notebook_path")) if isinstance(fields, dict) else None
            if isinstance(path, str) and path:
                seen.setdefault(path)
    return list(seen)


def _conversation_rows(file: Path, session_id: str) -> list[dict]:
    """Rows of the whole conversation; a stretch a compaction closed keeps only its resolved rows."""
    if not file.is_file():
        return []
    key = str(file)
    with _conversation_lock:
        offset, closed, current = _conversations.pop(key, (0, [], []))
        if offset > file.stat().st_size:
            offset, closed, current = 0, [], []
        for raw, offset in _complete_lines(file, offset):
            entry = _parse(raw.strip())
            if not isinstance(entry, dict):
                continue
            skeleton = _skeleton(entry)
            if entry.get("type") in _SPOKEN_TYPES:
                spoken = next((s for s in reversed(current) if s.get("type") in _SPOKEN_TYPES), None)
                command = spoken.pop("command", None) if spoken is not None else None
                if command is not None and _opened_turn(command, entry) and (row := _conversation_row(_as_typed(command))):
                    spoken["row"] = row
            row = _conversation_row(entry)
            if row is not None:
                skeleton["row"] = row
            elif _typed_command(entry) is not None:
                skeleton["command"] = entry
            if _is_boundary(skeleton):
                closed.extend(_segment_rows(current, session_id))
                current = []
            current.append(skeleton)
        _conversations[key] = (offset, closed, current)
        while len(_conversations) > _CONVERSATIONS_KEPT:
            _conversations.popitem(last=False)
        return closed + _segment_rows(current, session_id)


def _call_in(entry: dict, ident: str) -> dict | None:
    content = (entry.get("message") or {}).get("content")
    blocks = content if isinstance(content, list) else []
    return next((b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") == ident), None)


def _edited_path(call: dict) -> str:
    fields = call.get("input") or {}
    return fields.get("file_path") or fields.get("notebook_path") or ""


def _find_message(fh: IO[bytes], uuid: str, start: int, end: int) -> dict | None:
    """The transcript entry of one message, looked for from `end` back to `start`."""
    needle, at = uuid.encode(), end
    while (found := _last_index(fh, at, needle, _MESSAGE_BLOCK, start)) is not None:
        at = _line_start(fh, found, _LINE_BLOCK)
        fh.seek(at)
        entry = _parse(fh.readline().strip())
        if isinstance(entry, dict) and (entry.get("uuid") == uuid or _call_in(entry, uuid)):
            return entry
    return None


def _quoted_row(entry: dict, ident: str) -> dict | None:
    if call := _call_in(entry, ident):
        return {"role": "assistant", "text": _edited_path(call), "ts": _parse_ts(entry.get("timestamp"))}
    return _conversation_row(_as_typed(entry) if _typed_command(entry) is not None else entry)


def quoted_change(project_key: str, session_id: str, ident: str) -> str | None:
    with _session_file(project_key, session_id).open("rb") as fh:
        entry = _find_message(fh, ident, 0, fh.seek(0, 2))
    call = _call_in(entry, ident) if entry else None
    if not call or call.get("name") not in _FILE_EDIT_TOOLS:
        return None
    path = _edited_path(call)
    return diffs.written(path, _build_file_diff(call["name"], call.get("input") or {}, path))


def _excerpt_in(file: Path, uuid: str) -> dict | None:
    """What a reply quotes; found once, or once missing, only what the file gains is read again."""
    key = (str(file), uuid)
    with _quoted_lock:
        excerpt, read = _quoted.pop(key, (None, 0))
        if excerpt is None:
            with file.open("rb") as fh:
                size = fh.seek(0, 2)
                entry = _find_message(fh, uuid, read if read <= size else 0, size)
                read = _line_start(fh, size, _LINE_BLOCK)
            row = _quoted_row(entry, uuid) if entry else None
            if row:
                text = _REPLY_RE.sub("", row["text"]) if row["role"] == "user" else row["text"]
                excerpt = {"role": row["role"], "text": text[:REPLY_EXCERPT], "ts": row["ts"]}
        _quoted[key] = (excerpt, read)
        while len(_quoted) > _QUOTED_KEPT:
            _quoted.popitem(last=False)
        return excerpt


def _replies_in(file: Path, text: str) -> dict:
    first, *joined = [_excerpt_in(file, target) for target in _REPLY_RE.findall(text)] or [None]
    return {"reply": first, **({"joined_replies": joined} if joined else {})}


def reply_excerpts(cwd: str, session_id: str, text: str) -> dict:
    file = _transcript(cwd, session_id) if _REPLY_RE.search(text) else None
    return _replies_in(file, text) if file else {}


def _with_replies(items: list[dict], file: Path) -> list[dict]:
    for item in items:
        if item.get("type") == "text" and item.get("role") == "user" and _REPLY_RE.search(item.get("text") or ""):
            item.update(_replies_in(file, item["text"]))
    return items


_TASK_CREATED_RE = re.compile(r"Task #(\d+) created", re.IGNORECASE)


def _tasks_from_transcript(project_key: str, session_id: str) -> list[dict] | None:
    """Task state replayed from the recorded tool calls. A call answered "not found"
    is proof the task is gone, which the on-disk store cannot express."""
    try:
        path = _session_file(project_key, session_id)
    except ValueError:
        return None
    if not path.is_file():
        return None
    key = str(path)
    with _task_lock:
        try:
            scan = _task_scans.get(key)
            if scan is None or scan[0] > path.stat().st_size:
                scan = (0, {}, {}, False)
            offset, calls, tasks, seen = scan
            for raw, end in _complete_lines(path, offset):
                offset = end
                if any(tool in raw for tool in _TASK_TOOLS) or any(call.encode() in raw for call in calls):
                    seen = _replay_tasks(_parse(raw), calls, tasks) or seen
        except OSError:
            return None
        _task_scans[key] = (offset, calls, tasks, seen)
        return [dict(task) for task in tasks.values()] if seen else None


def _replay_tasks(entry: Any, calls: dict[str, tuple[str, dict]], tasks: dict[str, dict]) -> bool:
    if not isinstance(entry, dict) or entry.get("type") not in _TRAVELLING_TYPES:
        return False
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return False
    seen = False
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use" and block.get("name") in ("TaskCreate", "TaskUpdate"):
            if isinstance(block.get("id"), str):
                calls[block["id"]] = (block["name"], block.get("input") or {})
            seen = True
            continue
        if block.get("type") != "tool_result":
            continue
        call = calls.pop(block.get("tool_use_id"), None)
        if call is None:
            continue
        name, params = call
        output = _text_from_content(block.get("content")).lower()
        if "tool_use_error" in output or "inputvalidationerror" in output:
            continue
        if name == "TaskCreate":
            match = _TASK_CREATED_RE.search(output)
            if match:
                tasks[match.group(1)] = {
                    "id": match.group(1),
                    "content": str(params.get("subject") or ""),
                    "status": "pending",
                }
            continue
        key = str(params.get("taskId") or "")
        status = params.get("status")
        if "not found" in output or status == "deleted":
            tasks.pop(key, None)
        elif status and key in tasks:
            tasks[key]["status"] = status
    return seen


def chat_tasks(project_key: str, session_id: str) -> list[dict]:
    """Every task a chat's list holds, the finished ones too."""
    replayed = _tasks_from_transcript(project_key, session_id) if _SESSION_RE.match(session_id or "") else None
    return replayed if replayed is not None else session_tasks(session_id)


def session_tasks(session_id: str, project_key: str = "") -> list[dict]:
    """Current task state for a resumed chat, which the SDK doesn't re-stream. Rebuilt
    from the transcript, falling back to ~/.claude/tasks/<id>/<n>.json."""
    if not _SESSION_RE.match(session_id or ""):
        return []
    if project_key:
        replayed = _tasks_from_transcript(project_key, session_id)
        if replayed is not None:
            return [] if all(t["status"] == "completed" for t in replayed) else replayed
    directory = _base().parent / "tasks" / session_id
    if not directory.is_dir():
        return []
    files = sorted(directory.glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0)
    tasks: list[dict] = []
    for file in files:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("id"):
            tasks.append({
                "id": str(data["id"]),
                "content": data.get("subject", ""),
                "status": data.get("status", "pending"),
            })
    if tasks and all(t["status"] == "completed" for t in tasks):
        return []
    return tasks


def _entry_context_tokens(entry: dict) -> int | None:
    """Context size recorded on a transcript entry's usage (input + cache reads)."""
    msg = entry.get("message")
    usage = msg.get("usage") if isinstance(msg, dict) else None
    if not isinstance(usage, dict):
        return None
    return prompt_cache.input_tokens(usage) or None


def _post_compact_context(entries: list[dict], boundary_idx: int) -> int | None:
    """First real turn's context size after a compaction boundary. The summary's own usage
    reflects the pre-compaction read, so it's skipped."""
    for e in entries[boundary_idx + 1:]:
        if e.get("isCompactSummary"):
            continue
        total = _entry_context_tokens(e)
        if total:
            return total
    return None


def latest_compact(cwd: str, session_id: str) -> dict | None:
    """The most recent compaction's metadata + summary from the transcript. Live compaction
    omits the token counts and summary, so the client finalizes the block after the turn to
    match the resumed view. ``postTokens`` was dropped from the CLI's compactMetadata, so the
    post-compaction size is recovered from the first real turn's usage after the boundary."""
    file = _transcript(cwd, session_id)
    if file is None:
        return None
    boundary: dict | None = None
    meta: dict = {}
    summary = ""
    post: int | None = None
    post_locked = False
    for entry in _iter_lines(file, _last_compact_offset(file)):
        if _is_boundary(entry):
            boundary = entry
            meta = entry.get("compactMetadata") or {}
            summary = ""
            post = None
            post_locked = False
            continue
        if entry.get("isCompactSummary"):
            summary = _compact_summary_text(entry)
            continue
        if not post_locked:
            total = _entry_context_tokens(entry)
            if total:
                post = total
                post_locked = True
    if not meta and not summary:
        return None
    return {
        "earlier": _earlier_of(boundary),
        "trigger": meta.get("trigger"),
        "pre_tokens": meta.get("preTokens"),
        "post_tokens": meta.get("postTokens") or post,
        "summary": summary,
    }


def _is_compact_marker(entry: dict) -> bool:
    """A compaction boundary or its summary — a marker on the thread, not a branch of it."""
    return _is_boundary(entry) or bool(entry.get("isCompactSummary"))


def _reply_id(entry: dict) -> str | None:
    message = entry.get("message")
    return message.get("id") if entry.get("type") == "assistant" and isinstance(message, dict) else None


def _host_content(entry: dict) -> Any:
    if entry.get("type") == "attachment":
        attachment = entry.get("attachment") or {}
        return attachment.get("prompt") if attachment.get("type") == "queued_command" else None
    message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    return entry.get("hostContent") if entry.get("isVirtual") and entry.get("hostContent") else message.get("content")


def _image_refs(entry: dict, content: Any) -> list[dict] | None:
    refs = [
        {"uuid": entry.get("uuid"), "index": index}
        for index, block in enumerate(content if isinstance(content, list) else [])
        if isinstance(block, dict) and block.get("type") == "image"
    ]
    return refs or None


def _carries_only_tool_results(entry: dict) -> bool:
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return (
        isinstance(content, list)
        and bool(content)
        and all(isinstance(block, dict) and block.get("type") == "tool_result" for block in content)
    )


def _active_entries(entries: list[dict], anchor: str | None) -> list[dict]:
    """Only the transcript's active branch: rewound turns append as siblings, so walk
    parentUuid (logicalParentUuid across compacts) back from the last entry, like the
    CLI does. A pending (not yet branched) rewind truncates at its anchor instead."""
    if anchor is not None:
        idx = next((i for i, e in enumerate(entries) if e.get("uuid") == anchor), None)
        if idx is not None:
            entries = entries[: idx + 1]

    by_uuid: dict[str, dict] = {}
    child_count: dict[str, int] = {}
    leaf = None
    for e in entries:
        u = e.get("uuid")
        if not u or e.get("isSidechain") or e.get("type") not in _CHAIN_TYPES:
            continue
        by_uuid[u] = e
        if _is_compact_marker(e):
            continue
        parent = e.get("parentUuid") or e.get("logicalParentUuid")
        if parent:
            child_count[parent] = child_count.get(parent, 0) + 1
        leaf = e
    if leaf is None or all(c < 2 for c in child_count.values()):
        return entries
    active: set[str] = set()
    cur = leaf
    while cur is not None:
        u = cur.get("uuid")
        if u in active:
            break
        active.add(u)
        parent = cur.get("parentUuid") or cur.get("logicalParentUuid")
        cur = by_uuid.get(parent) if parent else None
    replies = {_reply_id(e) for e in by_uuid.values() if e.get("uuid") in active} - {None}
    active |= {u for u, e in by_uuid.items() if _reply_id(e) in replies}
    for u, e in by_uuid.items():
        if (e.get("isVirtual") or _carries_only_tool_results(e)) and (e.get("parentUuid") or e.get("logicalParentUuid")) in active:
            active.add(u)
    return [
        e for e in entries
        if not e.get("uuid")
        or e.get("type") not in _CHAIN_TYPES
        or e.get("isSidechain")
        or _is_compact_marker(e)
        or e.get("uuid") in active
    ]


def prompts_after(project_key: str, session_id: str, anchor: str) -> list[str]:
    """The user entries of the active branch past an entry, newest first, without tool results."""
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return []
    entries = _active_entries([entry for entry in _iter_lines(file, _last_compact_offset(file)) if _readable(entry)], None)
    at = next((index for index, entry in enumerate(entries) if entry.get("uuid") == anchor), len(entries))
    return [
        entry["uuid"]
        for entry in reversed(entries[at + 1:])
        if entry.get("type") == "user" and entry.get("uuid") and not entry.get("isSidechain") and not _carries_only_tool_results(entry)
    ]


def list_checkpoints(project_key: str, session_id: str, until: str | None = None) -> dict:
    """Rewind points: each real user prompt on the active branch. `id` rewinds files;
    `rewind_id` is the previous assistant TEXT entry (--resume-session-at accepts only
    those), which is why the first prompt is omitted."""
    file = _session_file(project_key, session_id)
    if not file.is_file():
        return {"points": [], "earlier": None}
    span = _closed_span(file, until) if until else (_last_compact_offset(file), None)
    anchor = rewind.get_pending(session_id)
    while span is not None:
        entries = list(_typed_commands(_active_entries([entry for entry in _iter_lines(file, *span) if _readable(entry)], anchor)))
        points = _points_of(entries)
        earlier = _earlier_of(next((entry for entry in entries if _is_boundary(entry)), None))
        if points or earlier is None or not until:
            return {"points": points, "earlier": earlier}
        span = _closed_span(file, earlier)
    return {"points": [], "earlier": None}


def _points_of(entries: list[dict]) -> list[dict]:
    points: list[dict] = []
    last_anchor: str | None = None
    untracked = 0
    for entry in entries:
        etype = entry.get("type")
        if entry.get("isMeta") or entry.get("isSidechain") or entry.get("isCompactSummary"):
            continue
        uuid = entry.get("uuid")
        content = entry.get("message", {}).get("content")
        if etype == "assistant" and uuid and isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip() for b in content):
                last_anchor = uuid
            if any(isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in _SHELL_TOOLS for b in content):
                untracked = len(points)
            continue
        if etype != "user" or not uuid:
            continue
        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                continue
            text = "\n".join(
                b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
            ).strip()
        else:
            continue
        unselectable = _UNSELECTABLE_RE.search(text) and not text.startswith(_SHELL_INPUT)
        if not text or _COMMAND_META_RE.search(text) or unselectable or _INTERRUPT_RE.match(text):
            continue
        if entry.get("promptSource") == _SYSTEM_PROMPT or last_anchor is None:
            continue
        points.append({
            "id": uuid,
            "rewind_id": last_anchor,
            "text": text,
            "ts": entry.get("timestamp"),
        })
        if text.startswith(_SHELL_INPUT):
            untracked = len(points)
    return [{**point, "untracked": index < untracked} for index, point in enumerate(points)]


def _parse_ts(value) -> int | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return int(datetime.fromisoformat(value).timestamp() * 1000)
    except Exception:
        return None


_PARALLEL_TOOLS = frozenset({"Agent", "Task", "Read", "Glob", "Grep", "LS", "ToolSearch", "WebFetch", "WebSearch"})


def _tool_durations(entries: list[dict]) -> dict[str, int]:
    """How long each tool call ran, by the transcript's timestamps, without its wait behind another."""
    asked: dict[str, tuple[int, bool]] = {}
    behind: dict[str, list[str]] = {}
    ended: dict[str, int] = {}
    elapsed: dict[str, int] = {}
    for entry in entries:
        if entry.get("type") not in _TRAVELLING_TYPES:
            continue
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        stamp = _parse_ts(entry.get("timestamp"))
        if stamp is None:
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                bid = block.get("id")
                if isinstance(bid, str):
                    parallel = block.get("name") in _PARALLEL_TOOLS
                    behind[bid] = [other for other, (_, together) in asked.items() if not (parallel and together)]
                    asked[bid] = (stamp, parallel)
            elif block.get("type") == "tool_result":
                tuid = block.get("tool_use_id")
                request = asked.pop(tuid, None) if isinstance(tuid, str) else None
                if request is None:
                    continue
                ended[tuid] = stamp
                began = max(request[0], *(ended[other] for other in behind.pop(tuid) if other in ended), 0)
                took = tool_calls.took(tuid)
                if took is not None or stamp >= began:
                    elapsed[tuid] = stamp - began if took is None else took
    return elapsed


class _StampedList(list):
    cur_ts: int | None = None
    cur_parent: str | None = None

    def append(self, item):
        if isinstance(item, dict):
            if self.cur_ts is not None:
                item.setdefault("ts", self.cur_ts)
            if self.cur_parent is not None and visibility.is_call(item):
                item.setdefault("parent", self.cur_parent)
        super().append(item)

    def extend(self, items):
        for item in items:
            self.append(item)


def _thinking_item(block: dict, entry: dict, vis: dict) -> dict | None:
    took = entry.get("thinkingDurationMs")
    if vis["thinking"] == "label":
        item: dict = {"type": "thinking", "label": True}
    else:
        text = (block.get("thinking") or block.get("text", "")).strip()
        if not text and not isinstance(took, int):
            return None
        item = {"type": "thinking", "text": text}
    tokens = reported_tokens((entry.get("message") or {}).get("usage")) if vis.get("tokens") else None
    if tokens:
        item["tokens"] = tokens
    if isinstance(took, int):
        item["ms"] = took
    return item


def _thinking_joined(rows: list[dict], goes_on: bool, item: dict) -> bool:
    """Put a thinking that goes on with the one before it in its row; False when there is none."""
    if not goes_on or not rows or rows[-1].get("type") != "thinking":
        return False
    last = rows[-1]
    if "text" in item:
        last["text"] = "\n\n".join(filter(None, (last["text"], item["text"])))
    if "ms" in item:
        last["ms"] = last.get("ms", 0) + item["ms"]
    return True


def _agent_result(tur: dict, vis: dict) -> dict:
    """The live `agent_result` shape, rebuilt from the transcript's own field names."""
    return {
        "status": tur.get("status"),
        "duration_ms": tur.get("totalDurationMs") if vis.get("timings") else None,
        "tokens": tur.get("totalTokens") if vis.get("tokens") else None,
        "tool_uses": tur.get("totalToolUseCount"),
    }


def _subagent_file(session_dir: Path, agent_id: str) -> Path | None:
    """A subagent transcript sits in `subagents/`, or nested under `workflows/<run>/`."""
    base = session_dir / "subagents"
    name = f"agent-{agent_id}.jsonl"
    flat = base / name
    return flat if flat.is_file() else next(base.rglob(name), None)


def _subagent_blocks(sub_file: Path, parent_id: str | None, vis: dict, calls: list[str]) -> list[dict]:
    located = [line for line in _located_lines(sub_file) if line[2].get("type") in _SUBAGENT_TYPES]
    lines = [line for line in located if line[2].get("type") in _TRAVELLING_TYPES]
    calls.extend(tool_calls.remember_entries(str(sub_file), lines))
    entries = [entry for _, _, entry in lines]
    folder = _read_cwd(sub_file)
    sub_ms = _tool_durations(entries)
    sub_results: dict[str, object] = {}
    sub_errors: dict[str, dict] = {}
    for entry in entries:
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tuid = block.get("tool_use_id")
                    if isinstance(tuid, str):
                        sub_results[tuid] = block.get("content")
                        sub_errors[tuid] = _errored(block)
    out: list[dict] = []
    thoughts = Thoughts()
    for _, _, entry in located:
        if entry.get("type") == "attachment":
            hook = hook_events.shown(hook_events.from_attachment(entry.get("attachment") or {}), vis["hooks"])
            if hook:
                out.append({**hook, "parent": parent_id})
            continue
        message = entry.get("message", {})
        if message.get("role") != "assistant":
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            goes_on = thoughts.goes_on(message.get("id"), block.get("type"))
            if block.get("type") == "text":
                text = (block.get("text") or "").strip()
                if text:
                    out.append({"type": "text", "role": "assistant", "text": text, "parent": parent_id})
                continue
            if block.get("type") == "thinking":
                item = _thinking_item(block, entry, vis) if vis["thinking"] != "off" else None
                if item and not _thinking_joined(out, goes_on, item):
                    out.append({**item, "parent": parent_id})
                continue
            if block.get("type") != "tool_use":
                continue
            name = (block.get("name") or "").strip()
            inp = block.get("input")
            bid = block.get("id")
            if name == "Agent" or name == "TodoWrite" or name.startswith("Task"):
                continue
            if name in _FILE_EDIT_TOOLS and isinstance(inp, dict):
                path = inp.get("file_path") or inp.get("notebook_path")
                if isinstance(path, str) and path:
                    if vis["file_change"] == "off":
                        _working(out, vis)
                        continue
                    extra = {**_notebook_cell(name, inp), **sub_errors.get(bid or "", {})}
                    if vis["file_change"] == "label":
                        out.append({"type": "file_change", "name": name, "path": path, "id": bid, "label": True, "parent": parent_id, **extra})
                        continue
                    out.append({"type": "file_change", "name": name, "path": path, "diff_lines": _build_file_diff(name, inp, path), "id": bid, "parent": parent_id, **extra})
                    continue
            shown = tool_views.mode(name, vis["tool_use"])
            if shown == "off":
                _working(out, vis)
                continue
            ev = {
                "type": "tool_use", **_tool_naming(name), "text": shown_input(name, bid, inp), "id": bid, "parent": parent_id,
                **tool_views.of_call(name, inp, folder), **sub_errors.get(bid or "", {}), **sent_view(name, bid, inp),
            }
            took = sub_ms.get(bid or "") if vis.get("timings") else None
            if took is not None:
                ev["ms"] = took
            if shown == "full":
                result = _shown_result(sub_results.get(bid or ""), sub_errors.get(bid or "", {}), name).strip()
                if result:
                    ev["result"] = result
                    ev.update(database_tools.result_view(name, result, inp))
            out.append(ev)
    return out


_NOTIFICATION_BLOCK_RE = re.compile(r"<task-notification>(.*?)</task-notification>", re.DOTALL)
_CLI_EVENT_RE = re.compile(r"\s*<event\s[^>]*\bkind=")
_EVENT_OPEN = "<event "
_EVENT_CLOSE = "</event>"
_EVENT_HEAD_LIMIT = 500
_SCRIPT_RESULT = "repl-eval"
_SCRIPT_PENDING = "repl-status"
_SCRIPT_RUNNING_RE = re.compile(r"#(\d{1,9}) running(?: for [^;(]*)?(\(detached)?")
_SCRIPT_ERROR_RE = re.compile(r"^<error>([^\n<]*)", re.MULTILINE)
_SCRIPT_CUT_SHORT = frozenset({"failed", "lost"})
_NUMBER_RE = re.compile(r"[0-9]{1,15}")
_DISPATCHED_RE = re.compile(r"\(dispatched #(\d{1,9})\)")
SCRIPT_CALL = "call"
SCRIPT_ANSWER = "answer"
SCRIPT_STATUS = "status"
SCRIPT_SETTLED = "settled"
SCRIPT_DELIVERED = "delivered"
SCRIPT_STOPPED = "stopped"
SCRIPT_RAN = "ran"
SCRIPT_RAISED = "raised"
SCRIPT_ERROR = "error"
_AGENT_MESSAGE_RE = re.compile(r"<agent-message\b([^>]*)>(.*?)</agent-message>", re.DOTALL)
_PLUGIN_MESSAGE_RE = re.compile(
    r"The (.+?) plugin sent a message(?: while you were working)?:\n(.*?)\n\nThis is how Claude Code surfaces "
    r"(?:a prompt a plugin submits|prompts a plugin submits) .*\Z",
    re.DOTALL,
)
_INCOMING_LEAD = "Another Claude session sent a message:"
_PEER_ORIGIN = "peer"
_SCHEDULED_TURN = "scheduled"
_WRITTEN_TWICE = frozenset({"agent_report", "session_message"})
_REPORT_LEAD_RE = re.compile(r"^.*?The report follows:[ \t]*\n", re.DOTALL)


def _peer_message(entry: dict) -> dict | None:
    origin = entry.get("origin")
    if not isinstance(origin, dict) or origin.get("kind") != _PEER_ORIGIN:
        return None
    return cross_messages.received(origin.get("name"), origin.get("body"), origin.get("msg_id"), origin.get("from"))


def _scheduled_message(entry: dict) -> dict | None:
    if entry.get("turnOrigin") != _SCHEDULED_TURN:
        return None
    text = _text_from_content((entry.get("message") or {}).get("content")).strip()
    return {"type": "scheduled_message", "text": text} if text else None


def _relayed_notification(entry: dict) -> dict | None:
    match = _NOTIFICATION_BLOCK_RE.search(_text_from_content((entry.get("message") or {}).get("content")))
    return _notification_item(match.group(0)) if match else None


def _carried_meta(entry: dict) -> dict | None:
    return _peer_message(entry) or _scheduled_message(entry) or _relayed_notification(entry)


def _plugin_message_item(text: str) -> dict | None:
    """A prompt a plugin submitted, without the frame the CLI puts around it for the model."""
    match = _PLUGIN_MESSAGE_RE.match(text.strip())
    if not match:
        return None
    return {"type": "plugin_message", "name": match.group(1), "text": match.group(2).strip()}


def _agent_report(match: re.Match) -> dict:
    """The final report a subagent hands back, without the harness frame around it."""
    attributes = dict(cross_messages.ATTRIBUTE.findall(match.group(1)))
    body = _REPORT_LEAD_RE.sub("", match.group(2).strip("\n"), count=1)
    return {
        "type": "agent_report",
        "name": attributes.get("from-name") or "",
        "text": dedent(body).strip(),
    }


def _agent_reports(text: str) -> list[dict]:
    return [_agent_report(match) for match in _AGENT_MESSAGE_RE.finditer(text or "")]


def _without_reports(text: str) -> str:
    return _AGENT_MESSAGE_RE.sub("", text or "").replace(_INCOMING_LEAD, "").strip()


def _agent_report_item(text: str) -> dict | None:
    reports = _agent_reports(text)
    return reports[0] if reports and not _without_reports(text) else None


def _tag(text: str, name: str) -> str | None:
    found = re.search(rf"<{name}>(.*?)</{name}>", text, re.DOTALL)
    return found.group(1).strip() if found else None


def _as_int(value: str | None) -> int | None:
    return int(value) if value and _NUMBER_RE.fullmatch(value) else None


def _notified_results(text: str) -> dict[str, dict]:
    """What a finished agent reports about itself, keyed by the call that launched it."""
    results = {}
    for match in _NOTIFICATION_BLOCK_RE.finditer(text or ""):
        body = match.group(1)
        tool_use_id = _tag(body, "tool-use-id")
        if not tool_use_id:
            continue
        usage = _tag(body, "usage") or ""
        results[tool_use_id] = {
            "status": _tag(body, "status"),
            "totalDurationMs": _as_int(_tag(usage, "duration_ms")),
            "totalTokens": _as_int(_tag(usage, "subagent_tokens")),
            "totalToolUseCount": _as_int(_tag(usage, "tool_uses")),
        }
    return results


TASK_COMPLETED = "completed"
TASK_FAILED = "failed"
TASK_STOPPED = "stopped"
AGENT_LAUNCHED = "async_launched"


def task_notification(tool_use_id: str, status: str, summary: str, result: str, duration_ms: int) -> str:
    lines = [
        f"<tool-use-id>{tool_use_id}</tool-use-id>",
        f"<status>{status}</status>",
        f"<summary>{summary}</summary>",
        *([f"<result>{result}</result>"] if result else []),
        f"<usage><duration_ms>{duration_ms}</duration_ms></usage>",
    ]
    return "\n".join(["<task-notification>", *lines, "</task-notification>"])


def _split_notifications(text: str) -> tuple[str, list[dict]]:
    """Notifications, plugin prompts and cross-session messages the CLI carries inside user text."""
    plugin = _plugin_message_item(text)
    if plugin is not None:
        return "", [plugin]
    items = []
    for match in _NOTIFICATION_BLOCK_RE.finditer(text):
        body = match.group(1)
        items.append({"type": "notification", "text": _tag(body, "summary") or "", "result": _tag(body, "status")})
    if items:
        text = _without_reminders(_NOTIFICATION_BLOCK_RE.sub("", text))
    session_items = [cross_messages.event(frame) for frame in cross_messages.FRAME.finditer(text)]
    if session_items:
        text = cross_messages.FRAME.sub("", text).strip()
    reports = _agent_reports(text)
    if reports:
        text = _without_reports(text)
    return text, items + session_items + reports


def _notification_item(text: str) -> dict | None:
    if not text.startswith("<task-notification>"):
        return None
    return {"type": "notification", "text": _tag(text, "summary") or "", "result": _tag(text, "status")}


def _working(messages, vis) -> None:
    """One ``working`` marker per run of hidden blocks, matching the live turn."""
    if not vis.get("simple"):
        return
    if messages and messages[-1].get("type") == "working":
        return
    messages.append({"type": "working"})


def _closes_working(item: dict) -> bool:
    kind = item.get("type")
    if item.get("parent"):
        return False
    return kind in _WORKING_CLOSERS or (kind == "tool_use" and visibility.whole(item))


def _working_blocks(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    open_id: str | None = None
    for item in messages:
        kind = item.get("type")
        if kind == "working" or kind == "file_change":
            if open_id is None:
                open_id = f"{visibility.WORKING_PREFIX}{len(out)}"
                out.append({"type": "working", "id": open_id, **({"ts": item["ts"]} if "ts" in item else {})})
            if kind == "file_change":
                out.append({**item, "parent": open_id})
            continue
        if _closes_working(item):
            open_id = None
        out.append(item)
    return out


def user_prompts(messages: list[dict], limit: int = 100) -> list[str]:
    """The composer's history, taken from the transcript already normalized for this request."""
    prompts: list[str] = []
    for message in messages:
        if message.get("role") != "user" or message.get("type") != "text":
            continue
        text = (message.get("text") or "").strip()
        if not text or (prompts and prompts[-1] == text):
            continue
        prompts.append(text)
    return prompts[-limit:]


@dataclass
class TurnStart:
    """Where a turn starts in its transcript, and how many rows each visibility shows before it."""

    project_key: str
    session_id: str
    size: int
    anchor: str | None
    rows: dict[str, int] = field(default_factory=dict)


def turn_start(project_key: str, session_id: str, shown: int | None = None) -> TurnStart | None:
    """Where a turn starts: the end of its transcript, or the first message past what the chat had `shown`."""
    size = session_size(project_key, session_id)
    if shown is not None and shown < size:
        rows, end = user_messages_since(project_key, session_id, shown)
        size = rows[0]["at"] if rows else end
    return turn_at(project_key, session_id, size) if size else None


def turn_at(project_key: str, session_id: str, size: int) -> TurnStart:
    return TurnStart(project_key, session_id, size, rewind.get_pending(session_id))


def main_rows(messages: list[dict]) -> int:
    return sum(1 for message in messages if not message.get("parent"))


def rows_before(turn: TurnStart, prefs: dict | None) -> int:
    key = json.dumps(visibility.resolve(prefs), sort_keys=True)
    if key not in turn.rows:
        file = _session_file(turn.project_key, turn.session_id)
        span = (_last_compact_offset(file), turn.size)
        items = _normalize(file, turn.project_key, turn.session_id, prefs, span, turn.anchor)[0] if span[0] < turn.size else []
        turn.rows[key] = main_rows(items)
    return turn.rows[key]


def committed_index(messages: list[dict], prefs: dict | None, turn: TurnStart | None, split: bool = False) -> int:
    """How many of the rows a client reads came before the running turn."""
    start = main_index(messages, rows_before(turn, prefs)) if turn and messages else 0
    if not split:
        return start
    stops = [index for index in range(start, len(messages)) if _interrupt_mark(messages[index])]
    return stops[-1] + 1 if stops else start


def main_index(messages: list[dict], main: int) -> int:
    seen = 0
    for index, message in enumerate(messages):
        if message.get("parent"):
            continue
        if seen == main:
            return index
        seen += 1
    return len(messages)


def _interrupt_mark(message: dict) -> bool:
    return message.get("type") == "interrupted" and not message.get("parent")


def _extras_stamp(session_dir: Path) -> tuple[int, int]:
    """The newest time and the count of the subagent transcripts and workflow runs a chat shows."""
    newest, count = 0, 0
    for folder, suffix in _SHOWN_EXTRAS:
        for root, _folders, names in os.walk(session_dir / folder):
            for name in names:
                if not name.endswith(suffix):
                    continue
                try:
                    newest = max(newest, os.stat(os.path.join(root, name)).st_mtime_ns)
                except OSError:
                    continue
                count += 1
    return newest, count


def _normalized_stamp(file: Path, session_id: str, known: tuple[int, int] | None = None) -> tuple:
    """Everything a normalized transcript is built from: the transcript, its subagents, its delegations, a pending rewind and the names it shows."""
    stat = None if known else file.stat()
    return (
        known or (stat.st_mtime_ns, stat.st_size),
        _extras_stamp(file.parent / session_id),
        delegate_runs.stamp(session_id),
        rewind.get_pending(session_id),
        tuple(sorted(claude_assets.mcp_tool_labels().items())),
        delegates.names(),
    )


def _quoted_reply(attachment: dict) -> str | None:
    """The quick reply a CLI note quotes as a JSON string for the row it answers."""
    for line in attachment.get("content") or ():
        start = line.find(': "') if isinstance(line, str) else -1
        if start < 0:
            continue
        try:
            reply, _ = json.JSONDecoder().raw_decode(line, start + 2)
        except ValueError:
            continue
        if isinstance(reply, str) and reply.strip():
            return reply
    return None


def get_session_messages(
    project_key: str,
    session_id: str,
    prefs: dict | None = None,
    trashed: bool = False,
    stamp: tuple[int, int] | None = None,
) -> list[dict]:
    return session_segment(project_key, session_id, prefs, trashed, stamp=stamp)[0]


def session_segment(
    project_key: str,
    session_id: str,
    prefs: dict | None = None,
    trashed: bool = False,
    until: str | None = None,
    stamp: tuple[int, int] | None = None,
) -> tuple[list[dict], str | None]:
    """The rows since the last compaction, or before `until`, as far as the transcript went at `stamp`."""
    file = _session_file(project_key, session_id, trashed)
    if not file.is_file():
        return [], None
    closed = _closed_span(file, until) if until else None
    if until and closed is None:
        return [], None
    key = (str(file), until, json.dumps(visibility.resolve(prefs), sort_keys=True))
    source = _normalized_stamp(file, session_id, closed or stamp)
    with _normalized_lock:
        known = _normalized.get(key)
        if known is not None and known[0] == source and tool_calls.knows(known[2]):
            _normalized.move_to_end(key)
            return known[1], known[3]
        building = _normalizing.get(key)
        if building is None or building[0] != source:
            building = None
            mine: Future = Future()
            _normalizing[key] = (source, mine)
    if building is not None:
        return building[1].result()
    try:
        start, end = 0 if closed else _last_compact_offset(file), source[0][1]
        span = closed or (start, end if end > start else None)
        items, calls, earlier = _normalize(file, project_key, session_id, prefs, span, rewind.get_pending(session_id))
        _with_replies(items, file)
    except BaseException as error:
        _done_normalizing(key, mine)
        mine.set_exception(error)
        raise
    with _normalized_lock:
        _normalized[key] = (source, items, calls, earlier)
        _normalized.move_to_end(key)
        while len(_normalized) > _NORMALIZED_KEPT:
            _normalized.popitem(last=False)
    _done_normalizing(key, mine)
    mine.set_result((items, earlier))
    return items, earlier


def _done_normalizing(key: tuple, mine: Future) -> None:
    with _normalized_lock:
        if key in _normalizing and _normalizing[key][1] is mine:
            del _normalizing[key]


def release_caches() -> None:
    with _normalized_lock:
        _normalized.clear()
    with _conversation_lock:
        _conversations.clear()


def _normalize(
    file: Path,
    project_key: str,
    session_id: str,
    prefs: dict | None,
    span: tuple[int, int | None],
    anchor: str | None,
) -> tuple[list[dict], list[str], str | None]:
    lines = [line for line in _located_lines(file, *span) if _readable(line[2])]
    entries = _active_entries([entry for _, _, entry in lines], anchor)
    active = {id(entry) for entry in entries}
    calls = tool_calls.remember_entries(str(file), (line for line in lines if id(line[2]) in active))
    entries = list(_typed_commands(entries))
    queued_user_texts: set[str] = set()
    sent: set[str] = set()

    def _register_user_text(t: str) -> None:
        t = (t or "").strip()
        if t:
            queued_user_texts.update((t, *filter(None, map(str.strip, t.split("\n")))))

    quick_replies: dict[str, str] = {}
    sources: dict[str, str] = {}
    for entry in entries:
        if entry.get("type") == "attachment":
            att = entry.get("attachment") or {}
            if att.get("type") == "queued_command":
                _register_user_text(_text_from_content(att.get("prompt")))
                if att.get("source_uuid") and entry.get("uuid"):
                    sources[entry["uuid"]] = att["source_uuid"]
            elif att.get("answersRow") and (reply := _quoted_reply(att)):
                quick_replies[att["answersRow"]] = reply
            continue
        if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
            continue
        sent.update(filter(None, (entry.get("uuid"), *(entry.get("mergedSendUuids") or ()))))
        c = entry.get("message", {}).get("content")
        if isinstance(c, str):
            cmd = _COMMAND_NAME_RE.search(c)
            _register_user_text(cmd.group(1) if cmd else c)
        elif isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "text":
                    _register_user_text(b.get("text") or "")
    tool_result_by_id: dict[str, object] = {}
    tool_media: dict[str, list[dict]] = {}
    tool_errors: dict[str, dict] = {}
    tool_ms = _tool_durations(entries)
    folder = _read_cwd(file)
    agent_files: dict[str, str] = {}
    agent_results: dict[str, dict] = {}
    flows: dict[str, dict] = {}
    notified: dict[str, dict] = {}
    host_hidden: set[str] = set()
    for entry in entries:
        queued = entry.get("content")
        if isinstance(queued, str):
            notified.update(_notified_results(queued))
        if entry.get("type") not in _TRAVELLING_TYPES:
            continue
        if not entry.get("isVirtual"):
            host_hidden.update(entry.get("hostHiddenToolUseIds") or ())
        content = _host_content(entry)
        notified.update(_notified_results(_text_from_content(content)))
        tur = entry.get("toolUseResult")
        aid = tur.get("agentId") if isinstance(tur, dict) else None
        if not isinstance(content, list):
            continue
        for index, block in enumerate(content):
            if isinstance(block, dict) and block.get("type") == "tool_result":
                tuid = block.get("tool_use_id")
                if isinstance(tuid, str):
                    tool_result_by_id[tuid] = block.get("content")
                    tool_errors[tuid] = _errored(block)
                    tool_media[tuid] = tool_calls.result_media(entry.get("uuid"), index, block.get("content"), entry.get("toolUseResult"))
                    if isinstance(tur, dict) and tur.get("taskType") == workflows.TASK:
                        flows[tuid] = tur
                    if isinstance(aid, str) and aid:
                        agent_files[tuid] = aid
                        agent_results[tuid] = tur
    last_boundary = max((i for i, e in enumerate(entries) if _is_boundary(e)), default=-1)
    earlier = _earlier_of(entries[last_boundary] if last_boundary >= 0 else None)
    vis = visibility.resolve(prefs)
    messages = _StampedList()
    thoughts = Thoughts()
    reported: set[str] = set()

    def _once(items: list[dict]) -> list[dict]:
        kept = []
        for item in items:
            if item.get("type") in _WRITTEN_TWICE:
                key = (item["type"], item.get("name"), item["text"])
                if key in reported:
                    continue
                reported.add(key)
            kept.append(item)
        return kept

    hidden_ids: set[str] = set()
    compact_block: dict | None = None
    program: dict | None = None
    programs: dict[str, dict] = {}
    failed_scripts, raised_by = _script_outcomes(entries)
    for i, entry in enumerate(entries):
        messages.cur_ts = _parse_ts(entry.get("timestamp"))
        messages.cur_parent = None
        etype = entry.get("type")
        if _is_boundary(entry):
            if i != last_boundary:
                continue
            meta = entry.get("compactMetadata") or {}
            compact_block = {
                "type": "compact",
                "trigger": meta.get("trigger"),
                "pre_tokens": meta.get("preTokens"),
                "post_tokens": meta.get("postTokens") or _post_compact_context(entries, i),
                "summary": "",
            }
            messages.append(compact_block)
            continue
        if entry.get("isCompactSummary"):
            if compact_block is not None and i > last_boundary and vis["compact"] != "label":
                compact_block["summary"] = _compact_summary_text(entry)
            continue
        if etype == "summary":
            text = entry.get("summary", "").strip()
            if text:
                messages.append({"type": "summary", "text": text})
            continue
        if entry.get("isMeta"):
            if i >= last_boundary and (carried := _carried_meta(entry)) is not None:
                messages.extend(_once([carried]))
            elif i >= last_boundary:
                meta_text = _text_from_content(entry.get("message", {}).get("content"))
                feedback = hook_events.from_feedback(meta_text)
                if feedback is None:
                    messages.extend(_once(_agent_reports(meta_text)))
                elif shown_hook := hook_events.shown(feedback, vis["hooks"]):
                    messages.append(shown_hook)
            continue
        if i < last_boundary:
            continue
        if etype == "system" and entry.get("subtype") == "informational":
            notice = mods.kept_notice(entry)
            if notice and not notice_hidden(notice, vis):
                messages.append(notice)
            continue
        if etype == "attachment":
            att = entry.get("attachment") or {}
            if att.get("type") == "queued_command":
                prompt = att.get("prompt")
                sent_again = att.get("source_uuid") in sent
                qtext, notifs = _split_notifications(_text_from_content(prompt).strip())
                if qtext and not sent_again and not _COMMAND_META_RE.search(qtext) and not _INTERRUPT_RE.match(qtext):
                    queued = {"type": "text", "role": "user", "text": qtext, "uuid": entry.get("uuid")}
                    images = _image_refs(entry, prompt)
                    if images:
                        queued["images"] = images
                    messages.append(queued)
                messages.extend(_once(notifs))
            elif shown_hook := hook_events.shown(hook_events.from_attachment(att), vis["hooks"]):
                messages.append(shown_hook)
            continue
        if etype == "queue-operation":
            if entry.get("operation") == "enqueue" and not _CLI_EVENT_RE.match(entry.get("content") or ""):
                qtext = (entry.get("content") or "").strip()
                seen = qtext in queued_user_texts
                qtext, notifs = _split_notifications(qtext)
                if qtext and not seen and not _COMMAND_META_RE.search(qtext) and not _INTERRUPT_RE.match(qtext):
                    messages.append({"type": "text", "role": "user", "text": qtext})
                if not seen:
                    messages.extend(_once(notifs))
            continue
        if etype not in _TRAVELLING_TYPES or entry.get("isSidechain"):
            continue
        message = entry.get("message", {})
        if entry.get("isVirtual"):
            raised = next((raised_by[block["id"]] for block in message.get("content") or () if isinstance(block, dict) and block.get("id") in raised_by), "")
            program = programs.get(entry.get("ranByToolUseId") or raised, program)
            if program is not None:
                messages.cur_parent = program["id"]
                if vis.get("timings") and messages.cur_ts is not None and program["ts"] is not None:
                    program["ms"] = messages.cur_ts - program["ts"]
        made = media_chats.shown(entry)
        if made is not None:
            messages.append(made)
            continue
        if entry.get("isApiErrorMessage"):
            err_text = _text_from_content(message.get("content")).strip()
            if err_text:
                messages.append(api_error(err_text, entry.get("error")))
            continue
        if message.get("stop_reason") == "stop_sequence" and not entry.get("isVirtual"):
            continue
        role = message.get("role", etype)
        content = _host_content(entry)
        if role == "user":
            interrupt_text = content if isinstance(content, str) else _text_from_content(content)
            if interruption(interrupt_text or ""):
                messages.append({"type": "interrupted"})
                continue
        if isinstance(content, str):
            text = content.strip()
            text, notifs = _split_notifications(text)
            joined = _joined_shell_output(messages, role, text)
            if text and not joined and not _COMMAND_META_RE.search(text) and not _INTERRUPT_RE.match(text):
                messages.append({"type": "text", "role": role, "text": text, "uuid": entry.get("uuid")})
            messages.extend(_once(notifs))
            continue
        if not isinstance(content, list):
            continue
        user_images = _image_refs(entry, content) if role == "user" else None
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            goes_on = thoughts.goes_on(message.get("id"), btype)
            if btype == "text":
                text = block.get("text", "").strip()
                text, notifs = _split_notifications(text)
                if text and not _COMMAND_META_RE.search(text) and not _INTERRUPT_RE.match(text):
                    item = {"type": "text", "role": role, "text": text, "uuid": entry.get("uuid")}
                    if user_images:
                        item["images"] = user_images
                        user_images = None
                    messages.append(item)
                if any(item["type"] == "session_message" for item in notifs):
                    user_images = None
                messages.extend(_once(notifs))
            elif btype == "thinking":
                if vis["thinking"] == "off":
                    continue
                item = _thinking_item(block, entry, vis)
                if item and not _thinking_joined(messages, goes_on, item):
                    messages.append(item)
            elif btype == "tool_use":
                name = (block.get("name") or "").strip()
                inp = block.get("input")
                bid = block.get("id")
                if bid in host_hidden or (not entry.get("isVirtual") and (name in PROGRAM_TOOLS or name == PROGRAM_POLL)):
                    if name in PROGRAM_TOOLS and vis["tool_use"] != "off":
                        program = {
                            "type": "program", "id": program_id(bid), "name": PROGRAM_NAME, "ts": messages.cur_ts,
                            "description": inp.get("description") if isinstance(inp, dict) else None,
                            **failed_scripts.get(bid or "", {}),
                        }
                        programs[bid] = program
                        messages.append(program)
                    continue
                if name == "AskUserQuestion" and isinstance(inp, dict):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    result_content = tool_result_by_id.get(bid or "")
                    if result_content is None:
                        continue
                    qs = [q for q in (inp.get("questions") or []) if isinstance(q, dict)]
                    qtexts = [q.get("question") or q.get("header") or "" for q in qs]
                    declined = DECLINE_MARK in _flatten_result_content(result_content)
                    parsed = {} if declined else _parse_ask_result(result_content, qtexts)
                    answered = {
                        str(q.get("question", "")): parsed.get(q.get("question") or q.get("header") or "", ("", ""))
                        for q in qs
                    }
                    messages.append({
                        "type": "interaction",
                        "kind": "component",
                        "title_key": "questions",
                        "submit_key": SUBMIT_KEY,
                        "dismiss": DISMISS,
                        "blocks": questions_to_blocks(qs),
                        "values": values_from_answers(qs, answered),
                        "submitted": True,
                        "declined": declined,
                    })
                    continue
                if name.endswith("ask_component") and isinstance(inp, dict):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    answered = _parse_component_result(tool_result_by_id.get(bid or ""))
                    if answered is None:
                        continue
                    messages.append({
                        "type": "interaction",
                        "kind": "component",
                        "title": inp.get("title"),
                        "submit": inp.get("submit"),
                        "dismiss": inp.get("dismiss"),
                        "blocks": [b for b in (inp.get("blocks") or []) if isinstance(b, dict)],
                        "values": answered["values"],
                        "submitted": True,
                        "declined": answered["dismissed"],
                        "dismissed_by": answered["dismissed_by"],
                    })
                    continue
                if name == "ExitPlanMode" and isinstance(inp, dict):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    rc = tool_result_by_id.get(bid or "")
                    if rc is None:
                        continue
                    rtext = _flatten_result_content(rc)
                    if "redirect" in rtext:
                        resolved = "different"
                    elif "approved" in rtext:
                        resolved = "allow"
                    elif "proceed" in rtext or "reject" in rtext or "declined" in rtext:
                        resolved = "deny"
                    else:
                        resolved = "allow"
                    messages.append({
                        "type": "interaction",
                        "kind": "permission",
                        "tool_name": "ExitPlanMode",
                        "input": (inp.get("plan") or "").strip(),
                        "resolved": resolved,
                    })
                    continue
                if name == "Agent" and isinstance(inp, dict):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    aid = agent_files.get(bid or "")
                    sub_file = _subagent_file(file.parent / session_id, aid) if aid else None
                    if vis["tool_use"] != "off":
                        block_event = {**_agent_event(bid, inp), **tool_errors.get(bid or "", {})}
                        done = notified.get(bid or "") or agent_results.get(bid or "")
                        if done is not None:
                            block_event["agent_result"] = _agent_result(done, vis)
                        messages.append(block_event)
                        if sub_file is not None:
                            for child in _subagent_blocks(sub_file, bid, vis, calls):
                                messages.append(child)
                    else:
                        _working(messages, vis)
                        if vis.get("simple") and sub_file is not None:
                            messages.extend(child for child in _subagent_blocks(sub_file, bid, vis, calls) if child["type"] == "file_change")
                    continue
                if name == delegates.TOOL_ID and isinstance(inp, dict):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    if vis["tool_use"] != "off":
                        block_event = {**_agent_event(bid, _agent_input(name, inp)), **tool_errors.get(bid or "", {})}
                        done = notified.get(bid or "")
                        if done is not None:
                            block_event["agent_result"] = _agent_result(done, vis)
                        messages.append(block_event)
                        steps = delegate_runs.children(session_id, bid, vis) if isinstance(bid, str) else None
                        messages.extend(steps or [])
                        answer = _flatten_result_content(tool_result_by_id.get(bid or "")).strip()
                        launched = done is not None or (isinstance(bid, str) and delegate_runs.running(session_id, bid))
                        if answer and not launched and not any(step["type"] == "text" for step in steps or []):
                            messages.append({"type": "text", "role": "assistant", "text": answer, "parent": bid})
                    continue
                if name == "TodoWrite" or name.startswith("Task"):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    continue
                ran = _ran(bid, tool_result_by_id, tool_errors)
                handed = (
                    mcps.handed_files(name, inp, _flatten_result_content(tool_result_by_id.get(bid or "")), project_key)
                    if ran and isinstance(inp, dict)
                    else []
                )
                if mcps.files_only(name):
                    if isinstance(bid, str):
                        hidden_ids.add(bid)
                    if handed:
                        messages.append({"type": "shared", "files": handed, "id": bid})
                    continue
                if name in _FILE_EDIT_TOOLS and isinstance(inp, dict):
                    path = inp.get("file_path") or inp.get("notebook_path")
                    if isinstance(path, str) and path:
                        if isinstance(bid, str):
                            hidden_ids.add(bid)
                        if vis["file_change"] == "off":
                            _working(messages, vis)
                            continue
                        extra = {**_notebook_cell(name, inp), **tool_errors.get(bid or "", {})}
                        if vis["file_change"] == "label":
                            messages.append({"type": "file_change", "name": name, "path": path, "id": bid, "label": True, **extra})
                            continue
                        messages.append({
                            "type": "file_change",
                            "name": name,
                            "path": path,
                            "diff_lines": _build_file_diff(name, inp, path),
                            "id": bid,
                            **extra,
                        })
                        continue
                shown = tool_views.mode(name, vis["tool_use"])
                if shown == "off":
                    _working(messages, vis)
                else:
                    ev = {
                        "type": "tool_use", **_tool_naming(name), "text": shown_input(name, bid, inp), "id": bid,
                        **tool_views.of_call(name, inp, folder), **tool_errors.get(bid or "", {}), **sent_view(name, bid, inp),
                    }
                    took = tool_ms.get(bid or "") if vis.get("timings") else None
                    if took is not None:
                        ev["ms"] = took
                    if shown == "full":
                        result = _shown_result(tool_result_by_id.get(bid or ""), tool_errors.get(bid or "", {}), name).strip()
                        if result:
                            ev["result"] = result
                            ev.update(database_tools.result_view(name, result, inp))
                    if name == workflows.TOOL:
                        ev.update(workflows.written(file.parent / session_id, bid, flows.get(bid or ""), vis))
                    if tool_media.get(bid or ""):
                        ev["result_media"] = tool_media[bid or ""]
                    messages.append(ev)
                if handed:
                    messages.append({"type": "shared", "files": handed})
        if user_images:
            messages.append({"type": "text", "role": role, "text": "", "images": user_images})
    peer_links.credit(messages)
    for item in messages:
        reply = quick_replies.get(sources.get(item.get("uuid"), item.get("uuid"))) if item.get("role") == "user" else None
        if reply:
            item["quick_reply"] = reply
    return (_working_blocks(messages) if vis.get("simple") else messages), calls, earlier


def get_message_media(
    project_key: str,
    session_id: str,
    uuid: str,
    index: int,
    trashed: bool = False,
    part: int | str | None = None,
) -> tuple[str, bytes] | None:
    file = _session_file(project_key, session_id, trashed)
    written = _written_media(file, uuid, index, part) if file.is_file() else None
    return written or (tool_calls.held_media(session_id, uuid, index, part) if isinstance(part, int) else None)


def _written_media(file: Path, uuid: str, index: int, part: int | str | None) -> tuple[str, bytes] | None:
    tail = _last_compact_offset(file)
    entry = _entry_by_uuid(file, uuid, tail) or (_entry_by_uuid(file, uuid, 0, tail) if tail else None)
    if entry is None:
        return None
    content = _host_content(entry)
    if not isinstance(content, list) or not (0 <= index < len(content)):
        return None
    block = content[index]
    if part == tool_calls.READ_PART:
        svg = tool_calls.read_svg(entry.get("toolUseResult")) if isinstance(block, dict) and block.get("type") == "tool_result" else None
        return (tool_calls.SVG_TYPE, svg.encode("utf-8")) if svg is not None else None
    if part is not None:
        inner = block.get("content") if isinstance(block, dict) and block.get("type") == "tool_result" else None
        block = inner[part] if isinstance(inner, list) and 0 <= part < len(inner) else None
    return tool_calls.media_bytes(block)


def _entry_by_uuid(file: Path, uuid: str, start: int, stop: int | None = None) -> dict | None:
    needle = uuid.encode()
    for raw, end in _complete_lines(file, start):
        if needle in raw:
            entry = _parse(raw)
            if isinstance(entry, dict) and entry.get("uuid") == uuid:
                return entry
        if stop is not None and end >= stop:
            return None
    return None
