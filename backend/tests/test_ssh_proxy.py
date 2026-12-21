import asyncio
import socket

import pytest

from core.ports import LOOPBACK
from services import ssh

SOCKS_VERSION = 5
NO_AUTH = 0
SUCCEEDED = 0
HOST_UNREACHABLE = 4
DOMAIN = 3


async def _socks_server(asked: list, reachable: dict[str, int]) -> asyncio.Server:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        methods = (await reader.readexactly(2))[1]
        await reader.readexactly(methods)
        writer.write(bytes([SOCKS_VERSION, NO_AUTH]))
        _, _, _, kind = await reader.readexactly(4)
        name = (await reader.readexactly((await reader.readexactly(1))[0])).decode() if kind == DOMAIN else ""
        port = int.from_bytes(await reader.readexactly(2), "big")
        asked.append((kind, name, port))
        if name not in reachable:
            writer.write(bytes([SOCKS_VERSION, HOST_UNREACHABLE, 0, 1, 0, 0, 0, 0, 0, 0]))
            await writer.drain()
            writer.close()
            return
        target_reader, target_writer = await asyncio.open_connection(LOOPBACK, reachable[name])
        writer.write(bytes([SOCKS_VERSION, SUCCEEDED, 0, 1, 127, 0, 0, 1]) + port.to_bytes(2, "big"))
        await writer.drain()
        writer.write(await target_reader.read(64))
        await writer.drain()
        target_writer.close()
        writer.close()

    return await asyncio.start_server(handle, LOOPBACK, 0)


async def _greeter() -> asyncio.Server:
    async def greet(_reader, writer):
        writer.write(b"SSH-2.0-OpenSSH_9.6\r\n")
        await writer.drain()
        writer.close()

    return await asyncio.start_server(greet, LOOPBACK, 0)


def _port(server: asyncio.Server) -> int:
    return server.sockets[0].getsockname()[1]


async def test_the_vpn_proxy_reaches_the_host_by_its_name():
    asked: list = []
    greeter = await _greeter()
    proxy = await _socks_server(asked, {"bastion.internal": _port(greeter)})
    async with greeter, proxy:
        connected = await ssh._socket({"host": "bastion.internal", "port": 22}, _port(proxy))
        reader, writer = await asyncio.open_connection(sock=connected)
        assert await reader.readline() == b"SSH-2.0-OpenSSH_9.6\r\n"
        writer.close()
    assert asked == [(DOMAIN, "bastion.internal", 22)]


async def test_a_host_the_vpn_cannot_reach_is_a_proxy_failure():
    proxy = await _socks_server([], {})
    async with proxy:
        with pytest.raises(ssh.SshError) as caught:
            await ssh._socket({"host": "nowhere.internal", "port": 22}, _port(proxy))
    assert caught.value.reason == ssh.PROXY_FAILED


async def test_a_proxy_that_is_not_running_is_a_proxy_failure():
    with socket.socket() as probe:
        probe.bind((LOOPBACK, 0))
        closed_port = probe.getsockname()[1]
    with pytest.raises(ssh.SshError) as caught:
        await ssh._socket({"host": "bastion.internal", "port": 22}, closed_port)
    assert caught.value.reason == ssh.PROXY_FAILED


async def test_without_a_vpn_there_is_no_socket():
    assert await ssh._socket({"host": "bastion.internal", "port": 22}, None) is None
