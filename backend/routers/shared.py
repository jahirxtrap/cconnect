"""Browse, download, upload and manage files in the backend's shared/ folder from the mobile app."""

import asyncio
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, WebSocket
from pydantic import BaseModel
from starlette.requests import ClientDisconnect

from core.access import key_matches
from core.responses import api_response, file_response
from core.ws import stream_watch
from schemas.files import FolderBody, PathsBody, Policy, RenameEntryBody, TransferBody, UnlockBody
from services import archives, attachments, file_info, temp
from services import shared as shared_service
from services.shared_watch import hub as watch_hub

router = APIRouter(tags=["Shared"])


def _watch_message(queue: asyncio.Queue, msg: dict):
    if msg.get("type") == "watch":
        watch_hub.set_path(queue, msg.get("path") or "")


@router.websocket("/shared/ws")
async def shared_ws(ws: WebSocket):
    await stream_watch(ws, watch_hub, _watch_message)


class LinkBody(BaseModel):
    source: str
    dest: str = ""


@router.post("/shared/folder")
def create_shared_folder(body: FolderBody):
    try:
        shared_service.create_folder(body.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response()


@router.post("/shared/rename")
def rename_shared(body: RenameEntryBody):
    try:
        renamed = shared_service.rename_entry(body.path, body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not renamed:
        raise HTTPException(status_code=404, detail="not found")
    return api_response()


@router.post("/shared/link")
def link_shared(body: LinkBody, x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    try:
        created = shared_service.create_link(body.source, body.dest)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"path": created})


@router.post("/shared/materialize")
def materialize_shared(body: FolderBody):
    try:
        created = shared_service.materialize(body.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if created is None:
        raise HTTPException(status_code=404, detail="not a reference")
    return api_response(data={"path": created})


@router.post("/shared/paths")
def shared_paths(body: PathsBody):
    try:
        return api_response(data=shared_service.absolute_paths(body.paths))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/shared/clashes")
async def shared_clashes(body: TransferBody):
    try:
        return api_response(data={"names": await shared_service.transfer_clashes(body.paths, body.dest)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ExpiryBody(BaseModel):
    path: str
    expires_at: float


@router.post("/shared/expiry")
def set_shared_expiry(body: ExpiryBody):
    try:
        temp.set_expiry(shared_service.located(body.path), datetime.fromtimestamp(body.expires_at, UTC))
    except (ValueError, OverflowError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response()


@router.post("/shared/move")
async def move_shared(body: TransferBody):
    try:
        count = await shared_service.move_entries(body.paths, body.dest, body.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"count": count})


@router.post("/shared/copy")
async def copy_shared(body: TransferBody):
    try:
        count = await shared_service.copy_entries(body.paths, body.dest, body.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"count": count})


@router.get("/shared-search")
def search_shared(q: str, path: str = "", hidden: bool = False):
    try:
        return api_response(data=shared_service.search_entries(path, q, hidden))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class CompressBody(BaseModel):
    paths: list[str]
    format: str = "zip"
    name: str | None = None
    password: str | None = None


class ExtractBody(BaseModel):
    path: str
    dest: str | None = None
    into_folder: bool = True
    members: list[str] | None = None
    base: str = ""
    key: str = ""


@router.get("/shared-capabilities")
def shared_capabilities():
    return api_response(data=shared_service.capabilities())


@router.post("/shared/compress")
def compress_shared(body: CompressBody):
    try:
        rel = shared_service.compress_entries(body.paths, body.format, body.name, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if rel is None:
        raise HTTPException(status_code=400, detail="nothing to compress")
    return api_response(data={"path": rel})


@router.post("/shared/extract")
def extract_shared(body: ExtractBody):
    with attachments.archive_errors():
        password = archives.password_for(shared_service.archive_at(body.path), body.key)
        rel = shared_service.extract_entry(body.path, body.dest, body.into_folder, body.members, body.base, password)
    if rel is None:
        raise HTTPException(status_code=400, detail="not a supported archive")
    return api_response(data={"path": rel})


@router.get("/shared-info")
def shared_info(path: str):
    try:
        resolved = shared_service.resolve_file(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if resolved is None:
        raise HTTPException(status_code=404, detail="file not found")
    expiry = temp.expiry_of(shared_service.located(path))
    return api_response(data={**file_info.describe(resolved), "expires_at": expiry.timestamp() if expiry else None})


@router.get("/shared-archive")
def list_archive(path: str, inner: str = "", key: str = ""):
    with attachments.archive_errors():
        src = shared_service.archive_at(path)
        return api_response(data=archives.entries(src, inner, archives.password_for(src, key)))


@router.get("/shared-archive-unlock")
def check_archive_key(path: str, key: str = ""):
    with attachments.archive_errors():
        archives.check_key(shared_service.archive_at(path), key)
    return api_response()


@router.post("/shared-archive-unlock")
def unlock_archive(body: UnlockBody):
    with attachments.archive_errors():
        return api_response(data={"key": archives.unlock(shared_service.archive_at(body.path), body.password)})


@router.get("/shared-archive-file")
def archive_file(path: str, inner: str, key: str = "", view: bool = False):
    with attachments.archive_errors():
        src = shared_service.archive_at(path)
        member = archives.member_stream(src, inner, archives.password_for(src, key))
    return attachments.member_response(member, view, "attachment")


@router.put("/shared/{path:path}")
async def upload_shared(path: str, request: Request, policy: Policy = "keep"):
    try:
        saved = await shared_service.save_upload(path, request.stream(), policy)
    except ClientDisconnect:
        raise HTTPException(status_code=499, detail="upload cancelled by client")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"path": saved, "file": str(shared_service.located(saved))})


@router.get("/shared/{path:path}")
def download_shared(path: str, request: Request, asked: Annotated[attachments.Asked, Depends()]):
    try:
        resolved = shared_service.resolve_file(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if resolved is None:
        raise HTTPException(status_code=404, detail="file not found")
    rendition = attachments.asked_response(request, resolved, asked)
    if rendition is not None:
        return rendition
    return file_response(
        request,
        resolved,
        filename=shared_service.visible_of(path),
        content_disposition_type="inline",
    )


@router.delete("/shared/{path:path}")
def delete_shared(path: str):
    try:
        deleted = shared_service.delete_entry(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="not found")
    return api_response()
