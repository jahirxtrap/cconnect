import asyncio
import json
import mimetypes
from email.utils import formatdate
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from fastapi import APIRouter, Header, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.requests import ClientDisconnect

from core.access import key_matches
from core.responses import api_response, byte_range, contained_response, lines_response, rendition_response
from core.ws import keyed_opening, send_event
from schemas.files import FolderBody, PathsBody, Policy, RenameEntryBody, TransferBody
from services import (
    adb,
    attachments,
    device_screen,
    device_storage,
    device_tools,
    devices,
    emulator_catalog,
    file_info,
    project_files,
    shared,
    terminal,
)
from services.devices import hub
from services.iphone_screen import IphoneScreen
from services.iphones import CONTROL, NotIphone, iphones

router = APIRouter(tags=["Devices"])

Screen = device_screen.ScreenSession | IphoneScreen

PNG = "png"
LOGCAT = "logcat"
SYSLOG = "syslog"

FAILURES = (devices.DeviceError, device_tools.ToolsError, adb.AdbError, emulator_catalog.CatalogError)


class PairRequest(BaseModel):
    address: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)


class AddressRequest(BaseModel):
    address: str = Field(min_length=1, max_length=255)


class NameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class CopyRequest(BaseModel):
    temporary: bool = False


class ScreenshotRequest(BaseModel):
    project: str = Field("", pattern=shared.PROJECT_KEY_PATTERN, max_length=255)


class PackageRequest(BaseModel):
    project: Optional[str] = None
    path: str = Field(min_length=1, max_length=4096)


class CreateRequest(BaseModel):
    image: str = Field(min_length=1, max_length=255)
    profile: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    accept: list[str] = []
    archive: Optional[PackageRequest] = None


class ShareRequest(BaseModel):
    shared: bool


class UsbStorageRequest(BaseModel):
    allowed: bool


class SharedSaveRequest(BaseModel):
    path: str
    project: str = Field("", pattern=shared.PROJECT_KEY_PATTERN, max_length=255)


class SigningRequest(BaseModel):
    key_id: str = Field(min_length=1, max_length=64)
    issuer_id: str = Field(min_length=1, max_length=64)
    private_key: str = Field(min_length=1, max_length=8192)


def _failed(exc: Exception) -> Response:
    data = {"reason": exc.reason, "detail": exc.detail}
    return api_response(status=404 if exc.reason == devices.MISSING else 422, data=data)


async def _keyed(key: str, work: Callable[[], Awaitable[Any]]) -> Response:
    if not key_matches(key):
        return api_response(status=403)
    try:
        return api_response(data=await work())
    except FAILURES as exc:
        return _failed(exc)


async def _state() -> dict:
    hub.start()
    return hub.snapshot()


async def _changed(work: Awaitable[Any]) -> dict:
    await work
    return hub.snapshot()


async def _saved_changed(work: Callable[[], Any]) -> dict:
    await asyncio.to_thread(work)
    hub.reload_saved()
    return hub.snapshot()


async def _connect(address: str) -> None:
    try:
        await iphones.connect(address)
    except NotIphone:
        await devices.connect(address)


async def _pair(address: str, code: str) -> None:
    try:
        await iphones.pair(address, code)
    except NotIphone:
        await devices.pair(address, code)


async def _connect_saved(device_id: str) -> None:
    entry = await asyncio.to_thread(devices.find_saved, device_id)
    address = hub.address_for(entry)
    if not address:
        raise devices.DeviceError(devices.INVALID, device_id)
    if entry["platform"] == devices.IOS:
        try:
            await iphones.connect(address)
        except NotIphone as exc:
            raise devices.DeviceError(devices.CONNECT_FAILED, str(exc)) from exc
    else:
        await devices.connect(address)


async def _disconnect(serial: str) -> None:
    if iphones.owns(serial):
        await iphones.disconnect(serial)
    else:
        await devices.disconnect(serial)


async def _screenshot(serial: str, project: str) -> dict:
    found = hub.ready_device(serial)
    image = await (iphones.screenshot(serial) if iphones.owns(serial) else devices.screenshot(serial))
    target = shared.dated_file(shared.project_dir(project) / shared.DEVICES_FOLDER, shared.file_safe(found["name"]) or shared.file_safe(serial), PNG)
    await asyncio.to_thread(target.write_bytes, image)
    return {"path": shared.relative(target)}


def _package(body: PackageRequest) -> Optional[Path]:
    direct = Path(body.path)
    if body.project is None and direct.is_absolute():
        return direct if direct.is_file() else None
    try:
        return project_files.located(body.project, body.path, True)
    except ValueError as exc:
        raise devices.DeviceError(devices.INVALID, body.path) from exc


async def _install(serial: str, body: PackageRequest) -> dict:
    if not (iphones.owns(serial) and hub.device(serial)["state"] == CONTROL):
        hub.ready_device(serial)
    package = _package(body)
    if package is None:
        raise devices.DeviceError(devices.MISSING, body.path)
    if iphones.owns(serial):
        return {"output": await iphones.install(serial, str(package))}
    return {"output": await adb.install(serial, str(package))}


async def _logcat(serial: str) -> dict:
    found = hub.ready_device(serial)
    if iphones.owns(serial):
        argv, env = iphones.syslog_command(serial)
        return terminal.watched(terminal.spawn(None, f"{SYSLOG} {found['name']}", argv=argv, env=env))
    return terminal.watched(terminal.spawn(None, f"{LOGCAT} {found['name']}", argv=[adb.executable(), "-s", serial, LOGCAT]))


async def _share(serial: str, shared_on: bool) -> dict:
    await iphones.share(serial, shared_on)
    return hub.snapshot()


async def _prepare(serial: str) -> dict:
    iphones.prepare(serial)
    return hub.snapshot()


@router.get("/devices")
async def list_devices(x_security_key: str = Header("")):
    return await _keyed(x_security_key, _state)


@router.post("/devices/tools/install")
async def install_tools(x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(hub.install_tools()))


@router.post("/devices/pairing")
async def start_pairing(x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    await hub.ready()
    return api_response(data=hub.start_pairing())


@router.delete("/devices/pairing")
async def stop_pairing(x_security_key: str = Header("")):
    if not key_matches(x_security_key):
        return api_response(status=403)
    hub.stop_pairing()
    return api_response()


@router.post("/devices/pair")
async def pair_device(body: PairRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(_pair(body.address, body.code)))


@router.post("/devices/connect")
async def connect_device(body: AddressRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(_connect(body.address)))


@router.post("/devices/{serial}/disconnect")
async def disconnect_device(serial: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(_disconnect(serial)))


@router.post("/devices/{serial}/share")
async def share_device(serial: str, body: ShareRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _share(serial, body.shared))


@router.post("/devices/{serial}/prepare")
async def prepare_device(serial: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _prepare(serial))


@router.put("/devices/signing")
async def set_signing(body: SigningRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(iphones.set_signing(body.key_id, body.issuer_id, body.private_key)))


@router.delete("/devices/signing")
async def forget_signing(x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(iphones.forget_signing()))


@router.patch("/devices/saved/{device_id}")
async def rename_device(device_id: str, body: NameRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _saved_changed(lambda: devices.rename(device_id, body.name)))


@router.delete("/devices/saved/{device_id}")
async def forget_device(device_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _saved_changed(lambda: devices.forget(device_id)))


@router.post("/devices/saved/{device_id}/connect")
async def connect_saved(device_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(_connect_saved(device_id)))


def _archive(body: PackageRequest) -> Path:
    found = _package(body)
    if found is None:
        raise devices.DeviceError(devices.MISSING, body.path)
    return found


async def _create(body: CreateRequest) -> dict:
    if body.archive is None:
        found = await asyncio.to_thread(emulator_catalog.plan, body.image)
    else:
        found = await asyncio.to_thread(emulator_catalog.local_plan, _archive(body.archive))
    hub.start_creation(found, body.profile, body.name, body.accept)
    return hub.snapshot()


async def _cancel_creation() -> dict:
    hub.cancel_creation()
    return hub.snapshot()


@router.get("/devices/emulators/catalog")
async def emulator_catalog_list(local: bool = False, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: asyncio.to_thread(emulator_catalog.catalog, not local))


@router.post("/devices/emulators/archive")
async def describe_emulator_archive(body: PackageRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: asyncio.to_thread(emulator_catalog.described_local, _archive(body)))


@router.post("/devices/emulators")
async def create_emulator(body: CreateRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _create(body))


@router.delete("/devices/creation")
async def cancel_emulator_creation(x_security_key: str = Header("")):
    return await _keyed(x_security_key, _cancel_creation)


@router.post("/devices/emulators/{name}/start")
async def start_emulator(name: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(asyncio.to_thread(devices.start_emulator, name)))


@router.get("/devices/emulators/{name}/copy")
async def emulator_copy_size(name: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: asyncio.to_thread(devices.copy_size, name))


@router.post("/devices/emulators/{name}/copy")
async def copy_emulator(name: str, body: CopyRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(asyncio.to_thread(devices.copy_emulator, name, body.temporary)))


@router.delete("/devices/emulators/{name}")
async def delete_emulator(name: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(asyncio.to_thread(devices.delete_emulator, name)))


@router.post("/devices/emulators/{name}/stop")
async def stop_emulator(name: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(devices.stop_emulator(name)))


@router.post("/devices/{serial}/screenshot")
async def screenshot_device(serial: str, body: ScreenshotRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _screenshot(serial, body.project))


@router.post("/devices/{serial}/install")
async def install_package(serial: str, body: PackageRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _install(serial, body))


@router.post("/devices/{serial}/logcat")
async def open_logcat(serial: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _logcat(serial))


async def _on_android(serial: str, work: Callable[[], Awaitable[Any]]) -> Any:
    hub.ready_device(serial)
    if iphones.owns(serial):
        raise devices.DeviceError(devices.INVALID, serial)
    return await work()


async def _storage(key: str, serial: str, work: Callable[[], Awaitable[Any]]) -> Response:
    return await _keyed(key, lambda: _on_android(serial, work))


async def _storage_file(key: str, serial: str, path: str, answer: Callable[[device_storage.DeviceFile], Awaitable[Response]]) -> Response:
    if not key_matches(key):
        return api_response(status=403)
    try:
        return await answer(await _on_android(serial, lambda: device_storage.stored(serial, path)))
    except FAILURES as exc:
        return _failed(exc)


@router.get("/devices/{serial}/storage")
async def list_storage(serial: str, path: str = "", x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.listing(serial, path))


@router.get("/devices/{serial}/storage-units")
async def storage_units(serial: str, x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.units(serial))


@router.post("/devices/{serial}/storage-usb")
async def allow_usb_storage(serial: str, body: UsbStorageRequest, x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.allow_usb(serial, body.allowed))


@router.get("/devices/{serial}/storage-info")
async def storage_info(serial: str, path: str, x_security_key: str = Header("")):
    async def described(source: device_storage.DeviceFile) -> Response:
        return api_response(data=await asyncio.to_thread(file_info.describe, source))

    return await _storage_file(x_security_key, serial, path, described)


@router.get("/devices/{serial}/storage-search")
async def search_storage(serial: str, q: str, path: str = "", x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.search(serial, path, q))


@router.post("/devices/{serial}/storage/folder")
async def storage_folder(serial: str, body: FolderBody, x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.create_folder(serial, body.path))


@router.post("/devices/{serial}/storage/rename")
async def storage_rename(serial: str, body: RenameEntryBody, x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.rename(serial, body.path, body.name))


@router.post("/devices/{serial}/storage/paths")
async def storage_paths(serial: str, body: PathsBody, x_security_key: str = Header("")):
    async def located() -> list[str]:
        return device_storage.absolute_paths(body.paths)

    return await _storage(x_security_key, serial, located)


@router.post("/devices/{serial}/storage/clashes")
async def storage_clashes(serial: str, body: TransferBody, x_security_key: str = Header("")):
    async def found() -> dict:
        return {"names": await device_storage.transfer_clashes(serial, body.paths, body.dest)}

    return await _storage(x_security_key, serial, found)


@router.post("/devices/{serial}/storage/move")
async def storage_move(serial: str, body: TransferBody, x_security_key: str = Header("")):
    async def moved() -> dict:
        return {"count": await device_storage.transfer(serial, body.paths, body.dest, body.policy, move=True)}

    return await _storage(x_security_key, serial, moved)


@router.post("/devices/{serial}/storage/copy")
async def storage_copy(serial: str, body: TransferBody, x_security_key: str = Header("")):
    async def copied() -> dict:
        return {"count": await device_storage.transfer(serial, body.paths, body.dest, body.policy, move=False)}

    return await _storage(x_security_key, serial, copied)


@router.post("/devices/{serial}/storage/shared")
async def storage_to_shared(serial: str, body: SharedSaveRequest, x_security_key: str = Header("")):
    async def saved(source: device_storage.DeviceFile) -> Response:
        return lines_response(device_storage.save_to_shared(serial, body.path, source.size, body.project))

    return await _storage_file(x_security_key, serial, body.path, saved)


@router.delete("/devices/{serial}/storage/{path:path}")
async def storage_delete(serial: str, path: str, x_security_key: str = Header("")):
    return await _storage(x_security_key, serial, lambda: device_storage.delete(serial, [path]))


@router.put("/devices/{serial}/storage/{path:path}")
async def storage_upload(serial: str, path: str, request: Request, policy: Policy = "keep", x_security_key: str = Header("")):
    async def saved() -> dict:
        try:
            return {"path": await device_storage.save_upload(serial, path, request.stream(), policy)}
        except ClientDisconnect:
            raise devices.DeviceError(device_storage.FAILED, "upload cancelled by client")

    return await _storage(x_security_key, serial, saved)


@router.get("/devices/{serial}/storage/{path:path}")
async def storage_file(
    serial: str,
    path: str,
    request: Request,
    size: int | None = Query(None, ge=1),
    fit: int | None = Query(None, ge=1),
    x_security_key: str = Header(""),
):
    async def served(source: device_storage.DeviceFile) -> Response:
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
            return contained_response(device_storage.read(serial, path), 200, {**headers, "Content-Length": str(total)})
        start, length = span
        if not length:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{total}"})
        return contained_response(
            device_storage.read_range(serial, path, start, length),
            206,
            {**headers, "Content-Length": str(length), "Content-Range": f"bytes {start}-{start + length - 1}/{total}"},
        )

    return await _storage_file(x_security_key, serial, path, served)


@router.websocket("/devices/ws")
async def devices_ws(ws: WebSocket):
    if await keyed_opening(ws) is None:
        return
    queue = hub.subscribe()

    async def outgoing():
        while True:
            await send_event(ws, await queue.get())

    pump = asyncio.create_task(outgoing())
    try:
        while True:
            await ws.receive_json()
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        pump.cancel()
        hub.unsubscribe(queue)


def _dispatch(session: Screen, payload: dict) -> None:
    kind = payload.get("type")
    if kind == "touch":
        session.touch(str(payload.get("action") or ""), int(payload.get("pointer") or 0), int(payload.get("x") or 0), int(payload.get("y") or 0))
    elif kind == "scroll":
        session.scroll(int(payload.get("x") or 0), int(payload.get("y") or 0), float(payload.get("horizontal") or 0), float(payload.get("vertical") or 0))
    elif kind == "key":
        session.key(str(payload.get("name") or ""), str(payload.get("action") or ""), device_screen.modifiers_of(payload))
    elif kind == "press":
        session.press(str(payload.get("name") or ""))
    elif kind == "text":
        session.text(str(payload.get("value") or ""))
    elif kind == "display":
        session.display_power(payload.get("on") is True)
    elif kind == "rotate":
        session.rotate()
    elif kind == "keyframe":
        session.ask_key()


@router.websocket("/devices/{serial}/screen")
async def device_screen_ws(ws: WebSocket, serial: str):
    opening = await keyed_opening(ws)
    if opening is None:
        return
    session: Optional[Screen] = None
    viewer: asyncio.Queue = asyncio.Queue()

    async def outgoing():
        while True:
            kind, body = await viewer.get()
            if kind == device_screen.VIDEO:
                await ws.send_bytes(body[1])
            elif kind == device_screen.FRAME:
                await ws.send_bytes(body)
            else:
                await send_event(ws, body)

    pump = asyncio.create_task(outgoing())
    try:
        try:
            await hub.ready()
            hub.ready_device(serial)
            session = iphones.screen(serial) if iphones.owns(serial) else device_screen.session(serial)
            await session.watch(viewer, opening.get("video") is True, int(opening.get("width") or 0), int(opening.get("height") or 0))
        except FAILURES as exc:
            await send_event(ws, {"type": "error", "reason": exc.reason, "detail": exc.detail})
        while True:
            payload = await ws.receive_json()
            if session is not None:
                _dispatch(session, payload)
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        pump.cancel()
        if session is not None:
            await session.unwatch(viewer)
