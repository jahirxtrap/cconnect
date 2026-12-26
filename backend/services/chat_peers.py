"""Messages between chats: which one a name reaches, and starting the ones with no process running."""

import asyncio
import re
import time
from collections import Counter, deque
from dataclasses import dataclass
from typing import Any, Callable, Optional

from loguru import logger

from core.config import PERMISSION_LABELS, freer
from services import chat_turns, peer_links, persistent_sessions
from services import sessions as sessions_service
from services.chat_list import LOCKED, hub
from services.live_sessions import registry

SEND = "SendMessage"
HAND = "mcp__cconnect__chat_send"
LIST = "ListAgents"
SPAWN = "Agent"
SESSION_PREFIX = 8

_MAIN = "main"
_REF_RE = re.compile(r"\[[0-9a-f]{4,}\]$")
_LISTED = 20
_ABOUT = 160
_MATCHED = 120
_KEPT = 200
_WHICH = (
    f"{SEND} takes the id as `to`: choose the one the user or your message is clearly about,"
    " else ask the user which, telling them what each is about"
)

_sent: deque[tuple[str, Optional[str], str]] = deque(maxlen=_KEPT)


@dataclass(frozen=True)
class Peer:
    session_id: str
    name: str
    running: bool = False
    folder: str = ""
    project_key: str = ""
    preview: str = ""
    used_at: float = 0.0
    title: str = ""

    @property
    def label(self) -> str:
        return " ".join((self.title or self.name).split())


def peers(cards: Optional[dict[str, dict]] = None, project: Optional[str] = None) -> list[Peer]:
    """Every chat a message can reach, the last used first; only the project's when one is locked."""
    cards = peer_links.running() if cards is None else cards
    found = [
        Peer(
            session_id=item["session_id"],
            name=(cards.get(item["session_id"]) or {}).get("name") or item.get("title") or item.get("preview") or "",
            running=item["session_id"] in cards,
            folder=item.get("path") or "",
            project_key=item.get("project_key") or "",
            preview=item.get("preview") or "",
            used_at=item.get("last_active") or 0.0,
            title=item.get("title") or "",
        )
        for item in hub.sessions(project)
    ]
    listed = {item["session_id"] for item in hub.sessions()}
    found += [
        Peer(session_id=session_id, name=card.get("name") or "", running=True, folder=card.get("cwd") or "", used_at=(card.get("startedAt") or 0) / 1000)
        for session_id, card in cards.items()
        if session_id not in listed and project in (None, sessions_service.project_key_for(card.get("cwd") or ""))
    ]
    return sorted(found, key=lambda peer: peer.used_at, reverse=True)


def matching(given: str, known: list[Peer]) -> list[Peer]:
    """The chats a name or an id stands for."""
    wanted = given.strip().casefold()
    if not wanted:
        return []
    by_id = [peer for peer in known if peer.session_id == wanted or (len(wanted) >= SESSION_PREFIX and peer.session_id.startswith(wanted))]
    return by_id or [peer for peer in known if wanted in (peer.name.strip().casefold(), peer.title.strip().casefold())]


def _shortened(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _ABOUT else f"{flat[:_ABOUT]}…"


def about(peer: Peer) -> dict[str, str]:
    """What tells a chat from another with its name: how it started and what was last asked in it."""
    entry = sessions_service.last_entry(peer.project_key, peer.session_id, "last-prompt") if peer.project_key else None
    first, last = peer.preview, (entry or {}).get("lastPrompt") or ""
    return {"first": _shortened(first), "last": "" if last.startswith(first) else _shortened(last)}


def _line(peer: Peer) -> str:
    known = about(peer)
    parts = [
        "running now" if peer.running else "not running",
        peer.folder,
        f"last used {_moment(peer.used_at)}",
        f'started with "{known["first"]}"' if known["first"] else "",
        f'last asked "{known["last"]}"' if known["last"] else "",
    ]
    return f"- id {peer.session_id}: {', '.join(part for part in parts if part)}"


def _moment(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


def in_use(session_id: str):
    live = registry.get_by_session(session_id)
    return live if live is not None and (live.attached or live.running) else None


async def open_chat(session_id: str, like=None):
    """The live session of a chat; one nobody has open goes on as `like`, the chat that opens it."""
    session = registry.get_by_session(session_id)
    if session is None:
        state = await asyncio.to_thread(chat_turns.reopened, session_id, like.state if like is not None else None)
        session = registry.get_by_session(session_id)
        if session is None:
            if state is None:
                return None
            session = registry.create(state)
    elif not (session.attached or session.holds_process or session.state.media):
        session.state.inherit(like.state if like is not None else None)
    if session.warmer is None or not session.attached:
        chat_turns.equip(session, like.capabilities if like is not None else session.capabilities)
        session.unlocked = session.unlocked or (like is not None and like.unlocked)
    return session


async def wake(session_id: str, like=None) -> Optional[str]:
    """Start the process of a chat; what stopped it when it could not."""
    if not persistent_sessions.enabled():
        return "persistent sessions are off in Settings, so a chat has a process only while it answers"
    session = await open_chat(session_id, like)
    if session is None:
        return "its folder is not on this machine any more"
    if session.state.media:
        return "it only makes images, video or audio"
    if not session.resident_alive:
        try:
            await session.warmer()
        except Exception as exc:
            logger.warning(f"chat not started for a message: {type(exc).__name__}: {exc}")
            return str(exc) or type(exc).__name__
        if not session.resident_alive:
            return "the server is short of memory"
        session.rest()
    return None


def _remember(sender: Optional[str], receiver: Optional[str], text: str) -> None:
    if sender and text:
        _sent.append((sender, receiver, text.strip()))


def sender_of(receiver: Optional[str], text: Optional[str]) -> Optional[str]:
    """The chat of this server that wrote a message Claude Code holds in another one."""
    start = (text or "").strip()[:_MATCHED]
    if not start:
        return None
    return next((sender for sender, to, said in reversed(_sent) if to in (None, receiver) and said.startswith(start)), None)


def _refused(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def _choices(given: str, found: list[Peer]) -> str:
    return (
        f'{len(found)} chats are called "{given}", so nothing was sent. {_WHICH}:\n'
        + "\n".join(_line(peer) for peer in found)
    )


def _roster(own: Optional[str], locked: Optional[str]) -> str:
    """The chats Claude Code cannot list, and what tells apart the ones that share a name."""
    known = [peer for peer in peers(project=locked) if peer.name and peer.session_id != own]
    stopped = [peer for peer in known if not peer.running]
    if not stopped:
        return ""
    names = Counter(peer.name.casefold() for peer in known)
    shown = stopped[:_LISTED]
    alone = [peer for peer in shown if names[peer.name.casefold()] == 1]
    shared = dict.fromkeys(peer.name for peer in shown if names[peer.name.casefold()] > 1)
    parts = []
    if alone:
        parts.append(
            f"Chats of this server with no process running, which {SEND} starts when you write to them by name:\n"
            + "\n".join(f'- "{_shortened(peer.name)}", {peer.folder}, last used {_moment(peer.used_at)}' for peer in alone)
        )
    for name in shared:
        parts.append(
            f'Several chats are called "{name}". {_WHICH}:\n'
            + "\n".join(_line(peer) for peer in known if peer.name.casefold() == name.casefold())
        )
    if len(stopped) > _LISTED:
        parts.append(f"{len(stopped) - _LISTED} older ones, not listed, are reached the same way by their exact title.")
    return "\n\n".join(parts)


class Mailroom:
    """The hooks that let one chat write to any other of this server."""

    def __init__(self, session_info: Callable[[], dict]):
        self._session_info = session_info
        self._agents: set[str] = set()

    def _own(self) -> tuple[Optional[str], Optional[str]]:
        info = self._session_info()
        return info.get("session_id"), info.get("locked_project")

    async def spawned(self, input_data: Any, tool_use_id: Any, context: Any) -> dict:
        name = (input_data.get("tool_input") or {}).get("name")
        if isinstance(name, str):
            self._agents.add(name)
        return {}

    async def _delivered(self, receiver: str, text: str, tool_use_id: Any) -> None:
        own, _ = self._own()
        _remember(own, receiver, text)
        if own and tool_use_id:
            await asyncio.to_thread(peer_links.record, tool_use_id, own, receiver)

    async def send(self, input_data: Any, tool_use_id: Any, context: Any) -> dict:
        given = input_data.get("tool_input") or {}
        to, text = str(given.get("to") or "").strip(), str(given.get("message") or "")
        own, locked = self._own()
        if not to or to == _MAIN or to in self._agents:
            return {}
        cards = await asyncio.to_thread(peer_links.running)
        reach = [peer for peer in peers(cards, locked) if peer.session_id != own]
        outside = _refused(f"That chat is of another project. {LOCKED}")
        if _REF_RE.search(to):
            if locked and not matching(_REF_RE.sub("", to), reach):
                return outside
            _remember(own, None, text)
            return {}
        found = matching(to, reach)
        if len(found) > 1:
            return _refused(await asyncio.to_thread(_choices, to, found))
        if not found:
            answered = peer_links.owner_of(to, cards)
            if answered in {peer.session_id for peer in reach}:
                await self._delivered(answered, text, tool_use_id)
                return {}
            return outside if locked and (peer_links.is_address(to) or matching(to, peers(cards))) else {}
        peer, name = found[0], found[0].name
        if not (peer.running or text):
            return {}
        if not peer.running:
            reason = await wake(peer.session_id, registry.get_by_session(own))
            if reason:
                return _refused(f'"{peer.name}" has no process running and it could not be started: {reason}.')
            cards = await asyncio.to_thread(peer_links.running)
            name = (cards.get(peer.session_id) or {}).get("name") or peer.name
        if Counter(card.get("name") for card in cards.values())[name] > 1:
            started = _moment((cards.get(peer.session_id, {}).get("startedAt") or 0) / 1000)
            return _refused(
                f'It is running, with the same name as another chat. {LIST} shows both with a reference: write to "{name} [reference]",'
                f" the one started at {started}."
            )
        await self._delivered(peer.session_id, text, tool_use_id)
        return {} if name == to else {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {**given, "to": name}}}

    async def posted(self, input_data: Any, tool_use_id: Any, context: Any) -> dict:
        told, (own, _) = input_data.get("tool_response"), self._own()
        message_id = told.get("msg_id") if isinstance(told, dict) else None
        if own and message_id:
            await asyncio.to_thread(peer_links.sign, message_id, own)
        return {}

    async def handed(self, input_data: Any, tool_use_id: Any, context: Any) -> dict:
        given, own = input_data.get("tool_input") or {}, self._session_info()
        mode, to = given.get("permission_mode"), "" if given.get("server") else str(given.get("to") or "")
        found = matching(to, await asyncio.to_thread(peers, None, own.get("locked_project")))
        live = in_use(found[0].session_id) if len(found) == 1 else None
        if live is not None:
            mode = live.state.permission_mode
            if await asyncio.to_thread(peer_links.allowed, own.get("session_id"), live.state.session_id):
                return {}
        if not mode or not freer(mode, own.get("permission_mode") or "default"):
            return {}
        reason = f"That chat runs in {PERMISSION_LABELS.get(mode, mode)} mode, which asks for less than this one."
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}

    async def listed(self, input_data: Any, tool_use_id: Any, context: Any) -> dict:
        if not persistent_sessions.enabled() or (input_data.get("tool_input") or {}).get("cursor"):
            return {}
        text = await asyncio.to_thread(_roster, *self._own())
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}} if text else {}

    def hooks(self) -> list[tuple[str, str, Callable]]:
        return [
            ("PreToolUse", SEND, self.send), ("PreToolUse", HAND, self.handed), ("PreToolUse", SPAWN, self.spawned),
            ("PostToolUse", LIST, self.listed), ("PostToolUse", SEND, self.posted),
        ]
