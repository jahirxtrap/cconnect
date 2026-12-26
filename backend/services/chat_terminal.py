"""Chats opened as Claude Code itself in a terminal, with CConnect's tools and instructions."""

from __future__ import annotations

import asyncio
import functools
import json
import os
import secrets
import shutil
import sys
import sysconfig
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import AsyncIterator, Callable, Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

import mcps
from core import cli_manager, paths
from core.config import BYPASS_MODE, FALLBACK_PERMISSION_MODE, PORT, YOLO_MODE, permission_modes, resolve_permission_mode
from services import (
    accounts,
    adb_relay,
    agent_link,
    agent_sessions,
    agents,
    blocks,
    chat_list,
    claude_runtime,
    cli_info,
    cli_settings,
    files,
    media_chats,
    media_formats,
    live_sessions,
    mcp_lazy,
    notifications,
    persistent_sessions,
    prompt_updates,
    providers,
    scheduled_prompts,
    sessions,
    settings_store,
    shared,
    terminal,
)
from services.agent_mcp import NAME, AgentMcp

CAPABILITIES = ("usage", "terminal", "databases", "devices", "browser")
APP_ONLY_TOOLS = ("ask_component", "compact", "reload")
FILES_DIR = paths.STATE_DIR / "chat-terminals"
CHANNEL_PREFIX = "terminal:"
REDRAW_KEY = b"\x0c"
CLI_TEMP_DIR = "claude"
IMAGES_DIR = "images"
MOD_FOLDER = "mod"
HOOK_ROUTE = "/terminal/hook"
HOOK_PATH = f"/api{HOOK_ROUTE}"
HOOK_TIMEOUT = 5
FULLSCREEN = "fullscreen"
SCREENS = {FULLSCREEN: "fullscreen", "classic": "default"}
SCREEN_FLAGS = {FULLSCREEN: "--fullscreen", "classic": "--classic"}
AUTO_THEME = "auto"
WORKING = "working"
WAITING = "waiting"
IDLE = "persistent"
IDLE_TITLE = "✳"
BRIDGED = (WORKING, WAITING, IDLE)
BUSY = (WORKING, WAITING)
AWAITED = ("permission", "question")
ACP_BRIDGE = paths.SCRIPTS_DIR / "acp_bridge.py"
TERMINAL_CLIENT = "cconnect-acp"
KEPT_ENV = "CCONNECT_CHAT_KEPT"
BLOCK_ENV = "CCONNECT_BLOCK_URL"
BLOCK_PATH = "block"
TOOL_ENV = "CCONNECT_TOOL_URL"
TOOL_PATH = "tool"
GENERATION_ENV = "CCONNECT_GENERATION_URL"
GENERATION_PATH = "generation"
GUARD_PATH = "guard"
ASK_ENV = "CCONNECT_ASK_URL"
ASK_PATH = "ask"
RUN_ENV = "CCONNECT_RUN_URL"
RUN_PATH = "run"
MODEL_HOOK = "PostModelSwitch"
PICKED_MODEL = ("command", "picker")
KEPT = (
    "This chat is open in CConnect, which gives each chat its own tab: "
    "open another chat or start a new one from CConnect's chat list. Nothing was changed."
)
PROMPT_HOOK = "UserPromptSubmit"
TYPED = (None, "user")
PERMISSION_HOOK = "PermissionRequest"
REST_HOOK = "Stop"
GUARD_EVENT = "PreToolUse"
_HOOKED: dict[str, Optional[str]] = {
    PROMPT_HOOK: None,
    "PostToolUse": None,
    "PostToolUseFailure": None,
    "PreToolUse": "AskUserQuestion",
    PERMISSION_HOOK: None,
    REST_HOOK: None,
    "StopFailure": None,
    MODEL_HOOK: None,
}
_STATES: dict[str, tuple[str, Optional[str]]] = {
    PROMPT_HOOK: (WORKING, None),
    "PostToolUse": (WORKING, None),
    "PostToolUseFailure": (WORKING, None),
    "PreToolUse": (WAITING, "question"),
    PERMISSION_HOOK: (WAITING, "permission"),
    REST_HOOK: (IDLE, None),
    "StopFailure": (IDLE, None),
}


Publish = Callable[[str, Optional[str], Optional[str], bool], None]


class _Chat:
    """A terminal chat's activity, from its hooks, window title or bridge, and since when it rests."""

    def __init__(
        self,
        session_id: Optional[str],
        agent: Optional[str],
        publish: Publish,
        refresh: Callable[[], None] = lambda: None,
    ):
        self.session_id = session_id
        self.agent = agent
        self.token = secrets.token_urlsafe(24)
        self.publish = publish
        self.refresh = refresh
        self.held: Optional[terminal.Terminal] = None
        self.activity: Optional[str] = None
        self.awaiting: Optional[str] = None
        self.kept = False
        self.idle_at = time.monotonic()
        self.changed = asyncio.Event()
        self._busy_title = False
        self.account: Optional[str] = None
        self.yolo = False
        self.tuning: dict[str, Optional[str]] = {}
        self.ask_session: Optional[str] = None
        self.guides: Callable[[], dict[str, str]] = dict

    def from_cli(self, client: tuple[str, int]) -> bool:
        return self.held is not None and self.held.owns_connection(client, PORT)

    def tuned(self, body: dict, client: tuple[str, int]) -> None:
        """Hands the devices showing this chat what its CLI switched to, as the toolbar would set it."""
        if body.get("agent_id") or self.held is None:
            return
        picked = body.get("hook_event_name") == MODEL_HOOK and body.get("source") in PICKED_MODEL
        effort = body.get("effort")
        mode = body.get("permission_mode")
        learned = {
            "model": (body.get("requested_model") or cli_info.DEFAULT_MODEL) if picked else None,
            "effort": effort.get("level") if isinstance(effort, dict) else None,
            "permission_mode": YOLO_MODE if self.yolo and mode == BYPASS_MODE else mode,
        }
        if learned["permission_mode"] not in permission_modes(self.account):
            learned["permission_mode"] = None
        changed = {name: value for name, value in learned.items() if isinstance(value, str) and value and value != self.tuning.get(name)}
        if changed and self.from_cli(client):
            self.tuning.update(changed)
            self.held.announce({"type": "generation", **changed})

    def move(self, activity: str, awaiting: Optional[str], kept: Optional[bool] = None) -> None:
        kept = self.kept if kept is None else kept
        if (activity, awaiting, kept) == (self.activity, self.awaiting, self.kept):
            return
        if activity == IDLE and self.activity != IDLE:
            self.idle_at = time.monotonic()
        answered = self.activity == WAITING != activity
        self.activity, self.awaiting, self.kept = activity, awaiting, kept
        if self.session_id:
            self.publish(self.session_id, activity, awaiting, kept)
        if answered:
            notifications.read(self.session_id)
        self.changed.set()

    def adopt(self, session_id: str) -> None:
        if session_id == self.session_id:
            return
        self.session_id = session_id
        if self.held is not None:
            self.held.chat = session_id
            self.held.announce({"type": "session", "session": session_id})
        self.publish(session_id, self.activity, self.awaiting, self.kept)
        self.refresh()

    def retitled(self, title: str) -> None:
        busy = not title.startswith(IDLE_TITLE)
        if self._busy_title and not busy and self.activity == WORKING:
            self.move(IDLE, None)
        self._busy_title = busy


_chats: set[_Chat] = set()


def _listed(session_id: str, activity: Optional[str], awaiting: Optional[str], kept: bool) -> None:
    chat_list.hub.set_activity(session_id, activity, activity is not None, awaiting, kept)


def _hooks(url: str, yolo: bool) -> dict:
    """The status hooks and the tool guard; YOLO goes without PermissionRequest."""
    def entry(matcher: Optional[str]) -> dict:
        hook = {"hooks": [{"type": "http", "url": url, "async": True, "timeout": HOOK_TIMEOUT}]}
        return {"matcher": matcher, **hook} if matcher else hook

    hooks = {event: [entry(matcher)] for event, matcher in _HOOKED.items() if not (yolo and event == PERMISSION_HOOK)}
    hooks[GUARD_EVENT] = [*hooks.get(GUARD_EVENT, []), {"hooks": [{"type": "http", "url": f"{url}/{GUARD_PATH}", "timeout": HOOK_TIMEOUT}]}]
    for own in (prompt_updates, notifications):
        for event, entries in own.http_hooks(f"{url}/{own.PATH}").items():
            hooks[event] = [*hooks.get(event, []), *entries]
    return hooks


def _by_token(token: str) -> Optional[_Chat]:
    return next((chat for chat in list(_chats) if secrets.compare_digest(chat.token, token)), None)


def _left_waiting(chat: _Chat, body: dict) -> bool:
    """Whether a chat's turn ended with work in the background or prompts scheduled for later."""
    scheduled = scheduled_prompts.remember(chat.session_id, scheduled_prompts.shown(body.get("session_crons") or []))
    return bool(scheduled or body.get("background_tasks"))


def hook_event(token: str, body: dict, client: tuple[str, int]) -> bool:
    """Moves a chat to what its CLI's hooks or its agent bridge report."""
    chat = _by_token(token)
    if chat is None:
        return False
    if "hook_event_name" in body:
        event = str(body.get("hook_event_name") or "")
        if event in _STATES:
            chat.move(*_STATES[event], _left_waiting(chat, body) if event == REST_HOOK else None)
        if event == PROMPT_HOOK and body.get("source") in TYPED:
            notifications.read(chat.session_id)
        chat.tuned(body, client)
        return True
    session = body.get("session")
    if isinstance(session, str) and session:
        chat.adopt(session)
    if body.get("activity") in BRIDGED:
        awaiting = body.get("awaiting")
        chat.move(body["activity"], awaiting if awaiting in AWAITED else None)
    if body.get("changed"):
        chat.refresh()
    return True


def tool_ran(token: str) -> bool:
    """Back to working once the tool its chat asked a permission for runs."""
    chat = _by_token(token)
    if chat is None:
        return False
    if (chat.activity, chat.awaiting) == _STATES[PERMISSION_HOOK]:
        chat.move(WORKING, None)
    return True


def block_markdown(token: str, source: str) -> Optional[str]:
    """A terminal chat's cconnect block as the Markdown links a terminal draws, for its own chat only."""
    return blocks.degrade_text(f"{blocks.OPENER}\n{source}\n```", terminal=True).strip("\n") if _by_token(token) else None


def tool_markdown(token: str, tool: str, args: dict, result: str) -> Optional[str]:
    """A cconnect tool call as a terminal chat draws it, for its own chat only."""
    chat = _by_token(token)
    folder = chat.held.cwd if chat is not None and chat.held is not None else None
    return mcps.terminal_markdown(tool, args, result, sessions.project_key_for(folder) if folder else "") if chat else None


async def guard(token: str, body: dict) -> Optional[dict]:
    """CConnect's own tool guard for a call a terminal chat makes."""
    return await claude_runtime.block_stale_shared(body, None, None) if _by_token(token) else None


async def notification(token: str, body: dict) -> Optional[dict]:
    return await notifications.shown(body) if _by_token(token) else None


async def instructions(token: str, body: dict, part: int) -> Optional[dict]:
    chat = _by_token(token)
    if chat is None or part not in prompt_updates.PARTS:
        return None
    return await asyncio.to_thread(lambda: prompt_updates.answer(body.get("transcript_path"), chat.guides(), part))


def ask(token: str, client: tuple[str, int], question: str) -> Optional[AsyncIterator[str]]:
    """A quick side question from a terminal chat, answered in NDJSON lines as it streams."""
    chat = _by_token(token)
    if chat is None or chat.agent is not None or not question.strip() or not chat.from_cli(client):
        return None
    return _answer(chat, question)


async def _answer(chat: _Chat, question: str) -> AsyncIterator[str]:
    folder = chat.held.cwd if chat.held is not None else None
    context = await asyncio.to_thread(sessions.session_context, folder, chat.session_id or "")
    model = chat.tuning.get("model") if accounts.provider_for(chat.account) else None
    said = ""
    async for event in claude_runtime.ask_side_question(
        question,
        context,
        chat.ask_session,
        partial=bool(settings_store.get("streaming")),
        account=chat.account,
        permission_mode=chat.tuning.get("permission_mode") or "default",
        model=model,
        channel=channel_of(chat.session_id) if chat.session_id else None,
    ):
        kind = event.get("type")
        if kind == "ask_text":
            said += event.get("text") or ""
            yield json.dumps({"text": event.get("text") or ""}) + "\n"
        elif kind == "ask_session":
            chat.ask_session = event.get("session_id") or chat.ask_session
    yield json.dumps({"done": blocks.degrade_text(said, terminal=True)}) + "\n"


def _signed_in() -> list[dict]:
    return [{"id": item["id"], "label": item["label"]} for item in accounts.list_accounts() if item["logged_in"]]


def _without_yolo(account: Optional[str]) -> str:
    mode = resolve_permission_mode(settings_store.get("permission_mode"), account)
    return resolve_permission_mode(FALLBACK_PERMISSION_MODE, account) if mode == YOLO_MODE else mode


async def generation_of(token: str, client: tuple[str, int], with_models: bool) -> Optional[dict]:
    """What a terminal chat's commands offer, asked by its CLI: accounts, YOLO and models."""
    chat = _by_token(token)
    if chat is None or chat.agent is not None or not chat.from_cli(client):
        return None
    model = chat.tuning.get("model")
    listed = await cli_info.offered_models(chat.account) if with_models and accounts.provider_for(chat.account) else []
    return {
        "account": chat.account,
        "accounts": _signed_in(),
        "yolo": chat.tuning.get("permission_mode") == YOLO_MODE,
        "yolo_offered": YOLO_MODE in permission_modes(chat.account),
        "model": accounts.model_for(chat.account, model or "") if model in (None, cli_info.DEFAULT_MODEL) else model,
        "models": [{"id": entry["id"], "label": entry["label"]} for entry in listed],
    }


def retune(token: str, client: tuple[str, int], account: Optional[str], yolo: Optional[bool]) -> Optional[bool]:
    """Asks the devices showing a terminal chat to open it again on another account or with YOLO switched."""
    chat = _by_token(token)
    if chat is None or chat.held is None or chat.agent is not None:
        return None
    if not chat.from_cli(client):
        return False
    changes: dict[str, str] = {}
    if account is not None:
        if account not in {item["id"] for item in _signed_in()}:
            raise ValueError("no signed-in account has that name")
        changes["account"] = account
    target = changes.get("account", chat.account)
    if yolo is not None:
        if yolo and YOLO_MODE not in permission_modes(target):
            raise ValueError("YOLO is not available on this account")
        changes["permission_mode"] = YOLO_MODE if yolo else _without_yolo(target)
    if not changes:
        raise ValueError("nothing to change")
    chat.held.announce({"type": "generation", **changes, "reopen": True})
    return True


def _chat_of(session_id: Optional[str], agent: Optional[str]) -> Optional[_Chat]:
    return next((chat for chat in list(_chats) if session_id and chat.session_id == session_id and chat.agent == agent), None)


def state_of(session_id: Optional[str], agent: Optional[str] = None) -> Optional[tuple[Optional[str], Optional[str], bool]]:
    """The activity, awaited answer and `kept` of a chat open in a terminal, None for any other chat."""
    chat = _chat_of(session_id, agent)
    return (chat.activity, chat.awaiting, chat.kept) if chat is not None else None


def holds(session_id: Optional[str], agent: Optional[str] = None) -> bool:
    return _chat_of(session_id, agent) is not None


def suggest(held: terminal.Terminal, text: str) -> bool:
    """Writes a picked suggestion in a chat's box, only while the chat rests and no dialog could take it."""
    chat = next((chat for chat in list(_chats) if chat.held is held), None)
    if chat is None or chat.activity in BUSY or not text.strip():
        return False
    held.paste_line(text)
    return True


async def rested(session_id: Optional[str], agent: Optional[str] = None) -> None:
    """Wait until the terminal a chat is open in stops working, or closes."""
    while (chat := _chat_of(session_id, agent)) is not None:
        chat.changed.clear()
        if chat.activity not in BUSY:
            return
        await chat.changed.wait()


async def _nothing(*_args, **_kwargs) -> None:
    return None


def _write(folder: Path, name: str, content: str) -> str:
    target = folder / name
    files.write_private(target, content)
    return str(target)


_folders: set[str] = set()


def _sweep() -> None:
    for stale in FILES_DIR.glob("*"):
        if stale.name not in _folders:
            shutil.rmtree(stale, ignore_errors=True)


def pasted_image(uri: str) -> Optional[Path]:
    """The image a chat's CLI links in its transcript, only from its own temp folder and an open chat."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    path = Path(url2pathname(parsed.path)).resolve()
    session_folder = path.parent.parent
    inside = Path(tempfile.gettempdir(), CLI_TEMP_DIR).resolve() in path.parents
    if not inside or path.parent.name != IMAGES_DIR or not media_formats.is_image(path.name) or not path.is_file():
        return None
    return path if terminal.for_chat(session_folder.name) is not None else None


def channel_of(session_id: str, agent: Optional[str] = None) -> str:
    return f"{CHANNEL_PREFIX}{agent}:{session_id}" if agent else f"{CHANNEL_PREFIX}{session_id}"


def held_on(channel: Optional[str]) -> Optional[terminal.Terminal]:
    """The chat terminal whose processes carry this channel."""
    if not channel or not channel.startswith(CHANNEL_PREFIX):
        return None
    return next((term for term in terminal.running() if term.channel == channel), None)


async def _close_unwatched(held: terminal.Terminal, chat: _Chat) -> None:
    """Closes the chat's CLI once it rests unseen, silent and with nothing waiting for the session grace."""
    while held.alive:
        await held.unwatched.wait()
        if chat.activity != IDLE or chat.kept:
            chat.changed.clear()
            await chat.changed.wait()
            continue
        quiet_since = max(held.unwatched_at, held.output_at, chat.idle_at)
        remaining = persistent_sessions.grace() - (time.monotonic() - quiet_since)
        if remaining <= 0:
            terminal.close(held.id)
            return
        await asyncio.sleep(remaining)


async def _release(
    held: terminal.Terminal,
    chat: _Chat,
    mcp: AgentMcp,
    lazy: Optional[mcp_lazy.LazyServers],
    folder: Path,
    relay: Optional[adb_relay.Relay] = None,
) -> None:
    await held.exited.wait()
    chat.changed.set()
    _chats.discard(chat)
    if chat.session_id and _chat_of(chat.session_id, chat.agent) is None:
        chat.publish(chat.session_id, None, None, False)
        chat.refresh()
        _reopen_in_app(chat.session_id, chat.agent)
    await _discard(mcp, lazy, folder, relay)


def _reopen_in_app(session_id: str, agent: Optional[str]) -> None:
    """An agent chat the app holds open loads again once its terminal closes, so it shows the latest."""
    live = live_sessions.registry.get_by_session(session_id, agent)
    if live is not None and live.agent is not None and not live.agent.holding:
        live.reopen_agent()


def _start(
    held: terminal.Terminal,
    chat: _Chat,
    mcp: AgentMcp,
    lazy: Optional[mcp_lazy.LazyServers],
    folder: Path,
    relay: Optional[adb_relay.Relay] = None,
) -> None:
    chat.held = held
    _chats.add(chat)
    chat.move(IDLE, None)
    asyncio.create_task(_release(held, chat, mcp, lazy, folder, relay))
    asyncio.create_task(_close_unwatched(held, chat))


def _private_folder() -> Path:
    _sweep()
    folder = FILES_DIR / uuid.uuid4().hex[:12]
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    folder.mkdir(mode=files.PRIVATE_DIR)
    _folders.add(folder.name)
    return folder


async def _discard(mcp: AgentMcp, lazy: Optional[mcp_lazy.LazyServers], folder: Path, relay: Optional[adb_relay.Relay] = None) -> None:
    await mcp.close()
    if lazy is not None:
        await lazy.close()
    if relay is not None:
        await relay.close()
    _folders.discard(folder.name)
    shutil.rmtree(folder, ignore_errors=True)


class ChatBusy(Exception):
    """The chat is working in the app and the terminal was asked not to take it."""


def _check_free(session: Optional[str], agent: Optional[str], take: bool) -> None:
    live = live_sessions.registry.get_by_session(session, agent)
    if not take and live is not None and live.working:
        raise ChatBusy(session)


async def _released_from_app(session: Optional[str], agent: Optional[str]) -> None:
    live = live_sessions.registry.get_by_session(session, agent)
    if live is None:
        return
    if live.running:
        await live.give_up_turn()
    await live.release_process("opened in a terminal")
    if live.agent is not None:
        live.agent.outdate()


async def close_held(session_id: Optional[str], agent: Optional[str] = None) -> bool:
    """Close the terminal a chat is open in and wait until it exits."""
    held = terminal.for_chat(session_id, agent)
    if held is None:
        return False
    terminal.close(held.id)
    await held.exited.wait()
    return True


_opening: dict[str, asyncio.Lock] = {}


def _one_open_per_chat(opener):
    """Two devices opening one chat at once get the same terminal instead of two CLIs."""
    @functools.wraps(opener)
    async def opened(session: Optional[str], *args, **kwargs):
        if not session:
            return await opener(session, *args, **kwargs)
        async with _opening.setdefault(session, asyncio.Lock()):
            return await opener(session, *args, **kwargs)

    return opened


@_one_open_per_chat
async def open_chat(
    session: Optional[str],
    cwd: str,
    account: Optional[str],
    model: Optional[str],
    effort: Optional[str],
    ultracode: bool,
    permission_mode: str,
    capabilities: list[str],
    title: Optional[str] = None,
    cols: int = 0,
    rows: int = 0,
    screen: str = FULLSCREEN,
    take: bool = True,
) -> dict:
    held = terminal.for_chat(session)
    if held is not None:
        return {**terminal.meta(held), "session": session}
    program = cli_manager.executable()
    if not program:
        raise ValueError("Claude Code is not installed")
    folder_of_chat = (sessions.find_session_cwd(session) if session else None) or cwd
    if session and media_chats.choice_of(sessions.project_key_for(folder_of_chat), session):
        raise ValueError("this chat makes media and opens only in the app")
    _check_free(session, None, take)
    await _released_from_app(session, None)
    session_id = session or str(uuid.uuid4())
    resolved = accounts.resolve(account)
    offered = [item for item in capabilities if item in CAPABILITIES]
    flags, env, settings, effort_level = await claude_runtime.terminal_launch(account, model, effort, ultracode, permission_mode, offered)
    chat = _Chat(session_id, None, _listed)
    chat.account = resolved
    chat.yolo = permission_mode == YOLO_MODE
    chat.guides = lambda: claude_runtime.system_guides(folder_of_chat, capabilities, providers.TERMINAL_SCOPE)
    chat.kept = bool(scheduled_prompts.resumed(session))
    chat.tuning = {"model": model or cli_info.DEFAULT_MODEL, "effort": effort_level, "permission_mode": permission_mode}
    settings["tui"] = SCREENS.get(screen, SCREENS[FULLSCREEN])
    hooks = settings.setdefault("hooks", {})
    for event, entries in _hooks(f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}", chat.yolo).items():
        hooks[event] = [*hooks.get(event, []), *entries]
    channel = channel_of(session_id)
    env[claude_runtime.CHANNEL_ENV] = channel
    lazy = await mcp_lazy.open_for(SimpleNamespace(setting_sources=cli_settings.SOURCES, cwd=folder_of_chat, env=env), lambda: session_id)
    relay = await adb_relay.open_for(env, lambda: session_id)
    if relay is not None:
        env = relay.env(env)
    mcp = AgentMcp(
        {
            "capabilities": offered,
            "account": account,
            "emit": _nothing,
            "session_info": lambda: {"cwd": folder_of_chat, "session_id": session_id},
        },
        "",
        only=None,
        exclude=APP_ONLY_TOOLS,
    )
    await mcp.start()
    folder = _private_folder()
    instructions = claude_runtime.system_append(folder_of_chat, capabilities, providers.TERMINAL_SCOPE)
    served = lazy.entries() if lazy is not None else {}
    named = sessions.custom_title(session) if session else None
    argv = [
        program,
        *(["--resume", session_id] if session else ["--session-id", session_id]),
        "--append-system-prompt-file", _write(folder, "instructions.md", instructions),
        "--settings", _write(folder, "settings.json", json.dumps(settings)),
        "--mcp-config", _write(folder, "mcp.json", json.dumps({"mcpServers": {**served, NAME: {"type": "http", "url": mcp.url}}})),
        "--plugin-dir", str(shutil.copytree(paths.TERMINAL_MOD_DIR, folder / MOD_FOLDER)),
        *(["--name", named] if named else []),
        *flags,
    ]
    try:
        hook = f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}"
        routes = {BLOCK_ENV: f"{hook}/{BLOCK_PATH}", TOOL_ENV: f"{hook}/{TOOL_PATH}", GENERATION_ENV: f"{hook}/{GENERATION_PATH}", ASK_ENV: f"{hook}/{ASK_PATH}", RUN_ENV: f"{hook}/{RUN_PATH}"}
        held = terminal.spawn([folder_of_chat], title, cols, rows, argv=argv, env={**os.environ, **env, KEPT_ENV: KEPT, **routes})
    except (OSError, ValueError):
        await _discard(mcp, lazy, folder, relay)
        raise
    held.chat = session_id
    held.channel = channel
    held.redraw = REDRAW_KEY
    held.retitled = chat.retitled
    _start(held, chat, mcp, lazy, folder, relay)
    return {**terminal.listed(held), "session": session_id}


def _terminal_client() -> Optional[str]:
    """cconnect-acp from this server's own environment, where its package installs it, else from the PATH."""
    return shutil.which(TERMINAL_CLIENT, path=sysconfig.get_path("scripts")) or shutil.which(TERMINAL_CLIENT)


async def open_agent(
    agent_id: str,
    session: Optional[str],
    cwd: str,
    capabilities: list[str],
    title: Optional[str] = None,
    cols: int = 0,
    rows: int = 0,
    screen: str = FULLSCREEN,
    take: bool = True,
    permission_mode: Optional[str] = None,
) -> dict:
    """A chat with an Agent Client Protocol agent, in cconnect-acp through CConnect's bridge."""
    held = terminal.for_chat(session, agent_id)
    if held is not None:
        return {**terminal.meta(held), "session": session}
    usable = agents.usable(agent_id)
    if usable is None:
        raise ValueError("this agent is not available")
    try:
        login = {"argv": agents.launch(usable)[0], "env": {**usable["env"], **usable["user_env"]}}
    except agents.AgentError as exc:
        raise ValueError(str(exc)) from None
    client = _terminal_client()
    if client is None:
        raise ValueError(f"{TERMINAL_CLIENT} is not installed")
    _check_free(session, agent_id, take)
    await _released_from_app(session, agent_id)
    chat = _Chat(
        session,
        agent_id,
        lambda session_id, activity, _awaiting, _kept: agent_sessions.watch.activity(agent_id, cwd, session_id, activity),
        lambda: agent_sessions.watch.changed(agent_id, cwd),
    )
    instructions = claude_runtime.system_append(cwd, capabilities, providers.AGENT_TERMINAL_SCOPE)
    mcp = AgentMcp(
        {"session_info": lambda: {"cwd": cwd, "session_id": chat.session_id}, "emit": _nothing},
        instructions,
        guides=lambda: claude_runtime.system_guides(cwd, capabilities, providers.AGENT_TERMINAL_SCOPE),
    )
    await mcp.start()
    folder = _private_folder()
    channel = channel_of(session or uuid.uuid4().hex, agent_id)
    link = agent_link.Link(agent_id, cwd)
    bridge = {
        "link": link.url,
        "session": session,
        "mcp": {"http": mcp.entry(True), "stdio": mcp.entry(False)},
        "system": instructions,
        "meta": agent_sessions.session_meta(mcp.hooks()),
        "hook": f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}",
        "kept": KEPT,
        "login": login,
    }
    theme = cli_settings.theme()
    mode = agent_sessions.wanted_mode(permission_mode)
    remembered = agent_sessions.remembered_choices(agent_id)
    name = agent_sessions.given_title(agent_id, session)
    opened = [
        *(["--resume", session] if session else []),
        *(["--name", name] if name else []),
        SCREEN_FLAGS.get(screen, SCREEN_FLAGS[FULLSCREEN]),
        "--allow-dir", str(shared.project_dir(sessions.project_key_for(cwd))),
        *(["--theme", theme] if theme and theme != AUTO_THEME else []),
        *(["--mode", mode] if mode else []),
        *[part for option, value in remembered.items() for part in ("--option", f"{option}={value}")],
    ]
    command = [client, *opened, "--", sys.executable, str(ACP_BRIDGE), _write(folder, "bridge.json", json.dumps(bridge))]
    try:
        held = terminal.spawn([cwd], title, cols, rows, argv=command, env={**os.environ, claude_runtime.CHANNEL_ENV: channel})
    except (OSError, ValueError):
        link.close()
        await _discard(mcp, None, folder)
        raise
    held.chat = session
    held.agent = agent_id
    held.channel = channel
    held.redraw = REDRAW_KEY
    _start(held, chat, mcp, None, folder)
    asyncio.create_task(_drop_link(held, link))
    return {**terminal.listed(held), "session": session}


async def _drop_link(held: terminal.Terminal, link: agent_link.Link) -> None:
    await held.exited.wait()
    link.close()
