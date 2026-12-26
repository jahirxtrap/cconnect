"""A message to a chat from outside the apps, as the cconnect command sends it, and its answer."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path
from textwrap import shorten
from typing import Any, Optional

from pydantic import BaseModel

from core.access import KEYED_CAPABILITIES
from core.config import YOLO_MODE, permission_modes, resolve_permission_mode
from services import accounts, chat_peers, chat_terminal, chat_turns, claude_runtime, cli_info, cross_messages, peer_links, shared, shell_commands
from services import sessions as sessions_service
from services.chat_list import LOCKED, hub
from services.live_sessions import LiveSession, registry

ANSWERED = "answered"
ASKING = "asking"
FAILED = "failed"
SENT = "sent"

_ENDS = frozenset({"done", "interrupted"})
_OFFERED = 20
_NAME_CHARS = 60


class Like(BaseModel):
    model: Optional[str] = None
    effort: Optional[str] = None


class Order(BaseModel):
    text: str
    chat: Optional[str] = None
    project: Optional[str] = None
    sender: Optional[str] = None
    address: Optional[str] = None
    files: list[str] = []
    account: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    permission_mode: Optional[str] = None
    like: Optional[Like] = None


class NotDelivered(Exception):
    """Why a message went nowhere, with the chats or names to choose from when there are several."""

    def __init__(self, status: int, message: str, choices: Optional[list[dict]] = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.choices = choices or []


def described(peer: chat_peers.Peer) -> dict[str, Any]:
    return {
        "id": peer.session_id, "name": peer.label, "folder": peer.folder, "running": peer.running,
        "used_at": peer.used_at, **chat_peers.about(peer),
    }


def _named(items: list[dict], given: str, fields: tuple[str, ...]) -> list[dict]:
    wanted = given.strip().casefold()
    return [item for item in items if any(str(item.get(field) or "").casefold() == wanted for field in fields)]


def project_name(cwd: str) -> str:
    key = sessions_service.project_key_for(cwd)
    found = next((item for item in hub.projects() if item.get("project_key") == key), {})
    return found.get("custom_name") or found.get("name") or Path(cwd).name


def project_named(given: str) -> dict:
    """The project a key, a name or a folder stands for; a folder with no chats yet counts too."""
    found = _named(hub.projects(), given.rstrip("/\\") or given, ("project_key", "path", "name", "custom_name"))
    if len(found) == 1:
        return found[0]
    choices = [{"name": item.get("custom_name") or item.get("name"), "folder": item.get("path")} for item in found or hub.projects()]
    if found:
        raise NotDelivered(409, f'{len(found)} projects are called "{given}"; pass the folder of one.', choices)
    folder = Path(given).expanduser()
    if folder.is_absolute() and folder.is_dir():
        return {"project_key": sessions_service.project_key_for(str(folder)), "path": str(folder)}
    raise NotDelivered(404, f'No project is called "{given}".', choices)


def _account(given: str) -> str:
    known = accounts.list_accounts()
    found = _named(known, given, ("id", "label"))
    if len(found) != 1:
        raise NotDelivered(404, f'No account is called "{given}".', [{"id": item["id"], "name": item["label"]} for item in known])
    if not found[0]["logged_in"]:
        raise NotDelivered(400, f'The account "{found[0]["label"]}" is not signed in.')
    return found[0]["id"]


async def _offers(model: str, account: Optional[str]) -> bool:
    return cli_info.known_model(await cli_info.server_info(account=account), model) or cli_info.provider_model(model, account)


async def _chosen(order: Order, state: chat_turns.ChatState, unlocked: bool) -> None:
    """Put what the order picks over the settings the chat would run with."""
    if order.account:
        state.account = await asyncio.to_thread(_account, order.account)
        state.permission_mode = resolve_permission_mode(state.permission_mode, state.account)
    running_on = accounts.resolve(state.account)
    if order.model:
        if not await _offers(order.model, running_on):
            offered = [{"name": item["id"]} for item in cli_info.models(await cli_info.server_info(account=running_on), running_on)]
            raise NotDelivered(400, f'That account does not offer the model "{order.model}".', offered)
        state.model = order.model
    if order.effort:
        state.effort, state.ultracode = order.effort, False
    if order.permission_mode:
        if order.permission_mode not in permission_modes(running_on):
            raise NotDelivered(400, f'"{order.permission_mode}" is not a permission mode.', [{"name": mode} for mode in permission_modes(running_on)])
        if order.permission_mode == YOLO_MODE and not unlocked:
            raise NotDelivered(403, "YOLO needs the security key.")
        state.permission_mode = order.permission_mode


async def _alike(like: Like, state: chat_turns.ChatState) -> None:
    if like.model and await _offers(like.model, accounts.resolve(state.account)):
        state.model = like.model
    if like.effort:
        state.effort, state.ultracode = like.effort, False


def _found(order: Order, project: Optional[str], own: Optional[str]) -> chat_peers.Peer:
    known = [peer for peer in chat_peers.peers(project=project) if peer.session_id != own]
    found = chat_peers.matching(order.chat or "", known)
    if not found:
        raise NotDelivered(404, f'No chat is called "{order.chat}".', [described(peer) for peer in known[:_OFFERED]])
    if len(found) > 1:
        raise NotDelivered(409, f'{len(found)} chats are called "{order.chat}"; pass the id of one.', [described(peer) for peer in found])
    return found[0]


async def _session(order: Order, unlocked: bool, writer: Optional[LiveSession]) -> LiveSession:
    """The live session the message goes to: a chat's, or a new one in the project."""
    own = writer.state if writer is not None else None
    locked = own.locked_project if own is not None else None
    project = await asyncio.to_thread(project_named, order.project) if order.project else None
    if locked and project is not None and project["project_key"] != locked:
        raise NotDelivered(403, LOCKED)
    picks = any((order.account, order.model, order.effort, order.permission_mode))
    if order.chat:
        peer = await asyncio.to_thread(_found, order, project["project_key"] if project else locked, own.session_id if own is not None else None)
        if chat_terminal.holds(peer.session_id):
            raise NotDelivered(409, f'"{peer.label}" is open in a terminal; close it there first.')
        live = chat_peers.in_use(peer.session_id)
        if live is not None:
            if live.unlocked and not unlocked:
                raise NotDelivered(403, f'"{peer.label}" works with the security key, which this message comes without.')
            if picks:
                raise NotDelivered(409, f'"{peer.label}" is open in an app, so it runs with the account and model picked there; leave those options out.')
            return live
        session = await chat_peers.open_chat(peer.session_id, writer)
        if session is None:
            raise NotDelivered(404, f'The folder of "{peer.label}" is not on this machine any more.')
    else:
        if project is None:
            raise NotDelivered(400, "A new chat needs a project.")
        state = chat_turns.ChatState()
        state.inherit(own)
        state.cwd = project["path"]
        if order.like is not None:
            await _alike(order.like, state)
        session = registry.create(state)
    if picks:
        await _chosen(order, session.state, unlocked)
    session.unlocked = unlocked
    chat_turns.equip(session, writer.capabilities if writer is not None else list(KEYED_CAPABILITIES) if unlocked else [])
    return session


def _missing(paths: list[str]) -> list[str]:
    return [path for path in paths if not Path(path).is_file()]


def _asked(event: dict) -> str:
    return " ".join(str(event.get(field) or "") for field in ("title", "tool_name", "input")).strip()


async def deliveries(order: Order, unlocked: bool, wait: bool, writer: Optional[LiveSession] = None) -> AsyncIterator[dict[str, Any]]:
    """Send the message and, unless told not to, stay until the chat answers it."""
    if not order.text.strip():
        raise NotDelivered(400, "The message is empty.")
    if shell_commands.pending_command(order.text) is not None:
        raise NotDelivered(403, "Only the user runs a ! command, from the app.")
    if missing := await asyncio.to_thread(_missing, order.files):
        raise NotDelivered(404, f"Not a file that exists: {', '.join(missing)}.")
    session = await _session(order, unlocked, writer)
    message_id = uuid.uuid4().hex
    own = writer.state.session_id if writer is not None else None
    text = cross_messages.framed(order.text, order.sender, order.address, message_id if own else None) if order.sender else order.text
    if not unlocked and (barred := claude_runtime.needs_key_to_send(text, session.state.cwd)):
        raise NotDelivered(403, barred)
    project_key = sessions_service.project_key_for(session.state.cwd)
    attached = [await asyncio.to_thread(shared.attach, Path(path), project_key) for path in order.files]
    if own and order.sender:
        await asyncio.to_thread(peer_links.sign, message_id, own)
    has_it, over = asyncio.Event(), asyncio.Event()
    seen: dict[str, Any] = {"taken": False, "asks": "", "error": ""}

    async def sink(event: dict) -> None:
        kind = event.get("type")
        if kind == "dequeued" and message_id in (event.get("ids") or []):
            seen["taken"] = True
        if not seen["taken"]:
            return
        if kind == "interaction_request":
            seen["asks"] = _asked(event)
        elif kind in ("api_error", "error"):
            seen["error"] = str(event.get("message") or event.get("text") or kind)
        if kind in _ENDS or seen["asks"]:
            over.set()
        if session.state.session_id or over.is_set():
            has_it.set()

    def told(status: str, **more: str) -> dict[str, Any]:
        session_id = session.state.session_id or ""
        label = hub.label_of(session_id)
        name = shorten(order.text if session_id.startswith(label) else label, _NAME_CHARS, placeholder="…")
        return {"chat": session_id, "name": name, "folder": session.state.cwd, "status": status, "answer": "", "detail": "", **more}

    await session.attach(sink)
    try:
        if session.running or not await chat_turns.start_turn(session, message_id, text, attached, session.capabilities):
            await session.enqueue(message_id, text, attached)
            has_it.set()
        await has_it.wait()
        if not over.is_set():
            yield told(SENT)
            if not wait:
                return
        await over.wait()
    finally:
        await session.detach(sink)
    if seen["asks"]:
        yield told(ASKING, detail=seen["asks"])
    elif seen["error"]:
        yield told(FAILED, detail=seen["error"])
    else:
        rows = await asyncio.to_thread(sessions_service.conversation, session.state.cwd, session.state.session_id or "")
        yield told(ANSWERED, answer=next((row["text"] for row in reversed(rows) if row["role"] == "assistant"), ""))


async def last(steps: AsyncIterator[dict[str, Any]]) -> dict[str, Any]:
    told: dict[str, Any] = {}
    async with aclosing(steps):
        async for told in steps:
            pass
    return told
