"""Auto-discovers tools from sibling modules and assembles the cconnect MCP server.
Drop a new .py file here exposing `make_tools(context)` and it's picked up on next
backend start — no manual registration. It gets built fresh on every turn, and
returns an empty list to hide its tools from turns it can't serve.

`mcp_disabled` (a settings list of tool names) hides tools from Claude without
touching this file, so a new tool needs no client change to become configurable."""

import functools
import importlib
import pkgutil
import re
from collections.abc import Iterable
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server

from mcps import components
from mcps.definition import ASKS_FIRST, SERVER, TOOL_PREFIX, Definition
lazy from services import settings_store

SETTING = "mcp_disabled"
OFFERED = "offered"
LIST_TOOLS = "tools/list"
ALWAYS_LOAD = "anthropic/alwaysLoad"
NEEDS_PERSON = "anthropic/requiresUserInteraction"

_FIRST_SENTENCE = re.compile(r"\s*(.+?[.!?])(?:\s|$)", re.DOTALL)
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
_NAMED_TOOL = re.compile(rf"{SERVER}(?:__|_|\.|/|: ?| - )([a-z][a-z0-9_]*)", re.IGNORECASE)


def _tool_name(tool: Any) -> str:
    return getattr(tool, "name", None) or getattr(tool, "__name__", "")


def _tool_summary(tool: Any) -> str:
    """The opening sentence of the tool's description."""
    text = getattr(tool, "description", "") or ""
    match = _FIRST_SENTENCE.match(text)
    return " ".join((match.group(1) if match else text).split())


def _tool_opening(tool: Any) -> str:
    text = (getattr(tool, "description", "") or "").strip()
    return " ".join(_PARAGRAPH_BREAK.split(text, 1)[0].split())


_MODULE_NAMES = tuple(info.name for info in pkgutil.iter_modules(__path__))


@functools.cache
def _modules() -> tuple[Any, ...]:
    return tuple(importlib.import_module(f"{__name__}.{name}") for name in _MODULE_NAMES)


@functools.cache
def _definitions() -> frozendict[str, Definition]:
    return frozendict(
        (value.name, value)
        for module in _modules()
        for value in vars(module).values()
        if isinstance(value, Definition)
    )


def _own(tool: str) -> Definition | None:
    return _definitions().get(tool.removeprefix(TOOL_PREFIX)) if tool.startswith(TOOL_PREFIX) else None


def terminal_markdown(tool: str, args: dict, result: str, project_key: str) -> str | None:
    """A tool call as the Markdown a terminal draws, or None to leave the CLI's own."""
    definition = _own(tool)
    return definition.terminal(args, result, project_key) if definition is not None and definition.terminal is not None else None


def handed_files(tool: str, args: dict, result: str, project_key: str) -> list[dict]:
    """The files a call of this tool that ran handed the user, shown as the chat's shared files block."""
    definition = _own(tool)
    return definition.files(args, result, project_key) if definition is not None and definition.files is not None else []


def files_only(tool: str) -> bool:
    """Whether a call of this tool shows only as the files it handed over, with no row of its own."""
    definition = _own(tool)
    return definition is not None and definition.files_only


def named_tool(*labels: Any) -> str | None:
    """The full name of the cconnect tool any of these labels names, as an agent titles a call."""
    tools = _definitions()
    for label in labels:
        found = _NAMED_TOOL.search(label) if isinstance(label, str) else None
        if found and found.group(1).lower() in tools:
            return f"{TOOL_PREFIX}{found.group(1).lower()}"
    return None


def standalone(tool: str) -> bool:
    """Whether a call of this tool shows as a row of its own, never folded among the steps around it."""
    definition = _own(tool)
    return definition is not None and definition.standalone


def row_name(tool: str) -> str:
    definition = _own(tool)
    return definition.row if definition is not None and definition.row else tool


def shown_args(tool: str, args: Any) -> Any:
    definition = _own(tool)
    return definition.shown(args) if definition is not None and definition.shown is not None and isinstance(args, dict) else args


def asked_first(tool: str, args: dict) -> dict | None:
    definition = _own(tool)
    return definition.asks(args) if definition is not None and definition.asks is not None else None


def _declared(tool: Any, definitions: dict[str, Definition], flag: str) -> bool:
    return bool(getattr(definitions.get(_tool_name(tool)), flag, False))


def _discover(context: dict) -> list[tuple[Any, Any]]:
    """Every tool a turn with this context exposes, paired with the module providing it."""
    collected: list[tuple[Any, Any]] = []
    for module in _modules():
        make_tools = getattr(module, "make_tools", None)
        collected.extend((module, tool) for tool in (make_tools(context) if make_tools else []))
    return collected


def _probe(capabilities: Iterable[str], cwd: str | None = None) -> dict:
    return {
        "request_compact": lambda *_args: None,
        "reload": lambda *_args: None,
        "session_info": lambda: {"cwd": cwd} if cwd else {},
        "emit": lambda *_args, **_kwargs: None,
        "ask_user": lambda *_args, **_kwargs: None,
        "account": None,
        "capabilities": list(capabilities),
    }


def needs_key(tool: str, args: Any) -> bool:
    if not tool.startswith(TOOL_PREFIX):
        return False
    name = tool[len(TOOL_PREFIX):]
    given = args if isinstance(args, dict) else {}
    return any(module.needs_key(name, given) for module in _modules() if hasattr(module, "needs_key"))


def disabled_tools() -> set[str]:
    raw = settings_store.get(SETTING) or ""
    definitions = _definitions()
    return {
        name.strip()
        for name in raw.split(",")
        if name.strip() and getattr(definitions.get(name.strip()), "configurable", True)
    }


def tool_specs(capabilities: Iterable[str] = ()) -> list[dict]:
    """Every tool the server can expose to a client with these capabilities."""
    specs: dict[str, dict] = {}
    definitions = _definitions()
    for module, tool in _discover(_probe([components.CAPABILITY, *capabilities])):
        name = _tool_name(tool)
        if name and name not in specs and getattr(definitions.get(name), "configurable", True):
            specs[name] = {
                "name": name,
                "description": _tool_summary(tool),
                "group": getattr(module, "GROUP", None),
                "group_description": getattr(module, "GROUP_SUMMARY", None),
            }
    return [specs[name] for name in sorted(specs)]


def tool_guides(capabilities: Iterable[str], cwd: str | None, in_app: bool = True, all_searched: bool = False) -> list[str]:
    hidden = disabled_tools()
    definitions = _definitions()
    context = {**_probe(capabilities, cwd), **({} if in_app else {"request_compact": None, "reload": None})}
    lines = []
    for _module, tool in _discover(context):
        name = _tool_name(tool)
        if name in hidden:
            continue
        if _declared(tool, definitions, "guide"):
            lines.append(f"- `{name}`: {_tool_opening(tool)}")
        elif all_searched and _declared(tool, definitions, "eager"):
            lines.append(f"- `{name}`: {_tool_summary(tool)}")
    return lines


def _mark(server: Any, marks: dict[str, set[str]]) -> None:
    entry = server.get_request_handler(LIST_TOOLS)

    async def listed(ctx: Any, params: Any) -> Any:
        result = await entry.handler(ctx, params)
        for item in result.tools:
            for mark, names in marks.items():
                if item.name in names:
                    item.meta = {**(item.meta or {}), mark: True}
        return result

    server.add_request_handler(LIST_TOOLS, entry.params_type, listed)


def build_cconnect_server(
    context: dict | None = None,
    exclude: Iterable[str] = (),
    only: Iterable[str] | None = None,
    eager: Iterable[str] | None = None,
) -> Any:
    hidden = disabled_tools() | set(exclude)
    wanted = None if only is None else set(only)

    def offered(name: str) -> bool:
        return name not in hidden and (wanted is None or name in wanted)

    collected = [(module, tool) for module, tool in _discover({**(context or {}), OFFERED: offered}) if offered(_tool_name(tool))]
    definitions = _definitions()
    config = create_sdk_mcp_server(name=SERVER, version="1.0.0", tools=[tool for _module, tool in collected])

    def declaring(flag: str) -> set[str]:
        return {_tool_name(tool) for _module, tool in collected if _declared(tool, definitions, flag)}

    _mark(config["instance"], {
        ALWAYS_LOAD: declaring("eager") if eager is None else set(eager),
        NEEDS_PERSON: declaring("asks") if (context or {}).get(ASKS_FIRST) else set(),
    })
    return config
