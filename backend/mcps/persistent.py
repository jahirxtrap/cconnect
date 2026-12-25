import asyncio

from mcps.definition import Definition, reply
from services import persistent_sessions as standing
from services import sessions
from services.chat_list import hub
from services.live_sessions import registry

TOOL = "persistent_sessions"
LIST = "list"
CLOSE = "close"
KEEP = "keep"
ACTIONS = [LIST, CLOSE, KEEP]
OTHERS = "others"
_IDLE_STATES = {None, "persistent"}
_MINUTE = 60
_MEGABYTE = 1024 * 1024

PERSISTENT_SESSIONS = Definition(
    TOOL,
    "The chats of this server whose Claude Code or agent process stays running between turns, and closing them to free"
    " the memory they take. list tells each one's memory, what it does and when it is set to close. close ends the"
    " process of this chat, or of the one in `chat`, as soon as it finishes what it is doing or `minutes` later; the"
    " conversation stays, and its next message starts a new process. keep calls off a close that was set. Use it when"
    " the user asks to close a persistent session now, in a while or once you finish, or to free memory. For this chat,"
    " call it and go on: it closes after your answer. Another chat needs the security key.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ACTIONS},
            "chat": {
                "type": "string",
                "description": f"close and keep: another chat, by its id or words of its title, or {OTHERS} for every one but this."
                " Leave it out for this chat.",
            },
            "minutes": {"type": "number", "description": "close: how long to wait first. Left out, it closes once the chat is free."},
            "stop_tasks": {
                "type": "boolean",
                "description": "close: do not wait for its background tasks, which end with the process. Left out, it closes when they end.",
            },
        },
        "required": ["action"],
    },
)


def needs_key(name: str, args: dict) -> bool:
    return name == TOOL and args.get("action") != LIST and bool(args.get("chat"))


def _holding(own) -> list:
    locked = own.state.locked_project if own is not None else None
    return [
        chat for chat in registry.live()
        if chat.holds_process and (chat is own or locked in (None, sessions.project_key_for(chat.state.cwd or "")))
    ]


def _titles() -> dict[str, str]:
    return {item["session_id"]: item.get("title") or item.get("preview") or "" for item in hub.sessions() if item.get("session_id")}


def _named(chat, titles: dict[str, str]) -> str:
    session_id = chat.state.session_id
    return f"{titles.get(session_id) or 'Untitled chat'} (id {session_id})"


def _targets(given: str, own, titles: dict[str, str]) -> list | str:
    """The chats a call names, or why there are none."""
    if not given:
        return [own] if own is not None and own.holds_process else "This chat keeps no process running."
    others = [chat for chat in _holding(own) if chat is not own]
    if given == OTHERS:
        return others or "No other chat keeps a process running."
    words = given.lower().split()
    found = [chat for chat in _holding(own) if chat.state.session_id == given] or [
        chat for chat in others if all(word in titles.get(chat.state.session_id, "").lower() for word in words)
    ]
    if len(found) > 1:
        return "Several chats match; pass the id of one:\n" + "\n".join(f"- {_named(chat, titles)}" for chat in found)
    return found or f"No chat that keeps a process running matches '{given}'."


def _span(seconds: float) -> str:
    return f"{seconds / _MINUTE:.0f} min" if seconds >= _MINUTE else f"{seconds:.0f} s"


def _tasks(chat) -> int:
    return len(chat.background_tasks)


def _closing(chat) -> str:
    """When the close a chat has pending comes."""
    closing = chat.closing
    waits = [] if closing.due or closing.remaining < 1 else [f"in {_span(closing.remaining)}"]
    if chat.running:
        waits.append("once its turn ends")
    if _tasks(chat) and not closing.stops_tasks:
        waits.append(f"once its {_tasks(chat)} background tasks end")
    lost = f"; its {len(chat.scheduled_tasks)} scheduled tasks end with it" if chat.scheduled_tasks else ""
    return f"closes {', '.join(waits) or 'now'}{lost}"


async def _memory() -> dict[str, int]:
    from services import processes

    shown = await asyncio.to_thread(processes.snapshot, await processes.owners())
    return {item["session_id"]: item["memory"] for item in shown["items"] if item.get("session_id")}


async def _listing(own) -> str:
    chats, titles, memory = _holding(own), _titles(), await _memory()
    lines = []
    for chat in chats:
        taken = memory.get(chat.state.session_id)
        facts = [
            "this chat" if chat is own else "",
            f"agent {chat.agent.agent_id}" if chat.agent is not None else "",
            "idle" if chat.activity in _IDLE_STATES else chat.activity,
            f"{_tasks(chat)} background tasks" if _tasks(chat) else "",
            f"{len(chat.scheduled_tasks)} scheduled tasks" if chat.scheduled_tasks else "",
            f"{taken / _MEGABYTE:.0f} MB" if taken else "",
            _closing(chat) if chat.closing is not None else "",
        ]
        lines.append(f"- {_named(chat, titles)}: {', '.join(fact for fact in facts if fact)}")
    return "\n".join(lines) or "No chat keeps a process running."


def make_tools(context: dict) -> list:
    info = context.get("session_info")
    if info is None or context.get("reload") is None or not standing.enabled():
        return []

    @PERSISTENT_SESSIONS
    async def persistent_sessions(args):
        action = args.get("action")
        own = registry.get_by_session((info() or {}).get("session_id"))
        if action == LIST:
            return reply(await _listing(own))
        if action not in ACTIONS:
            return reply(f"action is one of {', '.join(ACTIONS)}.", error=True)
        titles = _titles()
        chats = _targets(str(args.get("chat") or "").strip(), own, titles)
        if isinstance(chats, str):
            return reply(chats, error=True)
        if action == KEEP:
            kept = [chat for chat in chats if chat.cancel_close()]
            return reply("\n".join(f"- {_named(chat, titles)}: stays open" for chat in kept) or "None of them was set to close.")
        delay = max(float(args.get("minutes") or 0), 0) * _MINUTE
        for chat in chats:
            chat.close_later(delay, args.get("stop_tasks") is True)
        return reply("\n".join(f"- {_named(chat, titles)}: {_closing(chat)}" for chat in chats))

    return [persistent_sessions]
