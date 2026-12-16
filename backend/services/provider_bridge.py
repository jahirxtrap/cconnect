"""The local door where the CLI finds an OpenAI-format provider speaking Anthropic's Messages API."""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import re
import secrets
from typing import Any, AsyncIterator, Optional

import anyio
import httpx
import orjson
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response, StreamingResponse
from starlette.types import Receive, Scope, Send

from core.config import PORT
from services import accounts, cli_info, openai_replies, openai_requests, providers

PATH = "/api/provider"

_MESSAGES = "/v1/messages"
_TIMEOUT = httpx.Timeout(15.0, read=600.0, write=120.0, pool=None)
_LIMITS = httpx.Limits(max_connections=None, max_keepalive_connections=20, keepalive_expiry=120.0)
_PING_SECONDS = 10.0
_FORWARDED = (b"x-forwarded-for", b"x-forwarded-host", b"forwarded")
_BYTES_PER_TOKEN = 4

_KINDS = {
    400: "invalid_request_error",
    401: "authentication_error",
    402: "billing_error",
    403: "permission_error",
    404: "not_found_error",
    413: "request_too_large",
    429: "rate_limit_error",
    529: "overloaded_error",
}
_STATUS = {422: 400, 502: 529, 503: 529}
_CODES = (
    (re.compile(r"insufficient_(quota|balance|credits?|funds)|billing|payment_required", re.IGNORECASE), 402),
    (re.compile(r"rate_limit|too_many_requests", re.IGNORECASE), 429),
    (re.compile(r"overloaded|unavailable", re.IGNORECASE), 529),
    (re.compile(r"invalid_api_key|authentication|unauthorized", re.IGNORECASE), 401),
)
_PASSING = {408, 409, 429, 500, 504, 529}
_UNSPOKEN = {400, 404, 405, 415, 422, 501}
_FULL = re.compile(r"context[ _](length|window|size|limit)|maximum context|prompt is too long|input is too long|too many (input )?tokens", re.IGNORECASE)
_SPLIT = re.compile(r"(\d[\d,]*)\s*(?:tokens\s*)?(?:in|from|of)\s+(?:the\s+)?(?:messages|prompt|input)\b.*?(\d[\d,]*)\s*(?:tokens\s*)?(?:in|for|from|of)\s+(?:the\s+)?(?:completion|output)", re.IGNORECASE | re.DOTALL)
_NUMBER = re.compile(r"\d[\d,]{3,}")

_doors: dict[str, str] = {}
_client: Optional[asyncio.Future[httpx.AsyncClient]] = None


class Failure(Exception):
    """An error as the CLI understands it."""

    def __init__(self, status: int, message: str, retry_after: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.retry_after = retry_after

    @property
    def body(self) -> dict[str, Any]:
        return {"type": "error", "error": {"type": _KINDS.get(self.status, "api_error"), "message": self.message}}

    @property
    def response(self) -> Response:
        headers = {"x-should-retry": "true" if self.status in _PASSING else "false"}
        if self.retry_after:
            headers["retry-after"] = self.retry_after
        return Response(orjson.dumps(self.body), self.status, headers, "application/json")


def door(account: str) -> str:
    """The address the account's CLIs use in place of the provider's."""
    token = _doors.get(account)
    if token is None:
        token = _doors[account] = secrets.token_urlsafe(24)
    return f"http://127.0.0.1:{PORT}{PATH}/{token}"


def _account_at(token: str) -> Optional[str]:
    return next((account for account, known in _doors.items() if token and hmac.compare_digest(known, token)), None)


def _is_local(scope: Scope) -> bool:
    """Whether the request comes from this machine itself, not through a proxy on it."""
    host = (scope.get("client") or ("", 0))[0]
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
    return local and not any(name in _FORWARDED for name, _value in scope.get("headers") or [])


def _http() -> asyncio.Future[httpx.AsyncClient]:
    """The one client of every provider, made off the event loop."""
    global _client
    if _client is None:
        _client = asyncio.ensure_future(asyncio.to_thread(httpx.AsyncClient, timeout=_TIMEOUT, limits=_LIMITS))
    return _client


async def close() -> None:
    global _client
    client, _client = _client, None
    if client is not None:
        await (await client).aclose()


def _numbers(text: str) -> list[int]:
    return [int(found.replace(",", "")) for found in _NUMBER.findall(text)]


def _too_long(message: str, output: int) -> str:
    """The CLI's own words for a full context: it compacts on one and asks for less output on the other."""
    parts = _SPLIT.search(message)
    numbers = _numbers(message)
    if parts and numbers:
        given, wanted = (int(part.replace(",", "")) for part in parts.groups())
        limit = next((number for number in numbers if given < number < given + wanted), None)
        if limit is not None:
            return f"input length and `max_tokens` exceed context limit: {given} + {wanted} > {limit}, decrease input length or `max_tokens` and try again"
    if len(numbers) >= 2 and max(numbers) > min(numbers):
        return f"prompt is too long: {max(numbers)} tokens > {min(number for number in numbers if number != output)} maximum"
    return f"prompt is too long: {message}"


def _is_full(failure: Failure) -> bool:
    return failure.message.startswith(("prompt is too long", "input length"))


def _read_error(raw: Any) -> tuple[str, str, str]:
    """The message, the code and the parameter of an error in any of its shapes."""
    error = raw.get("error", raw) if isinstance(raw, dict) else raw
    if not isinstance(error, dict):
        return str(error or ""), "", ""
    message = error.get("message") or error.get("detail") or error.get("msg") or orjson.dumps(error).decode()
    code = " ".join(str(error[key]) for key in ("code", "type") if error.get(key))
    return message if isinstance(message, str) else orjson.dumps(message).decode(), code, str(error.get("param") or "")


def _failure(status: int, raw: Any, output: int, secret: str, retry_after: Optional[str] = None) -> Failure:
    message, code, _param = _read_error(raw)
    if secret:
        message = message.replace(secret, "***")
    if status < 500 and status != 429 and (_FULL.search(code) or _FULL.search(message)):
        return Failure(400, _too_long(message, output))
    by_code = next((known for pattern, known in _CODES if pattern.search(code)), None)
    known = _STATUS.get(status, max(status, 400))
    return Failure(known if status == 429 and by_code != 402 else by_code or known, message or f"The provider answered {status}.", retry_after)


def _secret(auth: dict[str, Any]) -> str:
    return auth.get("token") or auth.get("password") or auth.get("header_value") or ""


async def _gone(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def _unless_gone(request: Request, work: Any) -> Any:
    """The result of the work, dropped at once when the CLI hangs up."""
    task, gone = asyncio.ensure_future(work), asyncio.ensure_future(_gone(request))
    try:
        await asyncio.wait({task, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not task.done():
            raise ClientDisconnect
        return task.result()
    finally:
        for pending in (task, gone):
            pending.cancel()
        await asyncio.gather(task, gone, return_exceptions=True)


async def _events(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    """The JSON events of a stream, or the one answer of a provider that does not stream."""
    if "json" in response.headers.get("content-type", ""):
        yield orjson.loads(await response.aread())
        return
    data: list[str] = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            data.append(line[5:].strip())
            if data[-1].endswith("}") or data[-1] == "[DONE]":
                text, data = "\n".join(data), []
                if text == "[DONE]":
                    return
                try:
                    event = orjson.loads(text)
                except ValueError:
                    data = [text]
                    continue
                if isinstance(event, dict):
                    yield event
        elif not line:
            data = []


class _Exchange:
    """One request of the CLI and the provider's reply to it."""

    def __init__(self, account: str, provider: dict[str, Any], body: dict[str, Any]):
        self.account = account
        self.provider = provider
        self.body = body
        self.known = accounts.refused_by(provider, body["model"])
        self.output = body.get("max_tokens") or 0
        self.secret = _secret(provider.get("auth") or {})
        self.origin: Optional[openai_requests.Origin] = None
        self.sent: Optional[openai_requests.Request] = None
        self.size = 0

    def _build(self, refused: frozenset[str]) -> bytes:
        limits = cli_info.provider_limits(self.body["model"], self.account) or {}
        self.origin = openai_requests.origin_of(self.provider, self.body["model"], refused)
        self.sent = openai_requests.build(self.body, self.origin, limits, refused)
        content = orjson.dumps(self.sent.payload)
        self.size = len(content)
        return content

    async def open(self) -> httpx.Response:
        """The provider's reply, asked again without what it refuses and then in the other OpenAI format."""
        refused, first = self.known, None
        headers = {
            "content-type": "application/json",
            "accept": "text/event-stream",
            "accept-encoding": "identity",
            **accounts.auth_headers(self.provider.get("auth") or {}),
        }
        while True:
            try:
                content = await asyncio.to_thread(self._build, refused)
            except openai_requests.Unsupported as exc:
                raise first or Failure(400, str(exc)) from exc
            client = await asyncio.shield(_http())
            url = providers.endpoint(self.provider["base_url"], providers.PATHS[self.origin.api_format])
            try:
                response = await client.send(client.build_request("POST", url, content=content, headers=headers), stream=True)
            except httpx.HTTPError as exc:
                raise Failure(529, f"The provider could not be reached: {type(exc).__name__}") from exc
            if response.is_success:
                if refused != self.known:
                    await asyncio.to_thread(accounts.note_refused, self.account, self.body["model"], refused)
                return response
            failure, found = await self._refusal(response)
            if found - refused:
                refused |= found
                continue
            if response.status_code not in _UNSPOKEN or _is_full(failure):
                raise failure
            if refused & set(providers.OPENAI):
                raise first or failure
            first, refused = failure, refused | {self.origin.api_format}

    async def _refusal(self, response: httpx.Response) -> tuple[Failure, set[str]]:
        """The error of a failed reply, and the optional things of the request it complains about."""
        try:
            text = (await response.aread()).decode("utf-8", "replace")
        except httpx.HTTPError:
            text = ""
        finally:
            await response.aclose()
        try:
            raw = orjson.loads(text)
        except ValueError:
            raw = "" if "<html" in text.lower() else text
        failure = _failure(response.status_code, raw, self.output, self.secret, response.headers.get("retry-after"))
        message, _code, param = _read_error(raw)
        asked = response.status_code in (400, 415, 422) and not _is_full(failure) and self.sent
        return failure, openai_requests.refusals(self.sent.payload, param, message) if asked else set()

    async def stream(self, response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
        """The reply as Anthropic's events, with a ping while the provider is silent."""
        assert self.sent is not None
        writer = openai_replies.Writer(self.origin, self.sent.names, self.sent.call_ids)
        reply = openai_replies.reader(writer, self.size // _BYTES_PER_TOKEN)
        writer.start()
        source = _events(response)
        upcoming: Optional[asyncio.Future] = None
        try:
            for event in writer.drain():
                yield event
            while True:
                upcoming = upcoming or asyncio.ensure_future(anext(source, None))
                done, _pending = await asyncio.wait({upcoming}, timeout=_PING_SECONDS)
                if not done:
                    yield {"type": "ping"}
                    continue
                event, upcoming = upcoming.result(), None
                if event is None:
                    break
                reply.feed(event)
                for written in writer.drain():
                    yield written
            reply.close()
            for written in writer.drain():
                yield written
        except openai_replies.ProviderFailure as exc:
            status = exc.error.get("code") if isinstance(exc.error, dict) else None
            yield _failure(status if isinstance(status, int) and status >= 400 else 500, exc.error, self.output, self.secret).body
        except (httpx.HTTPError, ValueError) as exc:
            yield Failure(529, f"The provider's reply was cut short: {type(exc).__name__}").body
        finally:
            with anyio.CancelScope(shield=True):
                if upcoming is not None:
                    upcoming.cancel()
                    await asyncio.gather(upcoming, return_exceptions=True)
                await response.aclose()


async def _encoded(events: AsyncIterator[dict[str, Any]]) -> AsyncIterator[bytes]:
    async for event in events:
        yield b"event: " + event["type"].encode() + b"\ndata: " + orjson.dumps(event) + b"\n\n"


async def _whole(events: AsyncIterator[dict[str, Any]]) -> Response:
    written = [event async for event in events]
    failed = next((event for event in written if event["type"] == "error"), None)
    if failed:
        return Response(orjson.dumps(failed), next((code for code, kind in _KINDS.items() if kind == failed["error"]["type"]), 500), media_type="application/json")
    return Response(orjson.dumps(openai_replies.message_of(written)), media_type="application/json")


async def _answer(request: Request, account: str) -> Response:
    provider = accounts.provider_for(account)
    if request.method != "POST" or not request.url.path.endswith(_MESSAGES) or providers.format_of(provider) == providers.ANTHROPIC:
        return Failure(404, "Not found").response
    try:
        body = orjson.loads(await request.body())
        exchange = _Exchange(account, provider, body)
    except (ValueError, KeyError, TypeError):
        return Failure(400, "The request is not a Messages request").response
    try:
        response = await _unless_gone(request, exchange.open())
    except Failure as exc:
        return exc.response
    events = exchange.stream(response)
    if body.get("stream"):
        return StreamingResponse(_encoded(events), media_type="text/event-stream")
    return await _unless_gone(request, _whole(events))


async def asgi(scope: Scope, receive: Receive, send: Send) -> None:
    path, root = scope.get("path") or "", scope.get("root_path") or ""
    token = (path[len(root):] if root and path.startswith(root) else path).strip("/").split("/", 1)[0]
    account = _account_at(token) if scope.get("type") == "http" and _is_local(scope) else None
    if account is None:
        await Failure(404, "Not found").response(scope, receive, send)
        return
    try:
        response = await _answer(Request(scope, receive), account)
    except ClientDisconnect:
        return
    await response(scope, receive, send)
