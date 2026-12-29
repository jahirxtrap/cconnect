"""Read-only file browsing inside a project's working directory."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from loguru import logger

from core.access import key_matches
from core.responses import api_response, file_response
from core.ws import accept_authorized, send_event
from schemas.files import UnlockBody
from services import archives, attachments, file_info, project_files, project_watch

router = APIRouter()


def _root(project_key: str):
    root = project_files.root_for(project_key)
    if root is None:
        raise HTTPException(status_code=404, detail="project not found")
    return root


@router.get("/projects/{project_key}/tree")
def project_tree(project_key: str, path: str = Query(""), x_security_key: str = Header("")):
    try:
        return api_response(
            data=project_files.listing(_root(project_key), path, key_matches(x_security_key))
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/projects/{project_key}/search")
def project_search(project_key: str, q: str):
    return api_response(data=project_files.search(_root(project_key), q))


@router.get("/projects/{project_key}/changes")
def project_changes(project_key: str):
    return api_response(data=project_files.changes(_root(project_key)))


@router.get("/projects/{project_key}/diff")
def project_diff(project_key: str, path: str):
    try:
        return api_response(data=project_files.diff(_root(project_key), path))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.websocket("/projects/ws")
async def projects_ws(ws: WebSocket):
    if not await accept_authorized(ws):
        return
    queue = project_watch.hub.subscribe()

    async def pump():
        while True:
            await send_event(ws, await queue.get())

    pump_task = asyncio.create_task(pump())
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "watch":
                folders = msg.get("folders")
                await asyncio.to_thread(
                    project_watch.hub.watch,
                    queue,
                    str(msg.get("project_key") or ""),
                    frozenset(map(str, folders)) if isinstance(folders, list) else frozenset(),
                )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug(f"projects_ws ended: {type(exc).__name__}: {exc}")
    finally:
        pump_task.cancel()
        await asyncio.to_thread(project_watch.hub.unsubscribe, queue)


@router.get("/projects/{project_key}/archive")
def project_archive(project_key: str, path: str, inner: str = "", key: str = "", x_security_key: str = Header("")):
    with attachments.archive_errors():
        src = project_files.archive_at(_root(project_key), path, key_matches(x_security_key))
        return api_response(data=archives.entries(src, inner, archives.password_for(src, key)))


@router.get("/projects/{project_key}/archive-unlock")
def check_project_archive_key(project_key: str, path: str, key: str = "", x_security_key: str = Header("")):
    with attachments.archive_errors():
        archives.check_key(project_files.archive_at(_root(project_key), path, key_matches(x_security_key)), key)
    return api_response()


@router.post("/projects/{project_key}/archive-unlock")
def unlock_project_archive(project_key: str, body: UnlockBody, x_security_key: str = Header("")):
    with attachments.archive_errors():
        src = project_files.archive_at(_root(project_key), body.path, key_matches(x_security_key))
        return api_response(data={"key": archives.unlock(src, body.password)})


@router.get("/projects/{project_key}/archive-file")
def project_archive_file(project_key: str, path: str, inner: str, key: str = "", view: bool = False, x_security_key: str = Header("")):
    with attachments.archive_errors():
        src = project_files.archive_at(_root(project_key), path, key_matches(x_security_key))
        member = archives.member_stream(src, inner, archives.password_for(src, key))
    return attachments.member_response(member, view, "inline")


@router.get("/projects/{project_key}/info")
def project_info(project_key: str, path: str, x_security_key: str = Header("")):
    try:
        resolved = project_files.resolve_file(_root(project_key), path, key_matches(x_security_key))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if resolved is None:
        raise HTTPException(status_code=404, detail="file not found")
    return api_response(data=file_info.describe(resolved))


@router.get("/projects/{project_key}/file")
def project_file(
    project_key: str,
    path: str,
    request: Request,
    asked: Annotated[attachments.Asked, Depends()],
    x_security_key: str = Header(""),
):
    try:
        resolved = project_files.resolve_file(_root(project_key), path, key_matches(x_security_key))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if resolved is None:
        if project_files.deleted_at_head(_root(project_key), path):
            return Response(content=b"", media_type="text/plain")
        raise HTTPException(status_code=404, detail="file not found")
    rendition = attachments.asked_response(request, resolved, asked)
    if rendition is not None:
        return rendition
    return file_response(
        request,
        resolved,
        filename=resolved.name,
        content_disposition_type="inline",
    )
