import gzip
import json

import pytest

from middleware.compression import CompressionMiddleware, accepted, zstd

BODY = json.dumps({"data": [{"role": "assistant", "text": "a reply that repeats itself " * 20}] * 40}).encode()


def _app(body: bytes, kind: str = "application/json", status: int = 200, parts: int = 1):
    size = -(-len(body) // parts)
    chunks = [body[index:index + size] for index in range(0, len(body), size)]

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", kind.encode()), (b"content-length", str(len(body)).encode())]})
        for index, chunk in enumerate(chunks):
            await send({"type": "http.response.body", "body": chunk, "more_body": index < len(chunks) - 1})

    return app


async def _served(app, accept: str = "") -> tuple[dict, bytes]:
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "GET", "path": "/", "headers": [(b"accept-encoding", accept.encode())] if accept else []}
    await CompressionMiddleware(app)(scope, receive, send)
    headers = {name.decode().lower(): value.decode() for name, value in sent[0]["headers"]}
    return headers, b"".join(message.get("body", b"") for message in sent[1:])


async def test_zstd_when_the_client_takes_it():
    headers, body = await _served(_app(BODY), "gzip, deflate, br, zstd")
    assert headers["content-encoding"] == "zstd"
    assert "accept-encoding" in headers["vary"].lower()
    assert int(headers["content-length"]) == len(body) < len(BODY)
    assert zstd.decompress(body) == BODY


async def test_gzip_for_a_client_without_zstd():
    headers, body = await _served(_app(BODY), "gzip, deflate, br")
    assert headers["content-encoding"] == "gzip"
    assert gzip.decompress(body) == BODY


async def test_a_refused_zstd_falls_to_gzip():
    headers, _ = await _served(_app(BODY), "zstd;q=0, gzip")
    assert headers["content-encoding"] == "gzip"


@pytest.mark.parametrize("accept", ["", "identity", "br"])
async def test_nothing_to_agree_on_goes_plain(accept):
    headers, body = await _served(_app(BODY), accept)
    assert "content-encoding" not in headers
    assert body == BODY


async def test_a_streamed_response_decompresses_whole():
    headers, body = await _served(_app(BODY, parts=4), "zstd")
    assert headers["content-encoding"] == "zstd"
    assert "content-length" not in headers
    assert zstd.decompress(body) == BODY


@pytest.mark.parametrize(("body", "kind", "status"), [(b"{}", "application/json", 200), (BODY, "image/png", 200), (BODY, "video/mp4", 200), (BODY, "application/octet-stream", 206)])
async def test_small_media_and_ranges_go_as_they_are(body, kind, status):
    headers, sent = await _served(_app(body, kind, status), "zstd, gzip")
    assert "content-encoding" not in headers
    assert sent == body


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("gzip, deflate, br, zstd", {"gzip", "deflate", "br", "zstd"}),
        ("ZSTD;q=0.5, gzip;q=1.0", {"zstd", "gzip"}),
        ("zstd;q=0, gzip", {"gzip"}),
        ("", set()),
    ],
)
def test_accept_encoding_is_read_with_its_weights(header, expected):
    assert accepted(header) == expected
