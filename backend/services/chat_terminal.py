"""Chats opened as Claude Code itself in a terminal, with CConnect's tools and instructions."""

from __future__ import annotations

import asyncio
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
from typing import Callable, Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

import mcps
from core import cli_manager, paths
from core.config import PORT, YOLO_MODE
from services import (
    agent_link,
    agent_sessions,
    agents,
    attachments,
    blocks,
    chat_list,
    claude_runtime,
    cli_settings,
    files,
    live_sessions,
    mcp_lazy,
    persistent_sessions,
    providers,
    sessions,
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
SETTING_SOURCES = ["user", "project"]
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
KEPT = (
    "This chat is open in CConnect, which gives each chat its own tab: "
    "open another chat or start a new one from CConnect's chat list. Nothing was changed."
)
PERMISSION_HOOK = "PermissionRequest"
_HOOKED: dict[str, Optional[str]] = {
    "UserPromptSubmit": None,
    "PostToolUse": None,
    "PostToolUseFailure": None,
    "PreToolUse": "AskUserQuestion",
    PERMISSION_HOOK: None,
    "Stop": None,
    "StopFailure": None,
}
_STATES: dict[str, tuple[str, Optional[str]]] = {
    "UserPromptSubmit": (WORKING, None),
    "PostToolUse": (WORKING, None),
    "PostToolUseFailure": (WORKING, None),
    "PreToolUse": (WAITING, "question"),
    PERMISSION_HOOK: (WAITING, "permission"),
    "Stop": (IDLE, None),
    "StopFailure": (IDLE, None),
}


Publish = Callable[[str, Optional[str], Optional[str]], None]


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
        self.idle_at = time.monotonic()
        self.changed = asyncio.Event()
        self._busy_title = False

    def move(self, activity: str, awaiting: Optional[str]) -> None:
        if (activity, awaiting) == (self.activity, self.awaiting):
            return
        if activity == IDLE and self.activity != IDLE:
            self.idle_at = time.monotonic()
        self.activity, self.awaiting = activity, awaiting
        if self.session_id:
            self.publish(self.session_id, activity, awaiting)
        self.changed.set()

    def adopt(self, session_id: str) -> None:
        if session_id == self.session_id:
            return
        self.session_id = session_id
        if self.held is not None:
            self.held.chat = session_id
            self.held.announce({"type": "session", "session": session_id})
        self.publish(session_id, self.activity, self.awaiting)
        self.refresh()

    def retitled(self, title: str) -> None:
        busy = not title.startswith(IDLE_TITLE)
        if self._busy_title and not busy and self.activity == WORKING:
            self.move(IDLE, None)
        self._busy_title = busy


_chats: set[_Chat] = set()


def _listed(session_id: str, activity: Optional[str], awaiting: Optional[str]) -> None:
    chat_list.hub.set_activity(session_id, activity, activity is not None, awaiting)


def _hooks(url: str, yolo: bool) -> dict:
    """The status hooks; YOLO goes without PermissionRequest, which turns its variable off."""
    def entry(matcher: Optional[str]) -> dict:
        hook = {"hooks": [{"type": "http", "url": url, "async": True, "timeout": HOOK_TIMEOUT}]}
        return {"matcher": matcher, **hook} if matcher else hook

    return {event: [entry(matcher)] for event, matcher in _HOOKED.items() if not (yolo and event == PERMISSION_HOOK)}


def hook_event(token: str, body: dict) -> bool:
    """Moves a chat to what its CLI's hooks or its agent bridge report."""
    chat = next((item for item in list(_chats) if secrets.compare_digest(item.token, token)), None)
    if chat is None:
        return False
    if "hook_event_name" in body:
        state = _STATES.get(str(body.get("hook_event_name") or ""))
        if state is not None:
            chat.move(*state)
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


def _known(token: str) -> bool:
    return any(secrets.compare_digest(chat.token, token) for chat in list(_chats))


def block_markdown(token: str, source: str) -> Optional[str]:
    """A terminal chat's cconnect block as the Markdown links a terminal draws, for its own chat only."""
    return blocks.degrade_text(f"{blocks.OPENER}\n{source}\n```", images=False) if _known(token) else None


def tool_markdown(token: str, tool: str, args: dict, result: str) -> Optional[str]:
    """A cconnect tool call as a terminal chat draws it, for its own chat only."""
    chat = next((chat for chat in list(_chats) if secrets.compare_digest(chat.token, token)), None)
    folder = chat.held.cwd if chat is not None and chat.held is not None else None
    return mcps.terminal_markdown(tool, args, result, sessions.project_key_for(folder) if folder else "") if chat else None


def _chat_of(session_id: Optional[str], agent: Optional[str]) -> Optional[_Chat]:
    return next((chat for chat in list(_chats) if session_id and chat.session_id == session_id and chat.agent == agent), None)


def state_of(session_id: Optional[str], agent: Optional[str] = None) -> Optional[tuple[Optional[str], Optional[str]]]:
    """The activity and what it awaits of a chat open in a terminal, or None for any other chat."""
    chat = _chat_of(session_id, agent)
    return (chat.activity, chat.awaiting) if chat is not None else None


def holds(session_id: Optional[str], agent: Optional[str] = None) -> bool:
    return _chat_of(session_id, agent) is not None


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
    if not inside or path.parent.name != IMAGES_DIR or not attachments.is_image(path.name) or not path.is_file():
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
    """Closes the chat's CLI once it rests unseen and silent for the session grace."""
    while held.alive:
        await held.unwatched.wait()
        if chat.activity != IDLE:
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
) -> None:
    await held.exited.wait()
    chat.changed.set()
    _chats.discard(chat)
    if chat.session_id:
        chat.publish(chat.session_id, None, None)
        chat.refresh()
        _reopen_in_app(chat.session_id, chat.agent)
    await mcp.close()
    if lazy is not None:
        await lazy.close()
    _folders.discard(folder.name)
    shutil.rmtree(folder, ignore_errors=True)


def _reopen_in_app(session_id: str, agent: Optional[str]) -> None:
    """An agent chat the app holds open loads again once its terminal closes, so it shows the latest."""
    live = live_sessions.registry.get_by_session(session_id, agent)
    if live is not None and live.agent is not None and not live.agent.holding:
        live.reopen_agent()


def _start(held: terminal.Terminal, chat: _Chat, mcp: AgentMcp, lazy: Optional[mcp_lazy.LazyServers], folder: Path) -> None:
    chat.held = held
    _chats.add(chat)
    chat.move(IDLE, None)
    asyncio.create_task(_release(held, chat, mcp, lazy, folder))
    asyncio.create_task(_close_unwatched(held, chat))


def _private_folder() -> Path:
    _sweep()
    folder = FILES_DIR / uuid.uuid4().hex[:12]
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    folder.mkdir(mode=files.PRIVATE_DIR)
    _folders.add(folder.name)
    return folder


async def _discard(mcp: AgentMcp, lazy: Optional[mcp_lazy.LazyServers], folder: Path) -> None:
    await mcp.close()
    if lazy is not None:
        await lazy.close()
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


async def close_held(session_id: Optional[str], agent: Optional[str] = None) -> bool:
    """Close the terminal a chat is open in and wait until it exits."""
    held = terminal.for_chat(session_id, agent)
    if held is None:
        return False
    terminal.close(held.id)
    await held.exited.wait()
    return True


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
    _check_free(session, None, take)
    await _released_from_app(session, None)
    folder_of_chat = (sessions.find_session_cwd(session) if session else None) or cwd
    session_id = session or str(uuid.uuid4())
    offered = [item for item in capabilities if item in CAPABILITIES]
    flags, env, settings = await claude_runtime.terminal_launch(account, model, effort, ultracode, permission_mode, offered)
    chat = _Chat(session_id, None, _listed)
    settings["tui"] = SCREENS.get(screen, SCREENS[FULLSCREEN])
    hooks = settings.setdefault("hooks", {})
    for event, entries in _hooks(f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}", permission_mode == YOLO_MODE).items():
        hooks[event] = [*hooks.get(event, []), *entries]
    channel = channel_of(session_id)
    env[claude_runtime.CHANNEL_ENV] = channel
    lazy = await mcp_lazy.open_for(SimpleNamespace(setting_sources=SETTING_SOURCES, cwd=folder_of_chat, env=env), lambda: session_id)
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
    instructions = claude_runtime.system_append(folder_of_chat, offered, providers.TERMINAL_SCOPE)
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
        rendering = {BLOCK_ENV: f"{hook}/{BLOCK_PATH}", TOOL_ENV: f"{hook}/{TOOL_PATH}"}
        held = terminal.spawn([folder_of_chat], title, cols, rows, argv=argv, env={**os.environ, **env, KEPT_ENV: KEPT, **rendering})
    except (OSError, ValueError):
        await _discard(mcp, lazy, folder)
        raise
    held.chat = session_id
    held.channel = channel
    held.redraw = REDRAW_KEY
    held.retitled = chat.retitled
    _start(held, chat, mcp, lazy, folder)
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
    if agents.usable(agent_id) is None:
        raise ValueError("this agent is not available")
    client = _terminal_client()
    if client is None:
        raise ValueError(f"{TERMINAL_CLIENT} is not installed")
    _check_free(session, agent_id, take)
    await _released_from_app(session, agent_id)
    chat = _Chat(
        session,
        agent_id,
        lambda session_id, activity, _awaiting: agent_sessions.watch.activity(agent_id, cwd, session_id, activity),
        lambda: agent_sessions.watch.changed(agent_id, cwd),
    )
    instructions = claude_runtime.system_append(cwd, capabilities, providers.AGENT_TERMINAL_SCOPE)
    mcp = AgentMcp({"session_info": lambda: {"cwd": cwd, "session_id": chat.session_id}, "emit": _nothing}, instructions)
    await mcp.start()
    folder = _private_folder()
    channel = channel_of(session or uuid.uuid4().hex, agent_id)
    link = agent_link.Link(agent_id, cwd)
    bridge = {
        "link": link.url,
        "session": session,
        "mcp": {"http": mcp.entry(True), "stdio": mcp.entry(False)},
        "system": instructions,
        "meta": agent_sessions.session_meta(),
        "hook": f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}",
        "kept": KEPT,
    }
    theme = cli_settings.theme()
    mode = agent_sessions.wanted_mode(permission_mode)
    remembered = agent_sessions.remembered_choices(agent_id)
    name = agent_sessions.given_title(agent_id, session)
    opened = [
        *(["--resume", session] if session else []),
        *(["--name", name] if name else []),
        SCREEN_FLAGS.get(screen, SCREEN_FLAGS[FULLSCREEN]),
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
