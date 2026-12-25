"""A message to a chat from outside the apps, as the cconnect command sends it, and its answer."""

import asyncio
import uuid
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from core.access import KEYED_CAPABILITIES
from core.config import YOLO_MODE, permission_modes
from services import accounts, chat_peers, chat_terminal, chat_turns, cli_info
from services import sessions as sessions_service
from services.chat_list import hub
from services.live_sessions import registry

ANSWERED = "answered"
ASKING = "asking"
FAILED = "failed"
SENT = "sent"

_ENDS = frozenset({"done", "interrupted"})


class Order(BaseModel):
    text: str
    chat: Optional[str] = None
    project: Optional[str] = None
    sender: Optional[str] = None
    account: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    permission_mode: Optional[str] = None


class NotDelivered(Exception):
    """Why a message went nowhere, with the chats or names to choose from when there are several."""

    def __init__(self, status: int, message: str, choices: Optional[list[dict]] = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.choices = choices or []


def described(peer: chat_peers.Peer) -> dict[str, Any]:
    return {
        "id": peer.session_id, "name": peer.name, "folder": peer.folder, "running": peer.running,
        "used_at": peer.used_at, **chat_peers.about(peer),
    }


def _named(items: list[dict], given: str, fields: tuple[str, ...]) -> list[dict]:
    wanted = given.strip().casefold()
    return [item for item in items if any(str(item.get(field) or "").casefold() == wanted for field in fields)]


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


def _account(given: Optional[str]) -> Optional[str]:
    if not given:
        return None
    known = accounts.list_accounts()
    found = _named(known, given, ("id", "label"))
    if len(found) != 1:
        raise NotDelivered(404, f'No account is called "{given}".', [{"id": item["id"], "name": item["label"]} for item in known])
    if not found[0]["logged_in"]:
        raise NotDelivered(400, f'The account "{found[0]["label"]}" is not signed in.')
    return found[0]["id"]


async def _chosen(order: Order, state: chat_turns.ChatState, unlocked: bool) -> None:
    """Put what the order picks over the settings the chat would run with."""
    state.account = await asyncio.to_thread(_account, order.account)
    running_on = accounts.resolve(state.account)
    if order.model:
        info = await cli_info.server_info(account=running_on)
        if not (cli_info.known_model(info, order.model) or cli_info.provider_model(order.model, running_on)):
            offered = [{"name": item["id"]} for item in cli_info.models(info, running_on)]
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


def _found(order: Order, project: Optional[dict]) -> chat_peers.Peer:
    known = chat_peers.peers(project=project["project_key"] if project else None)
    found = chat_peers.matching(order.chat or "", known)
    if not found:
        raise NotDelivered(404, f'No chat is called "{order.chat}".', [{"id": peer.session_id, "name": peer.name, "folder": peer.folder} for peer in known[:20]])
    if len(found) > 1:
        raise NotDelivered(409, f'{len(found)} chats are called "{order.chat}"; pass the id of one.', [described(peer) for peer in found])
    return found[0]


async def _session(order: Order, unlocked: bool):
    """The live session the message goes to: a chat's, or a new one in the project."""
    project = await asyncio.to_thread(project_named, order.project) if order.project else None
    picks = any((order.account, order.model, order.effort, order.permission_mode))
    if order.chat:
        peer = await asyncio.to_thread(_found, order, project)
        if chat_terminal.holds(peer.session_id):
            raise NotDelivered(409, f'"{peer.name}" is open in a terminal; close it there first.')
        live = registry.get_by_session(peer.session_id)
        if live is not None and (live.attached or live.running):
            if picks:
                raise NotDelivered(409, f'"{peer.name}" is open in an app, so it runs with the account and model picked there; leave those options out.')
            return live
        session = await chat_peers.open_chat(peer.session_id)
        if session is None:
            raise NotDelivered(404, f'The folder of "{peer.name}" is not on this machine any more.')
    else:
        if project is None:
            raise NotDelivered(400, "A new chat needs a project.")
        state = chat_turns.ChatState()
        state.cwd = project["path"]
        state.inherit(None)
        session = registry.create(state)
    if picks:
        await _chosen(order, session.state, unlocked)
    session.unlocked = unlocked
    chat_turns.equip(session, list(KEYED_CAPABILITIES) if unlocked else [])
    return session


def _framed(order: Order) -> str:
    if not order.sender:
        return order.text
    name = order.sender.replace('"', "'").replace("\n", " ")
    return f'<cross-session-message from-name="{name}">\n{order.text}\n</cross-session-message>'


def _asked(event: dict) -> str:
    return " ".join(str(event.get(field) or "") for field in ("title", "tool_name", "input")).strip()


async def deliver(order: Order, unlocked: bool, wait: bool) -> dict[str, Any]:
    """Send the message and, unless told not to, stay until the chat answers it."""
    if not order.text.strip():
        raise NotDelivered(400, "The message is empty.")
    session = await _session(order, unlocked)
    message_id = uuid.uuid4().hex
    over = asyncio.Event()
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
        if kind in _ENDS or seen["asks"] or not wait and session.state.session_id:
            over.set()

    await session.attach(sink)
    try:
        text = _framed(order)
        if session.running or not await chat_turns.start_turn(session, message_id, text, None, session.capabilities):
            await session.enqueue(message_id, text)
            if not wait:
                over.set()
        await over.wait()
    finally:
        await session.detach(sink)
    session_id = session.state.session_id or ""
    result = {"chat": session_id, "name": hub.label_of(session_id), "folder": session.state.cwd, "answer": "", "detail": ""}
    if seen["asks"]:
        return {**result, "status": ASKING, "detail": seen["asks"]}
    if seen["error"]:
        return {**result, "status": FAILED, "detail": seen["error"]}
    if not wait:
        return {**result, "status": SENT}
    rows = await asyncio.to_thread(sessions_service.conversation, session.state.cwd, session_id)
    answer = next((row["text"] for row in reversed(rows) if row["role"] == "assistant"), "")
    return {**result, "status": ANSWERED, "answer": answer}
