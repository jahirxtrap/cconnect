"""The browser pane: a Chromium driven over CDP, streamed frame by frame."""

import asyncio
import json
from contextlib import suppress

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from core.responses import api_response, contained_response
from core.ws import opening_message, send_event
from services import browser, remote_files
from services.browser import BrowserSession
from services.frames import JPEG_KIND

router = APIRouter(tags=["browser"])
_PASSIVE = ("resize", "keyframe")


@router.get("/browser/status")
def status():
    return api_response(data=browser.session.status())


@router.post("/browser/stop")
async def stop():
    await browser.session.stop()
    return api_response(data=browser.session.status())


@router.get("/browser/fetch")
async def browser_file(url: str):
    if not remote_files.readable(url):
        raise HTTPException(status_code=400, detail="only http and https files")
    opened = await browser.session.open_file(url)
    if opened is None:
        raise HTTPException(status_code=502, detail="the browser could not read the file")
    return contained_response(opened.body, opened.status, opened.headers)


@router.get("/browser/download/{token}")
def browser_download(token: str):
    opened = browser.session.take_download(token)
    if opened is None:
        raise HTTPException(status_code=404, detail="no such download")
    return contained_response(opened.body, opened.status, opened.headers)


async def _dispatch(session: BrowserSession, payload: dict):
    kind = payload.get("type")
    if kind == "mouse":
        await session.mouse(payload)
    elif kind == "key":
        await session.key(payload)
    elif kind == "clip":
        await session.clip(payload.get("cut") is True)
    elif kind == "text":
        await session.insert(str(payload.get("value") or ""))
    elif kind == "navigate":
        await session.navigate(str(payload.get("url") or ""))
    elif kind == "home":
        await session.go_home()
    elif kind == "reload":
        await session.reload()
    elif kind == "back":
        await session.go(-1)
    elif kind == "forward":
        await session.go(1)
    elif kind == "pick":
        await session.set_picking(payload.get("enabled") is True)
    elif kind == "device":
        await session.set_device(str(payload.get("name") or ""))
    elif kind == "new_tab":
        await session.open_tab(str(payload.get("url") or ""))
    elif kind == "switch_tab":
        await session.switch_tab(str(payload.get("id") or ""))
    elif kind == "reorder":
        await session.reorder([str(item) for item in payload.get("ids") or []])
    elif kind == "close_tab":
        await session.close_tab(str(payload.get("id") or ""))
    elif kind == "resize":
        await session.resize(
            int(payload.get("width") or 0),
            int(payload.get("height") or 0),
            float(payload.get("scale") or 1.0),
        )
    elif kind == "touch":
        await session.touch(payload)
    elif kind == "keyframe":
        session.ask_key()


@router.websocket("/browser/feed/{token}")
async def browser_feed(ws: WebSocket, token: str):
    session = browser.session
    if not session.feed_ok(token, ws.client.host if ws.client else ""):
        await ws.close(code=1008)
        return
    await ws.accept()
    session.feed_attached(ws)
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data:
                session.video(data)
            elif message.get("text"):
                with suppress(ValueError):
                    session.stream_info(json.loads(message["text"]))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        session.feed_detached(ws)


@router.websocket("/browser/ws")
async def browser_ws(ws: WebSocket):
    opening = await opening_message(ws)
    if opening is None:
        return

    session = browser.session
    queue = session.subscribe()
    watching = opening.get("watch") is not False
    video = opening.get("video") is True

    async def outgoing():
        while True:
            kind, body = await queue.get()
            if kind == "frame":
                if watching:
                    number, frame = body
                    await ws.send_bytes(JPEG_KIND + frame)
                    await session.delivered(number)
            elif kind == "video":
                if watching:
                    await ws.send_bytes(body[1])
            else:
                await send_event(ws, {"type": kind, **body})

    async def watch(payload: dict):
        try:
            await session.ensure(
                int(payload.get("width") or 0),
                int(payload.get("height") or 0),
                float(payload.get("scale") or 1.0),
            )
        except (RuntimeError, OSError) as exc:
            await send_event(ws, {"type": "error", "reason": str(exc)})
        await send_event(ws, {"type": "state", **session.status()})

    async def follow(wanted: bool):
        try:
            await (session.watch(video) if wanted else session.unwatch(video))
        except (RuntimeError, OSError) as exc:
            await send_event(ws, {"type": "error", "reason": str(exc)})

    pump = asyncio.create_task(outgoing())
    try:
        if watching:
            await follow(True)
            await watch(opening)
        else:
            await send_event(ws, {"type": "state", **session.status()})
        while True:
            payload = await ws.receive_json()
            if payload.get("type") == "watch":
                wanted = payload.get("enabled") is True
                if wanted != watching:
                    await follow(wanted)
                watching = wanted
                if watching:
                    await watch(payload)
                continue
            if payload.get("type") not in _PASSIVE:
                session.drove(queue)
            try:
                await _dispatch(session, payload)
            except (RuntimeError, OSError, AttributeError, KeyError) as exc:
                await send_event(ws, {"type": "error", "reason": str(exc)})
                await send_event(ws, {"type": "state", **session.status()})
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        pump.cancel()
        session.unsubscribe(queue)
        if watching:
            with suppress(RuntimeError, OSError):
                await session.unwatch(video)
