"""A file on the web, read by the server for a page whose origin may not read it itself."""

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import AsyncIterator, Optional
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import httpx2

_SCHEMES = {"http": 80, "https": 443}
_TIMEOUT = httpx2.Timeout(30.0)
_REDIRECTS = 5
_KEPT = ("content-type", "content-length", "content-range", "accept-ranges", "etag", "last-modified")


class NotPublic(Exception):
    pass


@dataclass
class RemoteFile:
    status: int
    headers: dict[str, str]
    body: AsyncIterator[bytes]


def readable(url: str) -> bool:
    return urlsplit(url).scheme in _SCHEMES


async def _public_address(parts: SplitResult) -> str:
    port = parts.port or _SCHEMES[parts.scheme]
    try:
        found = await asyncio.to_thread(socket.getaddrinfo, parts.hostname, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise httpx2.ConnectError(str(exc)) from exc
    addresses = {info[4][0] for info in found}
    if not addresses or not all(ipaddress.ip_address(address.split("%")[0]).is_global for address in addresses):
        raise NotPublic(parts.hostname)
    return min(addresses)


async def _pinned(client: httpx2.AsyncClient, url: str, headers: dict[str, str]) -> httpx2.Response:
    parts = urlsplit(url)
    if parts.scheme not in _SCHEMES or not parts.hostname:
        raise NotPublic(url)
    address = await _public_address(parts)
    host = f"[{address}]" if ":" in address else address
    target = urlunsplit(parts._replace(netloc=f"{host}:{parts.port}" if parts.port else host))
    named = f"{parts.hostname}:{parts.port}" if parts.port else parts.hostname
    request = client.build_request("GET", target, headers={**headers, "Host": named}, extensions={"sni_hostname": parts.hostname})
    return await client.send(request, stream=True)


async def open_remote(url: str, byte_range: Optional[str]) -> Optional[RemoteFile]:
    """The file at a public address, following redirects only to public addresses; NotPublic otherwise."""
    client = httpx2.AsyncClient(timeout=_TIMEOUT, follow_redirects=False)
    headers = {"Accept-Encoding": "identity", **({"Range": byte_range} if byte_range else {})}
    try:
        for _ in range(_REDIRECTS + 1):
            response = await _pinned(client, url, headers)
            if not response.is_redirect:
                break
            await response.aclose()
            url = urljoin(url, response.headers["location"])
        else:
            await client.aclose()
            return None
    except httpx2.HTTPError:
        await client.aclose()
        return None
    except NotPublic:
        await client.aclose()
        raise

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return RemoteFile(response.status_code, {name: response.headers[name] for name in _KEPT if name in response.headers}, body())
