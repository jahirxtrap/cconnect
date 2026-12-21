import asyncio
import base64
import json
import socket

import pytest

from core.ports import LOOPBACK
from services import browser

PNG = b"\x89PNG\r\n\x1a\nicon"
ROUTES = {
    "/icon.png": (200, "image/png", PNG),
    "/moved": (302, "", b""),
    "/plain.png": (200, "text/html", PNG),
    "/huge.png": (200, "image/png", b"x" * (browser._ICON_BYTES + 1)),
    "/json/version": (200, "application/json", json.dumps({"webSocketDebuggerUrl": "ws://127.0.0.1/devtools/browser/1"}).encode()),
}


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    path = (await reader.readuntil(b"\r\n\r\n")).split(b" ")[1].decode()
    status, kind, body = ROUTES.get(path, (404, "text/plain", b""))
    head = f"HTTP/1.1 {status} X\r\nContent-Length: {len(body)}\r\nConnection: close\r\n"
    head += f"Content-Type: {kind}\r\n" if kind else "Location: /icon.png\r\n"
    writer.write(head.encode() + b"\r\n" + body)
    await writer.drain()
    writer.close()


@pytest.fixture
async def origin():
    server = await asyncio.start_server(_serve, LOOPBACK, 0)
    async with server:
        yield f"http://{LOOPBACK}:{server.sockets[0].getsockname()[1]}"


async def _icon(url: str) -> str:
    return await asyncio.to_thread(browser._fetch_icon, url, "CConnect")


async def test_an_icon_comes_back_as_a_data_url(origin):
    assert await _icon(f"{origin}/icon.png") == f"data:image/png;base64,{base64.b64encode(PNG).decode()}"


async def test_a_redirect_is_followed(origin):
    assert (await _icon(f"{origin}/moved")).startswith("data:image/png;base64,")


async def test_the_type_falls_back_to_the_file_name(origin):
    assert (await _icon(f"{origin}/plain.png")).startswith("data:image/png;base64,")


@pytest.mark.parametrize("path", ["/missing.png", "/huge.png"])
async def test_a_missing_or_oversized_icon_is_dropped(origin, path):
    assert await _icon(f"{origin}{path}") == ""


async def test_a_data_url_and_other_schemes():
    assert await _icon("data:image/png;base64,AAAA") == "data:image/png;base64,AAAA"
    assert await _icon("file:///etc/passwd") == ""


async def test_the_debugging_endpoint(origin):
    port = int(origin.rsplit(":", 1)[1])
    assert await browser._endpoint(port) == "ws://127.0.0.1/devtools/browser/1"


async def test_no_browser_no_endpoint():
    with socket.socket() as probe:
        probe.bind((LOOPBACK, 0))
        closed = probe.getsockname()[1]
    assert await browser._endpoint(closed) is None
