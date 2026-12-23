"""A terminal client's line to the agent process CConnect already runs."""

import asyncio
import hmac
import itertools
import json
import secrets
from contextlib import suppress
from typing import Any, Optional

from fastapi import WebSocket, WebSocketDisconnect

import mcps
from core.config import PORT
from services import acp_events, agent_sessions, agents, blocks, sessions
from services.acp_peer import INTERNAL_ERROR, AcpError
from services.agent_connections import AgentConnection, pool

PATH = "/api/agents/link"
JSONRPC = "2.0"
INITIALIZE = "initialize"
NEW = "session/new"
OPENING = ("session/load", "session/resume")
UPDATE = "session/update"
SET_OPTION = "session/set_config_option"
SET_TITLE = "session/set_title"
TITLE = "title"
CHOICES = (SET_OPTION, "session/set_mode")
MESSAGE = "agent_message_chunk"
TOOL_CALL = "tool_call"
TOOL_UPDATE = "tool_call_update"
COMPLETED = "completed"
TEXT = "text"
RESOURCE = "resource"
MARKDOWN = "text/markdown"
LOOPBACK = ("127.0.0.1", "::1")
REFUSED = 1008


class Link:
    """One terminal chat's way in, minted when its terminal opens and dropped when it closes."""

    def __init__(self, agent_id: str, cwd: str):
        self.agent_id = agent_id
        self.cwd = cwd
        self.token = secrets.token_urlsafe(24)
        _links[self.token] = self

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{PORT}{PATH}/{self.token}"

    def close(self) -> None:
        _links.pop(self.token, None)


_links: dict[str, Link] = {}


def _find(token: str) -> Optional[Link]:
    return next((link for key, link in _links.items() if token and hmac.compare_digest(key, token)), None)


def _result_text(update: dict) -> str:
    pieces = [
        str(item["content"].get("text") or "")
        for item in update.get("content") or []
        if isinstance(item, dict) and isinstance(item.get("content"), dict) and item["content"].get("type") == TEXT
    ]
    output = update.get("rawOutput")
    return "\n".join(pieces) if pieces else output if isinstance(output, str) else ""


class _Session:
    def __init__(self, line: "_Line", session_id: str):
        self.line = line
        self.session_id = session_id
        self.blocks = blocks.BlockStream(terminal=True)
        self.chunk: Optional[dict] = None
        self.calls: dict[str, tuple[str, dict]] = {}

    async def _send(self, update: dict) -> None:
        await self.line.send({"jsonrpc": JSONRPC, "method": UPDATE, "params": {"sessionId": self.session_id, "update": update}})

    async def received(self, update: dict) -> None:
        content = update.get("content")
        if update.get("sessionUpdate") == MESSAGE and isinstance(content, dict) and content.get("type") == TEXT:
            self.chunk = update
            text = self.blocks.feed(str(content.get("text") or ""))
            if text:
                await self._send({**update, "content": {**content, "text": text}})
            return
        await self.flush()
        await self._send(self._drawn(update))

    def _drawn(self, update: dict) -> dict:
        kind = update.get("sessionUpdate")
        call = str(update.get("toolCallId") or "")
        if kind not in (TOOL_CALL, TOOL_UPDATE) or not call:
            return update
        tool, args = self.calls.get(call) or (acp_events.own_tool(update), {})
        if not tool:
            return update
        given = update.get("rawInput")
        args = given if isinstance(given, dict) and given else args
        self.calls[call] = (tool, args)
        if update.get("status") != COMPLETED:
            return update
        markdown = mcps.terminal_markdown(tool, args, _result_text(update), sessions.project_key_for(self.line.connection.cwd))
        if not markdown:
            return update
        resource = {"uri": f"{mcps.SERVER}:{call}", "mimeType": MARKDOWN, "text": markdown}
        return {**update, "content": [{"type": "content", "content": {"type": RESOURCE, "resource": resource}}]}

    async def flush(self) -> None:
        rest = self.blocks.flush()
        if rest and self.chunk is not None:
            await self._send({**self.chunk, "content": {**self.chunk["content"], "text": rest}})

    async def requested(self, method: str, params: dict) -> Any:
        return await self.line.ask(method, params)

    def dropped(self) -> None:
        self.line.drop()

    def auth_changed(self) -> None:
        return None


def _titled(info: dict) -> dict:
    """The agent's capabilities with titles taken, since CConnect keeps the names the user gives."""
    capabilities = info.get("agentCapabilities") or {}
    session = capabilities.get("sessionCapabilities") or {}
    return {**info, "agentCapabilities": {**capabilities, "sessionCapabilities": {**session, TITLE: session.get(TITLE) or {}}}}


class _Line:
    def __init__(self, ws: WebSocket, connection: AgentConnection, agent_id: str, cwd: str):
        self.ws = ws
        self.connection = connection
        self.agent_id = agent_id
        self.cwd = cwd
        self.sessions: dict[str, _Session] = {}
        self.asked: dict[str, asyncio.Future] = {}
        self.ids = itertools.count(1)
        self.sending = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()

    async def send(self, message: dict) -> None:
        async with self.sending:
            with suppress(WebSocketDisconnect, RuntimeError):
                await self.ws.send_text(json.dumps(message, separators=(",", ":")))

    async def ask(self, method: str, params: dict) -> Any:
        rid = f"cconnect-{next(self.ids)}"
        answer = asyncio.get_running_loop().create_future()
        self.asked[rid] = answer
        await self.send({"jsonrpc": JSONRPC, "id": rid, "method": method, "params": params})
        try:
            message = await answer
        finally:
            self.asked.pop(rid, None)
        error = message.get("error")
        if isinstance(error, dict):
            raise AcpError(int(error.get("code") or INTERNAL_ERROR), str(error.get("message") or ""), error.get("data"))
        return message.get("result")

    def drop(self) -> None:
        asyncio.get_running_loop().create_task(self.ws.close())

    def bind(self, session_id: str) -> None:
        session = _Session(self, session_id)
        self.sessions[session_id] = session
        self.connection.bind(session_id, session)

    def unbind(self, session_id: str) -> None:
        session = self.sessions.pop(session_id, None)
        if session is not None and self.connection.receivers.get(session_id) is session:
            self.connection.unbind(session_id)

    async def answer(self, rid: Any, method: str, params: dict) -> None:
        if method == INITIALIZE:
            await self.send({"jsonrpc": JSONRPC, "id": rid, "result": _titled(self.connection.info)})
            return
        if method == SET_TITLE:
            await self.retitle(rid, params)
            return
        opened = str(params.get("sessionId") or "") if method in OPENING else ""
        if opened:
            self.bind(opened)
        try:
            result = await self.connection.call(method, params)
        except AcpError as exc:
            if opened:
                self.unbind(opened)
            await self.send({"jsonrpc": JSONRPC, "id": rid, "error": {"code": exc.code, "message": str(exc), "data": exc.data}})
            return
        if method == NEW and isinstance(result, dict) and result.get("sessionId"):
            self.bind(str(result["sessionId"]))
        if method in CHOICES:
            self.remember(method, params, result)
        session = self.sessions.get(str(params.get("sessionId") or ""))
        if session is not None:
            await session.flush()
        await self.send({"jsonrpc": JSONRPC, "id": rid, "result": result})

    async def retitle(self, rid: Any, params: dict) -> None:
        await agent_sessions.rename(self.agent_id, self.cwd, str(params.get("sessionId") or ""), str(params.get(TITLE) or ""))
        if self.connection.session_capabilities.get(TITLE) is not None:
            with suppress(AcpError):
                await self.connection.call(SET_TITLE, params)
        await self.send({"jsonrpc": JSONRPC, "id": rid, "result": {}})

    def remember(self, method: str, params: dict, result: Any) -> None:
        if method == SET_OPTION:
            options = agent_sessions.options_of(result.get("configOptions") if isinstance(result, dict) else None)
            agent_sessions.remember_choice(self.agent_id, str(params.get("configId") or ""), params.get("value"), options)
        else:
            agent_sessions.remember_choice(self.agent_id, agent_sessions.MODE_OPTION, params.get("modeId"))

    async def received(self, message: dict) -> None:
        method, rid = message.get("method"), message.get("id")
        if method is None:
            answer = self.asked.get(str(rid))
            if answer is not None and not answer.done():
                answer.set_result(message)
            return
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if rid is None:
            await self.connection.notify(str(method), params)
            return
        task = asyncio.create_task(self.answer(rid, str(method), params))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def close(self) -> None:
        for session_id in list(self.sessions):
            self.unbind(session_id)
        for answer in self.asked.values():
            if not answer.done():
                answer.set_exception(AcpError(INTERNAL_ERROR, "the terminal closed"))
        for task in self.tasks:
            task.cancel()


async def serve(ws: WebSocket, token: str) -> None:
    """Relay one terminal chat's messages to its agent's shared process while the socket is open."""
    link = _find(token)
    if link is None or ws.client is None or ws.client.host not in LOOPBACK:
        await ws.close(code=REFUSED)
        return
    await ws.accept()
    try:
        connection = await pool.take(link.agent_id, link.cwd)
    except (agents.AgentError, AcpError, OSError):
        await ws.close(code=REFUSED)
        return
    line = _Line(ws, connection, link.agent_id, link.cwd)
    try:
        while True:
            message = json.loads(await ws.receive_text())
            if isinstance(message, dict):
                await line.received(message)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        line.close()
        pool.give(connection)
