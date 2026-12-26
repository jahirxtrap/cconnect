"""CLI processes kept connected between turns, and the settings that govern them."""

from __future__ import annotations

import asyncio
import itertools
from contextlib import suppress
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

import psutil
from loguru import logger

from services import cli_info, control_requests, elicitation, mods, settings_store, usage

CLOSE_TIMEOUT = 20.0
OWN_TURN_TIMEOUT = 300.0
_MEGABYTE = 1024 * 1024
TURN_MESSAGES = frozenset({"AssistantMessage", "UserMessage", "StreamEvent"})
SIDE_QUESTION = "side_question"
REWIND = "rewind_conversation"
_REWINDS_IN_PLACE = "rewind_replaces_restart_v2"
UNATTENDED = "Nobody can answer this now: no turn is running in this chat, so there is no one to ask."


def opens_turn(message: Any) -> bool:
    """Whether a message is of the main conversation's turn, not of a background subagent."""
    return type(message).__name__ in TURN_MESSAGES and not getattr(message, "parent_tool_use_id", None)


async def _synthetic(text: str) -> AsyncIterator[dict]:
    yield {"type": "user", "message": {"role": "user", "content": text}, "parent_tool_use_id": None, "isSynthetic": True}


class TurnBinding:
    def __init__(self, emit, ask_user, request_compact, reload, session_info):
        self.emit = emit
        self.ask_user = ask_user
        self.request_compact = request_compact
        self.reload = reload
        self.session_info = session_info


class PersistentSession:
    def __init__(self, shape: dict):
        self.shape = shape
        self.mark: Optional[dict] = None
        self.restart_pending = False
        self.features: frozenset[str] = frozenset()
        self.connecting = asyncio.Lock()
        self._passing = asyncio.Lock()
        self.client: Any = None
        self.inbox: Optional[asyncio.Queue] = None
        self.turn: Optional[TurnBinding] = None
        self.listener: Optional[Callable[[dict], Awaitable[None]]] = None
        self.answerer: Optional[mods.Answerer] = None
        self.changed: Optional[Callable[[], None]] = None
        self.runner: Optional[Callable[..., Awaitable[bool]]] = None
        self.lazy: Any = None
        self.relay: Any = None
        self.surface = False
        self._attaching = asyncio.Lock()
        self._reattach: Optional[asyncio.Task] = None
        self._reader: Optional[asyncio.Task] = None
        self._owner: Optional[asyncio.Task] = None
        self._stop = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._own_turn = False
        self._aside = False

    @property
    def connected(self) -> bool:
        return self.client is not None

    @property
    def unread(self) -> bool:
        return self.turn is None and self._own_turn

    @property
    def aside(self) -> bool:
        """Whether the turn the CLI runs on its own so far holds only a background subagent's messages."""
        return self._aside

    def bind(self, turn: TurnBinding) -> None:
        self.turn = turn

    async def unbind(self) -> None:
        self.turn = None
        await self._pass_unread(self.inbox)

    async def report_crons(self, input_data, tool_use_id, context) -> dict:
        await self._notify({"type": "session_crons", "crons": (input_data or {}).get("session_crons") or []})
        return {}

    async def emit(self, event: dict) -> None:
        turn = self.turn
        if turn is not None and turn.emit is not None:
            await turn.emit(event)

    async def ask_user(self, payload: dict) -> dict:
        turn = self.turn
        if turn is None or turn.ask_user is None:
            return {"behavior": "deny", "message": UNATTENDED}
        return await turn.ask_user(payload)

    def request_compact(self, instructions: str, then: str) -> None:
        turn = self.turn
        if turn is not None and turn.request_compact is not None:
            turn.request_compact(instructions, then)

    async def reload_turn(self, kind: str) -> Optional[dict]:
        turn = self.turn
        if turn is None or turn.reload is None:
            return None
        return await turn.reload(kind)

    def session_info(self) -> dict:
        turn = self.turn
        if turn is None or turn.session_info is None:
            return {}
        return turn.session_info()

    async def run_background(self, tool_use_id: str, description: str, work: Callable, summary: Callable[[str], str]) -> bool:
        runner = self.runner
        return runner is not None and await runner(tool_use_id, description, work, summary)

    async def tell(self, text: str) -> bool:
        if self.client is None:
            return False
        try:
            await self.client.query(_synthetic(text))
        except Exception as exc:
            logger.warning(f"message to the CLI dropped: {type(exc).__name__}: {exc}")
            return False
        return True

    async def connect(self, options: Any) -> None:
        ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self.features = frozenset()
        self._stop = asyncio.Event()
        self._owner = asyncio.create_task(self._own(options, ready))
        await ready

    async def _own(self, options: Any, ready: asyncio.Future) -> None:
        from claude_agent_sdk import ClaudeSDKClient

        try:
            async with ClaudeSDKClient(options=options) as client:
                self.client = client
                control_requests.serve(client, elicitation.answers(self.ask_user))
                mods.serve(client, self._answer)
                self.inbox = asyncio.Queue()
                if not ready.done():
                    ready.set_result(None)
                self._changed()
                await self._stop.wait()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc)
            elif not isinstance(exc, asyncio.CancelledError):
                logger.warning(f"persistent session ended: {type(exc).__name__}: {exc}")
        finally:
            if self.client is not None and self._owner is asyncio.current_task():
                logger.info(f"persistent CLI of chat {self.shape['scope']} ended by itself")
            self.client = None
            lazy, self.lazy = self.lazy, None
            if lazy is not None:
                await asyncio.shield(lazy.close())
            relay, self.relay = self.relay, None
            if relay is not None:
                await asyncio.shield(relay.close())
            self._changed()

    def _changed(self) -> None:
        if self.changed is not None:
            self.changed()

    def listen(self) -> asyncio.Queue:
        """The client's messages, read once and shared by every turn on this session."""
        if self._reader is None or self._reader.done():
            self._reader = asyncio.create_task(self._pump(self.client, self.inbox, self._stop))
        return self.inbox

    async def attach_surface(self) -> bool:
        """Attach CConnect's surface to the CLI unless it already is; whether it is."""
        async with self._attaching:
            client = self.client
            if self.surface or client is None or not mods.enabled() or not await mods.attach(client):
                return self.surface
            self.surface = True
            await self._notify({"type": "mod_surface", "attached": True})
            roster = await mods.panes(client)
            if roster is not None:
                await self._notify(roster)
            info = await client.get_server_info()
            await self._notify(mods.commands((info or {}).get("commands")))
            return True

    async def _answer(self, subtype: str, data: dict) -> Optional[dict]:
        answerer = self.answerer
        return await answerer(subtype, data) if self.surface and answerer is not None else None

    async def _notify(self, event: dict) -> None:
        listener = self.listener
        if listener is None:
            return
        try:
            await listener(event)
        except Exception as exc:
            logger.warning(f"mod event dropped: {type(exc).__name__}: {exc}")

    async def settle(self) -> None:
        """Wait out an unadopted turn of the CLI's own; system messages no turn read go out as loose ones."""
        from claude_agent_sdk import SystemMessage

        try:
            await asyncio.wait_for(self._idle.wait(), OWN_TURN_TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning("the CLI's own turn did not end; writing the next one anyway")
        inbox = self.inbox
        async with self._passing:
            while inbox is not None and not inbox.empty():
                message = inbox.get_nowait()
                if message is None:
                    inbox.put_nowait(None)
                    return
                if isinstance(message, SystemMessage):
                    await self._pass_loose(message)

    async def _pass_loose(self, message: Any) -> None:
        await self._notify({"type": "loose_system", "subtype": message.subtype, "data": message.data})

    async def _pass_unread(self, inbox: Optional[asyncio.Queue]) -> None:
        from claude_agent_sdk import SystemMessage

        async with self._passing:
            if inbox is None or self.turn is not None or self._own_turn:
                return
            waiting = [inbox.get_nowait() for _ in range(inbox.qsize())]
            loose = list(itertools.takewhile(lambda message: isinstance(message, SystemMessage), waiting))
            for message in waiting[len(loose):]:
                inbox.put_nowait(message)
            for message in loose:
                await self._pass_loose(message)

    async def _pump(self, client: Any, inbox: asyncio.Queue, stop: asyncio.Event) -> None:
        from claude_agent_sdk import RateLimitEvent, SystemMessage

        try:
            async for message in control_requests.messages(client):
                reading = self.turn is not None or self._own_turn
                if mods.handles(message) and not (reading and mods.prompt_dropped(message)):
                    for event in mods.events(message.subtype, message.data):
                        await self._notify(event)
                        if event["type"] == "mod_panes" and not self.surface and (self._reattach is None or self._reattach.done()):
                            self._reattach = asyncio.create_task(self.attach_surface())
                    continue
                if isinstance(message, RateLimitEvent):
                    limits = usage.limits_event(message.rate_limit_info)
                    if limits is not None:
                        await self._notify(limits)
                    continue
                kind = type(message).__name__
                aside = bool(getattr(message, "parent_tool_use_id", None))
                if kind == "ResultMessage":
                    self._idle.set()
                elif self.turn is None and kind in TURN_MESSAGES and not self._own_turn:
                    self._own_turn = True
                    self._aside = aside
                    self._idle.clear()
                    await self._notify({"type": "own_turn", "aside": aside})
                elif self._aside and opens_turn(message):
                    self._aside = False
                    await self._notify({"type": "own_turn_main"})
                if self.turn is not None or self._own_turn:
                    await inbox.put(message)
                elif isinstance(message, SystemMessage):
                    await inbox.put(message)
                    await self._pass_unread(inbox)
                if kind == "ResultMessage":
                    self._own_turn = False
                    self._aside = False
        except BaseException:
            pass
        finally:
            self._idle.set()
            stop.set()
            await inbox.put(None)
            self.surface = False
            await self._notify({"type": "mod_surface", "attached": False})

    async def request(self, subtype: str, **payload) -> Optional[dict]:
        if self.client is None:
            return None
        return await mods.request(self.client, subtype, **payload)

    async def answer_aside(self, question: str, history: list[dict]) -> Optional[str]:
        """The CLI's answer to a question asked beside its conversation, None when it gave none."""
        client = self.client
        if client is None:
            return None
        try:
            answer = await control_requests.ask(client, SIDE_QUESTION, question=question, history=history)
        except Exception as exc:
            logger.debug(f"side question unanswered: {type(exc).__name__}: {exc}")
            return None
        text = answer.get("response")
        return text if isinstance(text, str) and text.strip() and not answer.get("synthetic") else None

    async def reload(self, subtype: str, hold: bool = False) -> Optional[dict]:
        return await self.request(subtype, **({"hold_on_cache_impact": True} if hold else {}))

    async def prune_servers(self) -> None:
        if self.lazy is None or self.client is None:
            return
        if await self.lazy.outdated():
            self.restart_pending = True
            return
        for name in await self.lazy.prune():
            with suppress(Exception):
                await self.client.reconnect_mcp_server(name)

    async def rewind(self, prompts: list[str], anchor: str) -> bool:
        """Drop each prompt and what followed it, newest first; whether the chat now ends at the anchor."""
        if _REWINDS_IN_PLACE not in self.features:
            return False
        await self.settle()
        last = None
        for prompt in prompts:
            answer = await self.request(REWIND, target_message_uuid=prompt, replaces_restart=True)
            if answer and answer.get("rewound"):
                last = answer.get("precedingAssistantUuid")
        return last == anchor

    async def retune(self, changes: dict) -> None:
        """Retune the running CLI's model, mode and effort; each answers with a line, so bind a turn."""
        if "model" in changes:
            await self.client.set_model(changes["model"])
        if "permission_mode" in changes:
            await self.client.set_permission_mode(changes["permission_mode"])
        if "effort" in changes and await self.request("apply_flag_settings", settings=cli_info.effort_flags(changes["effort"], changes["ultracode"])) is None:
            self.restart_pending = True

    async def close(self, reason: str) -> None:
        self.turn = None
        self.mark = None
        self.restart_pending = False
        owner = self._owner
        self._owner = None
        self.client = None
        if owner is None:
            return
        logger.info(f"persistent CLI of chat {self.shape['scope']} closed: {reason}")
        self._stop.set()
        done, _ = await asyncio.wait({owner}, timeout=CLOSE_TIMEOUT)
        if not done:
            logger.warning("persistent session did not close within the grace window")


def enabled() -> bool:
    return bool(settings_store.get("persistent_sessions"))


def grace() -> float:
    return max(float(settings_store.get("session_grace") or 0), 0.0)


def limit() -> int:
    return max(int(settings_store.get("session_limit") or 1), 1)


def memory_short() -> bool:
    reserve = max(int(settings_store.get("memory_reserve") or 0), 0) * _MEGABYTE
    return reserve > 0 and psutil.virtual_memory().available < reserve


def shape_of(cwd: str, account: Optional[str], scope_id: str) -> dict:
    return {"cwd": cwd or "", "account": account or "", "scope": scope_id or ""}


class SessionPool:
    def __init__(self):
        self._sessions: dict[str, PersistentSession] = {}

    def get(self, key: str) -> Optional[PersistentSession]:
        return self._sessions.get(key)

    def keys(self) -> list[str]:
        return list(self._sessions)

    async def take(self, key: str, shape: dict) -> PersistentSession:
        session = self._sessions.get(key)
        if session is not None and session.shape != shape:
            changed = ", ".join(f"{name} {session.shape.get(name)!r} -> {value!r}" for name, value in shape.items() if session.shape.get(name) != value)
            await self.drop(key, f"{changed} changed")
            session = None
        if session is None:
            session = PersistentSession(shape)
            self._sessions[key] = session
        return session

    async def drop(self, key: str, reason: str) -> bool:
        session = self._sessions.pop(key, None)
        if session is None:
            return False
        await session.close(reason)
        return True

    async def close_all(self, reason: str) -> None:
        for key in list(self._sessions):
            await self.drop(key, reason)


pool = SessionPool()
