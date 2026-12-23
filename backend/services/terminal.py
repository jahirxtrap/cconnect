"""Pseudo-terminals on the machine running the backend, relayed as raw bytes to the sockets
attached to each one."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import sys
import threading
import time
import uuid
from contextlib import suppress
from pathlib import Path
from typing import Any, Callable, Optional

import psutil

from services import settings_store

_WINDOWS = sys.platform == "win32"

if _WINDOWS:
    from winpty import PtyProcess
else:
    from ptyprocess import PtyProcess

_SCROLLBACK_BYTES = 256 * 1024
_READ_SIZE = 8192
DEFAULT_COLS = 80
DEFAULT_ROWS = 24
_TERM = "xterm-256color"
_CONPTY_BUILD = 17763
_CONSOLE_HOSTS = frozenset({"openconsole.exe", "winpty-agent.exe"})

ANSI_ESCAPE = re.compile(r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~]|[()*+][0-9A-Za-z]|[78=>DEHMNOZc])")
ANSI_QUERY = re.compile(rb"\x1b\[[0-9;?>=]*[cn]")
PRIVATE_MODE = re.compile(rb"\x1b\[\?([0-9;]+)([hl])")
WINDOW_TITLE = re.compile(rb"\x1b\][02];([^\x07\x1b]*)(?:\x07|\x1b\\)")
OSC_START = b"\x1b]"
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_PASTE_MODE = 2004
_KEPT_MODES = frozenset({47, 1047, 1049, 1000, 1002, 1003, 1004, 1006, 1015, _PASTE_MODE})
_MODE_CARRY = 32
_TITLE_CARRY = 512
SIZE_EVENT = "size"
_FIRST_VIEWER_SECONDS = 30

_terminals: dict[str, "Terminal"] = {}


def strip_ansi(raw: str) -> str:
    return ANSI_ESCAPE.sub("", raw)


def visible_text(raw: str) -> str:
    """Only what a terminal ends up showing: escapes gone and each line's repaints collapsed."""
    lines = []
    for line in strip_ansi(raw).split("\n"):
        settled = line.rstrip("\r")
        lines.append(settled.rsplit("\r", 1)[-1])
    return "\n".join(lines)


def _console_hosts() -> set[int]:
    """The console hosts the server runs for its pseudo-terminals, on Windows."""
    if not _WINDOWS:
        return set()
    try:
        children = psutil.Process().children()
    except psutil.Error:
        return set()
    hosts = set()
    for child in children:
        with suppress(psutil.Error):
            if child.name().lower() in _CONSOLE_HOSTS:
                hosts.add(child.pid)
    return hosts


def _read(proc) -> bytes:
    data = proc.read(_READ_SIZE)
    return data.encode("utf-8") if isinstance(data, str) else data


def _write(proc, data: bytes) -> None:
    proc.write(data.decode("utf-8", errors="replace") if _WINDOWS else data)


_WINDOWS_SHELLS = (("pwsh", "-NoLogo"), ("powershell", "-NoLogo"))
_LINE_VAR = "CCONNECT_SHELL_LINE"
_FOLDER_VAR = "CCONNECT_SHELL_FOLDER"
_POWERSHELL_LINE = (
    "-NonInteractive",
    "-Command",
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $global:LASTEXITCODE = 0; $Error.Clear(); "
    f"try {{ Invoke-Expression $env:{_LINE_VAR} }} finally {{ "
    f"[System.IO.File]::WriteAllText($env:{_FOLDER_VAR}, (Get-Location).ProviderPath) }}; "
    "if ($LASTEXITCODE) { exit $LASTEXITCODE }; if ($Error.Count) { exit 1 }",
)
_POSIX_LINE = ("-c", f"trap 'pwd > \"${_FOLDER_VAR}\"' EXIT; eval \"${_LINE_VAR}\"")
_POWERSHELLS = ("pwsh", "powershell")
_POSIX_SHELLS = ("sh", "bash", "dash", "zsh", "ksh", "mksh", "ash")


def _shell() -> list[str]:
    """The shell to spawn: the configured one, else PowerShell on Windows and $SHELL elsewhere."""
    configured = (settings_store.get("terminal_shell") or "").strip()
    if configured:
        return [configured]
    if not _WINDOWS:
        return [os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"]
    for name, *args in _WINDOWS_SHELLS:
        found = shutil.which(name)
        if found:
            return [found, *args]
    return [os.environ.get("COMSPEC") or "cmd.exe"]


def one_shot(command: str, folder_file: str) -> tuple[list[str], dict[str, str]]:
    """The terminal's shell set to run one command line in UTF-8 and write the folder it ends in to a file."""
    shell = _shell()
    name = Path(shell[0]).stem.lower()
    passed = {_LINE_VAR: command, _FOLDER_VAR: folder_file}
    if name in _POWERSHELLS:
        return [*shell, *_POWERSHELL_LINE], passed
    if name in _POSIX_SHELLS:
        return [*shell, *_POSIX_LINE], passed
    if name == "cmd":
        return [*shell, "/d", "/s", "/c", f"chcp 65001 >nul & {command}"], {}
    return [*shell, "-c", command], {}


class Terminal:
    def __init__(
        self,
        session_id: str,
        title: str,
        cwd: str,
        argv: list[str],
        cols: int,
        rows: int,
        env: Optional[dict[str, str]] = None,
        process: Optional[Any] = None,
    ) -> None:
        self.id = session_id
        self.title = title
        self.cwd = cwd
        self.chat: Optional[str] = None
        self.agent: Optional[str] = None
        self.channel: Optional[str] = None
        self.watched_only = False
        self.shell = argv[0]
        self.cols = cols
        self.rows = rows
        self.alive = True
        self.exit_status: Optional[int] = None
        self.exited = asyncio.Event()
        self.unwatched = asyncio.Event()
        self.unwatched.set()
        self.unwatched_at = time.monotonic()
        self.output_at = time.monotonic()
        self.redraw: Optional[bytes] = None
        self._modes: dict[int, bool] = {}
        self._mode_tail = b""
        self.window_title: Optional[str] = None
        self.retitled: Optional[Callable[[str], None]] = None
        self._title_tail = b""
        self._shown = False
        self.created_at = time.time()
        self.host_pid: Optional[int] = None
        self.pty = _PTY if process is None else _REMOTE_PTY
        if process is None:
            spawned = dict(env or os.environ)
            spawned["TERM"] = _TERM
            hosts = _console_hosts()
            self._proc = PtyProcess.spawn(argv, cwd=cwd, env=spawned, dimensions=(rows, cols))
            self.host_pid = next(iter(_console_hosts() - hosts), None)
        else:
            self._proc = process
        self.pid: Optional[int] = self._proc.pid
        self._loop = asyncio.get_running_loop()
        self._scrollback = bytearray()
        self._dropped = 0
        self._listeners: set[asyncio.Queue] = set()
        self._sizes: dict[int, tuple[int, int]] = {}
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        while True:
            try:
                data = _read(self._proc)
            except (EOFError, OSError):
                break
            if data:
                self._loop.call_soon_threadsafe(self._publish, data)
        status = None
        with suppress(Exception):
            status = self._proc.wait()
        self._loop.call_soon_threadsafe(self._finish, status)

    def _track_modes(self, data: bytes) -> None:
        for numbers, state in PRIVATE_MODE.findall(self._mode_tail + data):
            for number in numbers.split(b";"):
                if number.isdigit() and int(number) in _KEPT_MODES:
                    self._modes[int(number)] = state == b"h"
        self._mode_tail = data[-_MODE_CARRY:]

    def _track_title(self, data: bytes) -> None:
        joined = self._title_tail + data
        end = 0
        for match in WINDOW_TITLE.finditer(joined):
            end = match.end()
            title = match.group(1).decode("utf-8", "replace")
            if title != self.window_title:
                self.window_title = title
                if self.retitled is not None:
                    self.retitled(title)
        opened = joined.rfind(OSC_START, end)
        self._title_tail = joined[opened:] if 0 <= opened and len(joined) - opened <= _TITLE_CARRY else b""

    def _publish(self, data: bytes) -> None:
        self.output_at = time.monotonic()
        self._track_modes(data)
        self._track_title(data)
        self._scrollback += data
        if len(self._scrollback) > _SCROLLBACK_BYTES:
            self._dropped += len(self._scrollback) - _SCROLLBACK_BYTES
            del self._scrollback[:-_SCROLLBACK_BYTES]
        for queue in self._listeners:
            queue.put_nowait(data)

    def _finish(self, status: Optional[int]) -> None:
        self.alive = False
        self.exit_status = status
        self.exited.set()
        for queue in self._listeners:
            queue.put_nowait(None)

    def _size_event(self) -> dict:
        return {"type": SIZE_EVENT, "cols": self.cols, "rows": self.rows}

    def _apply_size(self) -> bool:
        """Sizes the terminal to the device used last, as tmux's `window-size latest`, and tells every viewer."""
        if not self._sizes:
            return False
        cols, rows = next(reversed(self._sizes.values()))
        if (cols, rows) == (self.cols, self.rows):
            return False
        self.cols, self.rows = cols, rows
        with suppress(Exception):
            self._proc.setwinsize(rows, cols)
        for queue in self._listeners:
            if id(queue) in self._sizes:
                queue.put_nowait(self._size_event())
        return True

    def attach(self, cols: int, rows: int, active: bool = True) -> tuple[bytes, asyncio.Queue]:
        """The scrollback so far, after the modes still set and with its queries dropped, plus the live queue."""
        queue: asyncio.Queue = asyncio.Queue()
        self._listeners.add(queue)
        self.unwatched.clear()
        if cols > 0 and rows > 0:
            viewer = {id(queue): (cols, rows)}
            self._sizes = {**self._sizes, **viewer} if active else {**viewer, **self._sizes}
            if not self._apply_size():
                queue.put_nowait(self._size_event())
        modes = b"".join(b"\x1b[?%dh" % mode for mode, on in sorted(self._modes.items()) if on)
        if self._shown and self.redraw:
            self.write(self.redraw)
        self._shown = True
        return modes + ANSI_QUERY.sub(b"", bytes(self._scrollback)), queue

    def announce(self, event: dict) -> None:
        """Tells every device showing this terminal something about it beside its output."""
        for queue in self._listeners:
            queue.put_nowait(event)

    def detach(self, queue: asyncio.Queue) -> None:
        self._listeners.discard(queue)
        self._sizes.pop(id(queue), None)
        self._apply_size()
        if self._listeners:
            return
        self.unwatched_at = time.monotonic()
        self.unwatched.set()
        if not self.alive:
            _terminals.pop(self.id, None)

    def resize(self, queue: asyncio.Queue, cols: int, rows: int) -> None:
        if cols <= 0 or rows <= 0 or id(queue) not in self._sizes:
            return
        self._sizes[id(queue)] = (cols, rows)
        self._apply_size()

    def activate(self, queue: asyncio.Queue) -> None:
        """Makes this viewer the device in use, whose size the terminal takes."""
        key = id(queue)
        if key not in self._sizes or next(reversed(self._sizes)) == key:
            return
        self._sizes[key] = self._sizes.pop(key)
        self._apply_size()

    def tail(self, limit: int) -> str:
        """What the terminal shows, with the escape sequences stripped."""
        text = visible_text(bytes(self._scrollback).decode("utf-8", errors="replace"))
        return text[-limit:] if limit > 0 else text

    @property
    def overflowed(self) -> bool:
        return self._dropped > 0

    def write(self, data: bytes) -> None:
        if self.alive:
            with suppress(Exception):
                _write(self._proc, data)

    def paste_line(self, text: str) -> None:
        """Writes text on one line and with no key in it, as a paste where the program takes pastes."""
        line = CONTROL_CHARS.sub(" ", text).encode()
        self.write(b"\x1b[200~%b\x1b[201~" % line if self._modes.get(_PASTE_MODE) else line)

    def close(self) -> None:
        with suppress(Exception):
            self._proc.terminate(force=True)

    def owns_connection(self, client: tuple[str, int], server_port: int) -> bool:
        """Whether a connection from this address to the server is the program's own, not a child's."""
        if self.pid is None:
            return False
        try:
            connections = psutil.Process(self.pid).net_connections(kind="tcp")
        except psutil.Error:
            return False
        return any(
            conn.laddr and conn.raddr and (conn.laddr.ip, conn.laddr.port) == client and conn.raddr.port == server_port
            for conn in connections
        )


def busy(term: Terminal) -> bool:
    """Whether the shell has a child process running."""
    if not term.alive or term.pid is None:
        return False
    try:
        return bool(psutil.Process(term.pid).children())
    except (psutil.Error, OSError):
        return False


def _pty_info() -> dict:
    """Which pty the shells run on, so a client can apply the quirks of that one."""
    if not _WINDOWS:
        return {"backend": "pty", "build": None}
    build = sys.getwindowsversion().build
    return {"backend": "conpty" if build >= _CONPTY_BUILD else "winpty", "build": build}


_PTY = _pty_info()
_REMOTE_PTY = {"backend": "pty", "build": None}


def meta(term: Terminal) -> dict:
    return {
        "id": term.id,
        "title": term.title,
        "cwd": term.cwd,
        "shell": term.shell,
        "pty": term.pty,
        "cols": term.cols,
        "rows": term.rows,
        "alive": term.alive,
        "busy": busy(term),
        "exit_status": term.exit_status,
        "created_at": term.created_at,
        "session": term.chat,
    }


def _root(candidates: Optional[list[str]]) -> str:
    """The first candidate directory that exists, falling back to the user's home."""
    for candidate in candidates or []:
        clean = (candidate or "").strip()
        if clean and Path(clean).is_dir():
            return clean
    return str(Path.home())


def spawn(
    cwd: Optional[list[str]] = None,
    title: Optional[str] = None,
    cols: int = 0,
    rows: int = 0,
    argv: Optional[list[str]] = None,
    env: Optional[dict[str, str]] = None,
) -> Terminal:
    """A terminal running the shell, or the program given, that no panel lists yet."""
    root = _root(cwd)
    return Terminal(
        uuid.uuid4().hex[:12],
        (title or "").strip() or Path(root).name or root,
        root,
        argv or _shell(),
        cols or DEFAULT_COLS,
        rows or DEFAULT_ROWS,
        env,
    )


def remote(title: str, argv: list[str], process: Any, cols: int = 0, rows: int = 0) -> Terminal:
    """A terminal on a process the server drives itself, such as an SSH session."""
    return Terminal(uuid.uuid4().hex[:12], title, str(Path.home()), argv, cols or DEFAULT_COLS, rows or DEFAULT_ROWS, process=process)


def listed(term: Terminal) -> dict:
    _terminals[term.id] = term
    return meta(term)


async def _close_unwatched(term: Terminal) -> None:
    await asyncio.sleep(_FIRST_VIEWER_SECONDS)
    await term.unwatched.wait()
    close(term.id)


def watched(term: Terminal) -> dict:
    """A terminal that belongs to the view that opened it: no panel lists it and it closes unseen."""
    term.watched_only = True
    asyncio.create_task(_close_unwatched(term))
    return listed(term)


def create(cwd: Optional[list[str]] = None, title: Optional[str] = None, cols: int = 0, rows: int = 0) -> dict:
    return listed(spawn(cwd, title, cols, rows))


def get(session_id: str) -> Optional[Terminal]:
    return _terminals.get(session_id)


def listing() -> list[dict]:
    shells = (term for term in _terminals.values() if term.channel is None and not term.watched_only)
    return [meta(term) for term in sorted(shells, key=lambda item: item.created_at)]


def for_chat(session_id: Optional[str], agent: Optional[str] = None) -> Optional[Terminal]:
    """The live terminal a chat is open in, if any: Claude's when `agent` is None, else that agent's."""
    if not session_id:
        return None
    return next((term for term in _terminals.values() if term.chat == session_id and term.agent == agent and term.alive), None)


def running() -> list[Terminal]:
    return [term for term in _terminals.values() if term.alive]


def close(session_id: str) -> bool:
    term = _terminals.pop(session_id, None)
    if term is None:
        return False
    term.close()
    return True


def close_all() -> None:
    for session_id in list(_terminals):
        close(session_id)
