"""Snapshot of what the CLI reports at handshake, kept per account until the binary or the configuration it reads changes."""

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from core import cli_manager, paths
from core.config import COMMANDS, DEFAULT_CWD
from services import cli_settings

_CONFIG_FILES = ("settings.json", "settings.local.json", "plugins/installed_plugins.json")
_CONFIG_FOLDERS = ("commands", "skills", "agents", "output-styles")
_OWN_KEYS = ("models", "account", "fast_mode_state", "fast_mode_disabled_reason")
_BUILTIN_KEYS = ("available_output_styles", "agents", "commands")
_BUILTINS = "builtins"
_ULTRACODE = "ultracode_available"
_BYPASS_OFF = "bypass_disabled"
_SESSION_FLAGS = (_ULTRACODE, _BYPASS_OFF)
_XHIGH = "xhigh"
DEFAULT_MODEL = "default"
MODEL_VARIANT = re.compile(r"\[[^\]]*\]$")

_snapshots: dict[str, tuple[tuple, dict[str, Any]]] = {}
_reading: dict[str, asyncio.Task] = {}
_shared: tuple[tuple, dict[str, Any]] = ((), {})
_shared_reading: Optional[asyncio.Task] = None
_generation = 0
_windows: dict[str, int] = {}
_compacts: dict[str, dict[str, int]] = {}
_compact_basis = ""
_warm_tasks: set[asyncio.Task] = set()
_provider_models: dict[str, list[dict]] = {}
_media_models: dict[str, dict[str, list[dict]]] = {}
_listing: dict[str, asyncio.Task] = {}
_PROVIDER_PATIENCE = 1.0


def _sizes(raw: Any) -> dict[str, int]:
    return {k: v for k, v in raw.items() if isinstance(v, int)} if isinstance(raw, dict) else {}


def load_windows() -> None:
    """Read the cached context windows and auto-compact thresholds for the active CLI version."""
    global _compact_basis
    try:
        stored = json.loads(paths.CONTEXT_WINDOWS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    cached = stored.get(cli_manager.active_version() or "") if isinstance(stored, dict) else None
    if not isinstance(cached, dict):
        return
    _windows.update(_sizes(cached.get("windows")))
    compacts = cached.get("compacts")
    if cached.get("basis") == cli_settings.compact_basis() and isinstance(compacts, dict):
        _compacts.update({account: _sizes(models) for account, models in compacts.items() if isinstance(models, dict)})
        _compact_basis = cached["basis"]


def _save_windows() -> None:
    cached = {"windows": _windows, "compacts": _compacts, "basis": _compact_basis}
    try:
        paths.CONTEXT_WINDOWS_FILE.write_text(
            json.dumps({cli_manager.active_version() or "": cached}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        logger.warning("could not persist context windows")


def _measured_compacts(account: str) -> dict[str, int]:
    """Where each model of the account compacts, as measured under the CLI's settings of now."""
    global _compact_basis
    basis = cli_settings.compact_basis()
    if basis != _compact_basis:
        _compacts.clear()
        _compact_basis = basis
    return _compacts.setdefault(account, {})


def _window_of(usage: dict) -> Optional[int]:
    size = usage.get("rawMaxTokens") or usage.get("maxTokens")
    return size if isinstance(size, int) and size > 0 else None


def observe_compact(account: Optional[str], usage: Any) -> Optional[dict]:
    """The window and compaction point of the model a chat's CLI runs, read after an API request."""
    model = usage.get("model") if isinstance(usage, dict) else None
    if not isinstance(model, str) or not model:
        return None
    threshold = usage.get("autoCompactThreshold") if usage.get("isAutoCompactEnabled") else 0
    value = threshold if isinstance(threshold, int) and threshold > 0 else 0
    window = _window_of(usage)
    target = _target(account)
    listed = _provider_entry(MODEL_VARIANT.sub("", model), target)
    model = listed["id"] if listed else model
    known = _measured_compacts(target)
    changed = known.get(model) != value
    known[model] = value
    if window is not None:
        for entry in _entries(_snapshot(target)):
            if model in (entry["value"], entry.get("resolvedModel")) and _windows.get(entry["value"]) != window:
                _windows[entry["value"]] = window
                changed = True
    if changed:
        _save_windows()
    return {"type": "compact_limit", "model": model, "compact_at": value or None, "context_window": window}


def _options(account: Optional[str] = None, own: bool = False):
    from claude_agent_sdk import ClaudeAgentOptions

    from services import accounts

    target = account or accounts.default_account()
    login = accounts.env_for(target) if accounts.provider_for(target) else accounts.identity_env(target)
    return ClaudeAgentOptions(
        cwd=DEFAULT_CWD,
        cli_path=cli_manager.resolve_cli_path(),
        setting_sources=[] if own else cli_settings.SOURCES,
        strict_mcp_config=True,
        env={**cli_settings.env(), **login} if own else accounts.env_for(target),
        max_turns=1,
    )


async def _cli_settings(client: Any) -> dict[str, Any]:
    return (await client._query._send_control_request({"subtype": "get_settings"})) or {}


def _bypass_off(reply: dict[str, Any]) -> bool:
    permissions = (reply.get("effective") or {}).get("permissions")
    return isinstance(permissions, dict) and permissions.get("disableBypassPermissionsMode") == "disable"


async def _ultracode_on(client: Any, info: dict[str, Any], applied: dict[str, Any]) -> bool:
    if applied.get("ultracodeAvailable") is not False:
        return True
    current = next((entry for entry in _entries(info) if entry["value"] == DEFAULT_MODEL), None)
    if current is not None and _XHIGH in _supported(current):
        return False
    other = next((entry for entry in _entries(info) if _XHIGH in _supported(entry)), None)
    if other is None:
        return False
    await client.set_model(other["value"])
    return ((await _cli_settings(client)).get("applied") or {}).get("ultracodeAvailable") is not False


async def _session_flags(client: Any, info: dict[str, Any]) -> dict[str, bool]:
    try:
        reply = await _cli_settings(client)
        return {_BYPASS_OFF: _bypass_off(reply), _ULTRACODE: await _ultracode_on(client, info, reply.get("applied") or {})}
    except Exception as exc:
        logger.warning(f"session flags unknown: {type(exc).__name__}: {exc}")
        return {}


async def _server_info(options: Any, flags: bool = False) -> dict[str, Any]:
    from claude_agent_sdk import ClaudeSDKClient

    async with ClaudeSDKClient(options) as client:
        info = await client.get_server_info() or {}
        return {**info, **await _session_flags(client, info)} if flags else info


async def _chat_flags(account: str) -> dict[str, bool]:
    info = await _server_info(_options(account=account), flags=True)
    return {key: info[key] for key in _SESSION_FLAGS if key in info}


async def _read_shared(stamp: tuple, generation: int) -> dict[str, Any]:
    global _shared
    from services import accounts

    info = await _server_info(_options(account=accounts.PRIMARY_ID), flags=True)
    if generation == _generation:
        _shared = (stamp, info)
    return info


async def _shared_info(stamp: tuple, fresh: bool) -> dict[str, Any]:
    global _shared_reading
    if not fresh and _shared[1] and _shared[0] == stamp:
        return _shared[1]
    if _shared_reading is None or _shared_reading.done():
        _shared_reading = asyncio.create_task(_read_shared(stamp, _generation))
    return await asyncio.shield(_shared_reading)


async def _fetch(account: str, stamp: tuple, fresh: bool) -> dict[str, Any]:
    from services import accounts

    await provider_models(account)
    reads = [_shared_info(stamp, fresh), _server_info(_options(account=account, own=True))]
    if account != accounts.PRIMARY_ID:
        reads.append(_chat_flags(account))
    shared, own, *chat = await asyncio.gather(*reads, return_exceptions=True)
    if isinstance(shared, BaseException):
        raise shared
    flags = {**dict.fromkeys(_SESSION_FLAGS), **(chat[0] if isinstance(chat[0], dict) else {})} if chat else {}
    if isinstance(own, BaseException):
        logger.warning(f"CLI info of account {account} unavailable: {type(own).__name__}: {own}")
        return {**shared, **flags}
    return {
        **shared,
        **{key: own[key] for key in _OWN_KEYS if key in own},
        _BUILTINS: {key: own[key] for key in _BUILTIN_KEYS if key in own},
        **flags,
    }


def _unprobed(listed: list[dict]) -> list[str]:
    return [entry["id"] for entry in listed if entry["context_window"] is None and entry["id"] not in _windows]


async def warm_windows(listed: list[dict], account: Optional[str] = None) -> None:
    """Probe through one CLI each model's unknown context window."""
    from claude_agent_sdk import ClaudeSDKClient

    missing = _unprobed(listed)
    if not missing:
        return
    try:
        async with ClaudeSDKClient(_options(account=account, own=True)) as client:
            for model in missing:
                try:
                    await client.set_model(None if model == DEFAULT_MODEL else model)
                    usage = await client.get_context_usage()
                except Exception as exc:
                    logger.warning(f"context window for {model} unavailable: {type(exc).__name__}: {exc}")
                    continue
                size = _window_of(usage)
                if size is not None:
                    _windows[model] = size
    except Exception as exc:
        logger.warning(f"context windows unavailable: {type(exc).__name__}: {exc}")
    _save_windows()


def _schedule_warm(listed: list[dict], account: str) -> None:
    """Probe the windows the CLI leaves out, never a provider's: each probe is a paid request."""
    if _warm_tasks or account in _provider_models or not _unprobed(listed):
        return
    task = asyncio.create_task(warm_windows(listed, account))
    _warm_tasks.add(task)
    task.add_done_callback(_warm_tasks.discard)


def _stat(path: Path) -> Optional[tuple[int, int]]:
    try:
        found = path.stat()
    except OSError:
        return None
    return (found.st_mtime_ns, found.st_size)


def _folder_stamp(folder: Path) -> tuple:
    return tuple(sorted((str(path), _stat(path)) for pattern in ("*.md", "*/*.md") for path in folder.glob(pattern)))


def _stamp() -> tuple:
    from services import accounts

    roots = (accounts.primary_dir(), Path(DEFAULT_CWD) / paths.CLAUDE_FOLDER)
    return (
        cli_manager.cli_stamp(),
        tuple(_stat(root / name) for root in roots for name in _CONFIG_FILES),
        tuple(_folder_stamp(root / name) for root in roots for name in _CONFIG_FOLDERS),
    )


async def _read(target: str, generation: int, fresh: bool) -> dict[str, Any]:
    stamp = await asyncio.to_thread(_stamp)
    try:
        info = await _fetch(target, stamp, fresh)
    except Exception as exc:
        logger.warning(f"CLI server info unavailable: {type(exc).__name__}: {exc}")
        return _snapshots.get(target, ((), {}))[1]
    if generation == _generation:
        _snapshots[target] = (stamp, info)
    _schedule_warm(models(info, target), target)
    return info


def _reread(target: str, fresh: bool = False) -> asyncio.Task:
    task = _reading.get(target)
    if task is None or task.done():
        task = _reading[target] = asyncio.create_task(_read(target, _generation, fresh))
    return task


def _target(account: Optional[str]) -> str:
    from services import accounts

    return accounts.resolve(account) if account else accounts.default_account()


async def server_info(refresh: bool = False, account: Optional[str] = None) -> dict[str, Any]:
    target = _target(account)
    known = _snapshots.get(target)
    if refresh or known is None or known[0] != await asyncio.to_thread(_stamp):
        return await asyncio.shield(_reread(target))
    _schedule_warm(models(known[1], target), target)
    return known[1]


async def cached_info(account: Optional[str] = None) -> dict[str, Any]:
    target = _target(account)
    known = _snapshots.get(target)
    if known is None:
        return await asyncio.shield(_reread(target))
    if known[0] != await asyncio.to_thread(_stamp):
        _reread(target)
    else:
        _schedule_warm(models(known[1], target), target)
    return known[1]


async def _read_provider(target: str, provider: dict, generation: int) -> None:
    from services import accounts, provider_media, providers

    headers = accounts.auth_headers(provider.get("auth") or {})
    if not providers.stored_format(provider):
        seen = await providers.detect(provider["base_url"], headers)
        if seen["api_format"] and generation == _generation:
            provider = accounts.note_format(target, seen["base_url"], seen["api_format"])
    spoken, named = providers.format_of(provider), provider.get("model")
    found, making = await asyncio.gather(
        providers.models(provider["base_url"], headers, spoken), provider_media.models(provider)
    )
    if spoken != providers.ANTHROPIC and named and all(entry["id"] != named for entry in found):
        found = [providers.unlisted(named), *found]
    if generation == _generation:
        _provider_models[target] = found
        _media_models[target] = making


def media_models(account: Optional[str] = None) -> dict[str, list[dict]]:
    """The models of the account's provider that make images, videos and sound, by kind."""
    return _media_models.get(_target(account)) or {}


def media_model(kind: Optional[str], model: Optional[str], account: Optional[str] = None) -> Optional[dict]:
    return next((entry for entry in media_models(account).get(kind or "", []) if entry["id"] == model), None)


async def provider_models(account: Optional[str] = None) -> None:
    """Read the provider's models again, going on with the known ones while a slow provider answers."""
    from services import accounts

    target = _target(account)
    provider = accounts.provider_for(target)
    if not provider:
        return
    task = _listing.get(target)
    if task is None or task.done():
        task = _listing[target] = asyncio.create_task(_read_provider(target, provider, _generation))
    await asyncio.wait({task}, timeout=_PROVIDER_PATIENCE if target in _provider_models else None)


def observe_init(account: Optional[str], data: dict) -> None:
    known = _snapshots.get(_target(account))
    if known is not None and "fast_mode_state" in data:
        known[1].update(fast_mode_state=data["fast_mode_state"], fast_mode_disabled_reason=data.get("fast_mode_disabled_reason"))


def refresh() -> asyncio.Task:
    """Starts the first read of the snapshot; a request that needs it waits on that same read."""
    load_windows()
    return _reread(_target(None))


def refresh_later(account: Optional[str] = None, shared: bool = False) -> None:
    _reread(_target(account), shared)


def invalidate() -> None:
    global _generation
    _generation += 1
    _reading.clear()
    _snapshots.clear()
    _listing.clear()
    _provider_models.clear()
    _media_models.clear()
    _windows.clear()
    load_windows()


def _snapshot(account: Optional[str]) -> dict[str, Any]:
    return (_snapshots.get(_target(account)) or ((), {}))[1]


def _entries(info: dict[str, Any]) -> list[dict]:
    listed = info.get("models")
    return [entry for entry in listed if isinstance(entry, dict) and entry.get("value")] if isinstance(listed, list) else []


def _supported(entry: dict) -> list[str]:
    raw = entry.get("supportedEffortLevels")
    if not entry.get("supportsEffort") or not isinstance(raw, list):
        return []
    return [level for level in raw if isinstance(level, str)]


def ultracode_available(info: dict[str, Any]) -> bool:
    return info.get(_ULTRACODE) is not False


def bypass_disabled(account: Optional[str] = None) -> bool:
    return _snapshot(account).get(_BYPASS_OFF) is True


def _levels(entry: dict) -> list[str]:
    levels = _supported(entry)
    return ["default", *levels] if levels else []


def subagent_efforts(info: dict[str, Any]) -> list[str]:
    return max((_supported(entry) for entry in _entries(info)), key=len, default=[])


def effort_levels_for(model: Optional[str], account: Optional[str] = None) -> list[str]:
    target = _target(account)
    listed = models(_snapshot(target), target)
    entry = next((item for item in listed if item["id"] == model), None)
    return entry["effort_levels"] if entry else []


def _provider_entry(model: Optional[str], account: Optional[str] = None) -> Optional[dict]:
    listed = _provider_models.get(_target(account))
    return next((item for item in listed or [] if item["id"] == model), None) if model else None


def provider_limits(model: Optional[str], account: Optional[str] = None) -> Optional[dict]:
    """What the provider declares of the named model, or of the account's own behind an alias."""
    from services import accounts

    return _provider_entry(model, account) or _provider_entry(accounts.model_for(_target(account), ""), account)


def provider_model(model: Optional[str], account: Optional[str] = None) -> bool:
    return _provider_entry(model, account) is not None


def served_model(listed: list[dict], model: str, account: Optional[str] = None) -> str:
    """The model a chat of the account runs when it names none."""
    from services import accounts

    if not listed:
        return model
    ids = [entry["id"] for entry in listed]
    return next((name for name in (model, accounts.model_for(_target(account), model)) if name in ids), ids[0])


def _cli_levels(info: dict[str, Any]) -> list[str]:
    return max((_levels(entry) for entry in _entries(info)), key=len, default=[])


def _provider_levels(entry: dict, levels: list[str]) -> list[str]:
    """The CLI's effort levels the model takes, every one when its provider names none."""
    if not entry["thinking"]:
        return []
    taken = [level for level in levels[1:] if not entry["efforts"] or level in entry["efforts"]]
    return [*levels[:1], *taken] if taken else []


def _provider_model(entry: dict, info: dict[str, Any], levels: list[str], compact_at: Optional[int]) -> dict:
    taken = _provider_levels(entry, levels)
    return {
        "id": entry["id"],
        "label": entry["label"],
        "description": entry["description"],
        "resolved_model": entry["id"],
        "effort_levels": taken,
        "ultracode": ultracode_available(info) and _XHIGH in taken,
        "context_window": entry["context_window"],
        "compact_at": compact_at,
        "compact_set": True,
        "fast_mode": False,
        "auto_mode": False,
    }


def _offered(target: str) -> list[dict]:
    from services import accounts, providers

    return providers.offered(_provider_models.get(target) or [], accounts.model_for(target, ""))


async def offered_models(account: Optional[str] = None) -> list[dict]:
    """The provider models a chat of the account can pick, read once when nothing asked for them yet."""
    target = _target(account)
    if target not in _provider_models:
        await provider_models(target)
    return _offered(target)


def models(info: dict[str, Any], account: Optional[str] = None) -> list[dict]:
    """The CLI's model lineup in the capabilities shape."""
    from services import accounts, providers

    resolved = _target(account)
    measured = _measured_compacts(resolved)
    listed = _offered(resolved)
    if listed:
        levels, size = _cli_levels(info), accounts.compact_window(resolved)
        return [
            _provider_model(entry, info, levels, providers.compact_point(entry, size) if size else measured.get(entry["id"]) or None)
            for entry in listed
        ]
    if accounts.provider_for(resolved):
        return []
    own_windows = cli_settings.model_windows()
    return [
        {
            "id": entry["value"],
            "label": entry.get("displayName") or entry["value"],
            "description": entry.get("description") or "",
            "resolved_model": entry.get("resolvedModel") or "",
            "effort_levels": _levels(entry),
            "ultracode": ultracode_available(info) and _XHIGH in _supported(entry),
            "context_window": _windows.get(entry["value"]),
            "compact_at": measured.get(entry.get("resolvedModel") or entry["value"]) or None,
            "compact_set": (entry.get("resolvedModel") or entry["value"]) in own_windows,
            "fast_mode": bool(entry.get("supportsFastMode")),
            "auto_mode": bool(entry.get("supportsAutoMode")),
        }
        for entry in _entries(info)
    ]


def _cli_commands(info: dict[str, Any]) -> dict[str, dict]:
    listed = info.get("commands")
    if not isinstance(listed, list):
        return {}
    return {c["name"]: c for c in listed if isinstance(c, dict) and c.get("name")}


def _aliases(entry: dict) -> list[str]:
    raw = entry.get("aliases")
    return [a for a in raw if isinstance(a, str) and a] if isinstance(raw, list) else []


def commands(info: dict[str, Any]) -> list[dict]:
    """CConnect's own commands first, then everything else the CLI reports."""
    reported = _cli_commands(info)
    listed = []
    for own in COMMANDS:
        entry = reported.pop(own["name"], {})
        listed.append({
            "name": own["name"],
            "description": own["description"] if own.get("own_description") else (
                entry.get("description") or own["description"]
            ),
            "kind": own["kind"],
            "require_confirmation": bool(own.get("require_confirmation")),
            "argument_hint": (entry.get("argumentHint") or "") if own["kind"] == "prompt" else "",
            "aliases": _aliases(entry),
        })
    for name, entry in reported.items():
        listed.append({
            "name": name,
            "description": entry.get("description") or "",
            "kind": "prompt",
            "require_confirmation": False,
            "argument_hint": entry.get("argumentHint") or "",
            "aliases": _aliases(entry),
        })
    return listed


def fast_mode(info: dict[str, Any]) -> dict[str, Any]:
    """Whether the CLI can serve fast mode for the server's own account and model."""
    reason = info.get("fast_mode_disabled_reason")
    return {
        "state": info.get("fast_mode_state") or "off",
        "disabled_reason": reason if isinstance(reason, str) and reason else None,
    }


def output_styles(info: dict[str, Any]) -> list[str]:
    styles = info.get("available_output_styles")
    return [style for style in styles if isinstance(style, str)] if isinstance(styles, list) else []


def builtins(info: dict[str, Any]) -> dict[str, Any]:
    own = info.get(_BUILTINS)
    return own if isinstance(own, dict) else {}


def builtin_commands(info: dict[str, Any]) -> list[dict]:
    return [entry for entry in _cli_commands(info).values() if entry.get("builtin")]


def agents(info: dict[str, Any]) -> list[dict]:
    listed = info.get("agents")
    return [a for a in listed if isinstance(a, dict) and isinstance(a.get("name"), str)] if isinstance(listed, list) else []


def known_model(info: dict[str, Any], model: Optional[str]) -> bool:
    """Whether the CLI still lists this model, anything goes while it reports no lineup."""
    entries = _entries(info)
    return not entries or model is None or any(entry["value"] == model for entry in entries)


def exact_model(info: dict[str, Any], model: str, account: Optional[str] = None) -> str:
    """The id a Claude account's lineup resolves a choice to, keeping a variant the id lacks."""
    from services import accounts

    entry = next((item for item in _entries(info) if item["value"] == (model or DEFAULT_MODEL)), None)
    resolved = entry.get("resolvedModel") if entry else None
    if not isinstance(resolved, str) or not resolved or accounts.provider_for(_target(account)):
        return model
    variant = MODEL_VARIANT.search(model)
    return resolved if variant is None or MODEL_VARIANT.search(resolved) else resolved + variant.group()


def effort_for(
    info: dict[str, Any],
    model: Optional[str],
    effort: Optional[str],
    account: Optional[str] = None,
) -> Optional[str]:
    """The `--effort` value to send, or None when this model does not list that level."""
    if effort in (None, "", "default"):
        return None
    if provider_model(model, account):
        listed = next((entry for entry in models(info, account) if entry["id"] == model), None)
        return effort if listed and effort in listed["effort_levels"] else None
    for entry in _entries(info):
        if entry["value"] == (model or DEFAULT_MODEL):
            return effort if effort in _supported(entry) else None
    return effort


def ultracode_for(info: dict[str, Any], model: Optional[str], account: Optional[str] = None) -> bool:
    listed = next((entry for entry in models(info, account) if entry["id"] == (model or DEFAULT_MODEL)), None)
    return bool(listed and listed["ultracode"])


def ultracode_offered(model: Optional[str], account: Optional[str] = None) -> bool:
    target = _target(account)
    return ultracode_for(_snapshot(target), model, target)


def effort_settings(
    info: dict[str, Any],
    model: Optional[str],
    effort: Optional[str],
    ultracode: bool,
    account: Optional[str] = None,
) -> tuple[Optional[str], bool]:
    return effort_for(info, model, effort, account), ultracode and ultracode_for(info, model, account)


def effort_flags(level: Optional[str], ultracode: bool) -> dict[str, Any]:
    return {"effortLevel": level, "ultracode": ultracode}
