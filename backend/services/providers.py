"""Models served by an Anthropic-compatible provider an account points at."""

from __future__ import annotations

from typing import Callable, Optional

import httpx
from loguru import logger

from core import display

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
ANTHROPIC_BASE_URL = "https://api.anthropic.com"

PRESETS = (
    {"id": "anthropic", "label": "Anthropic", "base_url": ANTHROPIC_BASE_URL, "pin_model": False, "default_scope": "full"},
    {"id": "omniroute", "label": "OmniRoute", "base_url": "http://127.0.0.1:20128", "pin_model": True, "default_scope": "standard"},
    {"id": "ollama", "label": "Ollama", "base_url": DEFAULT_BASE_URL, "pin_model": True, "default_scope": "light"},
)

_FILE_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep"]

HOSTED_TOOLS = ["WebSearch", "WebFetch"]

CONTEXT_SCOPES = (
    {"id": "full", "preset": True, "guides": True, "instructions": True, "project_files": True, "memory": True, "cconnect": True, "tools": True, "search": True, "hosted": True},
    {"id": "standard", "preset": True, "guides": True, "instructions": True, "project_files": True, "memory": True, "cconnect": True, "tools": True, "search": True, "hosted": False},
    {"id": "light", "preset": False, "guides": True, "instructions": True, "project_files": False, "memory": False, "cconnect": False, "tools": _FILE_TOOLS, "search": False, "hosted": False},
    {"id": "minimal", "preset": False, "guides": False, "instructions": False, "project_files": False, "memory": False, "cconnect": False, "tools": False, "search": False, "hosted": False},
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


_TIMEOUT = httpx.Timeout(5.0, read=15.0)
_LISTINGS = ("?detailed=true", "")
_TOOLS = "tools"
_THINKING = "thinking"
_CTX_FLAG = "--ctx-size"
_WINDOW_KEYS = ("context_length", "max_context_length", "max_model_len", "n_ctx")
_OUTPUT_KEYS = ("max_output_tokens", "max_completion_tokens")
_VERSION_HEADER = {"anthropic-version": "2023-06-01"}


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


def _model(name: str, description: str, tools: bool, thinking: bool, window: int | None, output: int | None = None, efforts: object = None) -> dict:
    return {
        "id": name,
        "label": name,
        "description": description,
        "context_window": window,
        "max_output": output,
        "tools": tools,
        "thinking": thinking,
        "efforts": efforts if isinstance(efforts, list) else None,
    }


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


def _listed(raw: dict) -> dict | None:
    name = raw.get("id")
    if not name:
        return None
    declared = raw.get("capabilities")
    capabilities = declared if isinstance(declared, dict) else {}
    label = raw.get("name") or raw.get("owned_by") or ""
    return _model(
        name,
        label if label != name else "",
        bool(capabilities.get("tool_calling", True)),
        bool(raw.get("supportsThinking") or capabilities.get(_THINKING) or capabilities.get("reasoning")),
        _declared(raw, _WINDOW_KEYS) or _from_args(raw),
        _declared(raw, _OUTPUT_KEYS),
        raw.get("reasoning_efforts"),
    )


def offered(listed: list[dict], pinned: str = "") -> list[dict]:
    """The models a chat can pick: the ones that call tools, and the one the account names."""
    return [entry for entry in listed if entry["tools"] or entry["id"] == pinned]


async def _get(client: httpx.AsyncClient, url: str) -> dict | None:
    try:
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.debug(f"provider listing failed at {url}: {type(exc).__name__}: {exc}")
        return None
    return payload if isinstance(payload, dict) else None


def _entries(payload: dict | None, key: str, read: Callable[[dict], dict | None]) -> list[dict]:
    raw = (payload or {}).get(key)
    return [entry for entry in (read(item) for item in raw if isinstance(item, dict)) if entry] if isinstance(raw, list) else []


async def models(base_url: str, headers: Optional[dict] = None) -> list[dict]:
    if not base_url:
        return []
    root = base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers={**_VERSION_HEADER, **(headers or {})}) as client:
        found = _entries(await _get(client, f"{root}/api/tags"), "models", _tagged)
        for query in _LISTINGS:
            found = found or _entries(await _get(client, f"{root}/v1/models{query}"), "data", _listed)
    return sorted(found, key=lambda entry: entry["id"])


async def detect(base_url: str = "", headers: Optional[dict] = None) -> dict:
    url = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
    listed = offered(await models(url, headers))
    return {"base_url": url, "models": [entry["id"] for entry in listed], "found": bool(listed)}
