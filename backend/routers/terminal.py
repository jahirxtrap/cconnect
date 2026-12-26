"""Shells on the machine running the backend, behind the security key run.py prints."""

import asyncio
import json

from fastapi import APIRouter, Body, Header, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse

from core.access import key_matches
from core.responses import api_response, file_response, lines_response
from core.ws import keyed_opening, refuse, send_event
from services import chat_terminal, notifications, prompt_updates, terminal

router = APIRouter(tags=["terminal"])


@router.get("/terminal/sessions")
def list_sessions(x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    return api_response(data=terminal.listing())


@router.post("/terminal/sessions")
async def open_session(body: dict = Body(default={}), x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    requested = body.get("cwd")
    try:
        created = terminal.create(
            cwd=requested if isinstance(requested, list) else [requested] if requested else None,
            title=body.get("title"),
            cols=int(body.get("cols") or 0),
            rows=int(body.get("rows") or 0),
        )
    except (ValueError, OSError) as exc:
        return api_response(status=400, message=str(exc))
    return api_response(data=created)


@router.get("/terminal/chat/image")
def chat_image(request: Request, uri: str = Query(...), x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    image = chat_terminal.pasted_image(uri)
    if image is None:
        return api_response(status=404)
    return file_response(request, image)


@router.post("/terminal/chat")
async def open_chat(body: dict = Body(default={}), x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    listed = body.get("capabilities")
    capabilities = [str(item) for item in listed] if isinstance(listed, list) else []
    session = body.get("session") or None
    cwd = str(body.get("cwd") or "")
    title = body.get("title")
    cols, rows = int(body.get("cols") or 0), int(body.get("rows") or 0)
    screen = str(body.get("screen") or chat_terminal.FULLSCREEN)
    take = body.get("take") is not False
    try:
        if body.get("agent"):
            opened = await chat_terminal.open_agent(
                str(body["agent"]), session, cwd, capabilities, title, cols, rows, screen, take, body.get("permission_mode") or None
            )
        else:
            opened = await chat_terminal.open_chat(
                session=session,
                cwd=cwd,
                account=body.get("account") or None,
                model=body.get("model") or None,
                effort=body.get("effort") or None,
                ultracode=bool(body.get("ultracode")),
                permission_mode=str(body.get("permission_mode") or "default"),
                capabilities=capabilities,
                title=title,
                cols=cols,
                rows=rows,
                screen=screen,
                take=take,
            )
    except chat_terminal.ChatBusy:
        return api_response(status=409, message="this chat is working in the app")
    except (ValueError, OSError) as exc:
        return api_response(status=400, message=str(exc))
    return api_response(data=opened)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.BLOCK_PATH}")
async def chat_block(token: str, request: Request):
    markdown = chat_terminal.block_markdown(token, (await request.body()).decode("utf-8", errors="replace"))
    if markdown is None:
        return api_response(status=404)
    return PlainTextResponse(markdown)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.TOOL_PATH}")
async def chat_tool(token: str, body: dict = Body(default={})):
    args = body.get("input") if isinstance(body.get("input"), dict) else {}
    markdown = chat_terminal.tool_markdown(token, str(body.get("tool") or ""), args, str(body.get("result") or ""))
    return PlainTextResponse(markdown) if markdown else api_response(status=404)


def _client(request: Request) -> tuple[str, int]:
    return (request.client.host, request.client.port) if request.client else ("", 0)


@router.get(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.GENERATION_PATH}")
async def chat_generation(token: str, request: Request, models: bool = Query(False)):
    info = await chat_terminal.generation_of(token, _client(request), models)
    return api_response(data=info) if info is not None else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.GENERATION_PATH}")
async def chat_retune(token: str, request: Request, body: dict = Body(default={})):
    account, yolo = body.get("account"), body.get("yolo")
    try:
        done = chat_terminal.retune(token, _client(request), str(account) if account else None, yolo if isinstance(yolo, bool) else None)
    except ValueError as exc:
        return api_response(status=400, message=str(exc))
    return api_response(status={None: 404, False: 403}.get(done, 200))


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.ASK_PATH}")
async def chat_ask(token: str, request: Request, body: dict = Body(default={})):
    answer = chat_terminal.ask(token, _client(request), str(body.get("question") or ""))
    return lines_response(answer) if answer is not None else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.GUARD_PATH}")
async def chat_guard(token: str, body: dict = Body(default={})):
    decision = await chat_terminal.guard(token, body)
    return JSONResponse(decision) if decision is not None else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{notifications.PATH}")
async def chat_notification(token: str, body: dict = Body(default={})):
    answer = await chat_terminal.notification(token, body)
    return JSONResponse(answer) if answer is not None else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{prompt_updates.PATH}/{{part}}")
async def chat_instructions(token: str, part: int, body: dict = Body(default={})):
    told = await chat_terminal.instructions(token, body, part)
    return JSONResponse(told) if told is not None else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}/{chat_terminal.RUN_PATH}")
async def chat_tool_ran(token: str):
    return api_response() if chat_terminal.tool_ran(token) else api_response(status=404)


@router.post(f"{chat_terminal.HOOK_ROUTE}/{{token}}")
async def chat_hook(token: str, request: Request, body: dict = Body(default={})):
    return api_response() if chat_terminal.hook_event(token, body, _client(request)) else api_response(status=404)


@router.delete("/terminal/sessions/{session_id}")
def close_session(session_id: str, x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    if not terminal.close(session_id):
        return api_response(status=404)
    return api_response()


@router.websocket("/terminal/sessions/{session_id}/ws")
async def terminal_ws(ws: WebSocket, session_id: str):
    opening = await keyed_opening(ws)
    if opening is None:
        return
    term = terminal.get(session_id)
    if term is None:
        await refuse(ws)
        return

    scrollback, queue = term.attach(
        int(opening.get("cols") or 0), int(opening.get("rows") or 0), opening.get("active") is not False
    )

    async def outgoing():
        while True:
            chunk = await queue.get()
            if chunk is None:
                await send_event(ws, {"type": "exit", "status": term.exit_status})
                return
            if isinstance(chunk, dict):
                await send_event(ws, chunk)
                continue
            await ws.send_bytes(chunk)

    await send_event(ws, {"type": "attached", **terminal.meta(term)})
    if scrollback:
        await ws.send_bytes(scrollback)
    pump = asyncio.create_task(outgoing())
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data is not None:
                term.write(data)
                continue
            text = message.get("text")
            if not text:
                continue
            payload = json.loads(text)
            if payload.get("type") == "resize":
                term.resize(queue, int(payload.get("cols") or 0), int(payload.get("rows") or 0))
            elif payload.get("type") == "active":
                term.activate(queue)
            elif payload.get("type") == "suggest":
                chat_terminal.suggest(term, str(payload.get("text") or ""))
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        pump.cancel()
        term.detach(queue)
