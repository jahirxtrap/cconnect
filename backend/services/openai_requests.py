"""Anthropic Messages requests written as OpenAI Chat Completions or Responses ones."""

from __future__ import annotations

import hashlib
import io
import re
from base64 import b64decode, urlsafe_b64decode, urlsafe_b64encode
from typing import Any, Iterator, NamedTuple, Optional

from core import json_codec
from services import providers

_SEAL = "cconnect1."
_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_NAME_STEM = 55
_BILLING = "x-anthropic-billing-header"
_EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
_MIN_RESPONSES_OUTPUT = 16
_CHOICES = {"auto": "auto", "any": "required", "none": "none"}
_PDF = "application/pdf"

IMAGES = "images"
FILES = "files"
REASONING_FIELDS = ("reasoning_content", "reasoning")
REASONING_DETAILS = "reasoning_details"


class Unsupported(Exception):
    """A request the provider has no way to serve."""


class Origin(NamedTuple):
    """Who may read back the opaque data of a reply: the format, the address and the model."""

    api_format: str
    address: str
    model: str


class Request(NamedTuple):
    payload: dict[str, Any]
    names: dict[str, str]
    call_ids: set[str]


def origin_of(provider: dict, model: str, refused: frozenset[str]) -> Origin:
    """Who answers for a model: the provider's format, or the other one when the model refused it."""
    spoken = providers.format_of(provider)
    if spoken in refused:
        spoken = next(name for name in providers.OPENAI if name != spoken)
    return Origin(spoken, hashlib.sha256(provider["base_url"].encode()).hexdigest()[:12], model)


def seal(origin: Origin, data: dict[str, Any]) -> str:
    """Opaque provider data as a thinking signature, which the CLI keeps and sends back."""
    return _SEAL + urlsafe_b64encode(json_codec.encode([*origin, data])).decode()


def unseal(origin: Origin, block: dict[str, Any]) -> Optional[dict[str, Any]]:
    raw = block.get("signature") or block.get("data") or ""
    if not raw.startswith(_SEAL):
        return None
    try:
        *written, data = json_codec.decode(urlsafe_b64decode(raw[len(_SEAL):]))
    except ValueError:
        return None
    return data if tuple(written) == origin and isinstance(data, dict) else None


def _sent_name(name: str) -> str:
    """The name itself when the API takes it, else a short one that is always the same."""
    if _NAME.fullmatch(name):
        return name
    digest = hashlib.sha256(name.encode()).hexdigest()[:8]
    return f"{re.sub(r'[^a-zA-Z0-9_-]', '_', name)[:_NAME_STEM]}_{digest}"


def _blocks(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    return [block for block in content or [] if isinstance(block, dict)]


def _turns(messages: list[dict[str, Any]]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """The conversation as alternating turns, with the system's notes inside it as the user's."""
    role, held = "", []
    for message in messages:
        blocks = _blocks(message.get("content"))
        speaker = message.get("role")
        if speaker == "system":
            speaker = "user"
            blocks = [{"type": "text", "text": f"<system-reminder>\n{_text(blocks)}\n</system-reminder>"}]
        if speaker != role and held:
            yield role, held
            held = []
        role = speaker
        held = [*held, *blocks]
    if held:
        yield role, held


def _text(blocks: list[dict[str, Any]]) -> str:
    return "\n\n".join(block["text"] for block in blocks if block.get("type") == "text" and block.get("text"))


def _system(body: dict[str, Any]) -> str:
    return _text([block for block in _blocks(body.get("system")) if not block.get("text", "").startswith(_BILLING)])


def _source_url(source: dict[str, Any]) -> Optional[str]:
    if source.get("type") == "base64":
        return f"data:{source.get('media_type')};base64,{source.get('data')}"
    return source.get("url")


def _pdf_text(source: dict[str, Any]) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    if source.get("type") != "base64":
        return source.get("url") or ""
    try:
        pages = PdfReader(io.BytesIO(b64decode(source.get("data") or ""))).pages
        return "\n\n".join(page.extract_text() for page in pages)
    except (PyPdfError, ValueError):
        return "[A PDF was here. Its text could not be read.]"


def _part(block: dict[str, Any], refused: frozenset[str]) -> Optional[dict[str, Any]]:
    """A block as plain text, an image or a file, whichever the model takes."""
    kind, source = block.get("type"), block.get("source") or {}
    if kind == "text":
        return {"text": block["text"]} if block.get("text") else None
    if kind == "tool_reference":
        return {"text": f"The tool {block.get('tool_name')} is loaded and can be called now."}
    if kind == "image":
        return {"text": "[An image was here. This model does not take images.]"} if IMAGES in refused else {"image": _source_url(source)}
    if kind != "document":
        return None
    if source.get("type") in ("text", "content"):
        return {"text": source.get("data") or _text(_blocks(source.get("content")))}
    if FILES in refused or source.get("type") != "base64":
        return {"text": _pdf_text(source)}
    return {"file": _source_url(source), "name": block.get("title") or f"document.{_PDF.rpartition('/')[2]}"}


def _parts(blocks: list[dict[str, Any]], refused: frozenset[str]) -> list[dict[str, Any]]:
    return [part for part in (_part(block, refused) for block in blocks) if part]


def _split_results(blocks: list[dict[str, Any]], order: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    results = [block for block in blocks if block.get("type") == "tool_result"]
    place = {ident: index for index, ident in enumerate(order)}
    results.sort(key=lambda block: place.get(block.get("tool_use_id"), len(place)))
    return results, [block for block in blocks if block.get("type") != "tool_result"]


def _result_parts(result: dict[str, Any], refused: frozenset[str]) -> list[dict[str, Any]]:
    parts = _parts(_blocks(result.get("content")), refused)
    return [{"text": "[Tool error]"}, *parts] if result.get("is_error") else parts


def _arguments(block: dict[str, Any]) -> str:
    return json_codec.encode(block.get("input") or {}).decode()


def _chat_content(parts: list[dict[str, Any]]) -> Any:
    if all("text" in part for part in parts):
        return "\n\n".join(part["text"] for part in parts)
    return [
        {"type": "text", "text": part["text"]} if "text" in part
        else {"type": "image_url", "image_url": {"url": part["image"]}} if "image" in part
        else {"type": "file", "file": {"filename": part["name"], "file_data": part["file"]}}
        for part in parts
    ]


def _chat_results(results: list[dict[str, Any]], refused: frozenset[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The tool messages, which only hold text, and the media left for the user message after."""
    messages, media = [], []
    for result in results:
        parts = _result_parts(result, refused)
        texts = [part["text"] for part in parts if "text" in part]
        attached = [part for part in parts if "text" not in part]
        if attached:
            note = f"The files of the tool result {result['tool_use_id']}:"
            texts.append("[Its files are in the next message.]")
            media += [{"text": note}, *attached]
        messages.append({"role": "tool", "tool_call_id": result["tool_use_id"], "content": "\n\n".join(texts) or "(no output)"})
    return messages, media


def _chat_reasoning(blocks: list[dict[str, Any]], origin: Origin) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """The reasoning fields to send back with an assistant message, and the extra fields of its calls."""
    fields: dict[str, Any] = {}
    calls: dict[str, dict[str, Any]] = {}
    for block in blocks:
        data = unseal(origin, block) if block.get("type") in ("thinking", "redacted_thinking") else None
        if data is None:
            continue
        if data.get("field"):
            fields[data["field"]] = fields.get(data["field"], "") + (block.get("thinking") or "")
        if data.get("details"):
            fields[REASONING_DETAILS] = [*fields.get(REASONING_DETAILS, []), *data["details"]]
        calls.update(data.get("calls") or {})
    return fields, calls


def _chat_call(block: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    function = {"name": _sent_name(block["name"]), "arguments": _arguments(block), **extra.get("function", {})}
    return {"id": block["id"], "type": "function", "function": function, **extra.get("call", {})}


def _chat_messages(body: dict[str, Any], origin: Origin, refused: frozenset[str]) -> list[dict[str, Any]]:
    system = _system(body)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    order: list[str] = []
    for role, blocks in _turns(body.get("messages") or []):
        if role == "assistant":
            calls = [block for block in blocks if block.get("type") == "tool_use"]
            order = [block["id"] for block in calls]
            fields, extras = _chat_reasoning(blocks, origin)
            message: dict[str, Any] = {"role": "assistant", "content": _text(blocks) or (None if calls else "")}
            message.update({name: value for name, value in fields.items() if name not in refused})
            if calls:
                message["tool_calls"] = [_chat_call(block, extras.get(block["id"], {})) for block in calls]
            messages.append(message)
            continue
        results, rest = _split_results(blocks, order)
        answered, media = _chat_results(results, refused)
        messages += answered
        parts = [*media, *_parts(rest, refused)]
        if parts:
            messages.append({"role": "user", "content": _chat_content(parts)})
    return messages


def _responses_part(part: dict[str, Any]) -> dict[str, Any]:
    if "text" in part:
        return {"type": "input_text", "text": part["text"]}
    if "image" in part:
        return {"type": "input_image", "image_url": part["image"]}
    return {"type": "input_file", "filename": part["name"], "file_data": part["file"]}


def _responses_input(body: dict[str, Any], origin: Origin, refused: frozenset[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    order: list[str] = []
    for role, blocks in _turns(body.get("messages") or []):
        if role == "assistant":
            order = [block["id"] for block in blocks if block.get("type") == "tool_use"]
            for block in blocks:
                kind = block.get("type")
                if kind == "text" and block.get("text"):
                    items.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": block["text"]}]})
                elif kind == "tool_use":
                    items.append({"type": "function_call", "call_id": block["id"], "name": _sent_name(block["name"]), "arguments": _arguments(block)})
                elif kind in ("thinking", "redacted_thinking"):
                    data = unseal(origin, block)
                    if data and data.get("item"):
                        items.append(data["item"])
            continue
        results, rest = _split_results(blocks, order)
        for result in results:
            parts = _result_parts(result, refused)
            plain = all("text" in part for part in parts)
            output = "\n\n".join(part["text"] for part in parts) if plain else [_responses_part(part) for part in parts]
            items.append({"type": "function_call_output", "call_id": result["tool_use_id"], "output": output or "(no output)"})
        parts = _parts(rest, refused)
        if parts:
            items.append({"type": "message", "role": "user", "content": [_responses_part(part) for part in parts]})
    return items


def _history(body: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for message in body.get("messages") or []:
        yield from _blocks(message.get("content"))


def _loaded(body: dict[str, Any]) -> set[str]:
    """The deferred tools a search already found in this conversation."""
    return {
        inner["tool_name"]
        for block in _history(body) if block.get("type") == "tool_result"
        for inner in _blocks(block.get("content")) if inner.get("type") == "tool_reference"
    }


def _tools(body: dict[str, Any]) -> list[dict[str, Any]]:
    declared = body.get("tools") or []
    own = [tool for tool in declared if tool.get("type") in (None, "custom")]
    if declared and not own:
        raise Unsupported(f"This provider cannot run {declared[0].get('name') or declared[0].get('type')}.")
    loaded = _loaded(body)
    return [tool for tool in own if not tool.get("defer_loading") or tool["name"] in loaded]


def _effort(body: dict[str, Any], limits: dict[str, Any]) -> Optional[str]:
    """The chat's effort as the nearest level the model declares, if it declares reasoning."""
    wanted = (body.get("output_config") or {}).get("effort")
    if wanted not in _EFFORTS or not limits.get("thinking") or (body.get("thinking") or {}).get("type") == "disabled":
        return None
    offered = [level for level in limits.get("efforts") or _EFFORTS if level in _EFFORTS]
    place = _EFFORTS.index(wanted)
    return min(offered, key=lambda level: abs(_EFFORTS.index(level) - place), default=None)


def _schema(body: dict[str, Any]) -> Optional[dict[str, Any]]:
    wanted = (body.get("output_config") or {}).get("format") or {}
    return {"name": "output", "schema": wanted["schema"], "strict": True} if wanted.get("type") == "json_schema" else None


def _chat(body: dict[str, Any], origin: Origin, limits: dict[str, Any], refused: frozenset[str]) -> dict[str, Any]:
    tools = _tools(body)
    choice = body.get("tool_choice") or {}
    schema = _schema(body)
    output = "max_completion_tokens" if "max_completion_tokens" not in refused else "max_tokens"
    forced = {"type": "function", "function": {"name": _sent_name(choice["name"])}} if choice.get("type") == "tool" else _CHOICES.get(choice.get("type", ""))
    return {
        "model": body["model"],
        "messages": _chat_messages(body, origin, refused),
        "stream": True,
        "stream_options": {"include_usage": True},
        output: body.get("max_tokens"),
        "reasoning_effort": _effort(body, limits),
        "temperature": body.get("temperature"),
        "top_p": body.get("top_p"),
        "stop": body.get("stop_sequences") or None,
        "response_format": {"type": "json_schema", "json_schema": schema} if schema else None,
        "tools": [
            {"type": "function", "function": {"name": _sent_name(tool["name"]), "description": tool.get("description") or "", "parameters": tool["input_schema"]}}
            for tool in tools
        ] or None,
        "tool_choice": forced if tools else None,
        "parallel_tool_calls": False if tools and choice.get("disable_parallel_tool_use") else None,
    }


def _responses(body: dict[str, Any], origin: Origin, limits: dict[str, Any], refused: frozenset[str]) -> dict[str, Any]:
    tools = _tools(body)
    choice = body.get("tool_choice") or {}
    schema = _schema(body)
    effort = _effort(body, limits)
    reasoning = {
        **({"effort": effort} if effort else {}),
        **({"summary": "auto"} if limits.get("thinking") and "summary" not in refused else {}),
    }
    forced = {"type": "function", "name": _sent_name(choice["name"])} if choice.get("type") == "tool" else _CHOICES.get(choice.get("type", ""))
    return {
        "model": body["model"],
        "instructions": _system(body) or None,
        "input": _responses_input(body, origin, refused),
        "stream": True,
        "store": False,
        "include": ["reasoning.encrypted_content"],
        "max_output_tokens": max(body.get("max_tokens") or 0, _MIN_RESPONSES_OUTPUT),
        "reasoning": reasoning or None,
        "temperature": body.get("temperature"),
        "top_p": body.get("top_p"),
        "text": {"format": {"type": "json_schema", **schema}} if schema else None,
        "tools": [
            {"type": "function", "name": _sent_name(tool["name"]), "description": tool.get("description") or "", "parameters": tool["input_schema"], "strict": False}
            for tool in tools
        ] or None,
        "tool_choice": forced if tools else None,
        "parallel_tool_calls": False if tools and choice.get("disable_parallel_tool_use") else None,
    }


def build(body: dict[str, Any], origin: Origin, limits: dict[str, Any], refused: frozenset[str]) -> Request:
    """The provider's request, without what the model declares it lacks or the provider refused before."""
    lacking = frozenset({IMAGES}) if limits.get("images") is False else frozenset()
    write = _responses if origin.api_format == providers.OPENAI_RESPONSES else _chat
    payload = write(body, origin, limits, refused | lacking)
    named = [*(body.get("tools") or []), *(block for block in _history(body) if block.get("type") == "tool_use")]
    return Request(
        {name: value for name, value in payload.items() if value is not None and name not in refused},
        {_sent_name(item["name"]): item["name"] for item in named if item.get("name")},
        {block["id"] for block in _history(body) if block.get("type") == "tool_use"},
    )


_REFUSABLE = {
    "stream_options": r"stream_options|include_usage",
    "max_completion_tokens": r"max_completion_tokens|max_tokens|completion tokens",
    "max_tokens": r"max_tokens|completion tokens",
    "max_output_tokens": r"max_output_tokens",
    "reasoning_effort": r"reasoning_effort|reasoning effort",
    "summary": r"reasoning\.summary|reasoning summar",
    "include": r"\binclude\b|encrypted[_ ]content",
    "store": r"\bstore\b",
    "reasoning": r"\breasoning\b",
    "temperature": r"temperature",
    "top_p": r"top_p",
    "stop": r"['\"`]stop['\"`]|stop sequences?",
    "response_format": r"response_format|json_schema",
    "text": r"text\.format|json_schema",
    "parallel_tool_calls": r"parallel_tool_calls",
    "tool_choice": r"tool_choice",
    "reasoning_content": r"reasoning_content",
    REASONING_DETAILS: r"reasoning_details",
    IMAGES: r"image|vision|multimodal",
    FILES: r"\bfiles?\b|\bpdfs?\b|file_data",
}


def _sent(payload: dict[str, Any]) -> set[str]:
    """The optional things a request carries."""
    found = {name for name in _REFUSABLE if name in payload}
    if "summary" in (payload.get("reasoning") or {}):
        found.add("summary")
    for message in payload.get("messages") or payload.get("input") or []:
        found |= {name for name in (*REASONING_FIELDS, REASONING_DETAILS) if name in message}
        for part in next((value for value in (message.get("content"), message.get("output")) if isinstance(value, list)), []):
            kind = part.get("type", "")
            found |= {IMAGES} if "image" in kind else {FILES} if "file" in kind else set()
    return found


def refusals(payload: dict[str, Any], param: str, message: str) -> set[str]:
    """The optional things of the request a provider's error names."""
    sent = _sent(payload)
    named = {name for name in sent if param and name in (param, param.split(".")[-1])}
    named = named or {name for name in sent if re.search(_REFUSABLE[name], message, re.IGNORECASE)}
    return named - {"reasoning"} or named
