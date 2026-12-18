"""Interactive chat over WebSocket.

The connection is a detachable transport over a connection-independent
``LiveSession`` (``services/live_sessions``): the running turn lives in the
session's worker, survives the socket dropping, and a reconnecting socket
re-attaches by ``channel`` — getting the current ``running`` state and any
still-pending permission prompt re-emitted.
"""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from loguru import logger
from pydantic import BaseModel, ValidationError

from core import paths
from core.access import authorize, key_matches
from core.config import CONTRACT_CHECK, DEFAULT_CWD, YOLO_MODE, permission_modes, resolve_permission_mode
from core.responses import api_response
from core.ws import SocketWriter, accept_authorized
from schemas.chat import ChatMessage, ModRenderMessage
from schemas.chat_events import CHAT_EVENT
from services import accounts
from services import agent_sessions
from services import blocks
from services import chat_list
from services import cli_info
from services import media_chats
from services import rewind as rewind_service
from services import sessions as sessions_service
from services import chat_terminal, settings_store, shell_commands, visibility
from services import todos as todos_store
from services import usage
from services.claude_runtime import run_prompt
from services.event_rows import page, visible_rows
from services.live_sessions import registry

router = APIRouter(tags=["Chat"])


class InteractionAnswer(BaseModel):
    id: str
    option_id: str | None = None
    free_text: str | None = None


@router.post("/chat/interaction")
async def answer_interaction(body: InteractionAnswer):
    payload = {"option_id": body.option_id, "free_text": body.free_text, "chat": None}
    session = registry.resolve_interaction(body.id, payload)
    if session is None:
        raise HTTPException(status_code=404, detail="interaction not pending")
    await session.announce_resolved(body.id, body.option_id)
    return api_response()


def _resolve_model(model: str | None) -> str:
    """The model named to the CLI, its own default when the chat has none."""
    return model or "default"


CHOSEN_FIELDS = ("account", "model", "effort", "ultracode", "permission_mode")


class _Session:
    def __init__(self):
        self.cwd: str = DEFAULT_CWD
        self.permission_mode: str = "default"
        self.session_id: str | None = None
        self.fork: bool = False
        self.account: str | None = None
        self.model: str | None = None
        self.effort: str = "max"
        self.ultracode: bool = False
        self.partial: bool = False
        self.agent: str | None = None
        self.locale: str | None = None
        self.side_of: str | None = None
        self.media: Optional[str] = None
        self.media_options: dict[str, str] = {}
        self.chosen: set[str] = set()

    def make(self, kind: Optional[str], options: dict[str, str]) -> None:
        """Make this a chat that generates that kind of media, with the options its next prompt uses."""
        self.media, self.media_options = kind or None, dict(options) if kind else {}

    def recall(self, choice: dict) -> None:
        """Go on with a media chat the way its last prompt left it."""
        self.make(choice.get("kind"), choice.get("options") or {})
        self.account, self.model = choice.get("account"), choice.get("model")
        self.chosen |= {"account", "model"}

    def choose(self, said: object, fields: tuple[str, ...] = CHOSEN_FIELDS) -> None:
        """Remember which generation fields a client picked by hand, not left to the server."""
        self.chosen |= {name for name in fields if getattr(said, name, None) not in (None, "")}


def _build_turn_runner(session, text: str, attachments: list[str] | None = None, seed_id: str | None = None, capabilities=None, on_transport=None, adopt=False, shown=None, seen=None):
    """Build the async-gen factory the LiveSession runs for one prompt. It wraps
    the run_prompt loop plus the post-turn session bookkeeping; the LiveSession
    appends the trailing ``done`` event itself."""
    state: _Session = session.state
    drain = session.drain

    def factory(ask_user, emit):
        async def one(text, attachments, seed_id, drain, request_compact, adopted=False):
            if state.media:
                work = media_chats.Work()
                on_transport(work)
                async for event in media_chats.turn(state, text, attachments or [], work):
                    yield event
                return
            command = shell_commands.pending_command(text)
            if command is not None:
                text = await session.run_shell(command)
            fresh = state.session_id is None
            compacted = False
            is_compact_cmd = text.strip() == "/compact" or text.strip().startswith("/compact ")
            is_local_cmd = text.strip().startswith("/") and not is_compact_cmd
            prompt_text, prompt_images = text, None
            if attachments:
                from services import attachments as attachments_service
                prompt_text, prompt_images = attachments_service.compose_prompt(text, attachments)
            resumed_sid = state.session_id
            written_from = (
                sessions_service.session_size(sessions_service.project_key_for(state.cwd), resumed_sid)
                if state.cwd and resumed_sid else 0
            )
            resume_at = rewind_service.get_pending(resumed_sid)
            resident = await session.resident(keep=adopted)
            try:
                async for event in run_prompt(
                    resident=resident,
                    tasks_alive=session.tasks_alive,
                    channel=session.channel,
                    unlocked=lambda: session.unlocked,
                    yolo=lambda: session.yolo,
                    prompt=prompt_text,
                    images=prompt_images,
                    cwd=state.cwd,
                    permission_mode=state.permission_mode,
                    resume=state.session_id,
                    resume_at=resume_at,
                    fork=state.fork,
                    model=_resolve_model(state.model),
                    account=accounts.resolve(state.account),
                    effort=state.effort,
                    ultracode=state.ultracode,
                    partial=state.partial,
                    ask_user=ask_user,
                    emit=emit,
                    drain=drain() if drain else None,
                    seed_id=seed_id,
                    request_compact=request_compact,
                    reload=lambda kind: session.reload(f"reload-{kind}"),
                    capabilities=capabilities,
                    locale=state.locale,
                    on_transport=on_transport,
                    adopt=adopted,
                    read_from=shown if adopted else None,
                    seen_notices=seen if adopted else None,
                    session_info=lambda: _session_info(state),
                ):
                    if event.get("type") == "session_started":
                        state.session_id = event["session_id"]
                        state.fork = False
                    if event.get("type") == "compact":
                        compacted = True
                    if event.get("type") == "result" and event.get("session_id"):
                        state.session_id = event["session_id"]
                        state.fork = False
                        if resume_at and not event.get("is_error"):
                            rewind_service.clear_pending(resumed_sid)
                            chat_list.hub.refresh_session(resumed_sid)
                        if state.cwd and not adopted:
                            sessions_service.record_prompt_history(state.cwd, state.session_id, prompt_text)
                    yield event
            finally:
                since = written_from if state.session_id == resumed_sid else 0
                if state.cwd and state.session_id:
                    await asyncio.to_thread(
                        sessions_service.normalize_session_entrypoint,
                        state.cwd,
                        state.session_id,
                        since,
                    )
            if state.cwd and state.session_id:
                if fresh and not adopted and not is_local_cmd and not is_compact_cmd:
                    asyncio.get_running_loop().create_task(
                        sessions_service.name_untitled(
                            sessions_service.project_key_for(state.cwd),
                            state.session_id,
                            accounts.resolve(state.account),
                        )
                    )
                if is_compact_cmd:
                    if await asyncio.to_thread(sessions_service.compacted_since, state.cwd, state.session_id, since):
                        data = await asyncio.to_thread(sessions_service.latest_compact, state.cwd, state.session_id)
                        if data:
                            yield {"type": "compact", **data}
                            if data.get("post_tokens"):
                                yield {"type": "context", "context_tokens": data["post_tokens"]}
                elif compacted:
                    data = await asyncio.to_thread(sessions_service.latest_compact, state.cwd, state.session_id)
                    if data:
                        yield {"type": "compact_summary", **data}
                elif is_local_cmd:
                    md = await asyncio.to_thread(
                        sessions_service.local_command_since, state.cwd, state.session_id, since
                    )
                    if md:
                        yield {"type": "command", "markdown": md}

        def sized(event: dict) -> dict:
            if event.get("type") != "context" or not (state.cwd and state.session_id):
                return event
            weight = sessions_service.request_weight(
                sessions_service.project_key_for(state.cwd), state.session_id
            )
            if weight:
                event["request_bytes"], event["media_bytes"] = weight
            return event

        async def gen():
            pending: dict = {"compact": False, "instructions": ""}

            def request_compact(instructions: str = ""):
                pending["compact"] = True
                pending["instructions"] = instructions

            async for event in one(text, attachments, seed_id, drain, request_compact, adopt):
                yield sized(event)
            if pending["compact"]:
                async for event in one(f"/compact {pending['instructions']}".strip(), None, None, None, None):
                    yield sized(event)
            while (item := await session.take_queued()) is not None:
                await session.commit_user(item["id"], item["text"])
                async for event in one(item["text"], item.get("attachments"), item["id"], drain, request_compact):
                    yield sized(event)

        return gen()

    return factory


def _media_choice(state: _Session) -> dict | None:
    return media_chats.choice_of(sessions_service.project_key_for(state.cwd), state.session_id)


async def _turn_start(state: _Session):
    if not (state.session_id and state.cwd):
        return None
    return await asyncio.to_thread(sessions_service.turn_start, sessions_service.project_key_for(state.cwd), state.session_id)


def _committed_index(session, prefs: dict) -> int | None:
    state = session.state
    if not session.running or session.agent is not None or not (state.session_id and state.cwd):
        return None
    try:
        items = sessions_service.get_session_messages(sessions_service.project_key_for(state.cwd), state.session_id, prefs)
        return sessions_service.committed_index(items, prefs, session.turn_start, session.turn_split)
    except Exception:
        return None


async def _start_turn(session, mid, text, attachments, capabilities=None):
    session.resumer = lambda: _resume_queue(session, capabilities)
    if session.agent is not None:
        if not session.start(agent_sessions.runner(session, session.agent, text, attachments or [], mid), seed_id=mid):
            return False
        if mid:
            await session.commit_user(mid, text)
        return True
    turn_start = await _turn_start(session.state)
    if not session.start(
        _build_turn_runner(session, text, attachments, seed_id=mid, capabilities=capabilities, on_transport=session.set_transport),
        seed_id=mid,
        compacting=(text or "").strip().startswith("/compact"),
    ):
        return False
    session.turn_start = turn_start
    session.adopter = lambda: _adopt_turn(session, capabilities)
    session.warmer = lambda: _warm_resident(session, capabilities)
    if mid:
        await session.commit_user(mid, text)
    return True


async def _resume_queue(session, capabilities=None):
    if session.running:
        return
    item = await session.take_queued()
    if item is not None and not await _start_turn(session, item["id"], item["text"], item.get("attachments"), capabilities):
        await session.enqueue(item["id"], item["text"], item.get("attachments"), again=True)


async def _warm_resident(session, capabilities=None):
    state: _Session = session.state
    if state.media:
        return
    resident = await session.resident()
    if resident is None:
        return
    async for _ in run_prompt(
        resident=resident,
        warm=True,
        tasks_alive=session.tasks_alive,
        channel=session.channel,
        unlocked=lambda: session.unlocked,
        prompt="",
        cwd=state.cwd,
        permission_mode=state.permission_mode,
        resume=state.session_id,
        model=_resolve_model(state.model),
        account=accounts.resolve(state.account),
        effort=state.effort,
        ultracode=state.ultracode,
        partial=state.partial,
        reload=lambda kind: session.reload(f"reload-{kind}"),
        capabilities=capabilities,
        locale=state.locale,
        session_info=lambda: _session_info(state),
    ):
        pass


async def _adopt_turn(session, capabilities=None):
    """Show a turn the CLI started on its own, such as a prompt a mod submitted, as it runs."""
    turn_start = await _turn_start(session.state)
    if session.start(
        _build_turn_runner(
            session, "", capabilities=capabilities,
            on_transport=session.set_transport, adopt=True, shown=session.shown_size, seen=set(session.shown_notices),
        ),
    ):
        session.turn_start = turn_start


def _effort_sent(state: _Session) -> str:
    if not accounts.provider_for(accounts.resolve(state.account)):
        return state.effort
    levels = cli_info.effort_levels_for(_resolve_model(state.model), state.account)
    return state.effort if state.effort in levels else ""


def _session_info(state: _Session) -> dict:
    account = accounts.resolve(state.account)
    return {
        "session_id": state.session_id,
        "cwd": state.cwd,
        "account": account,
        **accounts.signed_in_as(account),
        "model": state.model or None,
        "effort": _effort_sent(state),
        "ultracode": state.ultracode and cli_info.ultracode_offered(_resolve_model(state.model), state.account),
        "permission_mode": state.permission_mode,
    }


def _side_model(state: _Session) -> str | None:
    if not accounts.provider_for(accounts.resolve(state.account)):
        return None
    return _resolve_model(state.model)


def _build_side_runner(session, side_state: _Session, question: str, history: list[dict], resume_id: str | None, capabilities: list[str], channel: str):
    """One quick-chat turn: the chat's own CLI answers it, else an isolated, resumable side session."""
    main_state = session.state

    def factory(ask_user, emit):
        async def gen():
            from services.claude_runtime import ask_side_question
            answer = await session.answer_aside(question, history)
            if answer is not None:
                yield {"type": "ask_text", "text": answer}
                return
            context = await asyncio.to_thread(
                sessions_service.session_context, main_state.cwd, main_state.session_id or ""
            )
            async for ev in ask_side_question(
                question, context, resume_id,
                partial=settings_store.get("streaming"),
                ask_user=ask_user,
                account=main_state.account,
                permission_mode=main_state.permission_mode,
                model=_side_model(main_state),
                emit=emit,
                capabilities=capabilities,
                locale=main_state.locale,
                channel=channel,
                session_info=lambda: {
                    "session_id": side_state.session_id,
                    "cwd": str(paths.AI_WORKDIR),
                    "account": accounts.resolve(main_state.account),
                    "permission_mode": main_state.permission_mode,
                },
            ):
                if ev.get("type") == "ask_session" and ev.get("session_id"):
                    side_state.session_id = ev["session_id"]
                yield ev
        return gen()
    return factory


async def _run_usage(send, account: str | None = None, capabilities=None, locale: str | None = None):
    """Send the plan-usage report as a one-off markdown message."""
    from mcps.components import CAPABILITY as COMPONENTS

    try:
        if usage.CAPABILITY in (capabilities or ()):
            await send({"type": "usage", **await usage.usage_data(account, language=locale), "local": True})
        elif COMPONENTS in (capabilities or ()):
            await send({"type": "component", "blocks": await usage.usage_blocks(account, locale), "local": True})
        else:
            await send({"type": "command", "markdown": await usage.usage_markdown(account, locale), "local": True})
    except Exception as exc:
        logger.debug(f"usage report ended: {type(exc).__name__}: {exc}")


def _mod_tree(rid, component, instance_id, session, drawn: Optional[dict] = None) -> dict:
    return {
        "type": "mod_tree",
        "rid": rid,
        "component": component,
        "instance_id": instance_id,
        **(drawn or {"tree": None, "props": None, "hooked": False, "client_modules": {}}),
        "channel": session.channel if session is not None else None,
    }


async def _send_mod_tree(send, session, msg: ModRenderMessage):
    """Draw one mod component for the socket that asked, with a null tree when nothing draws it."""
    drawn = None
    try:
        if session is not None:
            drawn = await session.mod_render(msg.component, msg.instance_id, msg.props, msg.columns, msg.rows, msg.offset, msg.placement)
    except Exception as exc:
        logger.debug(f"mod render ended: {type(exc).__name__}: {exc}")
    await send(_mod_tree(msg.rid, msg.component, msg.instance_id, session, drawn))


async def _send_mod_reply(send, session, rid: int, work):
    """Run a mod request whose answer the asking socket waits on, and hand the answer back."""
    try:
        answer = await work
    except Exception as exc:
        logger.debug(f"mod request ended: {type(exc).__name__}: {exc}")
        answer = None
    await send({"type": "mod_reply", "rid": rid, "answer": answer, "channel": session.channel})


def _rejected(raw, reason: str) -> dict:
    request = raw.get("type") if isinstance(raw, dict) else None
    mid = raw.get("id") if isinstance(raw, dict) else None
    return {
        "type": "rejected",
        "request": request if isinstance(request, str) else None,
        "id": mid if isinstance(mid, str) else None,
        "message": reason,
    }


def _invalid(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(part) for part in error['loc']) or 'message'}: {error['msg']}" for error in exc.errors())


async def _send_tasks(send, session):
    tasks = await asyncio.to_thread(
        sessions_service.session_tasks,
        session.state.session_id,
        sessions_service.project_key_for(session.state.cwd or ""),
    )
    if session.running:
        return
    for task in tasks:
        await send({"type": "task", **task})
    remembered = todos_store.load(session.state.session_id)
    if not tasks and remembered:
        await send({"type": "todos", "items": remembered})



@router.websocket("/chat/ws")
async def chat_ws(ws: WebSocket):
    if not await accept_authorized(ws):
        return
    writer = SocketWriter(ws, CHAT_EVENT if CONTRACT_CHECK else None)
    send = writer.send
    session = None
    side_session = None
    bg_tasks: set = set()

    seen = {"prefs": visibility.defaults(), "offered": [], "capabilities": []}
    sink = visibility.sink_for(send, seen)

    def spawn(coro):
        task = asyncio.create_task(coro)
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)

    try:
        while True:
            try:
                raw = await ws.receive_json()
            except json.JSONDecodeError:
                await send(_rejected(None, "invalid JSON"))
                continue
            try:
                msg = ChatMessage.validate_python(raw)
            except ValidationError as exc:
                await send(_rejected(raw, _invalid(exc)))
                if isinstance(raw, dict) and raw.get("type") == "mod_render":
                    await send(_mod_tree(raw.get("rid"), raw.get("component"), raw.get("instance_id"), session))
                continue
            mtype = msg.type

            if mtype == "start":
                seen["prefs"] = visibility.resolve(msg.visibility.model_dump() if msg.visibility else None)
                seen["offered"] = msg.capabilities
                seen["capabilities"] = authorize(msg.capabilities, msg.security_key)
                existing = registry.get(msg.channel) if msg.channel else None
                if existing is not None and (existing.state.agent != msg.agent or (msg.resume and existing.state.session_id != msg.resume)):
                    existing = None
                stale = bool(msg.channel and msg.last_seq) and (existing is None or not existing.covers(msg.last_seq))
                by_session = None
                if existing is None and msg.resume:
                    by_session = registry.get_by_session(msg.resume, msg.agent)
                existing = existing or by_session
                previous = session
                if existing is not None:
                    session = existing
                elif msg.agent:
                    state = _Session()
                    state.agent = msg.agent
                    state.cwd = msg.cwd or DEFAULT_CWD
                    state.session_id = msg.resume
                    session = registry.create(state)
                    session.bind_agent(agent_sessions.AgentSession(
                        msg.agent,
                        state.cwd,
                        sessions_service.project_key_for(state.cwd),
                        msg.resume,
                        capabilities=msg.capabilities,
                        guided=True,
                        permission_mode=msg.permission_mode,
                    ))
                    session.agent.released = True
                else:
                    if msg.permission_mode == YOLO_MODE and not key_matches(msg.security_key or ""):
                        msg = msg.model_copy(update={"permission_mode": None})
                    state = _Session()
                    resumed_cwd = await asyncio.to_thread(sessions_service.find_session_cwd, msg.resume) if msg.resume else None
                    state.cwd = resumed_cwd or msg.cwd or DEFAULT_CWD
                    requested = msg.permission_mode or settings_store.get("permission_mode")
                    state.permission_mode = resolve_permission_mode(requested, msg.account)
                    state.session_id = msg.resume
                    state.fork = msg.fork
                    state.account = msg.account
                    state.model = msg.model or settings_store.get("model")
                    state.effort = msg.effort or settings_store.get("effort")
                    state.ultracode = msg.ultracode if msg.ultracode is not None else settings_store.get("ultracode")
                    state.choose(msg)
                    state.partial = msg.partial if msg.partial is not None else settings_store.get("streaming")
                    left = await asyncio.to_thread(_media_choice, state) if msg.resume else None
                    if left is not None:
                        state.recall(left)
                    elif msg.media and not msg.resume:
                        state.make(msg.media, msg.media_options)
                    session = registry.create(state)
                session.state.locale = msg.locale or session.state.locale
                session.terminal_view = msg.terminal
                if previous is not None and previous is not session:
                    await previous.detach(sink)
                committed = await asyncio.to_thread(_committed_index, session, seen["prefs"]) if by_session else None
                await send({
                    "type": "ready",
                    "session_id": session.state.session_id,
                    "project": sessions_service.project_key_for(session.state.cwd or ""),
                    "cwd": session.state.cwd,
                    **session.generation(),
                    "channel": session.channel,
                    "running": session.running,
                    "activity": session.activity,
                    "resident": session.resident_alive,
                    "resumed": bool(by_session),
                    "stale": stale,
                    "committed_count": committed,
                    "queued": session.queued_items(),
                    "quick_reply": session.quick_replies,
                    "agent": session.state.agent,
                    "unlocked": key_matches(msg.security_key or ""),
                })
                if session.agent is not None:
                    await sink({**session.agent.snapshot(), "channel": session.channel})
                    if not msg.last_seq:
                        await sink({**session.agent.history(), "channel": session.channel})
                await session.attach(sink, last_seq=msg.last_seq, since_committed=bool(by_session), prefs=seen)
                windows = usage.live_windows(accounts.resolve(session.state.account)) if session.agent is None else None
                if windows:
                    await send({"type": "rate_limit", "windows": windows})
                if session.agent is not None:
                    session.wake_agent()
                    if not session.running and session.agent.todos:
                        await send({"type": "todos", "items": session.agent.todos})
                await send({"type": "attached"})
                if session.agent is None and not session.running and session.state.session_id:
                    spawn(_send_tasks(send, session))
                existing_side = registry.get(msg.side_channel) if msg.side_channel else None
                if existing_side is None and msg.side_resume:
                    existing_side = registry.get_by_session(msg.side_resume)
                if existing_side is not None:
                    side_session = existing_side
                    await side_session.attach(send, last_seq=msg.side_last_seq)
                elif not msg.side_channel:
                    side_session = None

            elif mtype == "prompt":
                if session is None:
                    await send({"type": "error", "message": "send 'start' first"})
                    continue
                target = registry.get(msg.channel) if msg.channel and msg.channel != session.channel else session
                if target is None:
                    continue
                unlocked = key_matches(msg.security_key or "")
                if not unlocked and shell_commands.pending_command(msg.text) is not None:
                    await send(_rejected(raw, "a ! command needs the security key"))
                    continue
                await chat_terminal.close_held(target.state.session_id, target.state.agent)
                target.unlocked = unlocked
                seen["capabilities"] = authorize(seen["offered"], msg.security_key)
                if target.running:
                    if not await target.enqueue(msg.id, msg.text, msg.attachments) and msg.id and target.already_consumed(msg.id):
                        await target.consumed(msg.id)
                elif msg.id and target.already_consumed(msg.id):
                    await target.consumed(msg.id)
                elif not await _start_turn(target, msg.id, msg.text, msg.attachments, seen["capabilities"]):
                    await target.enqueue(msg.id, msg.text, msg.attachments)

            elif mtype == "unqueue":
                if session is not None:
                    await session.cancel_queued(msg.id)

            elif mtype == "send_now":
                if session is not None:
                    spawn(session.send_now(msg.id))

            elif mtype == "set_generation":
                if session is not None:
                    settled = session.state.session_id is not None or session.running or session.resident_alive
                    if msg.cwd is not None and not settled:
                        session.state.cwd = msg.cwd or DEFAULT_CWD
                    if msg.media is not None and not settled:
                        session.state.make(msg.media, session.state.media_options)
                    if session.state.media and msg.media_options is not None:
                        session.state.make(session.state.media, msg.media_options)
                    if msg.model is not None:
                        session.state.model = msg.model
                        if not session.state.media:
                            await session.set_model(_resolve_model(msg.model))
                    if msg.effort is not None:
                        session.state.effort = msg.effort
                    if msg.ultracode is not None:
                        session.state.ultracode = msg.ultracode
                    if msg.partial is not None:
                        session.state.partial = msg.partial
                    if msg.account is not None:
                        session.state.account = msg.account
                    session.state.choose(msg, ("account", "model", "effort", "ultracode"))
                    retuned = msg.effort is not None or msg.ultracode is not None
                    if retuned and session.running:
                        state = session.state
                        info = await cli_info.cached_info(state.account)
                        await session.set_effort(*cli_info.effort_settings(
                            info, _resolve_model(state.model), state.effort, state.ultracode, state.account,
                        ))
                    if retuned or msg.model is not None or msg.account is not None:
                        await session.announce_generation()

            elif mtype == "set_permission_mode":
                mode = msg.mode or settings_store.get("permission_mode")
                if mode not in permission_modes(session.state.account if session is not None else None):
                    await send(_rejected(raw, f"invalid permission_mode: {mode}"))
                    continue
                current = session.state.permission_mode if session is not None else None
                if msg.mode == YOLO_MODE and current != YOLO_MODE and not key_matches(msg.security_key or ""):
                    await send(_rejected(raw, "yolo needs the security key"))
                    if session is not None:
                        await session.announce_generation()
                    continue
                if session is not None:
                    session.state.permission_mode = mode
                    if msg.mode:
                        session.state.chosen.add("permission_mode")
                    else:
                        session.state.chosen.discard("permission_mode")
                    await session.set_permission_mode(mode)
                    await session.announce_generation()
                await send({"type": "permission_mode", "mode": mode})

            elif mtype == "set_option":
                if session is not None and session.agent is not None:
                    spawn(session.agent.choose(msg.id, msg.value))

            elif mtype == "agent_login":
                if session is not None and session.agent is not None:
                    spawn(session.agent.login(msg.method))

            elif mtype == "agent_login_cancel":
                if session is not None and session.agent is not None:
                    session.agent.cancel_login()

            elif mtype == "agent_logout":
                if session is not None and session.agent is not None:
                    spawn(session.agent.logout())

            elif mtype == "agent_retry":
                if session is not None and session.agent is not None:
                    session.agent.reopen(signing_in=session.agent.status == agent_sessions.SIGN_IN)

            elif mtype == "history":
                if session is not None and session.agent is not None:
                    await sink({**session.agent.history(), "channel": session.channel})

            elif mtype == "close_resident":
                if session is not None:
                    await session.release_resident("closed from the app")

            elif mtype == "mod_render":
                spawn(_send_mod_tree(send, session, msg))

            elif mtype == "mod_act":
                if session is not None:
                    work = session.mod_act(msg.action, msg.model_dump(exclude={"type", "action", "rid"}, exclude_unset=True))
                    spawn(work if msg.rid is None else _send_mod_reply(send, session, msg.rid, work))

            elif mtype == "mod_client_module":
                if session is not None:
                    spawn(_send_mod_reply(send, session, msg.rid, session.mod_client_module(msg.plugin)))

            elif mtype == "mod_answer":
                if session is not None:
                    session.answer_mod(msg.id, msg.answer)

            elif mtype == "set_visibility":
                seen["prefs"] = visibility.resolve(msg.model_dump(exclude={"type"}))

            elif mtype == "ask":
                question = msg.text.strip()
                if question and session is not None:
                    resume_id = msg.resume
                    if side_session is None:
                        side_state = _Session()
                        side_state.cwd = session.state.cwd
                        side_state.session_id = resume_id
                        side_state.side_of = session.channel
                        side_session = registry.create(side_state)
                        await side_session.attach(send)
                    history = [exchange.model_dump() for exchange in msg.history]
                    if not side_session.start(_build_side_runner(session, side_session.state, question, history, resume_id, seen["capabilities"], side_session.channel)):
                        await send({"type": "error", "message": "busy: a side question is already running", "channel": side_session.channel})

            elif mtype == "usage":
                spawn(_run_usage(
                    send,
                    accounts.resolve(session.state.account if session else None),
                    seen["capabilities"],
                    session.state.locale if session else None,
                ))

            elif mtype == "session_info":
                if session is not None and session.agent is None:
                    await send({"type": "session_info", **_session_info(session.state)})


            elif mtype == "reload":
                if session is not None:
                    spawn(session.reload(msg.command))

            elif mtype == "interrupt":
                target = side_session if msg.lane == "side" else session
                if target is not None:
                    await target.interrupt()
                    if target is session:
                        item = session.peek_queued()
                        if item is not None:
                            await _start_turn(session, item["id"], item["text"], item["attachments"], seen["capabilities"])

            elif mtype == "stop_task":
                if session is not None:
                    await session.stop_task(msg.id)

            elif mtype == "interaction_response":
                payload = msg.model_dump(include={"option_id", "free_text", "values", "chat", "dismissed_by"})
                for s in (session, side_session):
                    if s is not None and s.resolve(msg.id, payload):
                        await s.announce_resolved(msg.id, msg.option_id, values=msg.values, dismissed=bool(msg.chat))
                        break

            elif mtype == "load_history":
                project = msg.project or (session.state.cwd if session else DEFAULT_CWD)
                try:
                    if session is not None and session.agent is not None and msg.session_id == session.agent.session_id:
                        items, earlier = visible_rows(session.agent.rows, seen["prefs"]), None
                    else:
                        items, earlier = await asyncio.to_thread(
                            sessions_service.session_segment, project, msg.session_id, seen["prefs"], False, msg.until,
                        )
                except ValueError as exc:
                    await send(_rejected(raw, str(exc)))
                    continue
                if blocks.MEDIA_CAPABILITY not in seen["capabilities"]:
                    items = blocks.degrade_items(items)
                rows, start = page(items, msg.before_index, msg.limit)
                await send({
                    "type": "history_chunk",
                    "session_id": msg.session_id,
                    "items": rows,
                    "start_index": start,
                    "has_more": start > 0,
                    "earlier": earlier,
                    "earlier_prompts": sessions_service.user_prompts(items[:start]),
                })

            elif mtype == "ping":
                await send({"type": "pong"})

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error(f"chat_ws error: {type(exc).__name__}: {exc}")
    finally:
        writer.close()
        if session is not None:
            await session.detach(sink)
        if side_session is not None:
            await side_session.detach(send)
