import asyncio

from mcps.definition import Definition, reply
from services import claude_assets, claude_manage, mcp_remote, plugin_updates

GROUP = "extensions"
GROUP_SUMMARY = "Install, update and turn on or off Claude Code's plugins, marketplaces, MCP servers and skills, as the app's Claude screen does."

PLUGIN = "plugin"
MARKETPLACE = "marketplace"
MCP = "mcp"
SKILL = "skill"
KINDS = [PLUGIN, MARKETPLACE, MCP, SKILL]

INSTALL = "install"
UPDATE = "update"
ADD = "add"
REMOVE = "remove"
ENABLE = "enable"
DISABLE = "disable"
ACTIONS_BY_KIND = {
    PLUGIN: [INSTALL, "uninstall", ENABLE, DISABLE, UPDATE],
    MARKETPLACE: [ADD, REMOVE, UPDATE],
    MCP: [ADD, REMOVE, ENABLE, DISABLE],
    SKILL: [INSTALL],
}
ACTIONS = list(dict.fromkeys(*actions for actions in ACTIONS_BY_KIND.values()))

_HELD = "Chats in a turn, this one included, reload once their turn ends; reload brings it to this chat now."
_TEXT = {"type": "string"}
_KIND = {"type": "string", "enum": KINDS}

EXTENSION_LIST = Definition(
    "extension_list",
    "What Claude Code has installed of one kind, as the app's Claude screen lists it: plugins as name@marketplace "
    "with their version, the newer one their marketplace offers and whether they are on; marketplaces with their "
    "source; MCP servers with where they come from and whether they are on; skills with the plugin each comes from.",
    {"type": "object", "properties": {"kind": _KIND}, "required": ["kind"]},
)

EXTENSION_MANAGE = Definition(
    "extension_manage",
    "Install, update, turn on or off and remove Claude Code's plugins, marketplaces, MCP servers and skills, as the "
    "app's Claude screen does. Use it rather than the claude command in your shell: it goes through the app's own "
    "queue, so the Claude screen follows it and the running chats reload.\n\n"
    "plugin takes install, uninstall, enable, disable and update; marketplace add, remove "
    "and update; mcp add, remove, enable and disable; skill install. Most take one name or several. plugin update "
    "without names is the Claude screen's Update all: it updates every installed plugin, each fetching its "
    "marketplace's latest version, and reloads the chats once at the end if any changed; marketplace update without "
    "names refreshes every marketplace's catalog. Plugin updates run one after another in the "
    "server's queue, which the Claude screen shows as it goes. Running chats reload their plugins and skills once "
    "their turn ends; an MCP server just added reaches this chat with reload, and the others when their Claude Code "
    "process starts again.",
    {
        "type": "object",
        "properties": {
            "kind": _KIND,
            "action": {"type": "string", "enum": ACTIONS},
            "names": {
                "type": "array",
                "items": _TEXT,
                "description": "The ones to act on, as extension_list shows them: plugins as name@marketplace. mcp add: the new server's name.",
            },
            "source": {
                "type": "string",
                "description": "plugin install: a plugin folder on this machine, by absolute path, instead of names. marketplace "
                "add: owner/repo on GitHub, a git URL or a folder. skill install: owner/repo on GitHub or an https git URL.",
            },
            "path": {"type": "string", "description": "skill install: the folder holding SKILL.md, left out for the repository's root."},
            "ref": {"type": "string", "description": "skill install: the branch or tag, left out for the default branch."},
            "config": {
                "type": "object",
                "description": "mcp add: the entry .mcp.json holds, command with args and env, or url with type (http or sse) and headers.",
                "properties": {
                    "command": _TEXT,
                    "args": {"type": "array", "items": _TEXT},
                    "env": {"type": "object", "additionalProperties": _TEXT},
                    "url": _TEXT,
                    "type": _TEXT,
                    "headers": {"type": "object", "additionalProperties": _TEXT},
                },
            },
        },
        "required": ["kind", "action"],
    },
    guide=True,
)


def _state(enabled: bool) -> str:
    return "on" if enabled else "off"


def _plugin_line(plugin: dict) -> str:
    newer = f", {plugin['latest']} available" if plugin.get("latest") else ""
    named = " ".join(filter(None, [claude_assets.plugin_id(plugin), plugin.get("version")]))
    return f"{named} ({_state(plugin.get('enabled'))}{newer})"


async def _listed(kind: str, cwd: str | None) -> list[str]:
    if kind == PLUGIN:
        return list(map(_plugin_line, await asyncio.to_thread(claude_assets.listed_plugins)))
    if kind == MARKETPLACE:
        return [": ".join(filter(None, [entry["name"], entry.get("repo")])) for entry in claude_assets.list_marketplaces()]
    if kind == MCP:
        servers = await asyncio.to_thread(claude_assets.list_mcp_servers, cwd, mcp_remote.held_urls())
        return [f"{entry['name']} ({entry['source']}, {entry['type']}, {_state(entry['enabled'])}): {entry['detail']}" for entry in servers]
    skills = await asyncio.to_thread(claude_assets.list_skills)
    return [f"{skill['name']} ({skill.get('plugin') or 'user'}, {_state(skill['enabled'])})" for skill in skills]


def _line(name: str, result: dict, unchanged: str) -> str:
    if not result.get("ok"):
        return f"{name}: failed. {result.get('message') or ''}".rstrip()
    if unchanged and not result.get("changed", True):
        return f"{name}: {unchanged}"
    return f"{name}: {result.get('message') or 'done'}"


def _report(results: dict[str, dict], unchanged: str = "", held: bool = False) -> dict:
    lines = [_line(name, result, unchanged) for name, result in results.items()]
    if held or any(result.get("held") for result in results.values()):
        lines.append(_HELD)
    return reply("\n".join(lines), error=not any(result.get("ok") for result in results.values()))


def _missing(what: str) -> dict:
    return reply(f"Pass {what}.", error=True)


async def _plugins(action: str, names: list[str], source: str) -> dict:
    if action == INSTALL and source:
        return _report({source: await claude_manage.add_local_plugin(source)})
    if action == UPDATE and not names:
        done = await plugin_updates.updates.update_all(wait=True)
        moved = {name: result for name, result in done["results"].items() if not result.get("ok") or result.get("changed", True)}
        if not moved:
            return reply("Every plugin is up to date.")
        return _report(moved, "already up to date", done["held"])
    if action == UPDATE:
        return _report(await plugin_updates.updates.run(names), "already up to date")
    if not names:
        return _missing("names as name@marketplace")
    return _report({name: await plugin_updates.updates.act(action, name) for name in names})


async def _marketplaces(action: str, names: list[str], source: str) -> dict:
    if action == ADD:
        return _report({source: await plugin_updates.updates.marketplace(action, source)}) if source else _missing("source")
    if action == UPDATE and not names:
        return _report({"marketplaces": await plugin_updates.updates.refresh_marketplaces()})
    if not names:
        return _missing("names")
    return _report({name: await plugin_updates.updates.marketplace(action, name) for name in names})


async def _mcp_servers(action: str, names: list[str], config: dict) -> dict:
    if not names:
        return _missing("names")
    if action == ADD:
        if len(names) != 1 or not (config.get("command") or config.get("url")):
            return _missing("one name and a config with command or url")
        return _report({names[0]: await asyncio.to_thread(claude_manage.mcp_add_config, names[0], config)})
    if action == REMOVE:
        return _report({name: await asyncio.to_thread(claude_manage.mcp_remove, name) for name in names})
    enabled = action == ENABLE
    return _report({name: await asyncio.to_thread(claude_manage.mcp_set_enabled, name, enabled) for name in names})


async def _skill(source: str, path: str, ref: str) -> dict:
    if not source:
        return _missing("source")
    return _report({source: await claude_manage.install_skill(source, path, ref)})


def make_tools(context: dict) -> list:
    session_info = context.get("session_info")

    def cwd() -> str | None:
        return ((session_info() or {}).get("cwd") if session_info else None) or None

    @EXTENSION_LIST
    async def extension_list(args):
        kind = args.get("kind")
        if kind not in KINDS:
            return reply(f"kind is one of {', '.join(KINDS)}.", error=True)
        return reply("\n".join(await _listed(kind, cwd())) or f"No {kind} is installed.")

    @EXTENSION_MANAGE
    async def extension_manage(args):
        kind = args.get("kind")
        action = args.get("action")
        if action not in ACTIONS_BY_KIND.get(kind, []):
            allowed = ", ".join(ACTIONS_BY_KIND[kind]) if kind in KINDS else None
            return reply(f"{kind} takes {allowed}." if allowed else f"kind is one of {', '.join(KINDS)}.", error=True)
        names = [name.strip() for name in args.get("names") or [] if isinstance(name, str) and name.strip()]
        source = (args.get("source") or "").strip()
        if kind == PLUGIN:
            return await _plugins(action, names, source)
        if kind == MARKETPLACE:
            return await _marketplaces(action, names, source)
        if kind == MCP:
            config = args.get("config") if isinstance(args.get("config"), dict) else {}
            return await _mcp_servers(action, names, config)
        return await _skill(source, args.get("path") or "", args.get("ref") or "")

    return [extension_list, extension_manage]
