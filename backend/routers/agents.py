"""The Agent Client Protocol agents this server runs: the catalog, installing them, signing them in and their sessions."""

import asyncio
import os
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException, Request, WebSocket
from fastapi.responses import Response
from pydantic import BaseModel, Field

from core.access import key_matches
from core.responses import FILE_HEADERS, api_response, file_response
from core.ws import stream_watch
from services import agent_link, agent_registry, agent_sessions, agents, categories, chat_list, chat_terminal, terminal
from services.acp_peer import AcpError
from services.agent_connections import pool
from services.live_sessions import registry

router = APIRouter(tags=["Agents"])

ICON_HOST = urlparse(agent_registry.REGISTRY_URL).netloc
SVG = "image/svg+xml"


class CustomAgent(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    protocol: Literal[agents.ACP, agents.COMMAND] = agents.ACP
    purpose: str = Field("", max_length=400)
    program: str = Field(min_length=1, max_length=4096)
    args: list[str] = []
    edit_args: list[str] = []
    bypass_args: list[str] = []
    model_args: list[str] = []
    env: dict[str, str] = {}


class AgentChanges(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    protocol: Optional[Literal[agents.ACP, agents.COMMAND]] = None
    purpose: Optional[str] = Field(None, max_length=400)
    program: Optional[str] = Field(None, min_length=1, max_length=4096)
    args: Optional[list[str]] = None
    edit_args: Optional[list[str]] = None
    bypass_args: Optional[list[str]] = None
    model_args: Optional[list[str]] = None
    env: Optional[dict[str, str]] = None
    enabled: Optional[bool] = None


class TerminalLogin(BaseModel):
    method: str = Field(min_length=1, max_length=256)
    cwd: str


class SessionRename(BaseModel):
    cwd: str
    session: str = Field(min_length=1)
    title: str = Field("", max_length=200)


def _failed(exc: Exception) -> Response:
    if isinstance(exc, agents.AgentError):
        return api_response(status=422, data={"reason": exc.reason, "detail": exc.detail})
    return api_response(status=502, data={"reason": agents.INSTALL_FAILED, "detail": str(exc)})


def _listed(agent: dict) -> dict:
    shown = {key: value for key, value in agent.items() if key not in ("env", "user_env")}
    return {**shown, "env": sorted(agent["user_env"]), "icon": agents.icon_file(agent["id"]) is not None, "size": agents.size(agent)}


def _offered(item: dict, installed: dict[str, dict]) -> dict:
    kind, _spec, needs = agent_registry.runnable(item)
    return {
        "id": item["id"],
        "name": item.get("name") or item["id"],
        "description": item.get("description") or "",
        "version": item["version"],
        "icon": item.get("icon"),
        "website": item.get("website") or item.get("repository"),
        "authors": item.get("authors") or [],
        "license": item.get("license"),
        "runnable": kind,
        "needs": needs,
        "installed": (installed.get(item["id"]) or {}).get("version"),
    }


class BrowseRequest(BaseModel):
    url: str
    token: str


@router.post("/agents/browse")
async def browse(payload: BrowseRequest):
    connection = pool.by_browse_token(payload.token)
    if connection is None or urlparse(payload.url).scheme not in ("http", "https"):
        return api_response(status=404)
    await connection.browsed(payload.url)
    return api_response()


@router.get("/agents")
def list_agents():
    return api_response(data={
        "agents": [_listed(agent) for agent in agents.load()],
        "node": agent_registry.node_tools() is not None,
    })


@router.get("/agents/catalog")
async def catalog():
    try:
        items = await asyncio.to_thread(agent_registry.catalog)
    except agent_registry.RegistryError as exc:
        return api_response(status=502, data={"reason": agents.REGISTRY_FAILED, "detail": str(exc)})
    installed = {agent["id"]: agent for agent in agents.load() if agent["source"] == agents.REGISTRY}
    return api_response(data={"agents": [_offered(item, installed) for item in items]})


@router.get("/agents/catalog/icon")
async def catalog_icon(url: str):
    if urlparse(url).netloc != ICON_HOST:
        raise HTTPException(status_code=404, detail="not found")
    data = await asyncio.to_thread(agent_registry.icon, {"icon": url})
    if data is None:
        raise HTTPException(status_code=404, detail="not found")
    return Response(content=data, media_type=SVG, headers=FILE_HEADERS)


@router.get("/agents/{agent_id}/icon")
def agent_icon(agent_id: str, request: Request):
    found = agents.icon_file(agent_id)
    if found is None:
        raise HTTPException(status_code=404, detail="not found")
    return file_response(request, found, media_type=SVG)


@router.post("/agents/{agent_id}/install")
async def install_agent(agent_id: str):
    await pool.restart(agent_id)
    try:
        installed = await asyncio.to_thread(agents.install, agent_id)
    except (agents.AgentError, OSError) as exc:
        return _failed(exc)
    return api_response(data=_listed(installed))


@router.post("/agents")
def add_agent(body: CustomAgent, x_security_key: str = Header("")):
    if body.env and not key_matches(x_security_key):
        return api_response(status=403)
    fields = body.model_dump(exclude={"env"})
    return api_response(data=_listed(agents.add({
        **fields,
        "name": body.name.strip(),
        "purpose": body.purpose.strip(),
        "program": body.program.strip(),
        "user_env": body.env,
    })))


@router.patch("/agents/{agent_id}")
async def change_agent(agent_id: str, body: AgentChanges, x_security_key: str = Header("")):
    changes = body.model_dump(exclude_none=True)
    if "env" in changes:
        if not key_matches(x_security_key):
            return api_response(status=403)
        changes["user_env"] = changes.pop("env")
    updated = agents.update(agent_id, changes)
    if updated is None:
        raise HTTPException(status_code=404, detail="not found")
    await pool.restart(agent_id)
    return api_response(data=_listed(updated))


@router.delete("/agents/{agent_id}")
async def remove_agent(agent_id: str):
    await pool.restart(agent_id)
    if agents.remove(agent_id) is None:
        raise HTTPException(status_code=404, detail="not found")
    _placements_removed(agent_id, categories.forget_agent(agent_id))
    return api_response()


def _placements_removed(agent_id: str, session_ids: list[str]):
    if session_ids:
        chat_list.hub.publish([
            {"type": "agent_placement_removed", "agent": agent_id, "session_id": session_id}
            for session_id in session_ids
        ])


@router.get("/agents/{agent_id}/env")
def agent_env(agent_id: str, x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    found = agents.find(agent_id)
    if found is None:
        raise HTTPException(status_code=404, detail="not found")
    return api_response(data={"env": found["user_env"]})


@router.get("/agents/{agent_id}/log")
def agent_log(agent_id: str):
    return api_response(data={"lines": pool.log(agent_id)})


def _watch_message(queue: asyncio.Queue, message: dict):
    if message.get("type") == "watch":
        agent_sessions.watch.watch(queue, message.get("agent") or "", message.get("cwd") or "")


@router.websocket("/agents/ws")
async def agents_ws(ws: WebSocket):
    await stream_watch(ws, agent_sessions.watch, _watch_message)


@router.websocket("/agents/link/{token}")
async def agents_link(ws: WebSocket, token: str):
    await agent_link.serve(ws, token)


@router.post("/agents/{agent_id}/sessions/fork")
async def agent_session_fork(agent_id: str, cwd: str, session: str):
    try:
        forked = await agent_sessions.fork(agent_id, cwd, session)
    except (AcpError, agents.AgentError, OSError) as exc:
        return _failed(exc)
    return api_response(data={"session_id": forked})


@router.delete("/agents/{agent_id}/sessions")
async def agent_session_delete(agent_id: str, cwd: str, session: str):
    try:
        await agent_sessions.forget(agent_id, cwd, session)
    except (AcpError, agents.AgentError, OSError) as exc:
        return _failed(exc)
    if categories.forget_session(session, agent_id):
        _placements_removed(agent_id, [session])
    return api_response()


@router.delete("/agents/{agent_id}/sessions/folder")
async def agent_folder_delete(agent_id: str, cwd: str):
    try:
        gone = await agent_sessions.forget_folder(agent_id, cwd)
    except (AcpError, agents.AgentError, OSError) as exc:
        return _failed(exc)
    _placements_removed(agent_id, [session for session in gone if categories.forget_session(session, agent_id)])
    return api_response(data={"removed": gone})


@router.post("/agents/{agent_id}/sessions/close")
async def agent_session_close(agent_id: str, session: str):
    if await chat_terminal.close_held(session, agent_id):
        return api_response(message="closed")
    live = registry.get_by_session(session, agent_id)
    if live is None or not live.holds_process:
        raise HTTPException(status_code=404, detail="no persistent session")
    await live.release_process("closed from the app")
    return api_response(message="closed")


class SessionPlace(BaseModel):
    session: str = Field(min_length=1)
    category_id: Optional[str] = None
    index: Optional[int] = None


@router.post("/agents/{agent_id}/sessions/category")
async def agent_session_place(agent_id: str, body: SessionPlace):
    try:
        placement = categories.place_session(body.session, body.category_id, body.index, agent_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    chat_list.hub.publish([{"type": "agent_placement_changed", "placement": placement}])
    return api_response(data=placement)


class SessionOrder(BaseModel):
    sessions: list[str]


@router.post("/agents/{agent_id}/sessions/order")
async def agent_session_order(agent_id: str, body: SessionOrder):
    created = categories.seed_order(body.sessions, agent_id)
    if created:
        chat_list.hub.publish([{"type": "agent_placement_changed", "placement": item} for item in created])
    return api_response(data=created)


@router.post("/agents/{agent_id}/sessions/rename")
async def agent_session_rename(agent_id: str, body: SessionRename):
    try:
        await agent_sessions.rename(agent_id, body.cwd, body.session, body.title)
    except OSError as exc:
        return _failed(exc)
    return api_response()


async def _signed_in(agent_id: str, held: terminal.Terminal) -> None:
    await held.exited.wait()
    if held.exit_status in (None, 0):
        await pool.restart(agent_id)
        agent_sessions.watch.refresh(agent_id)


async def _login_command(agent_id: str, method: str, cwd: str) -> tuple[str, list[str], dict[str, str]]:
    connection = await pool.take(agent_id, cwd)
    try:
        login = connection.terminal_login(method)
    finally:
        pool.give(connection)
    if login is None:
        raise HTTPException(status_code=404, detail="not found")
    return connection.agent["name"], *login


@router.get("/agents/{agent_id}/login")
async def terminal_login_preview(agent_id: str, method: str, cwd: str, x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    try:
        _name, argv, env = await _login_command(agent_id, method, cwd)
    except (AcpError, agents.AgentError, OSError) as exc:
        return _failed(exc)
    return api_response(data={"command": argv, "env": {key: value for key, value in env.items() if os.environ.get(key) != value}})


@router.post("/agents/{agent_id}/login")
async def terminal_login(agent_id: str, body: TerminalLogin, x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    try:
        name, argv, env = await _login_command(agent_id, body.method, body.cwd)
    except (AcpError, agents.AgentError, OSError) as exc:
        return _failed(exc)
    try:
        held = terminal.spawn([body.cwd], name, argv=argv, env=env)
    except (OSError, ValueError) as exc:
        return _failed(exc)
    asyncio.get_running_loop().create_task(_signed_in(agent_id, held))
    return api_response(data=terminal.listed(held))
