"""Live chat/project list updates over WebSocket.

A single connection per client: on connect the server sends a ``snapshot`` of the
whole lightweight list, then pushes per-item deltas (``session_changed``,
``session_removed``, ``project_changed``, ``project_removed``) as the projects
directory changes — including edits made externally by the Claude CLI.
"""

import asyncio
import json

from fastapi import APIRouter, Header, WebSocket, WebSocketDisconnect
from loguru import logger

from core.access import key_matches
from core.responses import api_response
from core.ws import accept_authorized, send_event
from services import clients, notifications, power
from services.chat_list import hub

router = APIRouter(tags=["List"])
PRESENCE = "presence"
KEY = "key"


@router.get("/clients")
def connected_clients(x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    return api_response(data=clients.listed())


@router.websocket("/list/ws")
async def list_ws(ws: WebSocket):
    if not await accept_authorized(ws):
        return
    queue = hub.subscribe()
    client = clients.connect(ws)

    async def pump():
        await send_event(ws, hub.snapshot())
        await send_event(ws, power.watch.event())
        while True:
            seen = clients.seen_by(client, await queue.get())
            if seen is not None:
                await send_event(ws, seen)

    pump_task = asyncio.create_task(pump())
    try:
        while True:
            message = await ws.receive_text()
            try:
                said = json.loads(message)
            except ValueError:
                continue
            if not isinstance(said, dict):
                continue
            if said.get("type") == PRESENCE:
                clients.describe(client, said)
                for event in notifications.missed(client):
                    queue.put_nowait(event)
            elif said.get("type") == KEY:
                clients.unlock(client, str(said.get("key") or ""))
                queue.put_nowait(clients.listing())
            elif said.get("type") == notifications.READ:
                notifications.read(str(said.get("session_id") or ""))
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug(f"list_ws ended: {type(exc).__name__}: {exc}")
    finally:
        pump_task.cancel()
        hub.unsubscribe(queue)
        clients.disconnect(client)
