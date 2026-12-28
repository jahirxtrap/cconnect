"""Settings the app surfaces but the CLI owns, read and written only in its settings.json."""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services import files, settings_store
lazy from services import accounts

_SETTINGS_FILE = "settings.json"
_ATTRIBUTION = "attribution"
_ATTRIBUTION_PARTS = ("commit", "pr")
_LEGACY_ATTRIBUTION = "includeCoAuthoredBy"
_ENV = "env"
_COMPACT_WINDOW = "autoCompactWindow"
_MODEL_SETTINGS = "modelSettings"
_ESSENTIAL_VAR = "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
_TELEMETRY_VAR = "DISABLE_TELEMETRY"
_DO_NOT_TRACK_VAR = "DO_NOT_TRACK"
_ERROR_REPORTING_VAR = "DISABLE_ERROR_REPORTING"
_SWITCHED_ON = ("1", "true", "yes", "on")
_LEVEL_VARS = {"no_telemetry": _TELEMETRY_VAR, "essential": _ESSENTIAL_VAR}
_TODO_TOOLS_VAR = "CLAUDE_CODE_ENABLE_TODO_TOOLS"
CODE_MODE_VAR = "CLAUDE_CODE_EXPERIMENTAL_CODE_MODE"
_AGENTS_MD_OPTION = "pluginConfigs.cc-plugin-agents-md@builtin.options.instructionFiles"
_INSTRUCTION_FILES = ("claude-md-or-agents-md", "claude-md-and-agents-md", "claude-md", "managed-only")
_DEFAULT_STYLE = "default"

PROJECT_SOURCES = ["project", "local"]
SOURCES = ["user", *PROJECT_SOURCES]
DATA_SHARING_LEVELS = ("full", "no_telemetry", "essential")
MAX_SAFE_INTEGER = 9007199254740991


@dataclass(frozen=True)
class CliSettingDef:
    json_key: str
    default: Any
    type: type
    description: str
    minimum: int | None = None
    maximum: int | None = None
    unset_by: Any = None
    read: Callable[[dict], Any] | None = None
    write: Callable[[dict, Any], None] | None = None
    choices: tuple[str, ...] = ()
    inherited: Callable[[], Any] | None = None


def _attributed(data: dict) -> bool | None:
    """Whether commits carry the trailer: the CLI hides it with empty commit and pr texts."""
    stored = data.get(_ATTRIBUTION)
    if isinstance(stored, dict):
        return any(stored.get(part) != "" for part in _ATTRIBUTION_PARTS)
    if isinstance(stored, bool):
        return stored
    legacy = data.get(_LEGACY_ATTRIBUTION)
    return legacy if isinstance(legacy, bool) else None


def _attribute(data: dict, enabled: bool | None) -> None:
    stored = data.get(_ATTRIBUTION)
    kept = {key: value for key, value in stored.items() if key not in _ATTRIBUTION_PARTS} if isinstance(stored, dict) else {}
    data.pop(_LEGACY_ATTRIBUTION, None)
    if enabled is False:
        data[_ATTRIBUTION] = {**kept, **dict.fromkeys(_ATTRIBUTION_PARTS, "")}
    elif kept:
        data[_ATTRIBUTION] = kept
    else:
        data.pop(_ATTRIBUTION, None)


def _model_settings(data: dict) -> dict[str, dict]:
    stored = data.get(_MODEL_SETTINGS)
    return {model: entry for model, entry in stored.items() if isinstance(entry, dict)} if isinstance(stored, dict) else {}


def _compact_everywhere(data: dict, size: int | None) -> None:
    """Sets the size every model compacts at, dropping the ones set for a single model."""
    if size is None and _COMPACT_WINDOW not in data:
        return
    data.pop(_COMPACT_WINDOW, None)
    if size is not None:
        data[_COMPACT_WINDOW] = size
    for model, entry in _model_settings(data).items():
        entry.pop(_COMPACT_WINDOW, None)
        if not entry:
            del data[_MODEL_SETTINGS][model]
    if data.get(_MODEL_SETTINGS) == {}:
        del data[_MODEL_SETTINGS]


def _env_of(data: Mapping[str, Any]) -> Mapping[str, Any]:
    declared = data.get(_ENV)
    return declared if isinstance(declared, dict) else {}


def _sharing_in(env: Mapping[str, Any]) -> str:
    if env.get(_ESSENTIAL_VAR):
        return "essential"
    if env.get(_TELEMETRY_VAR) or str(env.get(_DO_NOT_TRACK_VAR) or "").strip().lower() in _SWITCHED_ON:
        return "no_telemetry"
    return "full"


def _shared_level(data: dict) -> str:
    return _sharing_in(_env_of(data))


def _share(data: dict, level: str | None) -> None:
    for name in (_ESSENTIAL_VAR, _TELEMETRY_VAR, _DO_NOT_TRACK_VAR):
        discard(data, f"{_ENV}.{name}")
    if level in _LEVEL_VARS:
        assign(data, f"{_ENV}.{_LEVEL_VARS[level]}", "1")


def _inherited_level() -> str | None:
    level = _sharing_in(os.environ)
    return None if level == "full" else level


def _reports_errors(data: dict) -> bool:
    return not _env_of(data).get(_ERROR_REPORTING_VAR)


def _report_errors(data: dict, enabled: bool | None) -> None:
    if enabled is False:
        assign(data, f"{_ENV}.{_ERROR_REPORTING_VAR}", "1")
    else:
        discard(data, f"{_ENV}.{_ERROR_REPORTING_VAR}")


def _inherited_reports() -> bool | None:
    return False if os.environ.get(_ERROR_REPORTING_VAR) else None


def _switch(name: str) -> tuple[Callable[[dict], bool], Callable[[dict, bool | None], None]]:
    def read(data: dict) -> bool:
        return str(_env_of(data).get(name) or "").strip().lower() in _SWITCHED_ON

    def write(data: dict, enabled: bool | None) -> None:
        if enabled:
            assign(data, f"{_ENV}.{name}", "1")
        else:
            discard(data, f"{_ENV}.{name}")

    return read, write


_TODO_TOOLS_READ, _TODO_TOOLS_WRITE = _switch(_TODO_TOOLS_VAR)
_CODE_MODE_READ, _CODE_MODE_WRITE = _switch(CODE_MODE_VAR)


SETTINGS: dict[str, CliSettingDef] = {
    "retention_days": CliSettingDef(
        json_key="cleanupPeriodDays",
        default=30,
        type=int,
        description="Days a chat is kept before the CLI deletes its transcript",
        minimum=1,
        maximum=MAX_SAFE_INTEGER,
    ),
    "output_style": CliSettingDef(
        json_key="outputStyle",
        default=_DEFAULT_STYLE,
        type=str,
        description="Voice Claude answers in, from the styles the CLI reports",
        unset_by=_DEFAULT_STYLE,
    ),
    "instruction_files": CliSettingDef(
        json_key=_AGENTS_MD_OPTION,
        default="",
        type=str,
        description="Which project instructions Claude reads: CLAUDE.md, AGENTS.md or both; empty follows the CLI's own choice",
        choices=_INSTRUCTION_FILES,
    ),
    "todo_tools": CliSettingDef(
        json_key=f"{_ENV}.{_TODO_TOOLS_VAR}",
        default=False,
        type=bool,
        description="Expose the task-tracking tools, which recent models otherwise omit to save context",
        unset_by=False,
        read=_TODO_TOOLS_READ,
        write=_TODO_TOOLS_WRITE,
    ),
    "code_mode": CliSettingDef(
        json_key=f"{_ENV}.{CODE_MODE_VAR}",
        default=False,
        type=bool,
        description="Claude writes JavaScript that calls its tools, MCP ones included, instead of calling them one by one",
        unset_by=False,
        read=_CODE_MODE_READ,
        write=_CODE_MODE_WRITE,
    ),
    "chat_language": CliSettingDef(
        json_key="language",
        default="",
        type=str,
        description="Language Claude replies in, by name; empty follows the conversation",
    ),
    "always_thinking": CliSettingDef(
        json_key="alwaysThinkingEnabled",
        default=False,
        type=bool,
        description="Think before every reply instead of only when the task calls for it",
    ),
    "auto_compact": CliSettingDef(
        json_key="autoCompactEnabled",
        default=True,
        type=bool,
        description="Compact a conversation on its own when it fills the context window",
    ),
    "auto_compact_window": CliSettingDef(
        json_key=_COMPACT_WINDOW,
        default=None,
        type=int,
        description="Context size, in tokens, at which a conversation compacts on every model; unset lets Claude Code pick per model, near 400K on 1M models",
        minimum=100_000,
        maximum=1_000_000,
        write=_compact_everywhere,
    ),
    "precompute_compact": CliSettingDef(
        json_key="precomputeCompactionEnabled",
        default=True,
        type=bool,
        description="Prepare the compaction summary in the background before the context window fills; spends a bit more of the plan",
    ),
    "remote_control": CliSettingDef(
        json_key="remoteControlAtStartup",
        default=None,
        type=bool,
        description="Let a session started here be taken over from claude.ai",
    ),
    "co_authored": CliSettingDef(
        json_key=_ATTRIBUTION,
        default=True,
        type=bool,
        description="Add the Co-Authored-By trailer to the commits and pull requests Claude writes",
        unset_by=True,
        read=_attributed,
        write=_attribute,
    ),
    "session_upload": CliSettingDef(
        json_key="autoUploadSessions",
        default=None,
        type=bool,
        description="Upload session transcripts to Anthropic",
    ),
    "data_sharing": CliSettingDef(
        json_key=_ENV,
        default="full",
        type=str,
        description="How much the CLI sends to Anthropic besides the conversations",
        unset_by="full",
        read=_shared_level,
        write=_share,
        choices=DATA_SHARING_LEVELS,
        inherited=_inherited_level,
    ),
    "error_reports": CliSettingDef(
        json_key=f"{_ENV}.{_ERROR_REPORTING_VAR}",
        default=True,
        type=bool,
        description="Send the CLI's error reports to Anthropic",
        unset_by=True,
        read=_reports_errors,
        write=_report_errors,
        inherited=_inherited_reports,
    ),
    "subagent_effort": CliSettingDef(
        json_key="env.CLAUDE_CODE_SUBAGENT_EFFORT",
        default="",
        type=str,
        description="Effort a subagent runs at when its own definition names none; empty follows the chat's",
    ),
    "block_outside_writes": CliSettingDef(
        json_key="permissions.blockWritesOutsideWorkingDirectories",
        default=False,
        type=bool,
        description="Refuse to create or edit files outside the working directories, in every permission mode",
        unset_by=False,
    ),
}


def lookup(data: dict, key: str) -> Any:
    *parents, leaf = key.split(".")
    for part in parents:
        data = data.get(part)
        if not isinstance(data, dict):
            return None
    return data.get(leaf)


def assign(data: dict, key: str, value: Any) -> None:
    *parents, leaf = key.split(".")
    for part in parents:
        child = data.get(part)
        if not isinstance(child, dict):
            child = data[part] = {}
        data = child
    data[leaf] = value


def discard(data: dict, key: str) -> None:
    *parents, leaf = key.split(".")
    chain = [data]
    for part in parents:
        child = chain[-1].get(part)
        if not isinstance(child, dict):
            return
        chain.append(child)
    chain[-1].pop(leaf, None)
    for depth in range(len(parents), 0, -1):
        if chain[depth]:
            return
        chain[depth - 1].pop(parents[depth - 1], None)


def _path() -> Path:
    return accounts.primary_dir() / _SETTINGS_FILE


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(data: dict) -> None:
    files.write_json(_path(), data)


def _valid(value: Any, expected: type) -> bool:
    return isinstance(value, expected) and (expected is bool or not isinstance(value, bool))


def _model_windows(data: dict) -> dict[str, Any]:
    return {model: entry.get(_COMPACT_WINDOW) for model, entry in _model_settings(data).items() if _COMPACT_WINDOW in entry}


def model_windows() -> dict[str, Any]:
    """The auto-compact sizes set for one model each, by model id."""
    return _model_windows(_read())


def compact_basis() -> str:
    """The settings the CLI's auto-compact threshold follows, as one comparable string."""
    data = _read()
    return json.dumps([data.get("autoCompactEnabled"), data.get(_COMPACT_WINDOW), _model_windows(data)], sort_keys=True)


def _stored(data: dict, defn: CliSettingDef) -> Any:
    value = defn.read(data) if defn.read else lookup(data, defn.json_key)
    return value if _valid(value, defn.type) else None


def declared_marketplaces() -> dict[str, dict]:
    declared = _read().get("extraKnownMarketplaces")
    if not isinstance(declared, dict):
        return {}
    return {name: entry for name, entry in declared.items() if isinstance(entry, dict)}


def declare_auto_update(name: str, enabled: bool) -> None:
    data = _read()
    declared = data.get("extraKnownMarketplaces")
    if not isinstance(declared, dict) or not isinstance(declared.get(name), dict):
        return
    declared[name] = {**declared[name], "autoUpdate": enabled}
    _write(data)


def theme() -> str | None:
    value = _read().get("theme")
    return value if isinstance(value, str) else None


def env() -> dict[str, str]:
    declared = _read().get("env")
    return {name: value for name, value in declared.items() if isinstance(value, str)} if isinstance(declared, dict) else {}


def _plugin_configs() -> dict[str, Any]:
    configs = _read().get("pluginConfigs")
    return configs if isinstance(configs, dict) else {}


def plugin_options(plugin: str) -> dict[str, Any]:
    found = _plugin_configs().get(plugin)
    options = found.get("options") if isinstance(found, dict) else None
    return options if isinstance(options, dict) else {}


def configured_plugins() -> set[str]:
    return {plugin for plugin in _plugin_configs() if plugin_options(plugin)}


def get(key: str) -> Any:
    if key not in SETTINGS:
        raise KeyError(key)
    stored = _stored(_read(), SETTINGS[key])
    return SETTINGS[key].default if stored is None else stored


def describe() -> dict[str, dict]:
    data = _read()
    stored = {key: _stored(data, defn) for key, defn in SETTINGS.items()}
    return {
        key: {
            "effective": defn.default if stored[key] is None else stored[key],
            "default": defn.default,
            "configured": stored[key] is not None,
            "description": defn.description,
            "minimum": defn.minimum,
            "maximum": defn.maximum,
            "choices": list(defn.choices),
            "inherited": defn.inherited() if defn.inherited else None,
        }
        for key, defn in SETTINGS.items()
    }


def _apply(key: str, value: Any) -> None:
    if key not in SETTINGS:
        raise KeyError(key)
    defn = SETTINGS[key]
    blank = value is None or value == defn.unset_by or (defn.type is str and value == "")
    if not blank:
        if not _valid(value, defn.type):
            raise ValueError(f"{key} expects {defn.type.__name__}")
        if defn.choices and value not in defn.choices:
            raise ValueError(f"{key} expects one of {', '.join(defn.choices)}")
        if defn.minimum is not None and value < defn.minimum:
            raise ValueError(f"{key} must be at least {defn.minimum}")
        if defn.maximum is not None and value > defn.maximum:
            raise ValueError(f"{key} must be at most {defn.maximum}")
    data = _read()
    if defn.write:
        defn.write(data, None if blank else value)
    elif not blank:
        assign(data, defn.json_key, value)
    elif value is None or _valid(lookup(data, defn.json_key), defn.type):
        discard(data, defn.json_key)
    _write(data)


def set(key: str, value: Any) -> None:
    _apply(key, value)
    settings_store.announce()


def reset() -> None:
    for key in SETTINGS:
        _apply(key, None)
    settings_store.announce()
