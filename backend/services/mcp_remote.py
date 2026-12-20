"""Remote MCP servers: how each is reached and the one sign-in every account shares."""

from __future__ import annotations

import asyncio
import math
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit

import anyio
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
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


class SignInNeeded(Exception):
    pass


@dataclass(eq=False)
class _SignIn:
    name: str
    url: str
    address: asyncio.Future = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    answer: asyncio.Future = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    state: str = ""
    task: Optional[asyncio.Task] = None


_signing: dict[str, _SignIn] = {}
_providers: dict[str, "_Provider"] = {}


def transport(remote: claude_assets.RemoteMcp, auth: Optional[OAuthClientProvider] = None, headers: Optional[dict[str, str]] = None) -> Any:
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


def _read(url: str) -> tuple[Optional[dict], Optional[dict]]:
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
        row.updated_at = datetime.now(timezone.utc)
        session.commit()


def held_urls() -> set[str]:
    with Session() as session:
        return {url for (url,) in session.query(McpSignIn.url).filter(McpSignIn.tokens.is_not(None))}


class _Stored:
    def __init__(self, url: str):
        self.url = url

    async def get_tokens(self) -> Optional[OAuthToken]:
        _, stored = await asyncio.to_thread(_read, self.url)
        if not stored:
            return None
        expires_at = stored.get(_EXPIRES_AT)
        left = None if expires_at is None else math.floor(expires_at - time.time())
        return OAuthToken.model_validate({**{key: value for key, value in stored.items() if key != _EXPIRES_AT}, "expires_in": left})

    async def set_tokens(self, tokens: OAuthToken) -> None:
        expires_at = time.time() + tokens.expires_in if tokens.expires_in is not None else None
        stored = {**tokens.model_dump(mode="json", exclude_none=True, exclude={"expires_in"}), _EXPIRES_AT: expires_at}
        await asyncio.to_thread(_write, self.url, tokens=stored)

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        client, _ = await asyncio.to_thread(_read, self.url)
        return OAuthClientInformationFull.model_validate(client) if client else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        await asyncio.to_thread(_write, self.url, client=client_info.model_dump(mode="json", exclude_none=True))


class _Fresh(_Stored):
    """The store a new sign-in sees: no tokens, and no client registered for another redirect address."""

    async def get_tokens(self) -> Optional[OAuthToken]:
        return None

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        client = await super().get_client_info()
        return client if client is not None and _redirect_uri() in {str(uri) for uri in client.redirect_uris or []} else None


class _Provider(OAuthClientProvider):
    async def _initialize(self) -> None:
        await super()._initialize()
        if self.context.current_tokens is not None:
            self.context.update_token_expiry(self.context.current_tokens)

    def reload(self) -> None:
        self._initialized = False


def auth_for(url: str) -> _Provider:
    provider = _providers.get(url)
    if provider is not None:
        return provider

    async def lost(_address: str) -> None:
        await asyncio.to_thread(_write, url, tokens=None)
        raise SignInNeeded(_SIGN_IN_AGAIN.format(url))

    async def unanswered() -> AuthorizationCodeResult:
        raise SignInNeeded(_SIGN_IN_AGAIN.format(url))

    provider = _providers[url] = _Provider(url, _client_metadata(), _Stored(url), lost, unanswered)
    return provider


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


async def _signed(signing: _SignIn, remote: claude_assets.RemoteMcp, provider: _Provider) -> bool:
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


async def start(name: str, cwd: Optional[str]) -> dict:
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

    provider = _Provider(remote.url, _client_metadata(), _Fresh(remote.url), redirect, callback)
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


async def redirected(query: str) -> Optional[dict]:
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


async def sign_out(name: str, cwd: Optional[str]) -> dict:
    remote = claude_assets.remote_mcp(claude_assets.mcp_config(name, cwd) or {})
    if remote is None:
        return {"ok": False, "message": f"Server not found: {name}"}
    await cancel(name)
    await asyncio.to_thread(_write, remote.url, tokens=None)
    auth_for(remote.url).reload()
    return {"ok": True}
