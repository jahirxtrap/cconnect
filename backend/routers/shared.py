"""Browse, download, upload and manage files in the backend's shared/ folder from the mobile app."""

import asyncio
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Header, HTTPException, Query, Request, WebSocket
from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect
from pydantic import BaseModel

from core.access import key_matches
from core.responses import api_response, file_response, rendition_response
from core.ws import stream_watch
from services import attachments, file_info, temp
from services import shared as shared_service
from services.shared_watch import hub as watch_hub

router = APIRouter(tags=["Shared"])


def _watch_message(queue: asyncio.Queue, msg: dict):
    if msg.get("type") == "watch":
        watch_hub.set_path(queue, msg.get("path") or "")


@router.websocket("/shared/ws")
async def shared_ws(ws: WebSocket):
    await stream_watch(ws, watch_hub, _watch_message)


class FolderBody(BaseModel):
    path: str


class RenameEntryBody(BaseModel):
    path: str
    name: str


class TransferBody(BaseModel):
    paths: list[str]
    dest: str
    policy: Literal["keep", "replace", "skip"] = "keep"


class PathsBody(BaseModel):
    paths: list[str]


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
def shared_clashes(body: TransferBody):
    try:
        return api_response(data={"names": shared_service.transfer_clashes(body.paths, body.dest)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ExpiryBody(BaseModel):
    path: str
    expires_at: float


@router.post("/shared/expiry")
def set_shared_expiry(body: ExpiryBody):
    try:
        temp.set_expiry(shared_service.located(body.path), datetime.fromtimestamp(body.expires_at, timezone.utc))
    except (ValueError, OverflowError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response()


@router.post("/shared/move")
def move_shared(body: TransferBody):
    try:
        count = shared_service.move_entries(body.paths, body.dest, body.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"count": count})


@router.post("/shared/copy")
def copy_shared(body: TransferBody):
    try:
        count = shared_service.copy_entries(body.paths, body.dest, body.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"count": count})


@router.get("/shared-search")
def search_shared(q: str, path: str = ""):
    try:
        return api_response(data=shared_service.search_entries(path, q))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class CompressBody(BaseModel):
    paths: list[str]
    format: str = "zip"
    name: str | None = None


class ExtractBody(BaseModel):
    path: str
    dest: str | None = None
    into_folder: bool = True
    members: list[str] | None = None
    base: str = ""


@router.get("/shared-capabilities")
def shared_capabilities():
    return api_response(data=shared_service.capabilities())


@router.post("/shared/compress")
def compress_shared(body: CompressBody):
    try:
        rel = shared_service.compress_entries(body.paths, body.format, body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if rel is None:
        raise HTTPException(status_code=400, detail="nothing to compress")
    return api_response(data={"path": rel})


@router.post("/shared/extract")
def extract_shared(body: ExtractBody):
    try:
        rel = shared_service.extract_entry(body.path, body.dest, body.into_folder, body.members, body.base)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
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
def list_archive(path: str, inner: str = ""):
    try:
        return api_response(data=shared_service.archive_entries(path, inner))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/shared-archive-file")
def archive_file(path: str, inner: str):
    try:
        result = shared_service.archive_member_stream(path, inner)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="member not found")
    chunks, filename, size = result
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    if size:
        headers["Content-Length"] = str(size)
    return StreamingResponse(chunks, headers=headers, media_type="application/octet-stream")


@router.put("/shared/{path:path}")
async def upload_shared(path: str, request: Request, policy: Literal["keep", "replace", "skip"] = "keep"):
    try:
        saved = await shared_service.save_upload(path, request.stream(), policy)
    except ClientDisconnect:
        raise HTTPException(status_code=499, detail="upload cancelled by client")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"path": saved, "file": str(shared_service.located(saved))})


@router.get("/shared/{path:path}")
def download_shared(
    path: str,
    request: Request,
    size: int | None = Query(None, ge=1),
    fit: int | None = Query(None, ge=1),
):
    try:
        resolved = shared_service.resolve_file(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if resolved is None:
        raise HTTPException(status_code=404, detail="file not found")
    rendition = rendition_response(request, resolved, attachments.rendering(resolved, size, fit))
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
