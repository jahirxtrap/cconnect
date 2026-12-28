"""What each tool call carried, kept by its tool_use_id for the render props mods read."""

import asyncio
import base64
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from core import json_codec

_BUDGET = 64 * 1024 * 1024
_INLINE_LINE = 16 * 1024
_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
SVG_SUFFIX = ".svg"
SVG_TYPE = "image/svg+xml"
READ_PART = "read"


@dataclass(frozen=True)
class OutputLine:
    path: str
    offset: int


_calls: "OrderedDict[str, dict]" = OrderedDict()
_sizes: dict[str, int] = {}
_total = 0
_claimed: set[str] = set()
_waiting: list[tuple[str, Any, asyncio.Future]] = []
_lock = threading.RLock()


def media_kind(block: Any) -> Optional[str]:
    if not isinstance(block, dict):
        return None
    media_type = (block.get("source") or {}).get("media_type")
    if block.get("type") == "image" and media_type in _IMAGE_TYPES:
        return "image"
    if block.get("type") == "document" and media_type == "application/pdf":
        return "pdf"
    return None


def media_bytes(block: Any) -> Optional[tuple[str, bytes]]:
    if media_kind(block) is None:
        return None
    source = block.get("source") or {}
    data = source.get("data")
    if not isinstance(data, str):
        return None
    try:
        return source["media_type"], base64.b64decode(data)
    except ValueError:
        return None


def row_of(session_id: str, message_uuid: str, index: int) -> str:
    return f"{session_id}/{message_uuid}/{index}"


def held_media(session_id: str, message_uuid: str, index: int, part: int) -> Optional[tuple[str, bytes]]:
    """An image or PDF a Code Mode call returned live, which the CLI keeps out of its transcript."""
    row = row_of(session_id, message_uuid, index)
    with _lock:
        blocks = next((call.get("blocks") for call in reversed(_calls.values()) if call.get("row") == row), None)
    return media_bytes(blocks[part]) if isinstance(blocks, list) and 0 <= part < len(blocks) else None


def read_svg(read: Any) -> Optional[str]:
    """The whole SVG a Read returned as text, the way the CLI records it in `toolUseResult`."""
    file = read.get("file") if isinstance(read, dict) and read.get("type") == "text" else None
    if not isinstance(file, dict) or not str(file.get("filePath") or "").lower().endswith(SVG_SUFFIX):
        return None
    content, shown, total = file.get("content"), file.get("numLines"), file.get("totalLines")
    whole = file.get("startLine", 1) == 1 and (not isinstance(total, int) or not isinstance(shown, int) or shown >= total)
    return content if isinstance(content, str) and whole and content.strip() else None


def result_media(message_uuid: Optional[str], index: int, content: Any, read: Any = None) -> list[dict]:
    """Each image or PDF a tool result holds, as a `<message uuid>/<block>/<part>` ref and its kind."""
    if not message_uuid:
        return []
    held = [
        {"ref": f"{message_uuid}/{index}/{part}", "kind": kind}
        for part, block in enumerate(content if isinstance(content, list) else [])
        if (kind := media_kind(block))
    ]
    if read_svg(read) is not None:
        held.append({"ref": f"{message_uuid}/{index}/{READ_PART}", "kind": "image"})
    return held


def _settle(future: asyncio.Future, tool_use_id: str) -> None:
    if not future.done():
        future.set_result(tool_use_id)


def _hand_over(tool_use_id: str, call: dict) -> None:
    for waiter in list(_waiting):
        tool, wanted, future = waiter
        if tool_use_id in _claimed or future.done() or call.get("tool") != tool or call.get("input") != wanted:
            continue
        _claimed.add(tool_use_id)
        _waiting.remove(waiter)
        future.get_loop().call_soon_threadsafe(_settle, future, tool_use_id)
        return


def _claim_known(tool: str, wanted: Any) -> Optional[str]:
    with _lock:
        for tool_use_id in reversed(_calls):
            call = _calls[tool_use_id]
            if tool_use_id not in _claimed and call.get("tool") == tool and call.get("input") == wanted:
                _claimed.add(tool_use_id)
                return tool_use_id
    return None


async def claim(tool: str, wanted: Any, timeout: float) -> Optional[str]:
    known = _claim_known(tool, wanted)
    if known is not None:
        return known
    entry = (tool, wanted, asyncio.get_running_loop().create_future())
    with _lock:
        _waiting.append(entry)
    try:
        return await asyncio.wait_for(entry[2], timeout)
    except asyncio.TimeoutError:
        return None
    finally:
        with _lock:
            if entry in _waiting:
                _waiting.remove(entry)


def remember(tool_use_id: Any, **fields: Any) -> None:
    global _total
    if not isinstance(tool_use_id, str) or not tool_use_id:
        return
    with _lock:
        known = _calls.get(tool_use_id)
        given = {key: value for key, value in fields.items() if value is not None}
        if known is not None and all(known.get(key) == value for key, value in given.items()):
            _calls.move_to_end(tool_use_id)
            return
        call = {**(known or {}), **given}
        size = len(json_codec.encode(call, fallback=str))
        _total += size - _sizes.get(tool_use_id, 0)
        _calls[tool_use_id] = call
        _sizes[tool_use_id] = size
        _calls.move_to_end(tool_use_id)
        while _total > _BUDGET and len(_calls) > 1:
            oldest, _ = _calls.popitem(last=False)
            _total -= _sizes.pop(oldest, 0)
            _claimed.discard(oldest)
        if _waiting:
            _hand_over(tool_use_id, call)


def recall(tool_use_id: Any) -> dict | None:
    if not isinstance(tool_use_id, str):
        return None
    with _lock:
        call = _calls.get(tool_use_id)
        if call is not None:
            _calls.move_to_end(tool_use_id)
        return call


def start(tool_use_id: Any) -> bool:
    """Records that the CLI runs a call now, and whether its row was shown waiting for it."""
    remember(tool_use_id, started=time.monotonic())
    return bool((recall(tool_use_id) or {}).get("waiting"))


def started(tool_use_id: Any) -> bool:
    return "started" in (recall(tool_use_id) or {})


def allowed(tool_use_id: Any) -> None:
    """Counts a call's time from now, once the person has allowed it."""
    remember(tool_use_id, started=time.monotonic())


def finish(tool_use_id: Any) -> Optional[int]:
    """The milliseconds a call ran since it started or was allowed; None when it never did."""
    call = recall(tool_use_id) or {}
    if "started" in call and "took" not in call:
        remember(tool_use_id, took=int((time.monotonic() - call["started"]) * 1000))
    return took(tool_use_id)


def took(tool_use_id: Any) -> Optional[int]:
    """How long a finished call ran, while this server remembers it."""
    return (_calls.get(tool_use_id) or {}).get("took")


def _read_output(tool_use_id: str, line: OutputLine) -> Any:
    try:
        with open(line.path, "rb") as fh:
            fh.seek(line.offset)
            entry = json_codec.decode(fh.readline())
    except (OSError, ValueError):
        return None
    content = (entry.get("message") or {}).get("content") if isinstance(entry, dict) else None
    if not isinstance(content, list) or not any(isinstance(block, dict) and block.get("tool_use_id") == tool_use_id for block in content):
        return None
    return entry.get("toolUseResult")


def output_of(tool_use_id: str, call: dict) -> Any:
    output = call.get("output")
    return _read_output(tool_use_id, output) if isinstance(output, OutputLine) else output


def knows(tool_use_ids: list[str]) -> bool:
    with _lock:
        if not all(tool_use_id in _calls for tool_use_id in tool_use_ids):
            return False
        for tool_use_id in tool_use_ids:
            _calls.move_to_end(tool_use_id)
    return True


def _output(entry: dict, path: str, offset: int, size: int) -> Any:
    result = entry.get("toolUseResult")
    return result if result is None or size <= _INLINE_LINE else OutputLine(path, offset)


def remember_entries(path: str, lines: Iterable[tuple[int, int, dict]]) -> list[str]:
    remembered: list[str] = []
    for offset, size, entry in lines:
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        if entry.get("type") == "assistant":
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    remember(block.get("id"), tool=block.get("name"), input=block.get("input"))
                    if isinstance(block.get("id"), str) and block["id"]:
                        remembered.append(block["id"])
        elif entry.get("type") == "user":
            results = [block for block in content if isinstance(block, dict) and block.get("type") == "tool_result"]
            for block in results:
                remember(
                    block.get("tool_use_id"),
                    errored=bool(block.get("is_error")),
                    output=_output(entry, path, offset, size) if len(results) == 1 else None,
                )
    return remembered
