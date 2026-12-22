"""Ports of the server opened to the internet, each through a cloudflared process of its own."""

import asyncio
import json
import os
import re
import socket
import subprocess
import uuid
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import httpx2
import psutil
from zeroconf import DNSIncoming, DNSOutgoing, DNSQuestion

from core import paths, process_job
from core.config import BROWSER_DEBUG_PORT, PORT
from core.packages import NO_WINDOW
from core.pinned_tools import PinnedTool
from services import adb, databases, vpns
from services.bridge_tls import unverified

CLOUDFLARED = "cloudflared"
LOCALHOST = "localhost"

TOOL_MISSING = "tunnel_tools"
NOT_LISTENING = "port"
OWN_PORT = "own_port"
LIMITED = "tunnel_limit"
START_FAILED = "tunnel"

TOOL = PinnedTool(CLOUDFLARED, paths.CONNECTION_TOOLS_FILE, paths.CONNECTION_TOOLS_DIR)

_SETTINGS_FILE = paths.CONNECTION_TOOLS_DIR / f"{CLOUDFLARED}.yml"
_SETTINGS = "loglevel: info\n"
_SETTINGS_PREFIX = "TUNNEL_"
_ANNOUNCED = re.compile(r"^\|\s+(https://\S+)\s+\|$")
_CONNECTED = "Registered tunnel connection"
_DROPPED = "Retrying connection"
_LIMIT_STATUS = re.compile(r"\b429\b")
_ERROR_LEVELS = {"error", "fatal"}
_LINE_BYTES = 1 << 20
_PROBE_SECONDS = 3
_EYEBALLS_SECONDS = 0.25
_FIRST_PAUSE = 1
_LAST_PAUSE = 60
_ADDRESS_SECONDS = 45
_READY_SECONDS = 45

_DNS_QUERY = "https://cloudflare-dns.com/dns-query"
_DNS_JSON = {"Accept": "application/dns-json"}
_DNS_PORT = 53
_DNS_ADDRESS = 1
_DNS_INTERNET = 1
_DNS_BYTES = 2048
_NAME_SECONDS = 20
_NAME_STEP = 0.5


class TunnelError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


@dataclass
class _Tunnel:
    id: str
    port: int
    opened_by: str
    address: str = ""
    reachable: bool = False
    detail: str = ""
    failure: Optional[TunnelError] = None
    pid: Optional[int] = None
    settled: asyncio.Event = field(default_factory=asyncio.Event)
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    task: Optional[asyncio.Task] = None


_tunnels: dict[str, _Tunnel] = {}


def _announce() -> None:
    from services import connections

    connections.hub.changed()


def _entry(tunnel: _Tunnel) -> dict:
    return {
        "id": tunnel.id,
        "host": LOCALHOST,
        "port": tunnel.port,
        "url": tunnel.address if tunnel.reachable else None,
        "detail": "" if tunnel.reachable else tunnel.detail,
        "opened_by": tunnel.opened_by,
    }


def listed() -> list[dict]:
    return [_entry(tunnel) for tunnel in list(_tunnels.values())]


def own_ports() -> set[int]:
    """The ports the server and the programs it runs for itself listen on."""
    ports = {PORT, BROWSER_DEBUG_PORT, adb.PORT, *(item["local"] for item in databases.tunnels())}
    for pid in (os.getpid(), *vpns.pids(), *(tunnel.pid for tunnel in list(_tunnels.values()) if tunnel.pid)):
        with suppress(psutil.Error, OSError):
            ports.update(item.laddr.port for item in psutil.Process(pid).net_connections("tcp") if item.status == psutil.CONN_LISTEN)
    return ports


async def _connects(port: int, **options) -> bool:
    try:
        async with asyncio.timeout(_PROBE_SECONDS):
            _, writer = await asyncio.open_connection(LOCALHOST, port, happy_eyeballs_delay=_EYEBALLS_SECONDS, **options)
    except (OSError, TimeoutError):
        return False
    writer.close()
    return True


async def _origin(port: int) -> str:
    """The address cloudflared reaches the port at, https when what listens there speaks TLS."""
    if not await _connects(port):
        raise TunnelError(NOT_LISTENING, str(port))
    scheme = "https" if await _connects(port, ssl=unverified()) else "http"
    return f"{scheme}://{LOCALHOST}:{port}"


async def _name_server(name: str) -> str:
    """The name server in charge of the zone a name belongs to."""
    async with httpx2.AsyncClient(timeout=_PROBE_SECONDS) as client:
        answer = await client.get(_DNS_QUERY, params={"name": name.split(".", 1)[1], "type": "NS"}, headers=_DNS_JSON)
    found = answer.raise_for_status().json()
    return (found.get("Answer") or found["Authority"])[0]["data"].split()[0].rstrip(".")


def _named(name: str, server: str) -> bool:
    """Whether a name server knows the name, asked with no resolver in between."""
    query = DNSOutgoing(0, multicast=False)
    query.add_question(DNSQuestion(f"{name}.", _DNS_ADDRESS, _DNS_INTERNET))
    family, kind, protocol, _, address = socket.getaddrinfo(server, _DNS_PORT, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, kind, protocol) as probe:
        probe.settimeout(_PROBE_SECONDS)
        probe.connect(address)
        probe.send(query.packets()[0])
        return DNSIncoming(probe.recv(_DNS_BYTES)).num_answers > 0


async def _published(tunnel: _Tunnel) -> None:
    """Shows the tunnel's address once its name exists for everyone."""
    name = tunnel.address.removeprefix("https://")
    server = ""
    with suppress(TimeoutError):
        async with asyncio.timeout(_NAME_SECONDS):
            while True:
                with suppress(OSError, httpx2.HTTPError, ValueError, LookupError):
                    server = server or await _name_server(name)
                    if await asyncio.to_thread(_named, name, server):
                        break
                await asyncio.sleep(_NAME_STEP)
    tunnel.reachable = True
    tunnel.detail = ""
    tunnel.ready.set()
    _announce()


def _command(executable: Path, origin: str, port: int) -> list[str]:
    return [
        str(executable), "tunnel", "--config", str(_SETTINGS_FILE), "--no-autoupdate", "--output", "json",
        "--url", origin, "--http-host-header", f"{LOCALHOST}:{port}", "--no-tls-verify",
    ]


def _environment() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if not name.startswith(_SETTINGS_PREFIX)}


def _line(raw: bytes) -> dict:
    text = raw.decode("utf-8", "replace").strip()
    with suppress(ValueError):
        entry = json.loads(text)
        if isinstance(entry, dict):
            return entry
    return {"level": "fatal", "message": text}


async def _run(tunnel: _Tunnel, executable: Path, origin: str) -> bool:
    """One cloudflared from its start to its end; answers whether it ever connected."""
    connected = False
    trouble = ""
    publishing: Optional[asyncio.Task] = None
    try:
        paths.CONNECTION_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        _SETTINGS_FILE.write_text(_SETTINGS, encoding="utf-8")
        process = await asyncio.create_subprocess_exec(
            *_command(executable, origin, tunnel.port),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env=_environment(), limit=_LINE_BYTES, creationflags=NO_WINDOW,
        )
    except OSError as exc:
        tunnel.detail = str(exc)
        return False
    process_job.tie(process.pid)
    tunnel.pid = process.pid
    try:
        with suppress(TimeoutError):
            async with asyncio.timeout(_ADDRESS_SECONDS) as unnamed:
                async for raw in process.stderr:
                    entry = _line(raw)
                    message = str(entry.get("message") or "")
                    if message and entry.get("level") in _ERROR_LEVELS:
                        trouble = str(entry.get("error") or message)
                    if not tunnel.address:
                        announced = _ANNOUNCED.match(message)
                        if announced:
                            unnamed.reschedule(None)
                            tunnel.address = announced.group(1)
                            tunnel.settled.set()
                    elif message.startswith(_CONNECTED):
                        connected = True
                        publishing = asyncio.create_task(_published(tunnel))
                    elif message.startswith(_DROPPED):
                        if publishing is not None:
                            publishing.cancel()
                        tunnel.reachable = False
                        tunnel.detail = trouble
                        _announce()
    finally:
        if publishing is not None:
            publishing.cancel()
        if process.returncode is None:
            process.kill()
        await process.wait()
        tunnel.pid = None
        tunnel.address = ""
        tunnel.reachable = False
        tunnel.detail = trouble
    return connected


async def _keep(tunnel: _Tunnel, executable: Path) -> None:
    """Runs cloudflared for as long as the tunnel is open, starting it again whenever it ends."""
    try:
        origin = await _origin(tunnel.port)
        pause = _FIRST_PAUSE
        while True:
            connected = await _run(tunnel, executable, origin)
            if not tunnel.settled.is_set():
                raise TunnelError(LIMITED if _LIMIT_STATUS.search(tunnel.detail) else START_FAILED, tunnel.detail)
            _announce()
            pause = _FIRST_PAUSE if connected else min(pause * 2, _LAST_PAUSE)
            await asyncio.sleep(pause)
    except TunnelError as exc:
        tunnel.failure = exc
    finally:
        _tunnels.pop(tunnel.id, None)
        tunnel.settled.set()
        tunnel.ready.set()
        _announce()


async def open_tunnel(port: int, opened_by: str) -> dict:
    """Opens the port to the internet, or answers the tunnel it already has, once Cloudflare names it."""
    if port in await asyncio.to_thread(own_ports):
        raise TunnelError(OWN_PORT, str(port))
    executable = TOOL.path()
    if executable is None:
        raise TunnelError(TOOL_MISSING, CLOUDFLARED)
    tunnel = next((item for item in _tunnels.values() if item.port == port), None)
    if tunnel is None:
        tunnel = _Tunnel(uuid.uuid4().hex[:12], port, opened_by)
        _tunnels[tunnel.id] = tunnel
        tunnel.task = asyncio.create_task(_keep(tunnel, executable))
        _announce()
    await tunnel.settled.wait()
    if tunnel.failure is not None:
        raise tunnel.failure
    return _entry(tunnel)


async def ready_tunnel(tunnel_id: str) -> Optional[dict]:
    """The tunnel once its address can be visited, or as it is when that takes too long."""
    tunnel = _tunnels.get(tunnel_id)
    if tunnel is None:
        return None
    with suppress(TimeoutError):
        async with asyncio.timeout(_READY_SECONDS):
            await tunnel.ready.wait()
    return _entry(tunnel) if tunnel.id in _tunnels else None


async def close_tunnel(tunnel_id: str) -> bool:
    tunnel = _tunnels.get(tunnel_id)
    if tunnel is None or tunnel.task is None:
        return False
    tunnel.task.cancel()
    await asyncio.wait([tunnel.task])
    return True


async def close_all() -> None:
    await asyncio.gather(*(close_tunnel(tunnel_id) for tunnel_id in list(_tunnels)))
