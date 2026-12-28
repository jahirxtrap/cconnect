import asyncio
import plistlib
import struct
import sys
from collections.abc import AsyncIterator
from pathlib import Path

from core.release import VERSION

PLIST_VERSION = 1
PLIST_MESSAGE = 8
LIBUSBMUX_VERSION = 3
PROGRAM = "cconnect"
CONNECTED = 0

_WINDOWS_ADDRESS = ("127.0.0.1", 27015)
_UNIX_ADDRESS = "/var/run/usbmuxd"
_HEADER = struct.Struct("<IIII")
_PORT = struct.Struct(">H")
_NATIVE_PORT = struct.Struct("=H")
_BROKEN = (asyncio.IncompleteReadError, OSError, plistlib.InvalidFileException)


class UsbmuxError(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def present() -> bool:
    return sys.platform == "win32" or Path(_UNIX_ADDRESS).exists()


async def _open() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    try:
        if sys.platform == "win32":
            return await asyncio.open_connection(*_WINDOWS_ADDRESS)
        return await asyncio.open_unix_connection(_UNIX_ADDRESS)
    except OSError as exc:
        raise UsbmuxError(f"usbmuxd: {exc}") from exc


def _network_order(port: int) -> int:
    return _NATIVE_PORT.unpack(_PORT.pack(port))[0]


def _request(message: dict) -> bytes:
    body = plistlib.dumps({**message, "ProgName": PROGRAM, "ClientVersionString": f"{PROGRAM} {VERSION}", "kLibUSBMuxVersion": LIBUSBMUX_VERSION})
    return _HEADER.pack(_HEADER.size + len(body), PLIST_VERSION, PLIST_MESSAGE, 1) + body


async def _answer(reader: asyncio.StreamReader) -> dict:
    length, _version, _message, _tag = _HEADER.unpack(await reader.readexactly(_HEADER.size))
    return plistlib.loads(await reader.readexactly(length - _HEADER.size))


async def connect(device_id: int, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await _open()
    writer.write(_request({"MessageType": "Connect", "DeviceID": device_id, "PortNumber": _network_order(port)}))
    try:
        await writer.drain()
        answer = await _answer(reader)
    except _BROKEN as exc:
        writer.close()
        raise UsbmuxError(f"usbmuxd: {exc}") from exc
    if answer.get("Number") != CONNECTED:
        writer.close()
        raise UsbmuxError(f"port {port} refused ({answer.get('Number')})")
    return reader, writer


async def listen() -> AsyncIterator[dict]:
    reader, writer = await _open()
    writer.write(_request({"MessageType": "Listen"}))
    try:
        await writer.drain()
        answer = await _answer(reader)
        if answer.get("Number") != CONNECTED:
            raise UsbmuxError(f"listening refused ({answer.get('Number')})")
        while True:
            yield await _answer(reader)
    except _BROKEN as exc:
        raise UsbmuxError(f"usbmuxd: {exc}") from exc
    finally:
        writer.close()
