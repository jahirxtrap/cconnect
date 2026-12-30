import time
from collections.abc import Iterator

import httpx2
import pytest
from mcp.client.oauth import AuthorizationRequiredError
from sqlalchemy import delete

from core.db import Base, Session, engine
from core.models import McpSignIn
from services import mcp_remote

ISSUER = "https://mcp.example.com"
URL = f"{ISSUER}/mcp"
CLIENT = {"client_id": "client", "redirect_uris": ["http://localhost/callback"], "token_endpoint_auth_method": "none", "issuer": ISSUER}
METADATA = {
    "issuer": ISSUER,
    "authorization_endpoint": f"{ISSUER}/authorize",
    "token_endpoint": f"{ISSUER}/token",
    "registration_endpoint": f"{ISSUER}/register",
    "response_types_supported": ["code"],
    "code_challenge_methods_supported": ["S256"],
}


class Remote:
    def __init__(self):
        self.accepted = {"fresh"}
        self.renewal = httpx2.Response(200, json={"access_token": "fresh", "token_type": "Bearer", "expires_in": 3600, "refresh_token": "next"})
        self.refusal = httpx2.Response(401)
        self.renewals = 0

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/.well-known/oauth-authorization-server":
            return httpx2.Response(200, json=METADATA)
        if path == "/token":
            self.renewals += 1
            if isinstance(self.renewal, Exception):
                raise self.renewal
            return httpx2.Response(self.renewal.status_code, content=self.renewal.content)
        if path != "/mcp":
            return httpx2.Response(404)
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        return httpx2.Response(200) if token in self.accepted else httpx2.Response(self.refusal.status_code, headers=self.refusal.headers)

    async def ask(self) -> httpx2.Response:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(self.answer), auth=mcp_remote.auth_for(URL)) as client:
            return await client.post(URL)


def refused(code: str, status: int = 400) -> httpx2.Response:
    return httpx2.Response(status, json={"error": code})


def hold(expires_in: float = -60, **tokens) -> None:
    held = {"access_token": "old", "token_type": "Bearer", "refresh_token": "renew", "bound_issuer": ISSUER, "bound_client_id": "client", **tokens}
    kept = {name: value for name, value in held.items() if value is not None}
    mcp_remote._write(URL, client=CLIENT, tokens={**kept, "expires_at": time.time() + expires_in})


@pytest.fixture
def remote() -> Iterator[Remote]:
    Base.metadata.create_all(engine)
    mcp_remote._providers.clear()
    yield Remote()
    with Session() as session:
        session.execute(delete(McpSignIn))
        session.commit()


async def test_an_expired_sign_in_is_renewed(remote):
    hold()
    assert (await remote.ask()).status_code == 200
    assert mcp_remote._read(URL)[1]["refresh_token"] == "next"


@pytest.mark.parametrize(
    "failure",
    [
        httpx2.Response(503),
        httpx2.Response(429),
        httpx2.Response(200, content=b"<html>"),
        refused("temporarily_unavailable"),
        httpx2.ConnectError("offline"),
    ],
    ids=["down", "busy", "not-json", "unavailable", "offline"],
)
async def test_a_failure_that_passes_keeps_the_sign_in(remote, failure):
    hold()
    renewal, remote.renewal = remote.renewal, failure
    with pytest.raises(Exception, match="offline|renew"):
        await remote.ask()
    assert URL in mcp_remote.held_urls()
    remote.renewal = renewal
    assert (await remote.ask()).status_code == 200


@pytest.mark.parametrize("status", [400, 401])
async def test_a_grant_the_issuer_ended_is_dropped(remote, status):
    hold()
    remote.renewal = refused("invalid_grant", status)
    with pytest.raises(mcp_remote.SignInNeeded):
        await remote.ask()
    client, tokens = mcp_remote._read(URL)
    assert client is not None
    assert tokens is None


async def test_a_client_the_issuer_forgot_is_dropped_too(remote):
    hold()
    remote.renewal = refused("invalid_client", 401)
    with pytest.raises(mcp_remote.SignInNeeded):
        await remote.ask()
    assert mcp_remote._read(URL) == (None, None)


async def test_a_refused_token_with_nothing_to_renew_it_is_dropped(remote):
    hold(expires_in=3600, refresh_token=None)
    with pytest.raises(mcp_remote.SignInNeeded):
        await remote.ask()
    assert mcp_remote._read(URL)[1] is None


async def test_a_server_that_refuses_a_renewed_token_keeps_the_sign_in(remote):
    hold()
    remote.accepted = set()
    with pytest.raises(mcp_remote.SignInNeeded):
        await remote.ask()
    assert mcp_remote._read(URL)[1]["refresh_token"] == "next"


@pytest.mark.parametrize("refresh_token", ["renew", None])
async def test_a_call_beyond_the_granted_scope_keeps_the_sign_in(remote, refresh_token):
    hold(expires_in=3600, refresh_token=refresh_token)
    remote.refusal = httpx2.Response(403, headers={"WWW-Authenticate": 'Bearer error="insufficient_scope", scope="admin"'})
    for _ in range(2):
        with pytest.raises(AuthorizationRequiredError, match="does not allow this"):
            await remote.ask()
    assert mcp_remote._read(URL)[1]["access_token"] == "old"
    assert remote.renewals == 0


async def test_an_old_refusal_leaves_a_newer_sign_in_alone(remote):
    hold()
    remote.renewal = refused("invalid_grant")
    answer = remote.answer

    def signed_in_meanwhile(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/token":
            hold(expires_in=3600, access_token="newer")
        return answer(request)

    remote.answer = signed_in_meanwhile
    with pytest.raises(mcp_remote.SignInNeeded):
        await remote.ask()
    assert mcp_remote._read(URL)[1]["access_token"] == "newer"
