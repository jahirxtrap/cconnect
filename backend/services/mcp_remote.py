"""Remote MCP servers: how each is reached and the one sign-in every account shares."""

import asyncio
import math
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import anyio
import httpx2
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
from mcp.client.oauth import AuthorizationRequiredError, OAuthUnavailableError
from mcp.client.sse import sse_client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthClientMetadata, OAuthToken

from core.config import PORT
from core.db import Session
from core.models import McpSignIn
from services import claude_assets

CALLBACK_ROUTE = "/mcp/sign-in/callback"
CALLBACK_PATH = f"/api{CALLBACK_ROUTE}"
_SSE_TIMEOUT = 10.0
_SIGN_IN_TIMEOUT = 600.0
_EXCHANGE_TIMEOUT = 120.0
_EXPIRES_AT = "expires_at"
_CLIENT_NAME = "CConnect"
_SIGN_IN_AGAIN = "CConnect holds no valid sign-in for {}: sign in again from its list of MCP servers"
_RENEW_LATER = "{} could not renew its sign-in now (HTTP {}): CConnect keeps it, try again later"
_OUT_OF_REACH = "The sign-in CConnect holds for {} does not allow this"
_BUSY_STATUSES = frozenset({408, 429})
_BUSY_ERRORS = frozenset({"server_error", "temporarily_unavailable"})
_CLIENT_ERRORS = frozenset({"invalid_client", "unauthorized_client"})


class SignInNeeded(AuthorizationRequiredError):
    pass


@dataclass(eq=False)
class _SignIn:
    name: str
    url: str
    address: asyncio.Future = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    answer: asyncio.Future = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    state: str = ""
    task: asyncio.Task | None = None


_signing: dict[str, _SignIn] = {}
_providers: dict[str, _Provider] = {}


def transport(remote: claude_assets.RemoteMcp, auth: OAuthClientProvider | None = None, headers: dict[str, str] | None = None) -> Any:
    sent = {**remote.headers, **(headers or {})}
    if remote.kind == "sse":
        return sse_client(remote.url, headers=sent, timeout=_SSE_TIMEOUT, auth=auth)
    return streamable_http_client(remote.url, http_client=create_mcp_http_client(headers=sent, auth=auth))


def _redirect_uri() -> str:
    return f"http://localhost:{PORT}{CALLBACK_PATH}"


def _client_metadata() -> OAuthClientMetadata:
    return OAuthClientMetadata(
        redirect_uris=[_redirect_uri()],
        client_name=_CLIENT_NAME,
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",
    )


def _read(url: str) -> tuple[dict | None, dict | None]:
    with Session() as session:
        row = session.get(McpSignIn, url)
        return (row.client, row.tokens) if row is not None else (None, None)


def _write(url: str, **values: Any) -> None:
    with Session() as session:
        row = session.get(McpSignIn, url)
        if row is None:
            row = McpSignIn(url=url)
            session.add(row)
        for name, value in values.items():
            setattr(row, name, value)
        row.updated_at = datetime.now(UTC)
        session.commit()


def _drop(url: str, held: dict | None, client: bool) -> None:
    if held is not None and _read(url)[1] == held:
        _write(url, tokens=None, **({"client": None} if client else {}))


def held_urls() -> set[str]:
    with Session() as session:
        return {url for (url,) in session.query(McpSignIn.url).filter(McpSignIn.tokens.is_not(None))}


class _Stored:
    def __init__(self, url: str):
        self.url = url
        self._held: dict | None = None

    async def get_tokens(self) -> OAuthToken | None:
        _, self._held = await asyncio.to_thread(_read, self.url)
        if not self._held:
            return None
        expires_at = self._held.get(_EXPIRES_AT)
        left = None if expires_at is None else math.floor(expires_at - time.time())
        return OAuthToken.model_validate({**{key: value for key, value in self._held.items() if key != _EXPIRES_AT}, "expires_in": left})

    async def set_tokens(self, tokens: OAuthToken) -> None:
        expires_at = time.time() + tokens.expires_in if tokens.expires_in is not None else None
        self._held = {**tokens.model_dump(mode="json", exclude_none=True, exclude={"expires_in"}), _EXPIRES_AT: expires_at}
        await asyncio.to_thread(_write, self.url, tokens=self._held)

    async def drop(self, client: bool = False) -> None:
        await asyncio.to_thread(_drop, self.url, self._held, client)

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        client, _ = await asyncio.to_thread(_read, self.url)
        return OAuthClientInformationFull.model_validate(client) if client else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        await asyncio.to_thread(_write, self.url, client=client_info.model_dump(mode="json", exclude_none=True))


class _Fresh(_Stored):
    """The store a new sign-in sees: no tokens, and no client registered for another redirect address."""

    async def get_tokens(self) -> OAuthToken | None:
        return None

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        client = await super().get_client_info()
        return client if client is not None and _redirect_uri() in {str(uri) for uri in client.redirect_uris or []} else None


async def _refusal(response: httpx2.Response) -> str | None:
    if not response.is_client_error or response.status_code in _BUSY_STATUSES:
        return None
    await response.aread()
    try:
        answer = response.json()
    except ValueError:
        return None
    code = answer.get("error") if isinstance(answer, dict) else None
    return code if isinstance(code, str) and code not in _BUSY_ERRORS else None


class _Provider(OAuthClientProvider):
    def __init__(self, url: str):
        self._stored = _Stored(url)
        super().__init__(url, _client_metadata(), self._stored, self._lost, self._unanswered)

    async def _initialize(self) -> None:
        await super()._initialize()
        if self.context.current_tokens is not None:
            self.context.update_token_expiry(self.context.current_tokens)

    async def _handle_refresh_response(self, response: httpx2.Response) -> bool:
        if await super()._handle_refresh_response(response):
            return True
        self.reload()
        refusal = await _refusal(response)
        if refusal is None:
            raise OAuthUnavailableError(_RENEW_LATER.format(self._stored.url, response.status_code))
        await self._stored.drop(client=refusal in _CLIENT_ERRORS)
        return False

    def _step_up_declined(self, offered_scope: str | None) -> bool:
        self.reload()
        raise AuthorizationRequiredError(_OUT_OF_REACH.format(self._stored.url))

    async def _lost(self, _address: str) -> None:
        if not self.context.can_refresh_token():
            await self._stored.drop()
        await self._unanswered()

    async def _unanswered(self) -> AuthorizationCodeResult:
        raise SignInNeeded(_SIGN_IN_AGAIN.format(self._stored.url))

    def reload(self) -> None:
        self._initialized = False


def auth_for(url: str) -> _Provider:
    if url not in _providers:
        _providers[url] = _Provider(url)
    return _providers[url]


def _reason(error: BaseException) -> str:
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return str(error) or type(error).__name__


def _outcome(task: asyncio.Task) -> dict:
    if not task.done():
        return {"ok": False, "message": "the server did not answer the sign-in"}
    if task.cancelled():
        return {"ok": False, "message": "the sign-in was cancelled"}
    if task.exception() is not None:
        return {"ok": False, "message": _reason(task.exception())}
    return {"ok": True}


async def _signed(signing: _SignIn, remote: claude_assets.RemoteMcp, provider: OAuthClientProvider) -> bool:
    try:
        with anyio.fail_after(_SIGN_IN_TIMEOUT):
            async with transport(remote, provider) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
        if provider.context.current_tokens is None:
            return False
        auth_for(remote.url).reload()
        return True
    finally:
        if _signing.get(signing.name) is signing:
            del _signing[signing.name]


async def start(name: str, cwd: str | None) -> dict:
    """Begin a sign-in that replaces the held one only if it succeeds; no url when none is needed."""
    remote = claude_assets.remote_mcp(claude_assets.mcp_config(name, cwd) or {})
    if remote is None:
        return {"ok": False, "message": f"Server not found: {name}"}
    await cancel(name)
    signing = _signing[name] = _SignIn(name, remote.url)

    async def redirect(address: str) -> None:
        signing.state = (parse_qs(urlsplit(address).query).get("state") or [""])[0]
        signing.address.set_result(address)

    async def callback() -> AuthorizationCodeResult:
        return await signing.answer

    provider = OAuthClientProvider(remote.url, _client_metadata(), _Fresh(remote.url), redirect, callback)
    signing.task = asyncio.create_task(_signed(signing, remote, provider))
    await asyncio.wait({signing.address, signing.task}, return_when=asyncio.FIRST_COMPLETED)
    if signing.address.done():
        return {"ok": True, "url": signing.address.result()}
    outcome = _outcome(signing.task)
    return {**outcome, "url": None} if outcome["ok"] else outcome


async def wait(name: str) -> bool:
    signing = _signing.get(name)
    if signing is None or signing.task is None:
        return False
    await asyncio.wait({signing.task})
    return _outcome(signing.task)["ok"] and signing.task.result()


def _answer(signing: _SignIn, query: dict[str, list[str]]) -> bool:
    if signing.answer.done():
        return False
    first = {key: values[0] for key, values in query.items() if values}
    if "error" in first:
        signing.answer.set_exception(SignInNeeded(first.get("error_description") or first["error"]))
        return True
    if not first.get("code"):
        return False
    signing.answer.set_result(AuthorizationCodeResult(code=first["code"], state=first.get("state"), iss=first.get("iss")))
    return True


async def _finish(signing: _SignIn) -> dict:
    await asyncio.wait({signing.task}, timeout=_EXCHANGE_TIMEOUT)
    return _outcome(signing.task)


async def submit(name: str, address: str) -> dict:
    signing = _signing.get(name)
    if signing is None or signing.task is None:
        return {"ok": False, "message": "no sign-in in progress"}
    if not _answer(signing, parse_qs(urlsplit(address.strip()).query)):
        return {"ok": False, "message": "the address holds no authorization code"}
    return await _finish(signing)


async def redirected(query: str) -> dict | None:
    """Complete the sign-in a browser on this machine was sent back for, if one waits for it."""
    parsed = parse_qs(query)
    state = (parsed.get("state") or [""])[0]
    signing = next((item for item in _signing.values() if state and item.state and secrets.compare_digest(item.state, state)), None)
    if signing is None or signing.task is None or not _answer(signing, parsed):
        return None
    return await _finish(signing)


async def cancel(name: str) -> None:
    signing = _signing.pop(name, None)
    if signing is None or signing.task is None:
        return
    signing.task.cancel()
    await asyncio.wait({signing.task})


async def sign_out(name: str, cwd: str | None) -> dict:
    remote = claude_assets.remote_mcp(claude_assets.mcp_config(name, cwd) or {})
    if remote is None:
        return {"ok": False, "message": f"Server not found: {name}"}
    await cancel(name)
    await asyncio.to_thread(_write, remote.url, tokens=None)
    auth_for(remote.url).reload()
    return {"ok": True}
