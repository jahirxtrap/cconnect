"""An Agent Client Protocol session as a chat holds it: its state, its history and what the agent asks of the client."""

import asyncio
import hashlib
import mimetypes
import os
import shutil
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable, Iterable, Optional
from urllib.parse import urlparse

from core.config import cli_permission_mode
from core.db import Session
from core.models import AgentDefaults, AgentKnownSession, AgentSessionTitle
from mcps.shared_files import listing
from services import acp_events, agents, attachments, claude_runtime, cli_settings, elicitation, event_rows, files, media_formats, projects, providers, settings_store, shared, terminal
from services.acp_peer import AUTH_REQUIRED, INVALID_PARAMS, METHOD_NOT_FOUND, RESOURCE_NOT_FOUND, AcpError
from services.agent_connections import AgentConnection, pool
from services.agent_mcp import AgentMcp
from services.api_errors import api_error
from services.live_sessions import registry
from services.sessions import project_key_for

CONNECTING = "connecting"
LOADING = "loading"
READY = "ready"
SIGN_IN = "auth"
FAILED = "error"
CLOSED = "closed"
LOGIN_FAILED = "login"
MISSING_SESSION = (INVALID_PARAMS, RESOURCE_NOT_FOUND)

MODE_OPTION = "mode"
SELECT = "select"
BOOLEAN = "boolean"
OUTPUT_LIMIT = 30000
STOP_REASONS = ("max_tokens", "max_turn_requests", "refusal")
STOP_SEVERITY = "warning"
CANCELLED_REASON = "cancelled"
CANCELLED = {"outcome": {"outcome": "cancelled"}}
TERMINAL_METHODS = ("terminal/create", "terminal/output", "terminal/wait_for_exit", "terminal/kill", "terminal/release")
CLOSE_TIMEOUT = 5.0

Emit = Callable[[dict], Awaitable[Any]]
Ask = Callable[[dict], Awaitable[dict]]


def _present(capabilities: dict, key: str) -> bool:
    return capabilities.get(key) is not None


def session_support(connection: Optional[AgentConnection]) -> dict[str, bool]:
    """What the agent lets the app do with its sessions, as its connection announced it."""
    capabilities = connection.capabilities if connection is not None else {}
    sessions = connection.session_capabilities if connection is not None else {}
    return {
        "list": _present(sessions, "list"),
        "load": bool(capabilities.get("loadSession")),
        "resume": _present(sessions, "resume"),
        "close": _present(sessions, "close"),
        "delete": _present(sessions, "delete"),
        "fork": _present(sessions, "fork"),
    }


async def _close(connection: AgentConnection, session_id: str) -> None:
    if not connection.alive or not _present(connection.session_capabilities, "close"):
        return
    try:
        await asyncio.wait_for(connection.call("session/close", {"sessionId": session_id}), CLOSE_TIMEOUT)
    except (AcpError, asyncio.TimeoutError):
        pass


def _defaults(agent_id: str) -> Optional[AgentDefaults]:
    with Session() as session:
        return session.get(AgentDefaults, agent_id)


def _remember(agent_id: str, **fields: list[dict]) -> None:
    with Session() as session:
        row = session.get(AgentDefaults, agent_id) or AgentDefaults(agent=agent_id)
        for field, value in fields.items():
            setattr(row, field, value)
        session.merge(row)
        session.commit()


def _known(agent_id: str) -> dict[str, str]:
    with Session() as session:
        rows = session.query(AgentKnownSession).filter(AgentKnownSession.agent == agent_id).order_by(AgentKnownSession.added_at.desc())
        return {row.session_id: row.cwd for row in rows}


def _drop_known(agent_id: str, session_id: str) -> None:
    with Session() as session:
        session.query(AgentKnownSession).filter(AgentKnownSession.agent == agent_id, AgentKnownSession.session_id == session_id).delete()
        session.commit()


def _titles(agent_id: str) -> dict[str, str]:
    with Session() as session:
        return {row.session_id: row.title for row in session.query(AgentSessionTitle).filter(AgentSessionTitle.agent == agent_id)}


def given_title(agent_id: str, session_id: Optional[str]) -> Optional[str]:
    """The title the user gave a session, if any."""
    if not session_id:
        return None
    with Session() as session:
        row = session.get(AgentSessionTitle, (agent_id, session_id))
        return row.title if row is not None else None


def _name(agent_id: str, session_id: str, title: Optional[str]) -> None:
    """Keep the title the user gave a session, or drop it when `title` is None."""
    with Session() as session:
        if title:
            session.merge(AgentSessionTitle(agent=agent_id, session_id=session_id, title=title))
        else:
            session.query(AgentSessionTitle).filter(AgentSessionTitle.agent == agent_id, AgentSessionTitle.session_id == session_id).delete()
        session.commit()


def _keep_id(connection: AgentConnection, agent_id: str, session_id: str, cwd: str) -> None:
    if not session_id or _present(connection.session_capabilities, "list"):
        return
    _drop_known(agent_id, session_id)
    with Session() as session:
        session.add(AgentKnownSession(agent=agent_id, session_id=session_id, cwd=cwd))
        session.commit()


def _choices(options: list) -> list[dict]:
    choices: list[dict] = []
    for option in options or []:
        if not isinstance(option, dict):
            continue
        if isinstance(option.get("options"), list):
            choices.extend({**choice, "group": str(option.get("name") or "")} for choice in _choices(option["options"]))
        elif option.get("value") is not None:
            choices.append({"value": str(option["value"]), "name": str(option.get("name") or option["value"]), "description": str(option.get("description") or "")})
    return choices


def options_of(listed: Any) -> list[dict]:
    options: list[dict] = []
    for option in listed or []:
        if not isinstance(option, dict) or not option.get("id") or option.get("type") not in (SELECT, BOOLEAN):
            continue
        options.append({
            "id": str(option["id"]),
            "name": str(option.get("name") or ""),
            "description": str(option.get("description") or ""),
            "category": str(option.get("category") or ""),
            "type": option["type"],
            "current": option.get("currentValue"),
            "choices": _choices(option.get("options")) if option["type"] == SELECT else [],
        })
    return options


def _carried(remembered: Any, options: list[dict]) -> dict[str, Any]:
    offered = {option["id"]: option for option in options}
    carried: dict[str, Any] = {}
    for option in remembered if isinstance(remembered, list) else []:
        target = offered.get(option.get("id")) if isinstance(option, dict) else None
        value = option.get("current") if target is not None else None
        if value is None or value == target["current"]:
            continue
        if target["type"] == SELECT and value not in {choice["value"] for choice in target["choices"]}:
            continue
        carried[target["id"]] = value
    return carried


def wanted_mode(permission_mode: Optional[str]) -> Optional[str]:
    """The mode a new agent session starts in, by id: CConnect's permission mode for new chats."""
    requested = permission_mode or settings_store.get("permission_mode")
    return cli_permission_mode(requested) if requested else None


def session_meta(hooks: dict) -> dict:
    """The Claude Code settings an agent session needs to resume this machine's chats."""
    env = {cli_settings.CODE_MODE_VAR: "1"} if cli_settings.get("code_mode") else {}
    settings = {key: value for key, value in (("env", env), ("hooks", hooks)) if value}
    return {"_meta": {"claudeCode": {"options": {"settings": settings}}}} if settings else {}


def remembered_choices(agent_id: str) -> dict[str, Any]:
    """What this agent was last left on, option by option, shared by the app and the terminal."""
    remembered = _defaults(agent_id)
    options = remembered.options if remembered and isinstance(remembered.options, list) else []
    return {option["id"]: option.get("current") for option in options if isinstance(option, dict) and option.get("id") and option.get("current") is not None}


def _starting(agent_id: str, options: list[dict], permission_mode: Optional[str]) -> dict[str, Any]:
    remembered = _defaults(agent_id)
    chosen = _carried(remembered.options if remembered else None, options)
    mode = next((option for option in options if option.get("category") == MODE_OPTION), None)
    wanted = wanted_mode(permission_mode)
    if mode is not None and wanted and wanted != mode["current"] and wanted in {choice["value"] for choice in mode["choices"]}:
        chosen[mode["id"]] = wanted
    return chosen


def remember_choice(agent_id: str, option_id: str, value: Any, options: Optional[list[dict]] = None) -> None:
    """Keep a choice made in any of the agent's chats as what its next chat starts from."""
    if options:
        _remember(agent_id, options=options)
        return
    remembered = _defaults(agent_id)
    known = remembered.options if remembered and isinstance(remembered.options, list) else []
    if any(isinstance(option, dict) and option.get("id") == option_id for option in known):
        _remember(agent_id, options=[{**option, "current": value} if option.get("id") == option_id else option for option in known])


def _modes(modes: Any) -> list[dict]:
    if not isinstance(modes, dict) or not isinstance(modes.get("availableModes"), list):
        return []
    return [{
        "id": MODE_OPTION,
        "name": "",
        "description": "",
        "category": MODE_OPTION,
        "type": SELECT,
        "current": modes.get("currentModeId"),
        "choices": [
            {"value": str(mode.get("id")), "name": str(mode.get("name") or mode.get("id")), "description": str(mode.get("description") or "")}
            for mode in modes["availableModes"]
            if isinstance(mode, dict) and mode.get("id")
        ],
        "legacy": True,
    }]


def _commands(listed: Any) -> list[dict]:
    return [
        {
            "name": str(command.get("name")),
            "description": str(command.get("description") or ""),
            "kind": "prompt",
            "argument_hint": str((command.get("input") or {}).get("hint") or "") or None,
            "aliases": [],
        }
        for command in listed or []
        if isinstance(command, dict) and command.get("name")
    ]


class AgentSession:
    def __init__(
        self,
        agent_id: str,
        cwd: str,
        project_key: str,
        resume: Optional[str] = None,
        capabilities: Optional[list[str]] = None,
        guided: bool = False,
        permission_mode: Optional[str] = None,
    ):
        self.agent_id = agent_id
        self.permission_mode = permission_mode
        self.cwd = cwd
        self.project_key = project_key
        self.capabilities = list(capabilities or ())
        self.guided = guided
        self._mcp: Optional[AgentMcp] = None
        self.session_id: Optional[str] = resume
        self.connection: Optional[AgentConnection] = None
        self._described: Optional[AgentConnection] = None
        self.status = CONNECTING
        self.reason: Optional[str] = None
        self.detail = ""
        self.title: Optional[str] = None
        self._named: Optional[str] = None
        self._named_for: Optional[str] = None
        self.options: list[dict] = []
        self.commands: list[dict] = []
        self.usage: Optional[dict] = None
        self.todos: list[dict] = []
        self.rows: list[dict] = []
        self.attached: set[Path] = set()
        self.released = False
        self.reader = acp_events.UpdateReader(self._share, self._watch, lambda: self.project_key, lambda: self._cancelled.is_set())
        self._replaying = False
        self._replayed: list[dict] = []
        self._turn: Optional[list[dict]] = None
        self._cancelled = asyncio.Event()
        self._emit: Optional[Emit] = None
        self._ask: Optional[Ask] = None
        self._terminals: dict[str, terminal.Terminal] = {}
        self._limits: dict[str, int] = {}
        self._opening: Optional[asyncio.Task] = None
        self._loading = asyncio.Lock()
        self._signing_in: Optional[asyncio.Task] = None
        self._chosen: dict[str, Any] = {}
        if self._process_up():
            self.status = LOADING
            self._recall()

    def bind(self, emit: Emit, ask: Ask) -> None:
        self._emit = emit
        self._ask = ask

    @property
    def ready(self) -> bool:
        return self.connection is not None and self.status == READY

    @property
    def rested(self) -> bool:
        return self.released and self.status == READY

    def outdate(self) -> None:
        self.status = CONNECTING

    def snapshot(self) -> dict:
        connection = self._described
        capabilities = connection.capabilities if connection is not None else {}
        prompt = capabilities.get("promptCapabilities") or {}
        return {
            "type": "agent_state",
            "agent": self.agent_id,
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail,
            "session_id": self.session_id,
            "title": self._shown_title(),
            "options": self.options,
            "commands": self.commands,
            "usage": self.usage,
            "methods": connection.methods() if connection is not None and self.status == SIGN_IN else [],
            "signing_in": self._signing_in is not None,
            "login_url": connection.login_url if connection is not None and self._signing_in is not None else None,
            "prompt": {"image": bool(prompt.get("image")), "audio": bool(prompt.get("audio")), "embedded": bool(prompt.get("embeddedContext"))},
            "sessions": session_support(connection),
            "logout": _present(capabilities.get("auth") or {}, "logout"),
            "info": (connection.info.get("agentInfo") if connection is not None else None) or None,
            "accounts": connection.accounts if connection is not None else [],
        }

    def _shown_title(self) -> Optional[str]:
        if self._named_for != self.session_id:
            self._named_for = self.session_id
            self._named = _titles(self.agent_id).get(self.session_id or "")
        return self._named or self.title

    async def renamed(self, title: Optional[str]) -> None:
        self._named_for = self.session_id
        self._named = title
        await self._announce()

    async def _announce(self) -> None:
        if self._emit is not None:
            await self._emit(self.snapshot())

    def _fail(self, status: str, detail: str, reason: Optional[str] = None) -> None:
        self.status = status
        self.reason = reason
        self.detail = detail

    async def open(self, resume: Optional[str] = None, signing_in: bool = False, create_now: bool = False) -> None:
        self.released = False
        signed_out = self.status == SIGN_IN
        self.status = LOADING if self._process_up() else CONNECTING
        self.reason, self.detail = None, ""
        await self._announce()
        try:
            async with self._loading:
                connection = await self._connect()
                if await connection.needs_sign_in():
                    raise AcpError(AUTH_REQUIRED, "")
                if resume:
                    await self._resume(connection, resume)
                elif create_now or not self._recall():
                    await self._create(connection)
            self.status = READY
        except AcpError as exc:
            if exc.code == AUTH_REQUIRED:
                self._fail(SIGN_IN, str(exc), LOGIN_FAILED if signing_in else None)
            else:
                self._fail(FAILED, str(exc))
        except agents.AgentError as exc:
            self._fail(FAILED, exc.detail, exc.reason)
        except OSError as exc:
            self._fail(FAILED, str(exc))
        await self._announce()
        if signed_out and self.status == READY:
            watch.refresh(self.agent_id)
        elif self.status == READY:
            watch.changed(self.agent_id, self.cwd)
        if resume and self._emit is not None:
            await self._emit(self.history())

    def history(self) -> dict:
        return {"type": "history", "items": list(self.rows)}

    def reopen(self, signing_in: bool = False) -> None:
        if self._opening is None or self._opening.done():
            self._opening = asyncio.create_task(self.open(self.session_id, signing_in))

    async def _connect(self) -> AgentConnection:
        if self.connection is not None and self.connection.alive:
            return self.connection
        if self.connection is not None:
            self.connection.watchers.discard(self)
            pool.give(self.connection)
            self.connection = None
        self.connection = self._described = await pool.take(self.agent_id, self.cwd)
        self.connection.watchers.add(self)
        return self.connection

    def auth_changed(self) -> None:
        connection = self.connection
        if connection is None:
            return
        if connection.auth_required and self.status == READY and self._turn is None:
            self._fail(SIGN_IN, "")
        elif not connection.auth_required and self.status == SIGN_IN and self._signing_in is None:
            self.reopen()
            return
        asyncio.get_running_loop().create_task(self._announce())

    def _process_up(self) -> bool:
        return (self.connection is not None and self.connection.alive) or pool.find(self.agent_id, self.cwd) is not None

    def _recall(self) -> bool:
        remembered = _defaults(self.agent_id)
        if remembered is None or not isinstance(remembered.options, list):
            return False
        self.options = [{**option, "current": self._chosen.get(option["id"], option.get("current"))} for option in remembered.options]
        self.commands = remembered.commands or []
        return True

    async def _context(self, connection: AgentConnection) -> dict:
        """The cconnect tools and guides this chat hands the agent, in the shape its capabilities accept."""
        if not self.guided:
            return {"mcpServers": []}
        text = claude_runtime.system_append(self.cwd, self.capabilities, providers.AGENT_SCOPE)
        if self._mcp is None:
            self._mcp = AgentMcp(
                {"session_info": lambda: {"cwd": self.cwd, "session_id": self.session_id}, "capabilities": self.capabilities},
                text,
                guides=lambda: claude_runtime.system_guides(self.cwd, self.capabilities, providers.AGENT_SCOPE),
            )
            await self._mcp.start()
        http = bool((connection.capabilities.get("mcpCapabilities") or {}).get("http"))
        context: dict = {"mcpServers": [self._mcp.entry(http)]}
        if connection.session_capabilities.get("systemPrompt") is not None and text:
            context["systemPrompt"] = {"mode": "append", "content": [{"type": "text", "text": text}]}
        return context

    async def _create(self, connection: AgentConnection) -> None:
        result = await connection.call("session/new", {"cwd": self.cwd, **await self._context(connection)}) or {}
        self.session_id = str(result.get("sessionId") or "")
        connection.bind(self.session_id, self)
        _keep_id(connection, self.agent_id, self.session_id, self.cwd)
        self._setup(result)
        chosen = {**_starting(self.agent_id, self.options, self.permission_mode), **self._chosen}
        self._chosen = {}
        for option_id, value in chosen.items():
            await self.set_option(option_id, value)
        _remember(self.agent_id, options=self.options)

    async def _resume(self, connection: AgentConnection, session_id: str) -> None:
        """Reopen a session, or start a new one when the agent no longer has it."""
        try:
            await self._attach(connection, session_id, replay=True)
        except AcpError as exc:
            if exc.code not in MISSING_SESSION and not await _gone(connection, self.cwd, session_id):
                raise
            connection.unbind(session_id)
            self.rows, self.todos = [], []
            await self._create(connection)

    async def _attach(self, connection: AgentConnection, session_id: str, replay: bool) -> None:
        self.session_id = session_id
        connection.bind(session_id, self)
        context = await self._context(connection)
        params = {"sessionId": session_id, "cwd": self.cwd, **context, **session_meta(self._mcp.hooks() if self._mcp else {})}
        if replay and connection.capabilities.get("loadSession"):
            self._replaying, self._replayed = True, []
            try:
                result = await connection.call("session/load", params)
            finally:
                self._replaying = False
            replayed, self._replayed = self._replayed, []
            self.rows = event_rows.rows_of(replayed)
            self.todos = next((event.get("items") or [] for event in reversed(replayed) if event.get("type") == "todos"), [])
        elif _present(connection.session_capabilities, "resume"):
            result = await connection.call("session/resume", params)
        elif connection.capabilities.get("loadSession"):
            self._replaying = True
            try:
                result = await connection.call("session/load", params)
            finally:
                self._replaying, self._replayed = False, []
        else:
            connection.unbind(session_id)
            await self._create(connection)
            return
        self._setup(result or {})

    def _setup(self, result: dict) -> None:
        options = options_of(result.get("configOptions"))
        self.options = options or _modes(result.get("modes"))

    async def _ensure(self) -> AgentConnection:
        async with self._loading:
            connection = self.connection
            if connection is not None and connection.alive and self.session_id in connection.receivers:
                return connection
            rested, self.released = self.released, False
            if rested:
                await registry.relieve()
            chosen = self.options if rested else []
            connection = await self._connect()
            if self.session_id:
                await self._attach(connection, self.session_id, replay=False)
            else:
                await self._create(connection)
            for option_id, value in _carried(chosen, self.options).items():
                await self.set_option(option_id, value)
        self.status = READY
        await self._announce()
        if rested:
            await registry.trim(None)
        return connection

    async def _roused(self) -> bool:
        if not self.rested:
            return self.connection is not None
        try:
            await self._ensure()
        except agents.AgentError as exc:
            self._fail(FAILED, exc.detail, exc.reason)
        except AcpError as exc:
            self._fail(SIGN_IN if exc.code == AUTH_REQUIRED else FAILED, str(exc))
        except OSError as exc:
            self._fail(FAILED, str(exc))
        else:
            return True
        await self._announce()
        return False

    async def received(self, update: dict) -> None:
        kind = update.get("sessionUpdate")
        if kind == "config_option_update":
            self.options = options_of(update.get("configOptions")) or self.options
        elif kind == "current_mode_update":
            self.options = [{**option, "current": update.get("currentModeId")} if option.get("legacy") else option for option in self.options]
        elif kind == "available_commands_update":
            self.commands = _commands(update.get("availableCommands"))
            _remember(self.agent_id, commands=self.commands)
        elif kind == "session_info_update":
            if "title" in update:
                self.title = update.get("title")
                watch.changed(self.agent_id, self.cwd)
        elif kind == "usage_update":
            self.usage = {"used": update.get("used"), "size": update.get("size"), "cost": update.get("cost")}
            if not self._replaying:
                await self._publish({"type": "context", "context_tokens": update.get("used"), "context_window": update.get("size")})
        else:
            events = await self.reader.events(update, self._replaying)
            if self._replaying:
                self._replayed.extend(events)
            else:
                for event in events:
                    await self._publish(event)
            return
        if not self._replaying:
            await self._announce()

    async def _publish(self, event: dict) -> None:
        if event.get("type") == "todos":
            self.todos = event.get("items") or []
        if self._turn is not None:
            self._turn.append(event)
        else:
            self.rows.extend(event_rows.rows_of([event]))
        if self._emit is not None:
            await self._emit(event)

    def dropped(self) -> None:
        if self.released:
            return
        steady = self.status in (READY, SIGN_IN)
        self.status = CLOSED
        asyncio.get_running_loop().create_task(self._announce())
        if steady:
            self.reopen()

    def _content(self, text: str, files: list[str]) -> list[dict]:
        prompt = (self.connection.capabilities.get("promptCapabilities") or {}) if self.connection is not None else {}
        blocks: list[dict] = [{"type": "text", "text": text}] if text else []
        for relpath in files:
            path = shared.resolve_file(relpath)
            if path is None:
                continue
            self.attached.add(path.resolve())
            encoded = attachments.encode_image(path) if prompt.get("image") and media_formats.is_image(path.name) else None
            if encoded:
                blocks.append({"type": "image", "mimeType": encoded[0], "data": encoded[1]})
            heard = attachments.encode_audio(path) if prompt.get("audio") and media_formats.is_audio(path.name) else None
            if heard:
                blocks.append({"type": "audio", "mimeType": heard[0], "data": heard[1]})
            blocks.append({"type": "resource_link", "uri": path.as_uri(), "name": path.name, **({"mimeType": mime} if (mime := mimetypes.guess_type(path.name)[0]) else {})})
        return blocks

    async def prompt(self, text: str, files: list[str]) -> list[dict]:
        """Run one prompt turn and return the events that close it."""
        self._cancelled.clear()
        self._turn = [{"type": "user_text", "text": text}]
        try:
            connection = await self._ensure()
            result = await connection.call("session/prompt", {"sessionId": self.session_id, "prompt": self._content(text, files)}) or {}
            reason = result.get("stopReason")
            for event in self.reader.cut_short() if reason == CANCELLED_REASON else ():
                await self._publish(event)
            closing = [{"type": "stop", "reason": reason, "severity": STOP_SEVERITY}] if reason in STOP_REASONS else []
            self._turn.extend([{"type": "interrupted"}] if reason == CANCELLED_REASON else closing)
        except AcpError as exc:
            if exc.code == AUTH_REQUIRED:
                self._fail(SIGN_IN, str(exc))
                await self._announce()
                return [{"type": "error", "message": str(exc)}]
            refused = api_error(str(exc), None)
            self._turn.append(refused)
            return [refused]
        except agents.AgentError as exc:
            self._fail(FAILED, exc.detail, exc.reason)
            await self._announce()
            return [{"type": "error", "message": exc.detail or exc.reason}]
        finally:
            self._commit()
        return [*closing, {"type": "result", "session_id": self.session_id, "cost_usd": None, "is_error": False}]

    def _commit(self) -> None:
        turn, self._turn = self._turn or [], None
        self.rows.extend(event_rows.rows_of(turn))
        if self.session_id:
            watch.changed(self.agent_id, self.cwd)

    async def control(self, subtype: str, _payload: dict) -> bool:
        connection = self.connection
        if subtype != "interrupt" or connection is None or not self.session_id:
            return False
        self._cancelled.set()
        await connection.notify("session/cancel", {"sessionId": self.session_id})
        return True

    async def choose(self, option_id: str, value: Any) -> None:
        if not await self._roused():
            return
        await self.set_option(option_id, value)
        if self.options:
            _remember(self.agent_id, options=self.options)

    async def set_option(self, option_id: str, value: Any) -> None:
        option = next((item for item in self.options if item["id"] == option_id), None)
        connection = self.connection
        if option is None or connection is None:
            return
        if not self.session_id:
            self._chosen[option_id] = value
            self.options = [{**item, "current": value} if item is option else item for item in self.options]
            await self._announce()
            return
        try:
            if option.get("legacy"):
                await connection.call("session/set_mode", {"sessionId": self.session_id, "modeId": str(value)})
                self.options = [{**item, "current": str(value)} if item is option else item for item in self.options]
            else:
                params = {"sessionId": self.session_id, "configId": option_id, "value": value}
                result = await connection.call("session/set_config_option", {**params, "type": BOOLEAN} if option["type"] == BOOLEAN else params) or {}
                self.options = options_of(result.get("configOptions")) or self.options
        except AcpError as exc:
            await self._publish({"type": "api_error", "text": str(exc), "severity": "warning"})
        await self._announce()

    async def login(self, method_id: str) -> None:
        connection = self.connection
        if connection is None or self._ask is None:
            return
        self._signing_in = asyncio.current_task()
        await self._announce()
        try:
            await connection.authenticate(method_id, self._ask, self._announce)
        except AcpError as exc:
            self._fail(SIGN_IN, str(exc), LOGIN_FAILED)
            return
        except asyncio.CancelledError:
            return
        finally:
            self._signing_in = None
            await self._announce()
        await self.open(self.session_id, signing_in=True)

    def cancel_login(self) -> None:
        if self._signing_in is not None:
            self._signing_in.cancel()

    async def logout(self) -> None:
        if not await self._roused():
            return
        connection = self.connection
        try:
            await connection.logout()
        except AcpError as exc:
            await self._publish({"type": "api_error", "text": str(exc), "severity": "warning"})
            return
        self._fail(SIGN_IN, "")
        await self._announce()
        watch.refresh(self.agent_id)

    async def _wait(self, asked: Awaitable[dict]) -> Optional[dict]:
        answer = asyncio.ensure_future(asked)
        stop = asyncio.ensure_future(self._cancelled.wait())
        done, _ = await asyncio.wait({answer, stop}, return_when=asyncio.FIRST_COMPLETED)
        stop.cancel()
        if answer in done:
            return answer.result()
        answer.cancel()
        return None

    async def requested(self, method: str, params: dict) -> Any:
        if method == "session/request_permission":
            return await self._permission(params)
        if method == "elicitation/create":
            return await self._elicit(params)
        if method == "fs/read_text_file":
            return {"content": self._read(params)}
        if method == "fs/write_text_file":
            await self._write(params)
            return {}
        if method in TERMINAL_METHODS:
            return await self._terminal(method, params)
        raise AcpError(METHOD_NOT_FOUND, f"{method} is not supported")

    async def _permission(self, params: dict) -> dict:
        if self._ask is None:
            return CANCELLED
        payload = acp_events.permission(params, self.reader.tools)
        answer = await self._wait(self._ask(payload))
        if answer is None:
            return CANCELLED
        outcome = acp_events.permission_outcome(answer, params)
        resolved = acp_events.resolved_id(answer.get("option_id"), payload["options"])
        acp_events.deny(params, resolved, self.reader.tools)
        if self._turn is not None and outcome["outcome"]["outcome"] == "selected":
            key = f"permission-{len(self._turn)}"
            self._turn.extend([
                {"type": "interaction_request", "id": key, **payload},
                {"type": "interaction_resolved", "id": key, "option_id": resolved},
            ])
        return outcome

    async def _elicit(self, params: dict) -> dict:
        if self._ask is None:
            return elicitation.cancelled()
        answer = await self._wait(self._ask(elicitation.form(params)))
        return elicitation.answer(answer, params) if answer is not None else elicitation.cancelled()

    def _path(self, raw: Any) -> Path:
        path = Path(str(raw or ""))
        if not path.is_absolute():
            raise AcpError(INVALID_PARAMS, f"{path} is not an absolute path")
        resolved = path.resolve()
        allowed = (Path(self.cwd).resolve(), shared.project_dir(self.project_key).resolve())
        if not any(resolved.is_relative_to(folder) for folder in allowed):
            raise AcpError(INVALID_PARAMS, f"{path} is outside {self.cwd}")
        return resolved

    def _readable(self, raw: Any) -> Path:
        """A path inside the working folder, or a file the user attached to this session."""
        path = Path(str(raw or ""))
        return path.resolve() if path.is_absolute() and path.resolve() in self.attached else self._path(raw)

    def _read(self, params: dict) -> str:
        path = self._readable(params.get("path"))
        try:
            text = path.read_bytes().decode("utf-8", errors="replace")
        except FileNotFoundError:
            raise AcpError(RESOURCE_NOT_FOUND, f"{path} does not exist") from None
        line, limit = params.get("line"), params.get("limit")
        if not isinstance(line, int) and not isinstance(limit, int):
            return text
        lines = text.splitlines(keepends=True)
        start = max(line - 1, 0) if isinstance(line, int) else 0
        return "".join(lines[start:start + limit] if isinstance(limit, int) else lines[start:])

    async def _write(self, params: dict) -> None:
        path = self._path(params.get("path"))
        content = str(params.get("content") or "")
        old = path.read_bytes().decode("utf-8", errors="replace") if path.is_file() else ""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        for event in self.reader.written(str(path), old, content):
            await self._publish(event)

    async def _terminal(self, method: str, params: dict) -> dict:
        if method == "terminal/create":
            return self._spawn(params)
        held = self._terminals.get(str(params.get("terminalId") or ""))
        if held is None:
            raise AcpError(RESOURCE_NOT_FOUND, "no such terminal")
        if method == "terminal/output":
            return self._output(held)
        if method == "terminal/wait_for_exit":
            await held.exited.wait()
            return {"exitCode": held.exit_status, "signal": None}
        held.close()
        if method == "terminal/release":
            self._terminals.pop(held.id, None)
            self._limits.pop(held.id, None)
        return {}

    def _spawn(self, params: dict) -> dict:
        command = str(params.get("command") or "")
        program = shutil.which(command) or command
        env = {**os.environ, **{str(item.get("name")): str(item.get("value") or "") for item in params.get("env") or [] if isinstance(item, dict) and item.get("name")}}
        cwd = str(self._path(params["cwd"])) if params.get("cwd") else self.cwd
        try:
            held = terminal.spawn([cwd], command, argv=[program, *[str(arg) for arg in params.get("args") or []]], env=env)
        except (OSError, ValueError) as exc:
            raise AcpError(INVALID_PARAMS, str(exc)) from None
        self._terminals[held.id] = held
        if isinstance(params.get("outputByteLimit"), int):
            self._limits[held.id] = params["outputByteLimit"]
        return {"terminalId": held.id}

    def _output(self, held: terminal.Terminal) -> dict:
        data = held.tail(0).encode("utf-8")
        limit = self._limits.get(held.id)
        truncated = held.overflowed or (limit is not None and len(data) > limit)
        if limit is not None and len(data) > limit:
            data = data[-limit:]
        exited = {"exitStatus": {"exitCode": held.exit_status, "signal": None}} if not held.alive else {}
        return {"output": data.decode("utf-8", errors="ignore"), "truncated": truncated, **exited}

    def _watch(self, tool_id: str, terminal_id: str) -> None:
        held = self._terminals.get(terminal_id)
        if held is not None:
            asyncio.get_running_loop().create_task(self._follow(tool_id, held))

    async def _follow(self, tool_id: str, held: terminal.Terminal) -> None:
        _, queue = held.attach(0, 0)
        try:
            running = True
            while running:
                running = await queue.get() is not None
                while running and not queue.empty():
                    running = queue.get_nowait() is not None
                shown = {"type": "tool_result", "tool_use_id": tool_id, "content": held.tail(OUTPUT_LIMIT)}
                await self._publish({**shown, "partial": True} if running else shown)
        finally:
            held.detach(queue)

    async def _share(self, data: bytes, mime: str, uri: str) -> Optional[dict]:
        suffix = Path(urlparse(uri).path).suffix if uri else mimetypes.guess_extension(mime) or ""
        name = f"agent-{hashlib.sha256(data).hexdigest()[:16]}{suffix}"
        target = shared.project_dir(self.project_key) / name
        if not target.exists():
            await asyncio.to_thread(target.write_bytes, data)
        found = listing({"paths": [name]}, self.project_key)
        return found[0] if found else None

    @property
    def holding(self) -> bool:
        return self.connection is not None

    async def release(self, linger: bool = True) -> None:
        for held in self._terminals.values():
            held.close()
        self._terminals.clear()
        self._limits.clear()
        connection, self.connection = self.connection, None
        self.released = True
        served, self._mcp = self._mcp, None
        if served is not None:
            await served.close()
        if connection is not None:
            connection.watchers.discard(self)
            if self.session_id:
                connection.unbind(self.session_id)
                await _close(connection, self.session_id)
            pool.give(connection, linger)


def runner(live: Any, session: AgentSession, text: str, files: list[str], seed_id: Optional[str]):
    """The work a chat runs for one prompt and for the ones queued behind it."""

    def factory(_ask_user, _emit):
        async def turns():
            item: Optional[dict] = {"id": seed_id, "text": text, "attachments": files}
            while item is not None:
                yield {
                    "type": "dequeued",
                    "ids": [item["id"]] if item.get("id") else [],
                    "text": item["text"],
                    "consumed": 0,
                }
                live.set_transport(session)
                for event in await session.prompt(item["text"], item.get("attachments") or []):
                    yield event
                item = await live.take_queued()
                if item is not None:
                    await live.commit_user(item["id"], item["text"])

        return turns()

    return factory


async def _every(connection: AgentConnection, cwd: Optional[str] = None) -> AsyncIterator[dict]:
    """Every session the agent lists, asking only for `cwd` when one is given."""
    cursor: Optional[str] = None
    while True:
        params = {**({"cwd": cwd} if cwd else {}), **({"cursor": cursor} if cursor else {})}
        result = await connection.call("session/list", params) or {}
        for item in result.get("sessions") or []:
            if isinstance(item, dict) and item.get("sessionId"):
                yield item
        following = result.get("nextCursor")
        if not following or following == cursor:
            return
        cursor = following


def _in_folder(item: dict, folder: str) -> bool:
    return not isinstance(item.get("cwd"), str) or files.folder_key(item["cwd"]) == folder


def _folders(spelled: Iterable[str]) -> list[str]:
    """Each folder once, in the spelling it first came with."""
    found: dict[str, str] = {}
    for folder in spelled:
        if folder:
            found.setdefault(files.folder_key(folder), folder)
    return list(found.values())


async def _gone(connection: AgentConnection, cwd: str, session_id: str) -> bool:
    if not _present(connection.session_capabilities, "list"):
        return False
    folder = files.folder_key(cwd)
    try:
        async for item in _every(connection, cwd):
            if item["sessionId"] == session_id and _in_folder(item, folder):
                return False
    except AcpError:
        return False
    return True


def _activity(agent_id: str, session_id: str) -> Optional[str]:
    from services import chat_terminal

    held = chat_terminal.state_of(session_id, agent_id)
    if held is not None:
        return held[0]
    live = registry.get_by_session(session_id, agent_id)
    return live.activity if live else None


def _in_terminal(agent_id: str, session_id: str) -> bool:
    from services import chat_terminal

    return chat_terminal.holds(session_id, agent_id)


_told: dict[tuple[str, str], tuple[list[dict], list[str], dict[str, bool]]] = {}


async def all_sessions(agent_id: str, cwd: str) -> tuple[list[dict], list[str], dict[str, bool]]:
    place = agent_id, files.folder_key(cwd)
    if place not in _told or pool.find(agent_id, cwd) is not None:
        connection = await pool.take(agent_id, cwd)
        try:
            _told[place] = *await _sessions_of(connection, agent_id, cwd), session_support(connection)
        finally:
            pool.give(connection)
    listed, folders, support = _told[place]
    removed = projects.removed_keys()
    folders = [folder for folder in folders if project_key_for(folder) not in removed]
    titles = _titles(agent_id)
    current = [
        {
            **item,
            "title": titles.get(item["session_id"]) or item["title"],
            "activity": _activity(agent_id, item["session_id"]),
            "terminal": _in_terminal(agent_id, item["session_id"]),
        }
        for item in listed
    ]
    return current, folders, support


async def _sessions_of(connection: AgentConnection, agent_id: str, cwd: str) -> tuple[list[dict], list[str]]:
    if _present(connection.session_capabilities, "list"):
        every = [item async for item in _every(connection)]
        folder = files.folder_key(cwd)
        listed = [
            {"session_id": str(item["sessionId"]), "title": item.get("title"), "updated_at": item.get("updatedAt"), "cwd": item.get("cwd")}
            for item in every
            if _in_folder(item, folder)
        ]
        return listed, _folders(item["cwd"] for item in every if isinstance(item.get("cwd"), str))
    if not (connection.capabilities.get("loadSession") or _present(connection.session_capabilities, "resume")):
        return [], []
    known = _known(agent_id)
    listed = [
        {"session_id": session_id, "title": None, "updated_at": None, "cwd": cwd}
        for session_id, folder in known.items()
        if folder == cwd
    ]
    return listed, _folders(known.values())


async def rename(agent_id: str, cwd: str, session_id: str, title: str) -> None:
    """Give a session the user's own title over the agent's; an empty title gives it back the agent's."""
    clean = title.strip() or None
    _name(agent_id, session_id, clean)
    live = registry.get_by_session(session_id, agent_id)
    if live is not None and isinstance(live.agent, AgentSession):
        await live.agent.renamed(clean)
    watch.changed(agent_id, cwd)


async def _forget(connection: AgentConnection, agent_id: str, session_id: str) -> None:
    if _present(connection.session_capabilities, "delete"):
        await connection.call("session/delete", {"sessionId": session_id})
    _drop_known(agent_id, session_id)
    _name(agent_id, session_id, None)


async def forget(agent_id: str, cwd: str, session_id: str) -> None:
    """Delete a session the agent keeps, along with what this server kept of it."""
    connection = await pool.take(agent_id, cwd)
    try:
        await _forget(connection, agent_id, session_id)
    finally:
        pool.give(connection)
    watch.changed(agent_id, cwd)


async def forget_folder(agent_id: str, cwd: str) -> list[str]:
    connection = await pool.take(agent_id, cwd)
    gone: list[str] = []
    try:
        listed, _ = await _sessions_of(connection, agent_id, cwd)
        for item in listed:
            if item["cwd"] is not None:
                await _forget(connection, agent_id, item["session_id"])
                gone.append(item["session_id"])
    finally:
        pool.give(connection)
        watch.changed(agent_id, cwd)
    return gone


async def fork(agent_id: str, cwd: str, session_id: str) -> str:
    connection = await pool.take(agent_id, cwd)
    try:
        result = await connection.call("session/fork", {"sessionId": session_id, "cwd": cwd, "mcpServers": []}) or {}
        forked = str(result.get("sessionId") or "")
        _keep_id(connection, agent_id, forked, cwd)
    finally:
        pool.give(connection)
    watch.changed(agent_id, cwd)
    return forked


async def _snapshot(agent_id: str, cwd: str) -> dict:
    reason = None
    support = session_support(None)
    folders: list[str] = []
    try:
        listed, folders, support = await all_sessions(agent_id, cwd)
    except AcpError as exc:
        listed = None
        reason = SIGN_IN if exc.code == AUTH_REQUIRED else FAILED
    except (agents.AgentError, OSError):
        listed = None
        reason = FAILED
    return {
        "type": "sessions",
        "agent": agent_id,
        "cwd": cwd,
        "sessions": listed,
        "folders": folders,
        "support": support,
        "reason": reason,
    }


class SessionsWatch:
    def __init__(self):
        self._watching: dict[asyncio.Queue, tuple[str, str]] = {}

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._watching[queue] = ("", "")
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._watching.pop(queue, None)

    def watch(self, queue: asyncio.Queue, agent_id: str, cwd: str) -> None:
        if queue in self._watching and agent_id and cwd:
            self._watching[queue] = (agent_id, cwd)
            asyncio.get_running_loop().create_task(self._push(agent_id, cwd, [queue]))

    def _watchers(self, agent_id: str, cwd: str) -> dict[str, list[asyncio.Queue]]:
        """The queues watching a folder, by the spelling each one watches it with."""
        wanted = files.folder_key(cwd)
        found: dict[str, list[asyncio.Queue]] = {}
        for queue, (agent, folder) in self._watching.items():
            if agent == agent_id and folder and files.folder_key(folder) == wanted:
                found.setdefault(folder, []).append(queue)
        return found

    def changed(self, agent_id: str, cwd: str) -> None:
        unwatched = {cwd: []} if pool.find(agent_id, cwd) is not None else {}
        for folder, queues in (self._watchers(agent_id, cwd) or unwatched).items():
            asyncio.get_running_loop().create_task(self._push(agent_id, folder, queues))

    def refresh(self, agent_id: str) -> None:
        for folder in {files.folder_key(cwd): cwd for agent, cwd in self._watching.values() if agent == agent_id and cwd}.values():
            self.changed(agent_id, folder)

    def refresh_all(self) -> None:
        for agent_id, cwd in {(agent, files.folder_key(cwd)): (agent, cwd) for agent, cwd in self._watching.values() if agent and cwd}.values():
            self.changed(agent_id, cwd)

    def activity(self, agent_id: str, cwd: str, session_id: str, activity: Optional[str]) -> None:
        terminal = _in_terminal(agent_id, session_id)
        for folder, queues in self._watchers(agent_id, cwd).items():
            update = {
                "type": "activity",
                "agent": agent_id,
                "cwd": folder,
                "session_id": session_id,
                "activity": activity,
                "terminal": terminal,
            }
            for queue in queues:
                queue.put_nowait(update)

    async def _push(self, agent_id: str, cwd: str, queues: list[asyncio.Queue]) -> None:
        snapshot = await _snapshot(agent_id, cwd)
        for queue in queues:
            if self._watching.get(queue) == (agent_id, cwd):
                queue.put_nowait(snapshot)


watch = SessionsWatch()
