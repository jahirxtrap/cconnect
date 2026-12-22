"""The ports of what a chat, an agent or a terminal started: listing, reaching and stopping them."""

import asyncio
import ipaddress
import os
import sys
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from typing import Optional

import psutil

from core import process_tree
from core.ports import LOOPBACK
from services import processes, public_tunnels
from services.public_tunnels import NOT_LISTENING, TunnelError

_STOP_SECONDS = 5
_INIT = 1
_LOOPBACKS = (LOOPBACK, "::1")
_GIVEN_BY_THE_SYSTEM = range(32768, 61000) if sys.platform in ("linux", "android") else range(49152, 65536)

_reached: dict[int, str] = {}


@dataclass
class _Listener:
    process: psutil.Process
    network: bool = False


def _user(process: psutil.Process) -> str:
    with suppress(psutil.Error, OSError):
        return process.username()
    return ""


def _sockets() -> Iterator[tuple[int, psutil.Process, str]]:
    """Every listening socket as its port, its process and the address it takes connections on."""
    try:
        for item in psutil.net_connections("tcp"):
            if item.status == psutil.CONN_LISTEN and item.pid:
                with suppress(psutil.Error):
                    yield item.laddr.port, psutil.Process(item.pid), item.laddr.ip
    except (psutil.Error, OSError):
        for process in psutil.process_iter():
            with suppress(psutil.Error, OSError):
                for item in process.net_connections("tcp"):
                    if item.status == psutil.CONN_LISTEN:
                        yield item.laddr.port, process, item.laddr.ip


def _listeners() -> dict[int, _Listener]:
    """Who listens on each port a program chose, without what runs for CConnect or another user."""
    own, user = public_tunnels.own_ports(), _user(psutil.Process(os.getpid()))
    found: dict[int, _Listener] = {}
    for port, process, address in _sockets():
        if port in _GIVEN_BY_THE_SYSTEM or port in own or process.pid == _INIT or _user(process) != user:
            continue
        listener = found.setdefault(port, _Listener(process))
        listener.network = listener.network or not ipaddress.ip_address(address.split("%")[0]).is_loopback
    return found


def _described(owners: dict) -> list[dict]:
    rows = []
    for port, listener in sorted(_listeners().items()):
        launcher = processes.launcher(listener.process, owners)
        if launcher is None:
            continue
        name, _ = processes.label(listener.process)
        rows.append({"port": port, "name": name, "network": listener.network, "chat": launcher.get("session_id")})
    return rows


async def listed() -> list[dict]:
    return await asyncio.to_thread(_described, await processes.owners())


async def reach(port: int) -> Optional[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
    """A connection to a port of this machine, first over the loopback address that answered last."""
    last = _reached.get(port)
    for address in sorted(_LOOPBACKS, key=lambda item: item != last):
        with suppress(OSError):
            opened = await asyncio.open_connection(address, port)
            _reached[port] = address
            return opened
    return None


async def stop(port: int) -> None:
    """Ends the program listening on a port, with everything it started."""
    listener = (await asyncio.to_thread(_listeners)).get(port)
    if listener is None:
        raise TunnelError(NOT_LISTENING, str(port))
    await asyncio.to_thread(process_tree.terminate, listener.process.pid, _STOP_SECONDS)
