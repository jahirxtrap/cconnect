"""Responses compressed with zstd, or with gzip for a client that does not take zstd."""

import sys

import anyio.to_thread
from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipResponder, IdentityResponder
from starlette.types import ASGIApp, Receive, Scope, Send

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd

ZSTD = "zstd"
GZIP = "gzip"
MINIMUM_SIZE = 512
ZSTD_LEVEL = 3
GZIP_LEVEL = 6
THREAD_MINIMUM_SIZE = 128 * 1024


def _refused(parameters: list[str]) -> bool:
    weight = next((parameter[2:] for parameter in parameters if parameter.lower().startswith("q=")), "1")
    try:
        return float(weight) == 0
    except ValueError:
        return False


def accepted(header: str) -> set[str]:
    """The encodings an Accept-Encoding header takes, leaving out those weighted q=0."""
    taken = set()
    for item in header.split(","):
        name, *parameters = (part.strip() for part in item.split(";"))
        if name and not _refused(parameters):
            taken.add(name.lower())
    return taken


class ZstdResponder(IdentityResponder):
    content_encoding = ZSTD

    def __init__(self, app: ASGIApp, minimum_size: int) -> None:
        super().__init__(app, minimum_size)
        self._compressor: zstd.ZstdCompressor | None = None

    @property
    def compressor(self) -> zstd.ZstdCompressor:
        if self._compressor is None:
            self._compressor = zstd.ZstdCompressor(level=ZSTD_LEVEL)
        return self._compressor

    async def apply_compression(self, body: bytes, *, more_body: bool) -> bytes:
        if len(body) >= THREAD_MINIMUM_SIZE:
            return await anyio.to_thread.run_sync(self._compress_body, body, more_body)
        return self._compress_body(body, more_body)

    def _compress_body(self, body: bytes, more_body: bool) -> bytes:
        return self.compressor.compress(body, zstd.ZstdCompressor.FLUSH_BLOCK if more_body else zstd.ZstdCompressor.FLUSH_FRAME)


class CompressionMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        encodings = accepted(Headers(scope=scope).get("accept-encoding", ""))
        if ZSTD in encodings:
            responder: ASGIApp = ZstdResponder(self.app, MINIMUM_SIZE)
        elif GZIP in encodings:
            responder = GZipResponder(self.app, MINIMUM_SIZE, compresslevel=GZIP_LEVEL, thread_minimum_size=THREAD_MINIMUM_SIZE)
        else:
            responder = IdentityResponder(self.app, MINIMUM_SIZE)
        await responder(scope, receive, send)


def register_compression_middleware(app: FastAPI) -> None:
    app.add_middleware(CompressionMiddleware)
