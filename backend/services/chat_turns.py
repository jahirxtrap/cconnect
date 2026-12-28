"""The turns of a chat over its live session, and the state each chat runs them with."""

import asyncio
from typing import Optional

from core.config import DEFAULT_CWD, resolve_permission_mode
from services import accounts
from services import agent_sessions
from services import chat_list
from services import cli_info
from services import cross_messages
from services import media_chats
from services import projects
from services import rewind as rewind_service
from services import sessions as sessions_service
from services import settings_store, shell_commands
from services.claude_runtime import run_prompt

CHOSEN_FIELDS = ("account", "model", "effort", "ultracode", "permission_mode")


class ChatState:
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
        self.locked_project: str | None = None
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

    def inherit(self, other: Optional["ChatState"]) -> None:
        """Run the way another chat does, as a tab opened from it, or as Settings say without one."""
        if other is None:
            self.permission_mode = resolve_permission_mode(settings_store.get("permission_mode"), self.account)
            self.model, self.effort = settings_store.get("model"), settings_store.get("effort")
            self.ultracode, self.partial = settings_store.get("ultracode"), settings_store.get("streaming")
            return
        for name in (*CHOSEN_FIELDS, "partial", "locale", "locked_project"):
            setattr(self, name, getattr(other, name))
        self.chosen = set(other.chosen)


def reopened(session_id: str, like: Optional[ChatState] = None) -> Optional[ChatState]:
    """The state of a chat nobody has open, which goes on the way the one that opens it runs."""
    cwd = sessions_service.find_session_cwd(session_id)
    if cwd is None:
        return None
    state = ChatState()
    state.cwd = cwd
    state.session_id = session_id
    state.inherit(like)
    choice = media_choice(state)
    if choice is not None:
        state.recall(choice)
    return state


def resolve_model(model: str | None) -> str:
    """The model named to the CLI, its own default when the chat has none."""
    return model or "default"


def _build_turn_runner(session, text: str, attachments: list[str] | None = None, seed_id: str | None = None, capabilities=None, on_transport=None, adopt=False, shown=None, seen=None):
    """The generator factory a live session runs for one prompt; the session adds the last ``done``."""
    state: ChatState = session.state
    drain = session.drain

    def factory(ask_user, emit):
        async def one(text, attachments, seed_id, drain, request_compact, adopted=False, synthetic=False):
            if state.media:
                work = media_chats.Work()
                on_transport(work)
                async for event in media_chats.turn(state, text, attachments or [], work):
                    yield event
                return
            command = None if synthetic else shell_commands.pending_command(text)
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
                    model=resolve_model(state.model),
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
                    on_read=session.read_to,
                    adopt=adopted,
                    synthetic=synthetic,
                    read_from=shown if adopted else None,
                    seen_notices=seen if adopted else None,
                    session_info=lambda: session_info(state),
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
                        if state.cwd and cross_messages.typed(text) and not adopted and not synthetic:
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
            media = sessions_service.carried_media(
                sessions_service.project_key_for(state.cwd), state.session_id
            )
            return event if media is None else {**event, "media_bytes": media}

        async def gen():
            asked: list[tuple[str, str]] = []

            def request_compact(instructions: str = "", then: str = ""):
                asked[:] = [(instructions, then)]

            async def answered(text, attachments, seed_id, adopted=False):
                async for event in one(text, attachments, seed_id, drain, request_compact, adopted):
                    yield sized(event)
                while asked and not session.stopping:
                    instructions, then = asked.pop()
                    failed = False
                    async for event in one(f"/compact {instructions}".strip(), None, None, None, None):
                        failed = failed or event.get("type") == "error"
                        yield sized(event)
                    if then and not failed and not session.stopping:
                        async for event in one(then, None, None, drain, request_compact, synthetic=True):
                            yield sized(event)
                asked.clear()

            async for event in answered(text, attachments, seed_id, adopt):
                yield event
            while (item := await session.take_queued()) is not None:
                await session.commit_user(item["id"], item["text"])
                async for event in answered(item["text"], item.get("attachments"), item["id"]):
                    yield event

        return gen()

    return factory


def media_choice(state: ChatState) -> dict | None:
    return media_chats.choice_of(sessions_service.project_key_for(state.cwd), state.session_id)


async def _turn_start(state: ChatState, shown: int | None = None):
    if not (state.session_id and state.cwd):
        return None
    return await asyncio.to_thread(sessions_service.turn_start, sessions_service.project_key_for(state.cwd), state.session_id, shown)


def committed_index(session, prefs: dict) -> int | None:
    state = session.state
    if not session.running or session.agent is not None or not (state.session_id and state.cwd):
        return None
    try:
        items = sessions_service.get_session_messages(sessions_service.project_key_for(state.cwd), state.session_id, prefs)
        return sessions_service.committed_index(items, prefs, session.turn_start, session.turn_split)
    except Exception:
        return None


def equip(session, capabilities=None) -> None:
    """Give a live session what it calls for its queue, the CLI's own turns and a restart."""
    session.capabilities = capabilities
    session.resumer = lambda: _resume_queue(session, capabilities)
    session.adopter = lambda: _adopt_turn(session, capabilities)
    session.warmer = lambda: warm(session, capabilities)


async def start_turn(session, mid, text, attachments, capabilities=None):
    session.resumer = lambda: _resume_queue(session, capabilities)
    if projects.restore(session.state.cwd):
        asyncio.get_running_loop().create_task(chat_list.hub.resync_projects())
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
    equip(session, capabilities)
    if mid:
        await session.commit_user(mid, text)
    return True


async def _resume_queue(session, capabilities=None):
    if session.running:
        return
    item = await session.take_queued()
    if item is not None and not await start_turn(session, item["id"], item["text"], item.get("attachments"), capabilities):
        await session.enqueue(item["id"], item["text"], item.get("attachments"), again=True)


async def warm(session, capabilities=None):
    state: ChatState = session.state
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
        model=resolve_model(state.model),
        account=accounts.resolve(state.account),
        effort=state.effort,
        ultracode=state.ultracode,
        partial=state.partial,
        reload=lambda kind: session.reload(f"reload-{kind}"),
        capabilities=capabilities,
        locale=state.locale,
        session_info=lambda: session_info(state),
    ):
        pass


async def _adopt_turn(session, capabilities=None):
    """Show a turn the CLI started on its own, such as a prompt a mod submitted, as it runs."""
    while True:
        shown = session.shown_size
        turn_start = await _turn_start(session.state, shown)
        if shown == session.shown_size:
            break
    if session.start(
        _build_turn_runner(
            session, "", capabilities=capabilities, on_transport=session.set_transport, adopt=True,
            shown=turn_start.size if turn_start else None, seen=set(session.shown_notices),
        ),
    ):
        session.turn_start = turn_start


def _effort_sent(state: ChatState) -> str:
    if not accounts.provider_for(accounts.resolve(state.account)):
        return state.effort
    levels = cli_info.effort_levels_for(resolve_model(state.model), state.account)
    return state.effort if state.effort in levels else ""


def session_info(state: ChatState) -> dict:
    account = accounts.resolve(state.account)
    return {
        "session_id": state.session_id,
        "cwd": state.cwd,
        "account": account,
        **accounts.signed_in_as(account),
        "model": state.model or None,
        "effort": _effort_sent(state),
        "ultracode": state.ultracode and cli_info.ultracode_offered(resolve_model(state.model), state.account),
        "permission_mode": state.permission_mode,
        "locked_project": state.locked_project,
    }
