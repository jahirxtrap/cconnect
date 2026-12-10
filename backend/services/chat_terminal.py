"""Chats opened as Claude Code itself in a terminal, with CConnect's tools and instructions."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

from core import cli_manager, paths
from core.config import PORT
from services import (
    attachments,
    chat_list,
    claude_runtime,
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
SCREENS = {"fullscreen": "fullscreen", "classic": "default"}
WORKING = "working"
WAITING = "waiting"
IDLE = "persistent"
IDLE_TITLE = "✳"
_HOOKED: dict[str, Optional[str]] = {
    "UserPromptSubmit": None,
    "PostToolUse": None,
    "PostToolUseFailure": None,
    "PreToolUse": "AskUserQuestion",
    "PermissionRequest": None,
    "Stop": None,
    "StopFailure": None,
}
_STATES: dict[str, tuple[str, Optional[str]]] = {
    "UserPromptSubmit": (WORKING, None),
    "PostToolUse": (WORKING, None),
    "PostToolUseFailure": (WORKING, None),
    "PreToolUse": (WAITING, "question"),
    "PermissionRequest": (WAITING, "permission"),
    "Stop": (IDLE, None),
    "StopFailure": (IDLE, None),
}


class _Chat:
    """A chat CLI's activity, from its hooks and its window title, and since when it rests."""

    def __init__(self, session_id: str, token: str):
        self.session_id = session_id
        self.token = token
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
        chat_list.hub.set_activity(self.session_id, activity, True, awaiting)
        self.changed.set()

    def retitled(self, title: str) -> None:
        busy = not title.startswith(IDLE_TITLE)
        if self._busy_title and not busy and self.activity == WORKING:
            self.move(IDLE, None)
        self._busy_title = busy


_chats: dict[str, _Chat] = {}


def _hooks(url: str) -> dict:
    def entry(matcher: Optional[str]) -> dict:
        hook = {"hooks": [{"type": "http", "url": url, "async": True, "timeout": HOOK_TIMEOUT}]}
        return {"matcher": matcher, **hook} if matcher else hook

    return {event: [entry(matcher)] for event, matcher in _HOOKED.items()}


def hook_event(token: str, body: dict) -> bool:
    """Moves a chat to what one of its CLI's hooks reports."""
    chat = next((item for item in _chats.values() if secrets.compare_digest(item.token, token)), None)
    if chat is None:
        return False
    state = _STATES.get(str(body.get("hook_event_name") or ""))
    if state is not None:
        chat.move(*state)
    return True


def state_of(session_id: Optional[str]) -> Optional[tuple[Optional[str], Optional[str]]]:
    """The activity and what it awaits of a chat open in a terminal, or None for any other chat."""
    chat = _chats.get(session_id or "")
    return (chat.activity, chat.awaiting) if chat is not None else None


async def close_held(session_id: Optional[str]) -> bool:
    """Close the terminal a chat is open in and wait until it exits."""
    held = terminal.for_chat(session_id)
    if held is None:
        return False
    terminal.close(held.id)
    await held.exited.wait()
    return True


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


def channel_of(session_id: str) -> str:
    return f"{CHANNEL_PREFIX}{session_id}"


def held_on(channel: Optional[str]) -> Optional[terminal.Terminal]:
    """The chat terminal whose processes carry this channel."""
    if not channel or not channel.startswith(CHANNEL_PREFIX):
        return None
    return terminal.for_chat(channel[len(CHANNEL_PREFIX):])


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
    if _chats.get(chat.session_id) is chat:
        del _chats[chat.session_id]
        chat_list.hub.set_activity(chat.session_id, None, False)
    await mcp.close()
    if lazy is not None:
        await lazy.close()
    _folders.discard(folder.name)
    shutil.rmtree(folder, ignore_errors=True)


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
    screen: str = "fullscreen",
) -> dict:
    held = terminal.for_chat(session)
    if held is not None:
        return {**terminal.meta(held), "session": session}
    program = cli_manager.executable()
    if not program:
        raise ValueError("Claude Code is not installed")
    live = live_sessions.registry.get_by_session(session)
    if live is not None:
        if live.running:
            await live.give_up_turn()
        await live.release_process("opened in a terminal")
    folder_of_chat = (sessions.find_session_cwd(session) if session else None) or cwd
    session_id = session or str(uuid.uuid4())
    offered = [item for item in capabilities if item in CAPABILITIES]
    flags, env, settings = await claude_runtime.terminal_launch(account, model, effort, ultracode, permission_mode, offered)
    chat = _Chat(session_id, secrets.token_urlsafe(24))
    settings["tui"] = SCREENS.get(screen, SCREENS["fullscreen"])
    hooks = settings.setdefault("hooks", {})
    for event, entries in _hooks(f"http://127.0.0.1:{PORT}{HOOK_PATH}/{chat.token}").items():
        hooks[event] = [*hooks.get(event, []), *entries]
    env[claude_runtime.CHANNEL_ENV] = channel_of(session_id)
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
    _sweep()
    folder = FILES_DIR / uuid.uuid4().hex[:12]
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    folder.mkdir(mode=files.PRIVATE_DIR)
    _folders.add(folder.name)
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
        held = terminal.spawn([folder_of_chat], title, cols, rows, argv=argv, env={**os.environ, **env})
    except (OSError, ValueError):
        await mcp.close()
        if lazy is not None:
            await lazy.close()
        _folders.discard(folder.name)
        shutil.rmtree(folder, ignore_errors=True)
        raise
    held.chat = session_id
    held.redraw = REDRAW_KEY
    held.retitled = chat.retitled
    _chats[session_id] = chat
    chat.move(IDLE, None)
    asyncio.create_task(_release(held, chat, mcp, lazy, folder))
    asyncio.create_task(_close_unwatched(held, chat))
    return {**terminal.listed(held), "session": session_id}
