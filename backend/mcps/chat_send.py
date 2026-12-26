import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

from core.access import key_matches
from mcps import connections
from mcps.definition import Definition, reply
from services import chat_delivery, cross_messages, peer_links, remote_chats, sessions
from services.chat_delivery import ANSWERED, ASKING, FAILED, SENT, Like, NotDelivered, Order
from services.chat_list import LOCKED, hub
from services.chat_peers import SEND
from services.live_sessions import LiveSession, registry
from services.ssh import SshError

TOOL = connections.SEND
PICKS = ("account", "model", "effort", "permission_mode")
FIRST_SHOWN = ("to", "project", "server", "message")
ENDS = {
    ANSWERED: "answered",
    ASKING: "waits for the user to answer it",
    sessions.TASK_FAILED: "could not answer",
    sessions.TASK_STOPPED: "is no longer waited for",
}

_REACHES = {
    True: "attach files, start a new chat or reach the chats of another server of the user's Connections panel that runs CConnect",
    False: "attach files or start a new chat",
}
_USE = (
    "\n\nThe chat reads the message as written by this one. A title that no chat has, or several do, comes back with the"
    " chats to choose from. Start a chat only when the user asks for one: the message opens it as if the user had typed"
    " it there, in this chat's project and with its account, model, effort and permission mode unless you pass others."
)
_ELSEWHERE = (
    " On another server it opens in the project of the same name, with that server's own account and permission mode; ask"
    " the user which project when it has none by that name."
)
_ANSWERS = {
    True: "Bring back what the chat answers, as a task notification when it finishes. Left out, the message is only delivered.",
    False: "Wait for what the chat answers. Left out, the message is only delivered.",
}
_PROPERTIES = {
    "to": {"type": "string", "description": "The chat's title or id. Leave it out with new."},
    "message": {"type": "string", "description": "The message, whole: the chat does not see this conversation."},
    "new": {"type": "boolean", "description": "Start a chat instead of writing to one."},
    "files": {"type": "array", "items": {"type": "string"}, "description": "Files to attach, absolute or from this chat's folder."},
    "as_user": {
        "type": "boolean",
        "description": "Deliver it as the user's own message, only when they ask for that, such as to tell a chat to go on.",
    },
    "project": {
        "type": "string",
        "description": "By name or folder: where a new chat starts, or the project of `to` when several chats share its title.",
    },
    "account": {"type": "string", "description": "new: the Claude account, by name or id."},
    "model": {"type": "string", "description": "new: the model."},
    "effort": {"type": "string", "description": "new: the effort."},
    "permission_mode": {"type": "string", "description": "new: the permission mode."},
}
_SERVER = {"server": {"type": "string", "description": f"The host's id or name, from {connections.LIST}. This server when left out."}}


def _description(servers: bool) -> str:
    opening = (
        f"Write to a Claude chat the way the app does, for what {SEND} cannot do: {_REACHES[servers]}. A plain message to"
        f" a chat of this server goes with {SEND}."
    )
    return opening + _USE + (_ELSEWHERE if servers else "")


def _schema(servers: bool, background: bool) -> dict:
    answer = {"answer": {"type": "boolean", "description": _ANSWERS[background]}}
    return {"type": "object", "properties": {**_PROPERTIES, **answer, **(_SERVER if servers else {})}, "required": ["message"]}


def _shown(args: dict) -> dict:
    ordered = {key: args[key] for key in FIRST_SHOWN if args.get(key)}
    files = args.get("files")
    attached = {"files": ", ".join(map(str, files))} if isinstance(files, list) else {}
    return {**ordered, **{key: value for key, value in args.items() if key not in ordered}, **attached}


CHAT_SEND = Definition(TOOL, _description(True), _schema(True, True), guide=True, row=SEND, shown=_shown)


def needs_key(name: str, args: dict) -> bool:
    return name == TOOL and bool(args.get("server"))


def _outcome(told: dict, where: str) -> str:
    chat = f'"{told["name"]}" (id {told["chat"]}){where}'
    return {
        SENT: cross_messages.delivered(chat),
        ANSWERED: cross_messages.answered(chat, told["answer"]),
        ASKING: f"{chat} waits for the user to answer it in the app: {told['detail']}",
        FAILED: f"{chat} could not answer: {told['detail']}",
    }[told["status"]]


class _Answer:
    def __init__(self, steps: AsyncIterator[dict[str, Any]], name: str, where: str):
        self.name = name
        self._steps = steps
        self._where = where
        self._status = ANSWERED

    async def arrives(self, _emit, _ask) -> str:
        told = await chat_delivery.last(self._steps)
        self._status = told["status"]
        if self._status == FAILED:
            raise RuntimeError(told["detail"])
        return _outcome(told, self._where)

    def summary(self, status: str) -> str:
        return f"{self.name} {ENDS[self._status if status == sessions.TASK_COMPLETED else status]}"


def _refusal(exc: NotDelivered) -> str:
    return "\n".join([exc.message, *map(cross_messages.choice_line, exc.choices)])


def make_tools(context: dict) -> list:
    session_info = context.get("session_info")
    if session_info is None:
        return []
    background = context.get("background")
    servers = connections.CAPABILITY in (context.get("capabilities") or ())
    offered = replace(CHAT_SEND, description=_description(servers), schema=_schema(servers, bool(background)))

    def _order(args: dict, info: dict, away: bool) -> Order:
        cwd, own = info.get("cwd") or "", info.get("session_id") or ""
        new, picked = args.get("new") is True, {field: args.get(field) or None for field in PICKS}
        project = str(args.get("project") or "")
        if new and not project:
            project = chat_delivery.project_name(cwd) if away else cwd
        signed = not new and args.get("as_user") is not True
        return Order(
            text=str(args.get("message") or ""),
            chat=None if new else str(args.get("to") or ""),
            project=project or None,
            sender=hub.label_of(own) if signed else None,
            address=own if signed and not away and args.get("answer") is not True else None,
            files=[str(Path(cwd, Path(str(path)).expanduser())) for path in args.get("files") or []],
            like=Like(model=info.get("model"), effort=info.get("effort")) if new and away else None,
            **picked,
        )

    async def _steps(args: dict, wait: bool, info: dict, writer: Optional[LiveSession]) -> tuple[AsyncIterator[dict[str, Any]], str]:
        server = str(args.get("server") or "") if servers else ""
        if not server:
            unlocked = key_matches("") or bool(writer and writer.unlocked)
            return chat_delivery.deliveries(_order(args, info, False), unlocked, wait, writer), ""
        if info.get("locked_project"):
            raise NotDelivered(403, LOCKED)
        host = await asyncio.to_thread(connections.host_named, server)
        return remote_chats.deliveries(host, _order(args, info, True), wait), f" on {host['name']}"

    async def send(args: dict) -> dict:
        if bool(args.get("to")) == (args.get("new") is True):
            return reply("Pass either to, for a chat there is, or new, to start one.", error=True)
        wait, info = args.get("answer") is True, session_info() or {}
        writer = registry.get_by_session(info.get("session_id"))
        steps, where = await _steps(args, wait, info, writer)
        kept = False
        try:
            told = await anext(steps)
            call = await CHAT_SEND.call_id(args) if writer is not None else None
            if call and not where:
                await asyncio.to_thread(peer_links.record, call, info["session_id"], told["chat"])
            if told["status"] == SENT and wait:
                answer = _Answer(steps, f'"{told["name"]}"{where}', where)
                if call and background and (kept := await background(call, answer.name, answer.arrives, answer.summary)):
                    return reply(f"{_outcome(told, where)} Its answer arrives as a task notification.")
                told = await chat_delivery.last(steps)
            return reply(_outcome(told, where), error=told["status"] == FAILED)
        finally:
            if not kept:
                await steps.aclose()

    @offered
    async def chat_send(args):
        try:
            return await send(args)
        except NotDelivered as exc:
            return reply(_refusal(exc), error=True)
        except SshError as exc:
            return reply(connections.failure(exc), error=True)

    return [chat_send]
