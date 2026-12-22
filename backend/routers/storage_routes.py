"""The routes of the files another machine holds, the same for a device's storage and an SSH host's."""

import asyncio
import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from email.utils import formatdate
from typing import Any, Protocol

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.requests import ClientDisconnect

from core.keyed import Answer
from core.responses import api_response, byte_range, contained_response, lines_response, rendition_response
from schemas.files import FolderBody, PathsBody, Policy, RenameEntryBody, TransferBody
from services import attachments, file_info, remote_storage, shared
from services.remote_storage import RemoteFile


class SharedSaveRequest(BaseModel):
    path: str
    project: str = Field("", pattern=shared.PROJECT_KEY_PATTERN, max_length=255)


class Storage(Protocol):
    SHARED_FOLDER: str

    async def listing(self, place: str, relative: str) -> list[dict]: ...

    async def search(self, place: str, relative: str, query: str) -> list[dict]: ...

    async def stored(self, place: str, relative: str) -> RemoteFile: ...

    def read(self, place: str, relative: str) -> AsyncIterator[bytes]: ...

    def read_range(self, place: str, relative: str, start: int, length: int) -> AsyncIterator[bytes]: ...

    async def save_upload(self, place: str, relative: str, chunks: AsyncIterator[bytes], policy: str) -> str: ...

    async def create_folder(self, place: str, relative: str) -> None: ...

    async def rename(self, place: str, relative: str, name: str) -> None: ...

    def absolute_paths(self, relatives: list[str]) -> list[str]: ...

    async def delete(self, place: str, relatives: list[str]) -> None: ...

    async def transfer_clashes(self, place: str, relatives: list[str], dest: str) -> list[str]: ...

    async def transfer(self, place: str, relatives: list[str], dest: str, policy: str, move: bool) -> int: ...


def add_storage_routes(router: APIRouter, root: str, storage: Storage, guarded: Callable[[str, str, Answer], Awaitable[Response]]) -> None:
    """Adds under a root with a `{place}` in it every route of that storage, each behind its guard."""

    async def told(key: str, place: str, work: Callable[[], Awaitable[Any]]) -> Response:
        async def answer() -> Response:
            return api_response(data=await work())

        return await guarded(key, place, answer)

    @router.get(root)
    async def list_storage(place: str, path: str = "", x_security_key: str = Header("")):
        return await told(x_security_key, place, lambda: storage.listing(place, path))

    @router.get(f"{root}-info")
    async def storage_info(place: str, path: str, x_security_key: str = Header("")):
        async def described() -> dict:
            return await asyncio.to_thread(file_info.describe, await storage.stored(place, path))

        return await told(x_security_key, place, described)

    @router.get(f"{root}-search")
    async def search_storage(place: str, q: str, path: str = "", x_security_key: str = Header("")):
        return await told(x_security_key, place, lambda: storage.search(place, path, q))

    @router.post(f"{root}/folder")
    async def storage_folder(place: str, body: FolderBody, x_security_key: str = Header("")):
        return await told(x_security_key, place, lambda: storage.create_folder(place, body.path))

    @router.post(f"{root}/rename")
    async def storage_rename(place: str, body: RenameEntryBody, x_security_key: str = Header("")):
        return await told(x_security_key, place, lambda: storage.rename(place, body.path, body.name))

    @router.post(f"{root}/paths")
    async def storage_paths(place: str, body: PathsBody, x_security_key: str = Header("")):
        async def located() -> list[str]:
            return storage.absolute_paths(body.paths)

        return await told(x_security_key, place, located)

    @router.post(f"{root}/clashes")
    async def storage_clashes(place: str, body: TransferBody, x_security_key: str = Header("")):
        async def found() -> dict:
            return {"names": await storage.transfer_clashes(place, body.paths, body.dest)}

        return await told(x_security_key, place, found)

    @router.post(f"{root}/move")
    async def storage_move(place: str, body: TransferBody, x_security_key: str = Header("")):
        async def moved() -> dict:
            return {"count": await storage.transfer(place, body.paths, body.dest, body.policy, move=True)}

        return await told(x_security_key, place, moved)

    @router.post(f"{root}/copy")
    async def storage_copy(place: str, body: TransferBody, x_security_key: str = Header("")):
        async def copied() -> dict:
            return {"count": await storage.transfer(place, body.paths, body.dest, body.policy, move=False)}

        return await told(x_security_key, place, copied)

    @router.post(f"{root}/shared")
    async def storage_to_shared(place: str, body: SharedSaveRequest, x_security_key: str = Header("")):
        async def saved() -> Response:
            source = await storage.stored(place, body.path)
            chunks = remote_storage.exactly(storage.read(place, body.path), source.size)
            return lines_response(remote_storage.save_to_shared(chunks, source, body.project, storage.SHARED_FOLDER))

        return await guarded(x_security_key, place, saved)

    @router.delete(f"{root}/{{path:path}}")
    async def storage_delete(place: str, path: str, x_security_key: str = Header("")):
        return await told(x_security_key, place, lambda: storage.delete(place, [path]))

    @router.put(f"{root}/{{path:path}}")
    async def storage_upload(place: str, path: str, request: Request, policy: Policy = "keep", x_security_key: str = Header("")):
        async def saved() -> Response:
            try:
                return api_response(data={"path": await storage.save_upload(place, path, request.stream(), policy)})
            except ClientDisconnect:
                return api_response(status=400)

        return await guarded(x_security_key, place, saved)

    @router.get(f"{root}/{{path:path}}")
    async def storage_file(
        place: str,
        path: str,
        request: Request,
        size: int | None = Query(None, ge=1),
        fit: int | None = Query(None, ge=1),
        x_security_key: str = Header(""),
    ):
        async def served() -> Response:
            source = await storage.stored(place, path)
            rendition = await asyncio.to_thread(rendition_response, request, source, attachments.rendering(source, size, fit))
            if rendition is not None:
                return rendition
            total = source.size
            headers = {
                "Accept-Ranges": "bytes",
                "ETag": f'"{total:x}-{source.modified:x}"',
                "Last-Modified": formatdate(source.modified, usegmt=True),
                "Content-Type": mimetypes.guess_type(path)[0] or "application/octet-stream",
            }
            span = byte_range(request.headers.get("range"), total)
            if span is None:
                body = remote_storage.exactly(storage.read(place, path), total)
                return contained_response(body, 200, {**headers, "Content-Length": str(total)})
            start, length = span
            if not length:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{total}"})
            return contained_response(
                storage.read_range(place, path, start, length),
                206,
                {**headers, "Content-Length": str(length), "Content-Range": f"bytes {start}-{start + length - 1}/{total}"},
            )

        return await guarded(x_security_key, place, served)
