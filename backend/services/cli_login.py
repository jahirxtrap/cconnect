from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any, Optional

from loguru import logger

from core import cli_manager
from core.config import DEFAULT_CWD
from services import accounts

_LOGIN_TIMEOUT = 600.0
_EXCHANGE_TIMEOUT = 120.0
_ACCOUNT = "account"


def _options(env: dict[str, str]):
    from claude_agent_sdk import ClaudeAgentOptions

    return ClaudeAgentOptions(
        cwd=DEFAULT_CWD,
        cli_path=cli_manager.resolve_cli_path(),
        setting_sources=[],
        strict_mcp_config=True,
        env=env,
    )


async def _ask(client: Any, request: dict, timeout: float = 60.0) -> dict:
    return await client._query._send_control_request(request, timeout) or {}


class _Login:
    def __init__(self, key: tuple) -> None:
        self.key = key
        self.client: Any = None
        self._stop = asyncio.Event()
        self._owner: Optional[asyncio.Task] = None

    async def open(self, options: Any) -> None:
        ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self._owner = asyncio.create_task(self._own(options, ready))
        await ready

    async def _own(self, options: Any, ready: asyncio.Future) -> None:
        from claude_agent_sdk import ClaudeSDKClient

        try:
            async with ClaudeSDKClient(options=options) as client:
                self.client = client
                ready.set_result(None)
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._stop.wait(), _LOGIN_TIMEOUT)
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc)
            elif not isinstance(exc, asyncio.CancelledError):
                logger.warning(f"sign-in ended: {type(exc).__name__}: {exc}")
        finally:
            self.client = None
            if _logins.get(self.key) is self:
                del _logins[self.key]

    async def ask(self, request: dict, timeout: float = 60.0) -> dict:
        if self.client is None:
            raise RuntimeError("the sign-in already ended")
        return await _ask(self.client, request, timeout)

    def close(self) -> None:
        self._stop.set()


_logins: dict[tuple, _Login] = {}


async def _begin(key: tuple, options: Any, request: dict) -> tuple[_Login, dict]:
    _cancel(key)
    login = _Login(key)
    _logins[key] = login
    try:
        await login.open(options)
        return login, await login.ask(request)
    except BaseException:
        _end(login)
        raise


def _cancel(key: tuple) -> None:
    login = _logins.get(key)
    if login is not None:
        _end(login)


def _end(login: _Login) -> None:
    if _logins.get(login.key) is login:
        del _logins[login.key]
    login.close()


def _account_key(account_id: str) -> tuple:
    return (_ACCOUNT, account_id)


async def start_account(account_id: str) -> dict:
    options = _options(accounts.identity_env(account_id))
    try:
        login, answer = await _begin(_account_key(account_id), options, {"subtype": "claude_authenticate", "loginWithClaudeAi": True})
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
    url = answer.get("manualUrl")
    if not url:
        _end(login)
        return {"ok": False, "message": "the CLI did not return an authorization URL"}
    return {"ok": True, "url": url}


async def submit_account_code(account_id: str, code: str) -> dict:
    login = _logins.get(_account_key(account_id))
    if login is None:
        return {"ok": False, "message": "no sign-in in progress"}
    authorization, _, state = code.strip().partition("#")
    try:
        await login.ask(
            {"subtype": "claude_oauth_callback", "authorizationCode": authorization, "state": state},
            _EXCHANGE_TIMEOUT,
        )
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
    finally:
        _end(login)
    return {"ok": True}


def cancel_account(account_id: str) -> None:
    _cancel(_account_key(account_id))
