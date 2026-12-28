"""OpenAI Chat Completions and Responses replies read as Anthropic's stream events."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Optional

from core import json_codec
from services import providers
from services.openai_requests import REASONING_DETAILS, REASONING_FIELDS, Origin, seal

_CALL_ID = re.compile(r"[a-zA-Z0-9_-]+")
_MIN_ID = 9
_THINK_OPEN, _THINK_CLOSE = "<think>", "</think>"
_REASONS = {"length": "max_tokens", "content_filter": "refusal"}
_INCOMPLETE = {"max_output_tokens": "max_tokens", "content_filter": "refusal"}
_DETAIL_TEXTS = ("text", "summary", "data")


class ProviderFailure(Exception):
    """An error the provider sends inside a reply it already started."""

    def __init__(self, error: Any):
        super().__init__(error)
        self.error = error


@dataclass
class _Call:
    """One tool call as its pieces arrive."""

    wanted: str = ""
    ident: str = ""
    name: str = ""
    arguments: str = ""
    written: int = 0
    finished: bool = False
    extra: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def whole(self) -> bool:
        try:
            return isinstance(json_codec.decode(self.arguments), dict)
        except ValueError:
            return False


class Writer:
    """Anthropic's events of one reply, with a single content block open at a time."""

    def __init__(self, origin: Origin, names: dict[str, str], call_ids: set[str]):
        self.origin = origin
        self.events: list[dict[str, Any]] = []
        self.called = False
        self._names = names
        self._taken = set(call_ids)
        self._index = -1
        self._open: Optional[str] = None
        self._calls: list[_Call] = []
        self._late: list[tuple[str, Any]] = []
        self._blank = ""

    def drain(self) -> list[dict[str, Any]]:
        events, self.events = self.events, []
        return events

    def start(self) -> None:
        self.events.append({"type": "message_start", "message": {
            "id": f"msg_{secrets.token_hex(12)}", "type": "message", "role": "assistant", "model": self.origin.model,
            "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 0, "output_tokens": 0},
        }})

    def _begin(self, kind: str, block: dict[str, Any]) -> None:
        self._index += 1
        self._open = kind
        self.events.append({"type": "content_block_start", "index": self._index, "content_block": {"type": kind, **block}})

    def _delta(self, kind: str, **value: str) -> None:
        self.events.append({"type": "content_block_delta", "index": self._index, "delta": {"type": kind, **value}})

    def _end(self) -> None:
        if self._open is not None:
            self.events.append({"type": "content_block_stop", "index": self._index})
            self._open = None

    @property
    def thinks(self) -> bool:
        return self._open == "thinking"

    def _waits(self, kind: str, value: Any) -> bool:
        """Whether a piece has to wait for a call still being written, and then keeps it."""
        self._write(moving=True)
        if self._calls:
            self._late.append((kind, value))
        return bool(self._calls)

    def thinking(self, text: str) -> None:
        if not text or self._waits("thinking", text):
            return
        if not self.thinks:
            self._end()
            self._begin("thinking", {"thinking": "", "signature": ""})
        self._delta("thinking_delta", thinking=text)

    def sign(self, data: dict[str, Any]) -> None:
        """Keep the provider's opaque data on the open thinking, or on a hidden one of its own."""
        if not self._waits("sign", data):
            self._seal(data)

    def _seal(self, data: dict[str, Any]) -> None:
        if self.thinks:
            self._delta("signature_delta", signature=seal(self.origin, data))
        else:
            self._end()
            self._begin("redacted_thinking", {"data": seal(self.origin, data)})
        self._end()

    def text(self, text: str) -> None:
        if not text or self._waits("text", text):
            return
        if self._open != "text":
            self._blank += text
            if not self._blank.strip():
                return
            text, self._blank = self._blank, ""
            self._end()
            self._begin("text", {"text": ""})
        self._delta("text_delta", text=text)

    def call(self, wanted: str = "") -> _Call:
        self.called = True
        self._calls.append(_Call(wanted))
        return self._calls[-1]

    def _call_id(self, wanted: str) -> str:
        """The provider's id, or one like it when the conversation already used it."""
        ident = wanted if _CALL_ID.fullmatch(wanted) else ""
        while not ident or ident in self._taken:
            ident = secrets.token_hex(max(len(wanted), _MIN_ID))[:max(len(wanted), _MIN_ID)]
        self._taken.add(ident)
        return ident

    def _keep_extra(self, call: _Call) -> None:
        if call.extra:
            self._seal({"calls": {call.ident: call.extra}})
            call.extra = {}

    def _open_call(self, call: _Call) -> None:
        call.ident = self._call_id(call.wanted)
        self._keep_extra(call)
        self._end()
        self._begin("tool_use", {"id": call.ident, "name": self._names.get(call.name, call.name), "input": {}})

    def write_calls(self) -> None:
        self._write()

    def _write(self, moving: bool = False, last: bool = False) -> None:
        """Write the calls in order, holding the later ones while an earlier one is unfinished."""
        while self._calls:
            call = self._calls[0]
            if not call.name:
                return
            if not call.ident:
                self._open_call(call)
            if call.written < len(call.arguments):
                self._delta("input_json_delta", partial_json=call.arguments[call.written:])
                call.written = len(call.arguments)
            if not (last or call.finished or ((moving or self._calls[1:]) and call.whole)):
                return
            self._keep_extra(call)
            self._end()
            self._calls.pop(0)

    def finish(self, reason: str, usage: dict[str, int]) -> None:
        self._write(last=True)
        self._calls = []
        late, self._late = self._late, []
        for kind, value in late:
            getattr(self, kind)(value)
        self._end()
        self.events.append({"type": "message_delta", "delta": {"stop_reason": reason, "stop_sequence": None}, "usage": usage})
        self.events.append({"type": "message_stop"})


def _count(value: Any) -> int:
    return value if isinstance(value, int) and value > 0 else 0


def _usage(raw: Optional[dict[str, Any]], guess: int) -> dict[str, int]:
    """Anthropic's counts, where the input leaves the cached tokens out."""
    if not raw:
        return {"input_tokens": guess, "output_tokens": 0}
    details = raw.get("prompt_tokens_details") or raw.get("input_tokens_details") or {}
    total = _count(raw.get("prompt_tokens")) or _count(raw.get("input_tokens"))
    cached = min(_count(details.get("cached_tokens")) or _count(raw.get("prompt_cache_hit_tokens")), total)
    return {
        "input_tokens": total - cached,
        "cache_read_input_tokens": cached,
        "cache_creation_input_tokens": 0,
        "output_tokens": _count(raw.get("completion_tokens")) or _count(raw.get("output_tokens")),
    }


class _Thoughts:
    """Splits a reply that opens with its reasoning between think tags."""

    def __init__(self) -> None:
        self.state = "start"
        self.held = ""

    def split(self, text: str) -> tuple[str, str]:
        """The reasoning and the answer in a piece of text, holding back what may be half a tag."""
        self.held += text
        if self.state == "start":
            ahead = self.held.lstrip()
            if len(ahead) < len(_THINK_OPEN) and _THINK_OPEN.startswith(ahead):
                return "", ""
            self.state = "thinking" if ahead.startswith(_THINK_OPEN) else "answer"
            self.held = ahead[len(_THINK_OPEN):] if self.state == "thinking" else self.held
        if self.state == "thinking":
            thought, closed, rest = self.held.partition(_THINK_CLOSE)
            if closed:
                self.state, self.held = "gap", rest
                return thought, self.split("")[1]
            kept = next((size for size in range(len(_THINK_CLOSE) - 1, 0, -1) if thought.endswith(_THINK_CLOSE[:size])), 0)
            self.held = thought[len(thought) - kept:]
            return thought[:len(thought) - kept], ""
        if self.state == "gap":
            self.held = self.held.lstrip()
            if not self.held:
                return "", ""
            self.state = "answer"
        answer, self.held = self.held, ""
        return "", answer

    def rest(self) -> tuple[str, str]:
        """What was held back, once nothing else is coming."""
        held, self.held = self.held, ""
        return (held, "") if self.state == "thinking" else ("", held)


def _plain(content: Any) -> str:
    if isinstance(content, list):
        return "".join(part.get("text") or "" for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


class _Reply:
    """What both formats share: when a reply ends and how."""

    def __init__(self, writer: Writer, guess: int):
        self.writer = writer
        self.reason: Optional[str] = None
        self.usage: Optional[dict[str, Any]] = None
        self.ended = False
        self._guess = guess

    def feed(self, event: dict[str, Any]) -> None:
        raise NotImplementedError

    def _settle(self) -> None:
        """Write what was still held back."""

    def close(self) -> None:
        self._settle()
        reason = self.reason or "end_turn"
        if self.writer.called and reason == "end_turn":
            reason = "tool_use"
        self.writer.finish(reason, _usage(self.usage, self._guess))


class ChatReply(_Reply):
    """A Chat Completions reply, from its chunks or from one whole answer."""

    def __init__(self, writer: Writer, guess: int):
        super().__init__(writer, guess)
        self._thoughts = _Thoughts()
        self._field: Optional[str] = None
        self._details: list[dict[str, Any]] = []
        self._calls: dict[Any, _Call] = {}

    def feed(self, event: dict[str, Any]) -> None:
        if event.get("error"):
            raise ProviderFailure(event["error"])
        self.usage = event.get("usage") or self.usage
        for choice in event.get("choices") or []:
            if choice.get("index"):
                continue
            self._read(choice.get("delta") or choice.get("message") or {})
            if choice.get("finish_reason"):
                self.ended = True
                self.reason = _REASONS.get(choice["finish_reason"], self.reason)

    def _read(self, delta: dict[str, Any]) -> None:
        self._read_reasoning(delta)
        answer = _plain(delta.get("content"))
        if answer:
            self._answer(answer)
        if delta.get("refusal"):
            self._answer(delta["refusal"])
            self.reason = "refusal"
        calls = delta.get("tool_calls") or ([{"function": delta["function_call"]}] if delta.get("function_call") else [])
        if calls:
            self._settle()
        for piece in calls:
            self._read_call(piece)
        self.writer.write_calls()

    def _read_reasoning(self, delta: dict[str, Any]) -> None:
        name = self._field or next((name for name in REASONING_FIELDS if delta.get(name)), None)
        text = _plain(delta.get(name)) if name else ""
        details = [item for item in delta.get(REASONING_DETAILS) or [] if isinstance(item, dict)]
        if not name and details:
            text = "".join(_plain(item.get("text")) or _plain(item.get("summary")) for item in details)
        self._field = name
        for item in details:
            self._keep_detail(item)
        self.writer.thinking(text)

    def _keep_detail(self, item: dict[str, Any]) -> None:
        last = self._details[-1] if self._details else None
        if last is None or (last.get("type"), last.get("index")) != (item.get("type"), item.get("index")):
            self._details.append(dict(item))
            return
        for key, value in item.items():
            last[key] = last[key] + value if key in _DETAIL_TEXTS and isinstance(value, str) and last.get(key) else value or last.get(key)

    def _answer(self, text: str) -> None:
        thought, answer = ("", text) if self._field else self._thoughts.split(text)
        self.writer.thinking(thought)
        if answer:
            self._sign()
            self.writer.text(answer)

    def _sign(self) -> None:
        details, self._details = self._details, []
        if details or (self._field and self.writer.thinks):
            self.writer.sign({**({"field": self._field} if self._field else {}), **({"details": details} if details else {})})

    def _settle(self) -> None:
        thought, answer = self._thoughts.rest()
        self.writer.thinking(thought)
        self._sign()
        self.writer.text(answer)

    def _call_for(self, piece: dict[str, Any], name: str) -> _Call:
        """The call a piece belongs to, also when the provider leaves out its index or its id."""
        index, ident = piece.get("index"), piece.get("id") or ""
        if index is not None:
            known = self._calls.get(index)
            if known and name and ident and known.wanted and known.wanted != ident:
                known = None
        elif ident:
            known = self._calls.get(ident)
        else:
            known = None if name else next(reversed(self._calls.values()), None)
        if known is None:
            known = self.writer.call(ident)
            self._calls[index if index is not None else ident or len(self._calls)] = known
        return known

    def _read_call(self, piece: dict[str, Any]) -> None:
        function = piece.get("function") or {}
        call = self._call_for(piece, function.get("name") or "")
        call.wanted = call.wanted or piece.get("id") or ""
        call.name = call.name or function.get("name") or ""
        arguments = function.get("arguments")
        call.arguments += arguments if isinstance(arguments, str) else json_codec.encode(arguments).decode() if arguments else ""
        extras = {
            "call": {key: value for key, value in piece.items() if key not in ("index", "id", "type", "function") and value is not None},
            "function": {key: value for key, value in function.items() if key not in ("name", "arguments") and value is not None},
        }
        for part, values in extras.items():
            if values:
                call.extra[part] = {**call.extra.get(part, {}), **values}


class ResponsesReply(_Reply):
    """A Responses reply, from its events or from one whole answer."""

    def __init__(self, writer: Writer, guess: int):
        super().__init__(writer, guess)
        self._calls: dict[Any, _Call] = {}
        self._spoken: set[Any] = set()
        self._thought: Optional[tuple[Any, Any]] = None

    def feed(self, event: dict[str, Any]) -> None:
        kind = event.get("type") or ""
        if kind == "error" or (not kind and event.get("error")):
            raise ProviderFailure(event.get("error") or event)
        if kind == "response.output_item.added":
            self._begin(event.get("output_index"), event.get("item") or {})
        elif kind in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
            self._think(event)
        elif kind in ("response.output_text.delta", "response.refusal.delta"):
            self._spoken.add(event.get("output_index"))
            self.writer.text(event.get("delta") or "")
            self.reason = "refusal" if kind == "response.refusal.delta" else self.reason
        elif kind == "response.function_call_arguments.delta":
            call = self._calls.get(event.get("output_index"))
            if call:
                call.arguments += event.get("delta") or ""
                self.writer.write_calls()
        elif kind == "response.output_item.done":
            self._complete(event.get("output_index"), event.get("item") or {})
        elif kind in ("response.completed", "response.incomplete", "response.failed"):
            self._conclude(event.get("response") or {})
        elif event.get("object") == "response":
            for index, item in enumerate(event.get("output") or []):
                self._begin(index, item)
                self._complete(index, item)
            self._conclude(event)

    def _begin(self, index: Any, item: dict[str, Any]) -> None:
        if item.get("type") == "function_call" and index not in self._calls:
            call = self._calls[index] = self.writer.call(item.get("call_id") or "")
            call.name = item.get("name") or ""
            self.writer.write_calls()

    def _think(self, event: dict[str, Any]) -> None:
        part = (event.get("output_index"), event.get("summary_index", event.get("content_index")))
        if self._thought and self._thought[0] == part[0] and self._thought != part:
            self.writer.thinking("\n\n")
        self._thought = part
        self.writer.thinking(event.get("delta") or "")

    def _complete(self, index: Any, item: dict[str, Any]) -> None:
        kind = item.get("type")
        if kind == "function_call":
            self._begin(index, item)
            call = self._calls[index]
            call.arguments = call.arguments or item.get("arguments") or ""
            call.finished = True
            self.writer.write_calls()
        elif kind == "message" and index not in self._spoken:
            self.writer.text(_plain(item.get("content")))
        elif kind == "reasoning":
            if self._thought is None or self._thought[0] != index:
                self.writer.thinking("\n\n".join(filter(None, (_plain([part]) for part in item.get("summary") or []))))
            self.writer.sign({"item": {key: value for key, value in item.items() if key != "status" and value is not None}})

    def _conclude(self, response: dict[str, Any]) -> None:
        if response.get("error"):
            raise ProviderFailure(response["error"])
        self.ended = True
        self.usage = response.get("usage")
        self.reason = _INCOMPLETE.get((response.get("incomplete_details") or {}).get("reason"), self.reason)


def reader(writer: Writer, guess: int) -> _Reply:
    return (ResponsesReply if writer.origin.api_format == providers.OPENAI_RESPONSES else ChatReply)(writer, guess)


def message_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    """The whole message a list of stream events adds up to."""
    message: dict[str, Any] = {}
    content: list[dict[str, Any]] = []
    pieces: list[str] = []
    for event in events:
        kind = event["type"]
        if kind == "message_start":
            message = dict(event["message"])
        elif kind == "content_block_start":
            content.append(dict(event["content_block"]))
            pieces = []
        elif kind == "content_block_delta":
            delta = event["delta"]
            if delta["type"] == "input_json_delta":
                pieces.append(delta["partial_json"])
            for key in ("text", "thinking", "signature"):
                if key in delta:
                    content[-1][key] += delta[key]
        elif kind == "content_block_stop" and content[-1]["type"] == "tool_use":
            content[-1]["input"] = json_codec.decode("".join(pieces) or "{}")
        elif kind == "message_delta":
            message.update(event["delta"], usage=event["usage"])
    return {**message, "content": content}
