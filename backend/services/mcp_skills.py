import asyncio
import base64
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import anyio
from loguru import logger
from mcp.client.client import Client

from services import accounts, claude_assets, mcp_lazy, mcp_remote

_SOURCES = ("user", "local", "plugin")
_TIMEOUT = 10.0
_SKILL_FILE = "SKILL.md"
_DYNAMIC = "dynamic"

_remote: dict[str, list[Any] | None] = {}


def _servers(cwd: str) -> list[claude_assets.DeclaredMcp]:
    return [server for server in claude_assets.declared_mcp(cwd) if server.source in _SOURCES and server.enabled and not server.muted]


def _sign_in(remote: claude_assets.RemoteMcp, name: str) -> tuple[bool, str]:
    """Whether CConnect holds this server's sign-in, else the token a Claude account has for it."""
    if remote.url in mcp_remote.held_urls():
        return True, ""
    known = sorted(accounts.known_ids(), key=lambda account: account != accounts.PRIMARY_ID)
    return False, next((token for account in known if (token := accounts.mcp_tokens(account).get(name))), "")


@asynccontextmanager
async def _connected(remote: claude_assets.RemoteMcp, held: bool, token: str) -> AsyncGenerator[Client]:
    if held:
        transport = mcp_remote.transport(remote, mcp_remote.auth_for(remote.url))
    else:
        transport = mcp_remote.transport(remote, headers={"Authorization": f"Bearer {token}"} if token else None)
    with anyio.fail_after(_TIMEOUT):
        async with Client(transport, mode="auto", read_timeout_seconds=_TIMEOUT) as client:
            yield client


async def _remote_skills(server: claude_assets.DeclaredMcp, refresh: bool) -> list[Any] | None:
    remote = claude_assets.remote_mcp(server.config)
    if remote is None:
        return None
    held, token = await asyncio.to_thread(_sign_in, remote, server.name)
    key = json.dumps([server.name, remote.kind, remote.url, remote.headers, held, bool(token)], sort_keys=True)
    if refresh or key not in _remote:
        try:
            async with _connected(remote, held, token) as client:
                _remote[key] = await mcp_lazy.skills_listed(client)
        except Exception as exc:
            logger.debug(f"skills of {server.name} unavailable: {type(exc).__name__}: {exc}")
            _remote[key] = None
    return _remote[key]


def _root(uri: str) -> str:
    return uri.rsplit("/", 1)[0] + "/"


def _entry(server: claude_assets.DeclaredMcp, skill: Any) -> dict | None:
    if not isinstance(skill, dict) or not isinstance(skill.get("uri"), str):
        return None
    frontmatter = skill.get("frontmatter") if isinstance(skill.get("frontmatter"), dict) else {}
    uri = skill["uri"]
    root = _root(uri)
    resources = skill.get("resources")
    files = (
        [item["uri"][len(root):] for item in resources if isinstance(item, dict) and str(item.get("uri", "")).startswith(root)]
        if isinstance(resources, list)
        else None
    )
    return {
        "name": str(frontmatter.get("name") or uri.removeprefix(root).removesuffix(_SKILL_FILE).strip("/") or uri),
        "id": uri,
        "description": frontmatter.get("description"),
        "plugin": None,
        "plugin_name": server.label,
        "enabled": True,
        "server": server.name,
        "root": root,
        "files": files,
    }


async def _skills_by_server(cwd: str, refresh: bool) -> list[tuple[claude_assets.DeclaredMcp, list[Any]]]:
    servers = await asyncio.to_thread(_servers, cwd)
    local = await mcp_lazy.local_skills(cwd)
    remote = await asyncio.gather(*(_remote_skills(server, refresh) for server in servers))
    return [
        (server, local.get(server.name) or found or [])
        for server, found in zip(servers, remote)
        if local.get(server.name) or found
    ]


async def listed(cwd: str, refresh: bool = False) -> list[dict]:
    return [entry for server, skills in await _skills_by_server(cwd, refresh) for skill in skills if (entry := _entry(server, skill))]


def _serves(skills: list[Any], uri: str) -> bool:
    for skill in skills:
        entry = skill if isinstance(skill, dict) else {}
        main = entry.get("uri")
        if not isinstance(main, str) or not uri.startswith(_root(main)):
            continue
        resources = entry.get("resources")
        listed_files = resources if isinstance(resources, list) else []
        if uri == main or resources == _DYNAMIC or any(isinstance(item, dict) and item.get("uri") == uri for item in listed_files):
            return True
    return False


def _text(result: Any) -> str:
    parts = []
    for content in result.contents:
        text = getattr(content, "text", None)
        parts.append(text if isinstance(text, str) else base64.b64decode(getattr(content, "blob", "") or "").decode("utf-8", "replace"))
    return "\n".join(parts)


async def read(server_name: str, uri: str, cwd: str) -> str | None:
    found = next(((server, skills) for server, skills in await _skills_by_server(cwd, False) if server.name == server_name), None)
    if found is None or not _serves(found[1], uri):
        return None
    server = found[0]
    remote = claude_assets.remote_mcp(server.config)
    try:
        if remote is None:
            result = await mcp_lazy.read_local(server.name, uri, cwd)
        else:
            async with _connected(remote, *await asyncio.to_thread(_sign_in, remote, server.name)) as client:
                result = await client.read_resource(uri)
    except Exception as exc:
        logger.debug(f"{uri} on {server_name} unreadable: {type(exc).__name__}: {exc}")
        return None
    return _text(result) if result is not None else None
