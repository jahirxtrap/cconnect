"""The model provider an account points at: its API format, its addresses and the models it serves."""

from __future__ import annotations

import re
from typing import Any, Callable, Optional
from urllib.parse import urlsplit, urlunsplit

import httpx2
from loguru import logger

from core import display, json_codec

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
ANTHROPIC_BASE_URL = "https://api.anthropic.com"

ANTHROPIC = "anthropic"
OPENAI_CHAT = "openai_chat"
OPENAI_RESPONSES = "openai_responses"
OPENAI = (OPENAI_RESPONSES, OPENAI_CHAT)
PATHS = {ANTHROPIC: "v1/messages", OPENAI_CHAT: "chat/completions", OPENAI_RESPONSES: "responses"}

PRESETS = (
    {"id": "anthropic", "label": "Anthropic", "base_url": ANTHROPIC_BASE_URL, "pin_model": False, "default_scope": "full"},
    {"id": "omniroute", "label": "OmniRoute", "base_url": "http://127.0.0.1:20128", "pin_model": True, "default_scope": "standard"},
    {"id": "ollama", "label": "Ollama", "base_url": DEFAULT_BASE_URL, "pin_model": True, "default_scope": "light"},
)

_CODING_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]

HOSTED_TOOLS = ["WebSearch", "WebFetch"]
ORCHESTRATION_TOOLS = ["Workflow", "ScheduleWakeup", "ReportFindings", "ListAgents"]
TOOL_SEARCH = "ToolSearch"

CONTEXT_SCOPES = (
    {"id": "full", "preset": True, "guides": True, "instructions": True, "project_files": True, "memory": True, "servers": True, "cconnect": True, "tools": True, "search": True, "hosted": True, "orchestration": True},
    {"id": "standard", "preset": True, "guides": True, "instructions": True, "project_files": True, "memory": True, "servers": True, "cconnect": True, "tools": True, "search": True, "hosted": False, "orchestration": False},
    {"id": "light", "preset": False, "guides": True, "instructions": True, "project_files": False, "memory": False, "servers": True, "cconnect": False, "tools": _CODING_TOOLS, "search": True, "hosted": False, "orchestration": False},
    {"id": "minimal", "preset": False, "guides": False, "instructions": False, "project_files": False, "memory": False, "servers": False, "cconnect": False, "tools": False, "search": False, "hosted": False, "orchestration": False},
)

AGENT_SCOPE = {"guides": True, "instructions": False, "project_files": False, "cconnect": False}

TERMINAL_SCOPE = {"guides": True, "instructions": True, "project_files": True, "cconnect": True, "chat": False}

AGENT_TERMINAL_SCOPE = {**AGENT_SCOPE, "chat": False}

SCOPE_IDS = tuple(scope["id"] for scope in CONTEXT_SCOPES)
FULL_SCOPE = SCOPE_IDS[0]
DEFAULT_SCOPE = "light"


def scope_for(scope_id: str | None) -> dict:
    """A model with a small window cannot afford Claude Code's full preamble."""
    wanted = (scope_id or "").strip() or DEFAULT_SCOPE
    fallback = next(scope for scope in CONTEXT_SCOPES if scope["id"] == DEFAULT_SCOPE)
    return next((scope for scope in CONTEXT_SCOPES if scope["id"] == wanted), fallback)


def default_scope_for(base_url: str) -> str:
    return preset_for(base_url).get("default_scope", DEFAULT_SCOPE)


COMPACT_WINDOWS = tuple(range(100_000, 1_000_001, 100_000))
DEFAULT_COMPACT_WINDOW = 200_000


def compact_window_for(size: int | None) -> int:
    """The context size a provider's chats compact at, the default for one that is not offered."""
    return size if size in COMPACT_WINDOWS else DEFAULT_COMPACT_WINDOW


_UNKNOWN_WINDOW = 200_000
_WINDOW_SHARE = 4
_MIN_OUTPUT_TOKENS = 1024
_MAX_OUTPUT_TOKENS = 32_000
_SUMMARY_TOKENS = 20_000
_COMPACT_MARGIN = 13_000


def output_tokens(limits: dict) -> int:
    """The longest answer to ask of the model, within what it declares and a share of its window."""
    share = (limits.get("context_window") or _UNKNOWN_WINDOW) // _WINDOW_SHARE
    return max(min(limits.get("max_output") or _MAX_OUTPUT_TOKENS, share, _MAX_OUTPUT_TOKENS), _MIN_OUTPUT_TOKENS)


def _compact_reserve(limits: dict) -> int:
    """What the CLI keeps free below a compact window to write the summary."""
    return min(output_tokens(limits), _SUMMARY_TOKENS) + _COMPACT_MARGIN


def compact_point(limits: dict, size: int) -> int | None:
    """The context size a chat of the model compacts at, none when its window leaves no room to."""
    window = min(limits.get("context_window") or _UNKNOWN_WINDOW, COMPACT_WINDOWS[-1])
    room = window - _compact_reserve(limits)
    return min(size, room) if room > window // _WINDOW_SHARE else None


def compact_window_setting(limits: dict, size: int) -> int:
    """The CLI's compact window that makes a chat of the model compact at that size."""
    return min(size + _compact_reserve(limits), COMPACT_WINDOWS[-1])


_TIMEOUT = httpx2.Timeout(5.0, read=15.0)
_UNREACHABLE = (httpx2.ConnectError, httpx2.ConnectTimeout)
_LISTINGS = ("detailed=true&limit=1000", "")
_ENDPOINT = re.compile(r"/(chat/completions|responses|messages|models)$")
_VERSION = re.compile(r"/v\d+\w*$")
_MISSING = (404, 405, 501)
_LOCKED = (401, 403)
_TOOLS = "tools"
_THINKING = "thinking"
_CTX_FLAG = "--ctx-size"
_WINDOW_KEYS = ("context_length", "context_window", "max_context_length", "max_model_len", "n_ctx", "max_input_tokens")
_OUTPUT_KEYS = ("max_output_tokens", "max_completion_tokens", "max_tokens")
_VERSION_HEADER = {"anthropic-version": "2023-06-01"}


def known_format(name: str | None) -> str:
    return name if name in PATHS else ANTHROPIC


def stored_format(provider: dict) -> str:
    """The format an account was saved with, empty when its provider did not answer then."""
    return provider.get("api_format", ANTHROPIC)


def format_of(provider: dict) -> str:
    return known_format(stored_format(provider))


def _root(base_url: str) -> str:
    """The address without the endpoint someone may have pasted with it."""
    parts = urlsplit(base_url.strip())
    return urlunsplit(parts._replace(path=_ENDPOINT.sub("", parts.path.rstrip("/"))))


def endpoint(base_url: str, path: str, query: str = "") -> str:
    """A provider's address for a path, with the prefix and the query the person wrote."""
    parts = urlsplit(_root(base_url))
    return urlunsplit(parts._replace(path=f"{parts.path}/{path}", query="&".join(filter(None, (parts.query, query)))))


def api_root(provider: dict) -> str:
    """The versioned address of a provider, which the Anthropic format leaves out of its own."""
    url = provider["base_url"].rstrip("/")
    return endpoint(url, "v1") if format_of(provider) == ANTHROPIC else url


def secret_of(auth: dict) -> str:
    return auth.get("token") or auth.get("password") or auth.get("header_value") or ""


def read_error(raw: Any) -> tuple[str, str, str]:
    """The message, the code and the parameter of an error in any of its shapes."""
    error = raw.get("error", raw) if isinstance(raw, dict) else raw
    if not isinstance(error, dict):
        return str(error or ""), "", ""
    message = error.get("message") or error.get("detail") or error.get("msg") or json_codec.encode(error).decode()
    code = " ".join(str(error[key]) for key in ("code", "type") if error.get(key))
    return message if isinstance(message, str) else json_codec.encode(message).decode(), code, str(error.get("param") or "")


def error_text(response: httpx2.Response, auth: dict) -> str:
    """What a provider says went wrong, without the key it may repeat."""
    try:
        message = read_error(response.json())[0]
    except ValueError:
        message = ""
    secret = secret_of(auth)
    return (message.replace(secret, "***") if secret else message) or f"The provider answered {response.status_code}."


def preset_for(base_url: str) -> dict:
    url = (base_url or "").strip().rstrip("/")
    return next((preset for preset in PRESETS if preset["base_url"] == url), {})


def pins_model(base_url: str) -> bool:
    """A provider serving its own models needs one pinned; an Anthropic endpoint knows the aliases."""
    return preset_for(base_url).get("pin_model", True)


def _window(value: object) -> int | None:
    return value if isinstance(value, int) and value > 0 else None


def _declared(raw: dict, keys: tuple[str, ...]) -> int | None:
    return next((found for found in (_window(raw.get(key)) for key in keys) if found), None)


def _from_args(raw: dict) -> int | None:
    args = (raw.get("status") or {}).get("args")
    if not isinstance(args, list):
        return None
    for index, arg in enumerate(args):
        if not isinstance(arg, str) or not arg.startswith(_CTX_FLAG):
            continue
        value = arg[len(_CTX_FLAG) + 1:] if arg.startswith(f"{_CTX_FLAG}=") else args[index + 1: index + 2]
        text = value if isinstance(value, str) else (value[0] if value else "")
        if isinstance(text, str) and text.isdigit():
            return _window(int(text))
    return None


def _model(
    name: str,
    description: str = "",
    tools: bool = True,
    thinking: bool = False,
    window: int | None = None,
    output: int | None = None,
    efforts: object = None,
    images: bool | None = None,
) -> dict:
    return {
        "id": name,
        "label": name,
        "description": description,
        "context_window": window,
        "max_output": output,
        "tools": tools,
        "thinking": thinking,
        "efforts": efforts if isinstance(efforts, list) else None,
        "images": images,
    }


def unlisted(name: str) -> dict:
    """A model the person named that its provider does not list."""
    return _model(name)


def _tagged(raw: dict) -> dict | None:
    name = raw.get("name") or raw.get("model")
    if not name:
        return None
    capabilities = raw.get("capabilities") or []
    details = raw.get("details") or {}
    parts = (details.get("parameter_size") or "", details.get("quantization_level") or "")
    return _model(
        name,
        display.joined(*parts),
        _TOOLS in capabilities,
        _THINKING in capabilities,
        _window(details.get("context_length")),
    )


def _ability(raw: dict, *names: str) -> bool | None:
    """Whether a listing declares an ability, none when it says nothing about it."""
    declared, parameters = raw.get("capabilities"), raw.get("supported_parameters")
    stated = [declared[name] for name in names if isinstance(declared.get(name), bool)] if isinstance(declared, dict) else []
    if stated:
        return any(stated)
    return any(name in parameters for name in names) if isinstance(parameters, list) else None


def _takes_images(raw: dict) -> bool | None:
    declared = raw.get("capabilities")
    if isinstance(declared, dict) and isinstance(declared.get("vision"), bool):
        return declared["vision"]
    modalities = (raw.get("architecture") or {}).get("input_modalities")
    return "image" in modalities if isinstance(modalities, list) else None


def _listed(raw: dict) -> dict | None:
    name = raw.get("id")
    if not name:
        return None
    label = raw.get("name") or raw.get("display_name") or raw.get("owned_by") or ""
    return _model(
        name,
        label if label != name else "",
        _ability(raw, "tool_calling", "function_calling", "tools") is not False,
        bool(raw.get("supportsThinking") or _ability(raw, _THINKING, "reasoning", "reasoning_effort")),
        _declared(raw, _WINDOW_KEYS) or _from_args(raw),
        _declared(raw, _OUTPUT_KEYS) or _declared(raw.get("top_provider") or {}, _OUTPUT_KEYS),
        raw.get("reasoning_efforts"),
        _takes_images(raw),
    )


def offered(listed: list[dict], pinned: str = "") -> list[dict]:
    """The models a chat can pick: the ones that call tools, and the one the account names."""
    return [entry for entry in listed if entry["tools"] or entry["id"] == pinned]


async def _get(client: httpx2.AsyncClient, url: str) -> dict | None:
    try:
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
    except (httpx2.HTTPError, ValueError) as exc:
        logger.debug(f"provider listing failed at {url}: {type(exc).__name__}: {exc}")
        return None
    return {"data": payload} if isinstance(payload, list) else payload if isinstance(payload, dict) else None


def _entries(payload: dict | None, key: str, read: Callable[[dict], dict | None]) -> list[dict]:
    raw = (payload or {}).get(key)
    return [entry for entry in (read(item) for item in raw if isinstance(item, dict)) if entry] if isinstance(raw, list) else []


async def listing(client: httpx2.AsyncClient, url: str, read: Callable[[dict], dict | None]) -> list[dict]:
    """The entries of a provider's list that the reader keeps."""
    return _entries(await _get(client, url), "data", read)


async def models(base_url: str, headers: Optional[dict] = None, api_format: str = ANTHROPIC) -> list[dict]:
    if not base_url:
        return []
    root = base_url.rstrip("/")
    found: list[dict] = []
    version = _VERSION_HEADER if api_format == ANTHROPIC else {}
    async with httpx2.AsyncClient(timeout=_TIMEOUT, headers={**version, **(headers or {})}) as client:
        if api_format == ANTHROPIC:
            found = _entries(await _get(client, f"{root}/api/tags"), "models", _tagged)
        for query in _LISTINGS:
            url = endpoint(f"{root}/v1" if api_format == ANTHROPIC else root, "models", query)
            found = found or await listing(client, url, _listed)
    return sorted(found, key=lambda entry: entry["id"])


async def _status(client: httpx2.AsyncClient, url: str) -> int:
    """What an address answers to an empty request, which nobody can run or bill, or 0 with nothing there."""
    try:
        response = await client.post(url, json={})
    except _UNREACHABLE:
        raise
    except httpx2.HTTPError:
        return 0
    missing = response.status_code in _MISSING or "html" in response.headers.get("content-type", "")
    return 0 if missing else response.status_code


def _places(base_url: str) -> list[tuple[str, str]]:
    """Where each format would answer, from the address the person wrote."""
    root = _root(base_url)
    anthropic = [] if urlsplit(root).query else [(ANTHROPIC, _VERSION.sub("", root))]
    addresses = dict.fromkeys((root, root if _VERSION.search(root) else endpoint(root, "v1")))
    return [*anthropic, *((name, address) for address in addresses for name in OPENAI)]


async def _locate(base_url: str, headers: dict, api_format: str) -> tuple[str, str, int]:
    """The format a provider answers in, its address for it and the status it gave, 0 when it cannot tell."""
    async with httpx2.AsyncClient(timeout=_TIMEOUT, headers={**_VERSION_HEADER, **headers}) as client:
        anywhere = 0 if api_format else await _status(client, endpoint(base_url, "cconnect-check"))
        for name, address in _places(base_url):
            if name == (api_format or name):
                status = await _status(client, endpoint(address, PATHS[name]))
                if status not in (0, anywhere):
                    return name, address, status
    return known_format(api_format), base_url, anywhere if anywhere in _LOCKED else 0


async def detect(base_url: str = "", headers: Optional[dict] = None, api_format: str = "") -> dict:
    """The models at an address and the format it speaks, left empty while nothing answers there."""
    url = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
    try:
        spoken, address, status = await _locate(url, headers or {}, api_format)
    except _UNREACHABLE:
        return {"base_url": url, "api_format": api_format, "models": [], "found": False, "locked": False}
    listed = offered(await models(address, headers, spoken))
    locked = not listed and status in _LOCKED
    return {
        "base_url": address,
        "api_format": spoken,
        "models": [entry["id"] for entry in listed],
        "found": bool(listed or status) and not locked,
        "locked": locked,
    }
