import asyncio
import os
import posixpath
import re
import shlex
from collections.abc import Callable

import psutil

from services import browser, chat_list, chat_terminal, devices, files, sessions, terminal
from services.agent_connections import pool as agent_pool
from services.claude_runtime import CHANNEL_ENV
from services.gpu_reading import UNUSED, Share, together
from services.live_sessions import registry
from services.mcp_lazy import SPAWN_MARKER, SPAWN_NAME

_OTHER = "other"
KINDS = ("server", "chat", "agent", "terminal", "browser", "emulator", _OTHER)
_LAUNCHING = frozenset({"chat", "agent", "terminal"})
_OUTSIDE = {"kind": "terminal"}
_APP = "cconnect"
_TERM_ENV = "TERM"
_CONSOLES = frozenset({"cmd", "powershell", "pwsh", "windowsterminal"})
_SERVER = {"kind": "server", "title": None, "detail": None, "project_key": None, "stop": None}
OPEN = "open"
KEYED = "key"
STOPPED = "stopped"
LOCKED = "locked"
UNKNOWN = "unknown"
QUICK_CHAT = "quick_chat"
SHELL = "shell"
MCP = "mcp"
_CORES = psutil.cpu_count() or 1
_EXE = ".exe"
_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "fish"})
_SHELL_LABEL = "Bash"
_LAUNCHERS = frozenset({"uvx", "uv", "npx", "npm", "pnpm", "bunx", "bun", "yarn", "node", "python", "python3", "py", "deno", "pipx"})
_LAUNCH_WORDS = frozenset({"tool", "run", "exec", "dlx", "x", "uvx"})
_VALUE_FLAGS = frozenset({
    "--from", "--with", "--with-editable", "--with-requirements", "--constraints", "--overrides", "-p", "--package",
    "--python", "-c", "-W", "-X", "--index", "--index-url", "--extra-index-url", "--directory", "--project", "--env-file",
})
_GENERIC_SCRIPTS = frozenset({"server", "main", "index", "app", "cli", "__main__", "run", "start"})
_NPX_SCRIPTS = frozenset({"npx-cli", "npm-cli"})
_PLAIN_NAME = re.compile(r"\w[\w.+-]*")
_DETAIL_LIMIT = 80

_tracked: dict[int, psutil.Process] = {}


def _project_key(cwd: str, roots: list[tuple[str, str]]) -> str | None:
    if not cwd:
        return None
    folder = files.folder_key(cwd)
    for root, key in roots:
        if folder == root or folder.startswith(root.rstrip(os.sep) + os.sep):
            return key
    return sessions.project_key_for(cwd)


def _chat(session_id: str | None, cwd: str, titles: dict, projects: dict, roots: list[tuple[str, str]]) -> dict:
    listed = titles.get(session_id) or {}
    return {
        "kind": "chat",
        "session_id": session_id,
        "title": listed.get("title") or listed.get("preview"),
        "detail": projects.get(cwd) or sessions._project_name(cwd),
        "project_key": _project_key(cwd, roots),
    }


async def owners() -> dict:
    titles = {item.get("session_id"): item for item in chat_list.hub.sessions()}
    listed = chat_list.hub.projects()
    projects = {item.get("path"): item.get("name") for item in listed}
    roots = sorted(
        ((files.folder_key(item["path"]), item["project_key"]) for item in listed if item.get("path") and item.get("project_key")),
        key=lambda root: len(root[0]),
        reverse=True,
    )
    live = registry.live()
    chats = {
        session.channel: {
            **_chat(session.state.session_id, session.state.cwd or "", titles, projects, roots),
            "activity": session.activity,
            "stop": OPEN,
        }
        for session in live
    }
    sides = {session.channel: session.state.side_of for session in live if session.state.side_of}
    pids: dict[int, dict] = {}
    for connection in agent_pool.connections():
        if connection.pid is not None:
            pids[connection.pid] = {
                "kind": "agent",
                "title": connection.agent.get("name") or connection.agent.get("id"),
                "detail": sessions._project_name(connection.cwd),
                "project_key": _project_key(connection.cwd, roots),
                "stop": OPEN,
            }
    hosts: dict[int, int | str] = {}
    for term in terminal.running():
        if term.channel is not None:
            channel = term.channel
            listed = _chat(term.chat, term.cwd, titles, projects, roots)
            chats[channel] = {
                **listed,
                "title": listed["title"] or term.title,
                "activity": (chat_terminal.state_of(term.chat, term.agent) or (None, None))[0],
                "stop": KEYED,
            }
            if term.host_pid is not None:
                hosts[term.host_pid] = channel
            continue
        if term.pid is None:
            continue
        if term.host_pid is not None:
            hosts[term.host_pid] = term.pid
        pids[term.pid] = {
            "kind": "terminal",
            "title": term.title,
            "detail": term.cwd,
            "project_key": _project_key(term.cwd, roots),
            "stop": KEYED,
        }
    if browser.session.pid is not None:
        pids[browser.session.pid] = {"kind": "browser", "title": None, "detail": None, "project_key": None, "stop": OPEN}
    if devices.hub.has_emulators():
        labels = {item["name"]: item["label"] for item in devices.avds()}
        running = await asyncio.to_thread(devices.emulator_processes)
        members = {process.pid for process, _avd in running}
        for process, avd in running:
            if _parent_pid(process) not in members:
                pids[process.pid] = {"kind": "emulator", "title": labels.get(avd, avd), "detail": None, "project_key": None, "stop": KEYED}
    return {"chats": chats, "sides": sides, "pids": pids, "hosts": hosts}


def _parent_pid(process: psutil.Process) -> int | None:
    try:
        return process.ppid()
    except psutil.Error:
        return None


def _tracked_process(process: psutil.Process) -> psutil.Process:
    known = _tracked.get(process.pid)
    if known is not None and known.create_time() == process.create_time():
        return known
    _tracked[process.pid] = process
    return process


def _own_memory(process: psutil.Process) -> int:
    try:
        info = process.memory_full_info()
    except (psutil.AccessDenied, AttributeError):
        return process.memory_info().rss
    return getattr(info, "pss", info.uss)


def _usage(process: psutil.Process, share_of: Callable[[int], Share] | None) -> dict | None:
    try:
        tracked = _tracked_process(process)
        with tracked.oneshot():
            return {
                "pid": tracked.pid,
                "name": tracked.name(),
                "cpu": tracked.cpu_percent(None) / _CORES,
                "memory": _own_memory(tracked),
                **(share_of(tracked.pid) if share_of else UNUSED),
                "started": tracked.create_time(),
            }
    except psutil.Error:
        return None


def _program(token: str) -> str:
    name = token.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return name[: -len(_EXE)] if name.lower().endswith(_EXE) else name


def _package(spec: str) -> str:
    at = spec.find("@", 1)
    return spec[:at] if at > 0 else spec


def _script(token: str) -> str:
    parts = [part for part in posixpath.normpath(token.replace("\\", "/")).split("/") if part]
    if "node_modules" in parts:
        rest = parts[len(parts) - parts[::-1].index("node_modules"):]
        if rest[:1] == [".bin"] and len(rest) > 1:
            return rest[1]
        if rest and rest[0].startswith("@") and len(rest) > 1:
            return f"{rest[0]}/{rest[1]}"
        if rest:
            return rest[0]
    stem = parts[-1].rsplit(".", 1)[0] if parts else token
    return parts[-2] if stem.lower() in _GENERIC_SCRIPTS and len(parts) > 1 else stem


def _shell_command(script: str) -> str:
    try:
        words = shlex.split(script)
    except ValueError:
        words = []
    command = next((words[index + 1] for index, word in enumerate(words[:-1]) if word == "eval"), script)
    return " ".join(command.split())[:_DETAIL_LIMIT]


def _launched(cmdline: list[str], fallback: str) -> tuple[str, str | None]:
    if not cmdline:
        return _program(fallback), None
    started_as = _program(cmdline[0])
    program = started_as.lower()
    args = [arg.replace("^", "") for arg in cmdline[1:]]
    if program == "cmd":
        after = next((args[index + 1:] for index, arg in enumerate(args) if arg.lower() == "/c"), [])
        rest = " ".join(after).split()
        return _launched(rest, rest[0]) if rest else (program, None)
    if program in _SHELLS:
        script = next((args[index + 1] for index, arg in enumerate(args[:-1]) if arg == "-c"), None)
        return (_SHELL_LABEL, _shell_command(script)) if script else (program, None)
    if program not in _LAUNCHERS:
        return (started_as if _PLAIN_NAME.fullmatch(started_as) else _program(fallback)), None
    skip = False
    for index, arg in enumerate(args):
        if skip:
            skip = False
            continue
        if arg == "-m" and index + 1 < len(args):
            return args[index + 1], None
        if arg in _VALUE_FLAGS:
            skip = True
            continue
        if arg.startswith("-") or arg in _LAUNCH_WORDS:
            continue
        if _program(arg).lower() in _LAUNCHERS:
            return _launched(args[index:], fallback)
        if arg.startswith("@"):
            return _package(arg), None
        if "/" in arg or "\\" in arg:
            if _program(arg).rsplit(".", 1)[0] in _NPX_SCRIPTS:
                return _launched(["npx", *args[index + 1:]], fallback)
            return _script(arg), None
        return _package(arg), None
    return program, None


def label(process: psutil.Process) -> tuple[str, str | None]:
    try:
        cmdline = [part for part in process.cmdline() if part]
        if len(cmdline) == 1 and " " in cmdline[0] and not os.path.exists(cmdline[0]):
            cmdline = cmdline[0].split()
        return _launched(cmdline, process.name())
    except psutil.Error:
        return process.name(), None


def _part(root: psutil.Process, usages: list[dict], server: str | None = None) -> dict:
    name, detail = (server, None) if server else label(root)
    return {
        "pid": usages[0]["pid"],
        "name": name,
        "detail": detail,
        **_taken(usages),
        "started": usages[0]["started"],
        "count": len(usages),
        "role": MCP if server else SHELL if name == _SHELL_LABEL else None,
    }


def _environ(process: psutil.Process) -> dict[str, str]:
    try:
        return process.environ()
    except psutil.Error:
        return {}


def channel_of(process: psutil.Process) -> str | None:
    return _environ(process).get(CHANNEL_ENV)


def launcher(process: psutil.Process, found: dict) -> dict | None:
    """The chat, agent or terminal a program was started from, None when it was anything else."""
    environ = _environ(process)
    channel = environ.get(CHANNEL_ENV)
    if SPAWN_MARKER in environ:
        return None
    started = channel is not None or _TERM_ENV in environ
    try:
        for program in (process, *process.parents()):
            _, owner = _owner(program, channel, found)
            if owner["kind"] != _OTHER:
                return owner if owner["kind"] in _LAUNCHING else None
            name = _program(program.name()).lower()
            if program.pid == os.getpid() or name == _APP:
                return _OUTSIDE if channel is not None else None
            started = started or name in _CONSOLES
    except psutil.Error:
        return None
    return _OUTSIDE if started else None


def _owner(process: psutil.Process, channel: str | None, found: dict) -> tuple[int | str, dict]:
    known = found["pids"].get(process.pid)
    if known is not None:
        return process.pid, known
    host = found["hosts"].get(process.pid)
    hosted = found["pids"].get(host) or found["chats"].get(host) if host is not None else None
    if hosted is not None:
        return host, hosted
    for key in (found["sides"].get(channel), channel):
        chat = found["chats"].get(key) if key else None
        if chat is not None:
            return key, chat
    return process.pid, {"kind": _OTHER, "title": None, "detail": None, "project_key": None, "stop": None}


def _taken(entries: list[dict]) -> dict:
    return {
        "cpu": sum(entry["cpu"] for entry in entries),
        "memory": sum(entry["memory"] for entry in entries),
        **together(entries),
    }


def _by_memory(entry: dict) -> float:
    return entry["memory"]


def snapshot(found: dict, share_of: Callable[[int], Share] | None = None) -> dict:
    try:
        server = psutil.Process(os.getpid())
        descendants = server.children(recursive=True)
    except psutil.Error:
        return {"items": [], "total": _taken([])}
    alive = {process.pid for process in descendants} | {server.pid}
    for pid in [pid for pid in _tracked if pid not in alive]:
        del _tracked[pid]
    children: dict[int, list[psutil.Process]] = {}
    tops: list[psutil.Process] = []
    for process in descendants:
        try:
            parent = process.ppid()
        except psutil.Error:
            continue
        if parent == server.pid or process.pid in found["pids"]:
            tops.append(process)
        else:
            children.setdefault(parent, []).append(process)

    def below(pid: int) -> list[psutil.Process]:
        found_below = []
        for child in children.get(pid, []):
            found_below.append(child)
            found_below.extend(below(child.pid))
        return found_below

    usages: dict[int, dict | None] = {}

    def usage_of(process: psutil.Process) -> dict | None:
        if process.pid not in usages:
            usages[process.pid] = _usage(process, share_of)
        return usages[process.pid]

    def measured(processes: list[psutil.Process]) -> list[dict]:
        return [entry for entry in (usage_of(process) for process in processes) if entry is not None]

    environs = {process.pid: _environ(process) for process in tops}
    channels = {pid: environ.get(CHANNEL_ENV) for pid, environ in environs.items()}
    grouped: dict[int | str, dict] = {}
    for process in sorted(tops, key=lambda top: (channels[top.pid] in found["sides"], top.pid in found["hosts"])):
        usage = usage_of(process)
        if usage is None:
            continue
        whole = measured([process, *below(process.pid)])
        if SPAWN_MARKER in environs[process.pid]:
            parts = [_part(process, whole, environs[process.pid].get(SPAWN_NAME))]
        else:
            root = _part(process, [usage])
            if channels[process.pid] in found["sides"]:
                root["role"] = QUICK_CHAT
            parts = [root]
            for child in children.get(process.pid, []):
                branch = measured([child, *below(child.pid)])
                if branch:
                    parts.append(_part(child, branch))
        key, owner = _owner(process, channels[process.pid], found)
        item = grouped.setdefault(key, {**owner, **usage, "processes": [], "parts": []})
        item["processes"].extend(whole)
        item["parts"].extend(parts)
    items = [
        {
            **item,
            **_taken(item["processes"]),
            "processes": sorted(item["processes"], key=_by_memory, reverse=True),
            "parts": sorted(item["parts"], key=_by_memory, reverse=True),
        }
        for item in grouped.values()
    ]
    own = usage_of(server)
    if own is not None:
        items.append({**_SERVER, **own, "processes": [own], "parts": [_part(server, [own])]})
    return {
        "items": sorted(items, key=lambda item: (KINDS.index(item["kind"]), item["started"])),
        "total": _taken(items),
        "graphics": share_of is not None,
    }


def _chat_channel(pid: int) -> str | None:
    try:
        process = next((child for child in psutil.Process(os.getpid()).children(recursive=True) if child.pid == pid), None)
    except psutil.Error:
        return None
    return channel_of(process) if process is not None else None


async def stop(pid: int, unlocked: bool) -> str:
    for connection in agent_pool.connections():
        if connection.pid == pid:
            await agent_pool.stop(connection)
            return STOPPED
    for term in terminal.running():
        if pid in (term.pid, term.host_pid):
            if not unlocked:
                return LOCKED
            terminal.close(term.id)
            return STOPPED
    if browser.session.pid == pid:
        await browser.session.stop()
        return STOPPED
    for process, avd in await asyncio.to_thread(devices.emulator_processes):
        if process.pid == pid:
            if not unlocked:
                return LOCKED
            await devices.stop_emulator(avd)
            return STOPPED
    channel = await asyncio.to_thread(_chat_channel, pid)
    held = chat_terminal.held_on(channel)
    if held is not None:
        if not unlocked:
            return LOCKED
        terminal.close(held.id)
        return STOPPED
    session = registry.get(channel) if channel else None
    if session is None:
        return UNKNOWN
    await session.interrupt()
    await session.release_resident("stopped from Processes")
    return STOPPED
