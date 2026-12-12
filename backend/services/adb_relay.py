"""A door to adb's server for each CLI, which notes the devices that chat's adb works with."""

import asyncio
import dataclasses
from contextlib import suppress
from typing import Any, Callable, Optional

from services import adb
from services.devices import hub
from services.work_claims import DEVICE, claims, in_use

SOCKET_ENV = "ADB_SERVER_SOCKET"
DIRECT = f"tcp:{adb.HOST}:{adb.PORT}"

_TPORT = "host:tport:"
_TRANSPORT = "host:transport:"
_TRANSPORT_ID = "host:transport-id:"
_HOST_SERIAL = "host-serial:"
_HOST_TRANSPORT_ID = "host-transport-id:"
_OKAY = b"OKAY"
_FAIL = b"FAIL"
_LENGTH_DIGITS = 4
_ID_BYTES = 8
_CHUNK = 64 * 1024
_CHECK = "Look at its screen"


def _named(request: str) -> Optional[str]:
    if request.startswith(_TRANSPORT):
        return request.removeprefix(_TRANSPORT)
    if request.startswith(_TRANSPORT_ID):
        return hub.serial_of_transport(request.removeprefix(_TRANSPORT_ID))
    if request.startswith(_HOST_TRANSPORT_ID):
        return hub.serial_of_transport(request.removeprefix(_HOST_TRANSPORT_ID).partition(":")[0])
    if request.startswith(_HOST_SERIAL):
        return hub.serial_leading(request.removeprefix(_HOST_SERIAL))
    return None


def _failure(message: str) -> bytes:
    encoded = message.encode("utf-8")
    return _FAIL + f"{len(encoded):0{_LENGTH_DIGITS}x}".encode("ascii") + encoded


async def _pipe(source: asyncio.StreamReader, sink: asyncio.StreamWriter) -> None:
    while data := await source.read(_CHUNK):
        sink.write(data)
        await sink.drain()
    with suppress(OSError, RuntimeError):
        if sink.can_write_eof():
            sink.write_eof()


class Relay:
    def __init__(self, session_of: Callable[[], Optional[str]]):
        self._session_of = session_of
        self._server: Optional[asyncio.Server] = None
        self._clients: set[asyncio.StreamWriter] = set()
        self.port = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, adb.HOST, 0)
        self.port = self._server.sockets[0].getsockname()[1]

    def env(self, env: dict[str, str]) -> dict[str, str]:
        return {**env, SOCKET_ENV: f"tcp:{adb.HOST}:{self.port}"}

    def apply(self, options: Any) -> Any:
        return dataclasses.replace(options, env=self.env(options.env or {}))

    async def close(self) -> None:
        if self._server is None:
            return
        self._server.close()
        for client in list(self._clients):
            client.close()
        await self._server.wait_closed()

    def _refusal(self, serial: Optional[str]) -> Optional[str]:
        users = claims.take(DEVICE, serial, self._session_of()) if serial else []
        return in_use(users, "device", _CHECK) if users else None

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.add(writer)
        upstream: Optional[adb.Connection] = None
        try:
            head = await reader.readexactly(_LENGTH_DIGITS)
            body = await reader.readexactly(int(head, 16))
            request = body.decode("utf-8", "replace")
            refusal = self._refusal(_named(request))
            if refusal:
                writer.write(_failure(refusal))
                await writer.drain()
                return
            upstream = await adb.server()
            upstream.writer.write(head + body)
            await upstream.writer.drain()
            if request.startswith(_TPORT):
                status = await upstream.reader.readexactly(len(_OKAY))
                if status == _OKAY:
                    ident = await upstream.reader.readexactly(_ID_BYTES)
                    refusal = self._refusal(hub.serial_of_transport(str(int.from_bytes(ident, "little"))))
                    if refusal:
                        writer.write(_failure(refusal))
                        await writer.drain()
                        return
                    status += ident
                writer.write(status)
                await writer.drain()
            await asyncio.gather(_pipe(reader, upstream.writer), _pipe(upstream.reader, writer), return_exceptions=True)
        except (OSError, ValueError, asyncio.IncompleteReadError, adb.AdbError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
            if upstream is not None:
                upstream.close()


async def open_for(env: Optional[dict[str, str]], session_of: Callable[[], Optional[str]]) -> Optional[Relay]:
    """A relay for a CLI whose environment sends adb to the server, else nothing."""
    if not env or SOCKET_ENV not in env:
        return None
    relay = Relay(session_of)
    try:
        await relay.start()
    except OSError:
        return None
    return relay
