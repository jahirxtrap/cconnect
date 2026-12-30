import asyncio
import re
import time
import unicodedata

from mcps.components import CAPABILITY as COMPONENTS
from mcps.definition import Definition, reply
from services import accounts, sessions, todos
from services.chat_list import LOCKED, hub
from services.usage import CAPABILITY as USAGE_BARS
from services.usage import bar_blocks, usage_data, window_line
lazy from services.live_sessions import RELOAD_COUNTS

SESSION_KIND = "session"
RELOAD_KINDS = ["plugins", "skills", SESSION_KIND]
HISTORY_MATCHES = 10
HISTORY_NEIGHBOURS = 5
HISTORY_LATEST = 10
HISTORY_MAX = 100
HISTORY_CHARS = 2000
HISTORY_EXCERPT = 280
WORKED_FILES = 40

COMPACT = Definition(
    "compact",
    "Compact this conversation: condense the history into a summary so the context window frees up."
    " Compaction starts as soon as the current turn ends, so call it and keep going — there is"
    " nothing to wait for. Use it when the user asks you to compact, and only then. What they want"
    " done once it is compacted goes in `then`, which gives you another turn for it.",
    {
        "type": "object",
        "properties": {
            "instructions": {
                "type": "string",
                "description": "What the user wants the summary to keep, in their own words.",
            },
            "then": {
                "type": "string",
                "description": "What to do after the compaction, whole: you start that turn with it and the summary.",
            },
        },
    },
    eager=True,
)

RELOAD = Definition(
    "reload",
    "Reload the plugins or the skills of this session right away, so the ones created, installed or edited"
    " during it can be used from this same turn; the user sees it in the chat. Use it after changing a"
    " plugin, a mod or an MCP server in this session, or when the user asks you to reload. Edits to"
    " settings.json, its hooks and env included, apply on their own.",
    {
        "type": "object",
        "properties": {
            "kind": {
                "type": "string",
                "enum": RELOAD_KINDS,
                "description": "plugins brings their commands, agents, hooks and MCP servers too and starts their mods"
                " again; skills only the skills; session restarts the CLI once this turn ends and no background task"
                " runs, for what it reads only when it starts, like its own version.",
            },
        },
        "required": ["kind"],
    },
    eager=True,
)

SESSION_INFO = Definition(
    "session_info",
    "What this very conversation is running on: its session id, working directory and project,"
    " the account with its email and plan, and the model, effort and permission mode in use. Call it"
    " when the user asks about the session itself, or when you need its id to read or act on this transcript.",
)

HISTORY = Definition(
    "history",
    "Messages of this conversation or of another chat, numbered in order, without the tool calls: the"
    " user's, yours and each compaction summary, before any compaction too. For this conversation, use"
    " it only when you truly don't remember something and it is no longer in your context, not to re-read"
    " what you can still see, and instead of reading the transcript file. For another chat or project, as"
    " when the user asks how work left running elsewhere is going, the reading starts with that chat's"
    " task list and the files it worked with; tell them in your own words. Search first with query (all"
    " its words, ignoring case and accents): each match comes as a short excerpt with its number and"
    " length. Then read only the message you need whole with around set to its number and limit 1, or its"
    " neighbours with around alone.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Words a message must hold, all of them."},
            "role": {
                "type": "string",
                "enum": ["user", "assistant", "summary"],
                "description": "Only the user's messages, your replies or the compaction summaries.",
            },
            "around": {"type": "integer", "description": "A message number from an earlier call. Reads the ones next to it."},
            "id": {"type": "string", "description": "The id of a `<reply-to>`. Reads that message, or that change to a file, whole."},
            "limit": {
                "type": "integer",
                "description": (
                    f"How many to return: {HISTORY_MATCHES} matches with query, {HISTORY_NEIGHBOURS} with around,"
                    f" {HISTORY_LATEST} otherwise, at most {HISTORY_MAX}. With 1 the message comes whole instead"
                    f" of as an excerpt or cut at {HISTORY_CHARS} characters."
                ),
            },
            "session": {
                "type": "string",
                "description": "Another chat, by its session id. This conversation when left out.",
            },
            "project": {
                "type": "string",
                "description": "Another project or one of its chats, as the user named it: a folder name, a path"
                " or words of a chat's title. Reads that chat, or the project's latest one.",
            },
        },
    },
    eager=True,
)

USAGE = Definition(
    "usage",
    "How much of the user's Claude plan is spent: percentage per limit window and when each one"
    " resets. Call it when they ask about their usage or how much they have left; the chat also"
    " shows the bars, so answer briefly on top of them.",
)


def _folded(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(char))


def _folded_map(text: str) -> tuple[str, list[int]]:
    folded: list[str] = []
    origin: list[int] = []
    for at, char in enumerate(text):
        piece = _folded(char)
        folded.append(piece)
        origin.extend([at] * len(piece))
    return "".join(folded), origin


def _excerpt(text: str, words: list[str]) -> str:
    flat = " ".join(text.split())
    if len(flat) <= HISTORY_EXCERPT:
        return flat
    folded, origin = _folded_map(flat)
    hits = [[origin[found.start()] for found in re.finditer(re.escape(word), folded)] for word in words]
    reach = HISTORY_EXCERPT // 2
    spots = [*found for found in hits] or [0]
    centre = max(spots, key=lambda at: (sum(any(abs(spot - at) <= reach for spot in found) for found in hits), -at))
    start = max(0, min(centre - HISTORY_EXCERPT // 3, len(flat) - HISTORY_EXCERPT))
    end = start + HISTORY_EXCERPT
    if start:
        start = flat.find(" ", start, centre) + 1 or start
    if end < len(flat) and flat.rfind(" ", centre, end) > centre:
        end = flat.rfind(" ", centre, end)
    return f"{'…' if start else ''}{flat[start:end]}{'…' if end < len(flat) else ''}"


def _history_window(rows: list[dict], args: dict) -> tuple[list[int], str, list[str]]:
    if args.get("id"):
        return [index for index, row in enumerate(rows) if row.get("uuid") == args["id"]], "", []
    words = _folded(args.get("query") or "").split()
    around = args.get("around")
    near = isinstance(around, int)
    asked = args.get("limit")
    default = HISTORY_NEIGHBOURS if near else HISTORY_MATCHES if words else HISTORY_LATEST
    limit = max(1, min(asked if isinstance(asked, int) else default, HISTORY_MAX))
    role = args.get("role")
    picked = [
        index
        for index, row in enumerate(rows)
        if (not role or row["role"] == role) and all(word in _folded(row["text"]) for word in words)
    ]
    if near:
        start = max(0, min(around - 1 - limit // 2, len(rows) - limit))
        return [index for index in picked if start <= index < start + limit], "", []
    shown = picked[-limit:]
    if not words or not shown or limit == 1:
        return shown, "", []
    lead = (
        f"{len(picked)} messages match, showing the last {len(shown)} as excerpts."
        " Read one whole with around set to its number and limit 1."
    )
    return shown, lead, words


def _history_text(rows: list[dict], shown: list[int], lead: str, whole: bool, words: list[str]) -> str:
    blocks = [lead] if lead else []
    for index in shown:
        row = rows[index]
        stamp = time.strftime("%d/%m %H:%M", time.localtime(row["ts"] / 1000)) if row["ts"] else ""
        text = row["text"]
        if whole:
            body = text
        elif words:
            body = _excerpt(text, words)
        elif len(text) > HISTORY_CHARS:
            body = f"{text[:HISTORY_CHARS]}… (+{len(text) - HISTORY_CHARS} chars)"
        else:
            body = text
        blocks.append(f"#{index + 1} {row['role']} {stamp} · {len(text)} chars\n{body}")
    return "\n\n".join(blocks) or "No messages match."


def _chat_of(reference: str, locked: str | None) -> tuple[str, str | None] | None:
    """The project and, when a chat title matched, the chat a reference names."""
    needle = reference.strip().lower()
    if not needle:
        return None
    projects = hub.projects(locked)
    for project in projects:
        if (project.get("project_key") or "").lower() == needle:
            return project["project_key"], None
    for project in projects:
        if needle in (project.get("path") or "").lower():
            return project["project_key"], None
    titled = [chat for chat in hub.sessions(locked) if needle in (chat.get("title") or "").lower()]
    if not titled:
        return None
    best = max(titled, key=lambda chat: chat.get("last_active") or 0)
    return best["project_key"], best["session_id"]


def _target(args: dict, current: dict) -> tuple[str, str] | str:
    """The project and chat a history call reads, or why there is none."""
    locked = current.get("locked_project")
    if args.get("project"):
        found = _chat_of(str(args["project"]), locked)
        session = (found[1] or sessions.latest_session(found[0], current.get("session_id"))) if found else None
        limits = f" {LOCKED}" if locked else ""
        return (found[0], session) if found and session else f"No project or chat matches '{args['project']}'.{limits}"
    session = args.get("session") or current.get("session_id")
    if not session or not current.get("cwd"):
        return "No conversation yet."
    listed = next((chat for chat in hub.sessions() if chat.get("session_id") == session), None)
    if locked and session != current.get("session_id") and (listed or {}).get("project_key") != locked:
        return f"That chat is not of this project. {LOCKED}"
    return (listed["project_key"] if listed else sessions.project_key_for(current["cwd"])), session


def _work(project_key: str, session_id: str) -> str:
    tasks = sessions.chat_tasks(project_key, session_id) or todos.load(session_id)
    files = sessions.worked_files(project_key, session_id)
    parts = []
    if tasks:
        parts.append("Tasks:\n" + "\n".join(f"- [{task.get('status', '?')}] {task.get('content', '')}" for task in tasks))
    if files:
        shown = files[:WORKED_FILES]
        more = f"\n(+{len(files) - len(shown)} more)" if len(files) > len(shown) else ""
        parts.append("Files it worked with:\n" + "\n".join(shown) + more)
    return "\n\n".join(parts)


def make_tools(context: dict) -> list:
    tools = []
    request_compact = context.get("request_compact")
    reload_session = context.get("reload")
    emit = context.get("emit")
    account = context.get("account")
    info = context.get("session_info")
    capabilities = context.get("capabilities") or ()
    locale = context.get("locale")
    on_provider = bool(accounts.provider_for(account))

    if info is not None:
        @SESSION_INFO
        async def session_info(args):
            current = info() or {}
            cwd = current.get("cwd")
            lines = [f"{key}: {value}" for key, value in current.items() if value]
            if cwd:
                lines.append(f"project: {sessions.project_key_for(cwd)}")
            return reply("\n".join(lines) or "No session yet.")

        tools.append(session_info)

        @HISTORY
        async def history(args):
            current = info() or {}
            target = await asyncio.to_thread(_target, args, current)
            if isinstance(target, str):
                return reply(target)
            project_key, session = target
            rows = await asyncio.to_thread(sessions.conversation_in, project_key, session)
            if not rows:
                return reply("No transcript for that chat.")
            shown, lead, words = _history_window(rows, args)
            if args.get("id") and not shown:
                change = await asyncio.to_thread(sessions.quoted_change, project_key, session, args["id"])
                return reply(change or "No messages match.")
            text = _history_text(rows, shown, lead, args.get("limit") == 1 or bool(args.get("id")), words)
            browsing = args.get("query") or args.get("id") or isinstance(args.get("around"), int)
            if session == current.get("session_id") or browsing:
                return reply(text)
            work = await asyncio.to_thread(_work, project_key, session)
            return reply(f"{work}\n\n{text}" if work else text)

        tools.append(history)

    if request_compact is not None:
        @COMPACT
        async def compact(args):
            then = str(args.get("then") or "").strip()
            request_compact(" ".join((args.get("instructions") or "").split()), then)
            after = ", and the one after it is for what you left: end this one now" if then else ""
            return reply(f"Compaction will start when this turn ends{after}.")

        tools.append(compact)

    if reload_session is not None:
        @RELOAD
        async def reload(args):
            kind = args.get("kind")
            if kind not in RELOAD_KINDS:
                return reply(f"kind is {' or '.join(RELOAD_KINDS)}.")
            report = await reload_session(kind)
            if kind == SESSION_KIND:
                if report and report.get("pending"):
                    return reply("The CLI restarts as soon as this turn ends and no background task runs.")
                return reply("The CLI could not be restarted." if report and report.get("failed") else "The CLI restarted.")
            if not report or not report.get("resident") or report.get("failed"):
                return reply(f"The {kind} could not be reloaded.")
            counts = ", ".join(f"{report[name]} {name.replace('_', ' ')}" for name in RELOAD_COUNTS if name in report)
            errors = f" with {report['errors']} errors" if report.get("errors") else ""
            loaded = f": {counts}" if counts else ""
            return reply(f"Reloaded the {kind}{errors}{loaded}.")

        tools.append(reload)

    if on_provider:
        return tools

    @USAGE
    async def usage(args):
        data = await usage_data(account, language=locale)
        if "error" in data:
            return reply(data["error"])
        windows = data.get("windows") or []
        if emit is not None and USAGE_BARS in capabilities and windows:
            await emit({"type": "usage", **data})
        elif emit is not None and COMPONENTS in capabilities and windows:
            await emit({"type": "component", "blocks": bar_blocks(windows)})
        lines = [f"Plan: {data['plan']}"] if data.get("plan") else []
        lines += [window_line(win) for win in windows]
        return reply("\n".join(lines) or "No usage data available.")

    tools.append(usage)
    return tools
