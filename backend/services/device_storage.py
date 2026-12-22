"""An Android device's shared storage: adb's sync protocol for files, its shell for the rest."""

import asyncio
import io
import json
import os
import posixpath
import re
import shlex
import struct
import time
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import BinaryIO, Optional

from services import adb, file_tree, files, shared
from services.devices import INVALID, MISSING, DeviceError
from services.files import StoredStat

INTERNAL = "internal"
CARD = "card"
USB = "usb"
OPEN = "open"
GRANTED = "granted"
BLOCKED = "blocked"
FAILED = "storage"
SEARCH_LIMIT = 200
CHUNK = 64 * 1024
_READ_AHEAD = 512 * 1024
_NANOSECONDS = 1_000_000_000

_LIST_V2 = "ls_v2"
_STAT_V2 = "stat_v2"
_FILE_MODE = 0o100644
_TYPE_MASK = 0o170000
_DIRECTORY = 0o040000
_REGULAR = 0o100000
_HEAD = struct.Struct("<4sI")
_DENT_V1 = struct.Struct("<4sIIII")
_DENT_V2 = struct.Struct("<4sIQQIIIIQqqqI")
_STAT_V1 = struct.Struct("<4sIII")
_STAT_V2_REPLY = struct.Struct("<4sIQQIIIIQqqq")
_EXIT = "__cconnect_exit="
_FOUND = "|"
_DIRECTORY_KIND = "directory"
_OUTPUT_TAIL = 2000
_INTERNAL_ROOT = "/sdcard"
_VOLUMES_ROOT = "/storage"
_UNIT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
_RESERVED_UNITS = ("emulated", "self")
_KIND_ORDER = (INTERNAL, CARD, USB)
_HIDDEN_ROOT = "/mnt/media_rw"
_ADOPTABLE_PROPERTY = "persist.sys.adoptable"
_FORCED = "force_on"
_REMOUNT_TRIES = 60
_REMOUNT_TIMEOUT = 60.0
_DISK = re.compile(r"DiskInfo\{([^}]+)\}:\s+flags=(\S*) size=(\d+)")
_VOLUME = re.compile(
    r"VolumeInfo\{[^}]+\}:\s+type=PUBLIC diskId=(\S+)[^\n]*? state=MOUNTED\S*\s+fsType=\S+ fsUuid=\S+ fsLabel=([^\n]*)\n\s+path=(\S+)"
)
_ROOM = re.compile(r"^(\d+)\|(\d+)\|(\d+)\|(\S+)$", re.MULTILINE)
_UNITS_COMMAND = (
    f"echo {_ADOPTABLE_PROPERTY}=$(getprop {_ADOPTABLE_PROPERTY}); dumpsys mount | sed -n '/^Disks:/,/^Records:/p'; "
    f"stat -f -c '%S|%a|%b|%n' {_INTERNAL_ROOT} {_VOLUMES_ROOT}/* 2>/dev/null; true"
)

_features: dict[str, set[str]] = {}


def _unit_root(unit: str) -> str:
    return _INTERNAL_ROOT if unit == INTERNAL else posixpath.join(_VOLUMES_ROOT, unit)


def located(relative: str) -> str:
    """The device path of one that starts with its unit: the internal storage, a card or a drive."""
    unit, *parts = [part for part in relative.replace("\\", "/").split("/") if part not in ("", ".")] or [""]
    if ".." in parts or unit in _RESERVED_UNITS or not _UNIT_ID.fullmatch(unit):
        raise DeviceError(INVALID, relative)
    return posixpath.join(_unit_root(unit), *parts)


def _relative(path: str) -> str:
    if path == _INTERNAL_ROOT or path.startswith(f"{_INTERNAL_ROOT}/"):
        return posixpath.normpath(posixpath.join(INTERNAL, posixpath.relpath(path, _INTERNAL_ROOT)))
    return posixpath.relpath(path, _VOLUMES_ROOT)


def _folder(path: str) -> str:
    return f"{path.rstrip('/')}/"


def _is_unit(path: str) -> bool:
    return path == _INTERNAL_ROOT or posixpath.dirname(path) == _VOLUMES_ROOT


def _named(relative: str) -> str:
    path = located(relative)
    if _is_unit(path) or not file_tree.valid_name(posixpath.basename(path)):
        raise DeviceError(INVALID, relative)
    return path


def _is_dir(mode: int) -> bool:
    return mode & _TYPE_MASK == _DIRECTORY


def _shown(mode: int) -> bool:
    return mode & _TYPE_MASK in (_DIRECTORY, _REGULAR)


async def _supports(serial: str, feature: str) -> bool:
    if serial not in _features:
        _features[serial] = set((await adb.query(f"host-serial:{serial}:features")).split(","))
    return feature in _features[serial]


async def _shell(serial: str, command: str, timeout: Optional[float] = adb.COMMAND_TIMEOUT) -> str:
    output = (await adb.exec_out(serial, f"{command} 2>&1; echo {_EXIT}$?", timeout)).decode("utf-8", "replace")
    body, _, code = output.rpartition(_EXIT)
    if code.strip() != "0":
        raise DeviceError(FAILED, body.strip()[-_OUTPUT_TAIL:])
    return body


class _Sync:
    def __init__(self, link: adb.Connection):
        self._link = link

    @classmethod
    async def open(cls, serial: str) -> "_Sync":
        link = await adb.transport(serial)
        try:
            await link.request("sync:")
        except BaseException:
            link.close()
            raise
        return cls(link)

    async def __aenter__(self) -> "_Sync":
        return self

    async def __aexit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        self._link.close()

    async def _ask(self, verb: bytes, payload: bytes) -> None:
        self._link.write(_HEAD.pack(verb, len(payload)) + payload)
        await self._link.writer.drain()

    async def _read(self, size: int) -> bytes:
        try:
            return await self._link.reader.readexactly(size)
        except asyncio.IncompleteReadError as exc:
            raise DeviceError(FAILED, "the device closed the connection") from exc

    async def _failure(self, length: int) -> DeviceError:
        return DeviceError(FAILED, (await self._read(length)).decode("utf-8", "replace"))

    async def listing(self, folder: str, v2: bool) -> list[tuple[str, int, int, int]]:
        """Every entry of a folder as (name, mode, size, mtime), sizes past 4 GB only with `ls_v2`."""
        layout = _DENT_V2 if v2 else _DENT_V1
        await self._ask(b"LIS2" if v2 else b"LIST", _folder(folder).encode("utf-8"))
        found = []
        while True:
            row = layout.unpack(await self._read(layout.size))
            if row[0] == b"DONE":
                return found
            if v2:
                _, error, _, _, mode, _, _, _, size, _, mtime, _, length = row
            else:
                _, mode, size, mtime, length = row
                error = 0
            name = (await self._read(length)).decode("utf-8", "replace")
            if not error and name not in (".", ".."):
                found.append((name, mode, size, mtime))

    async def stat(self, path: str, v2: bool) -> Optional[tuple[int, int, int]]:
        if v2:
            await self._ask(b"STA2", path.encode("utf-8"))
            _, error, _, _, mode, _, _, _, size, _, mtime, _ = _STAT_V2_REPLY.unpack(await self._read(_STAT_V2_REPLY.size))
            return None if error else (mode, size, mtime)
        await self._ask(b"STAT", path.encode("utf-8"))
        _, mode, size, mtime = _STAT_V1.unpack(await self._read(_STAT_V1.size))
        return (mode, size, mtime) if mode else None

    async def receive(self, path: str) -> AsyncIterator[bytes]:
        await self._ask(b"RECV", path.encode("utf-8"))
        while True:
            verb, length = _HEAD.unpack(await self._read(_HEAD.size))
            if verb == b"DATA":
                yield await self._read(length)
            elif verb == b"DONE":
                return
            else:
                raise await self._failure(length)

    async def send(self, path: str, chunks: AsyncIterator[bytes]) -> None:
        await self._ask(b"SEND", f"{path},{_FILE_MODE}".encode("utf-8"))
        async for chunk in chunks:
            for start in range(0, len(chunk), CHUNK):
                await self._ask(b"DATA", chunk[start:start + CHUNK])
        self._link.write(_HEAD.pack(b"DONE", int(time.time())))
        await self._link.writer.drain()
        verb, length = _HEAD.unpack(await self._read(_HEAD.size))
        if verb != b"OKAY":
            raise await self._failure(length)


class _Phone:
    """The device's storage seen as a tree, each folder listed once per operation."""

    def __init__(self, serial: str, sync: _Sync, v2: bool):
        self._serial = serial
        self._sync = sync
        self._v2 = v2
        self._listed: dict[str, dict[str, int]] = {}

    def name(self, node: str) -> str:
        return posixpath.basename(node)

    def parent(self, node: str) -> str:
        return posixpath.dirname(node)

    def label(self, node: str) -> str:
        return posixpath.basename(node)

    def child(self, folder: str, name: str) -> str:
        return posixpath.join(folder, name)

    async def _modes(self, folder: str) -> dict[str, int]:
        if folder not in self._listed:
            self._listed[folder] = {name: mode for name, mode, _, _ in await self._sync.listing(folder, self._v2)}
        return self._listed[folder]

    def _forget(self, *nodes: str) -> None:
        for node in nodes:
            for folder in [folder for folder in self._listed if folder == node or folder.startswith(f"{node}/")]:
                del self._listed[folder]
            self._listed.pop(posixpath.dirname(node), None)

    async def is_dir(self, node: str) -> bool:
        mode = (await self._modes(self.parent(node))).get(self.name(node))
        return mode is not None and _is_dir(mode)

    async def children(self, folder: str) -> list[str]:
        return [self.child(folder, name) for name in await self._modes(folder)]

    async def taken(self, folder: str, name: str) -> Optional[str]:
        return self.child(folder, name) if name in await self._modes(folder) else None

    async def free(self, folder: str, name: str) -> str:
        names = await self._modes(folder)
        return self.child(folder, next(candidate for candidate in file_tree.numbered(name) if candidate not in names))

    async def remove(self, node: str) -> None:
        await _shell(self._serial, f"rm -rf -- {shlex.quote(node)}")
        self._forget(node)

    async def move(self, source: str, target: str) -> None:
        await _shell(self._serial, f"mv -- {shlex.quote(source)} {shlex.quote(target)}", timeout=None)
        self._forget(source, target)

    async def copy(self, source: str, target: str) -> None:
        await _shell(self._serial, f"cp -r -- {shlex.quote(source)} {shlex.quote(target)}", timeout=None)
        self._forget(target)

    async def prune(self, folder: str) -> None:
        try:
            await _shell(self._serial, f"rmdir -- {shlex.quote(folder)}")
        except DeviceError:
            return
        self._forget(folder)


async def _phone(serial: str, sync: _Sync) -> _Phone:
    return _Phone(serial, sync, await _supports(serial, _LIST_V2))


def _units_in(report: str) -> list[dict]:
    disks = {disk: (kinds.split("|"), int(size)) for disk, kinds, size in _DISK.findall(report)}
    room = {path: (int(block) * int(free), int(block) * int(total)) for block, free, total, path in _ROOM.findall(report)}
    forced = f"{_ADOPTABLE_PROPERTY}={_FORCED}" in report
    found = [(INTERNAL, INTERNAL, "", _INTERNAL_ROOT, OPEN)]
    for disk, label, path in _VOLUME.findall(report):
        folder, unit = posixpath.split(path)
        kinds, size = disks.get(disk, ([], 0))
        kind = USB if "USB" in kinds else CARD
        blocked = folder == _HIDDEN_ROOT and kind == USB
        if not _UNIT_ID.fullmatch(unit) or not (blocked or path == _unit_root(unit)):
            continue
        if blocked:
            room[path] = (size, size)
        access = BLOCKED if blocked else GRANTED if forced and kind == USB else OPEN
        found.append((kind, unit, "" if label.strip() == "null" else label.strip(), path, access))
    units = []
    for kind, unit, label, path, access in sorted(found, key=lambda item: _KIND_ORDER.index(item[0])):
        free, total = room.get(path, (0, 0))
        units.append({"id": unit, "kind": kind, "label": label, "used": total - free, "total": total, "access": access})
    return units


async def units(serial: str) -> list[dict]:
    """The internal storage and every card or drive mounted on the device, with the room each has."""
    return _units_in(await _shell(serial, _UNITS_COMMAND))


def _usb_command(drives: list[str], allowed: bool) -> str:
    """Changes how Android mounts USB drives, which restarts the storage, and waits for them to be back."""
    back = [f"ls {_INTERNAL_ROOT}/ >/dev/null 2>&1"]
    for drive in drives:
        back += [f"{'' if allowed else '! '}[ -d {_unit_root(drive)} ]", f"sm list-volumes public | grep -q ' mounted {drive}$'"]
    return (
        f"sm set-force-adoptable {'on' if allowed else 'default'} && "
        f"{{ n=0; until {' && '.join(back)}; do n=$((n+1)); [ $n -lt {_REMOUNT_TRIES} ] || break; sleep 0.5; done; }}"
    )


async def allow_usb(serial: str, allowed: bool) -> list[dict]:
    """Lets adb read the USB drives of a device whose Android keeps them to itself, or no longer."""
    drives = [unit["id"] for unit in await units(serial) if unit["kind"] == USB]
    try:
        await _shell(serial, _usb_command(drives, allowed), _REMOUNT_TIMEOUT)
    except DeviceError as exc:
        raise DeviceError(BLOCKED, exc.detail) from exc
    found = await units(serial)
    if allowed and any(unit["access"] == BLOCKED for unit in found):
        raise DeviceError(BLOCKED)
    return found


async def listing(serial: str, relative: str) -> list[dict]:
    v2 = await _supports(serial, _LIST_V2)
    path = located(relative)
    async with await _Sync.open(serial) as sync:
        rows = await sync.listing(path, v2)
        if not rows and await sync.stat(path, await _supports(serial, _STAT_V2)) is None:
            raise DeviceError(MISSING, relative)
    return file_tree.ordered(
        [
            files.listed(name, _is_dir(mode), size, mtime)
            for name, mode, size, mtime in rows
            if _shown(mode) and not file_tree.hidden(name)
        ]
    )


async def search(serial: str, relative: str, query: str) -> list[dict]:
    base = located(relative)
    pattern = "*" + "".join(f"\\{char}" if char in "\\*?[" else char for char in query.strip()) + "*"
    output = await _shell(
        serial,
        f"find {shlex.quote(_folder(base))} -mindepth 1 -iname {shlex.quote(pattern)} -exec stat -c '%F|%s|%Y|%n' {{}} + 2>/dev/null"
        f" | head -n {SEARCH_LIMIT}",
    )
    found = []
    for line in output.splitlines():
        kind, size, mtime, path = (line.split(_FOUND, 3) + ["", "", "", ""])[:4]
        if not path:
            continue
        name = posixpath.relpath(posixpath.normpath(path), base)
        found.append({**files.listed(name, kind == _DIRECTORY_KIND, int(size or 0), float(mtime or 0)), "file": name})
    return found


class _Reader(io.RawIOBase):
    """A device file read by position from a worker thread, each read a range asked through adb."""

    def __init__(self, serial: str, relative: str, size: int, loop: asyncio.AbstractEventLoop):
        super().__init__()
        self.name = posixpath.basename(relative)
        self._serial = serial
        self._relative = relative
        self._size = size
        self._loop = loop
        self._at = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        base = {os.SEEK_SET: 0, os.SEEK_CUR: self._at, os.SEEK_END: self._size}[whence]
        self._at = max(base + offset, 0)
        return self._at

    def readinto(self, buffer) -> int:
        length = min(len(buffer), self._size - self._at)
        if length <= 0:
            return 0
        asked = adb.exec_out(self._serial, _range_command(self._relative, self._at, length))
        data = asyncio.run_coroutine_threadsafe(asked, self._loop).result()
        buffer[:len(data)] = data
        self._at += len(data)
        return len(data)


class DeviceFile:
    """A file on a device, read like one on disk; opened only in a worker thread."""

    def __init__(self, serial: str, relative: str, size: int, modified: int):
        self.name = posixpath.basename(relative)
        self.size = size
        self.modified = modified
        self._serial = serial
        self._relative = relative
        self._loop = asyncio.get_running_loop()

    def stat(self) -> StoredStat:
        return SimpleNamespace(st_size=self.size, st_mtime=self.modified, st_mtime_ns=self.modified * _NANOSECONDS)

    def open(self, _mode: str) -> BinaryIO:
        return io.BufferedReader(_Reader(self._serial, self._relative, self.size, self._loop), _READ_AHEAD)


async def stored(serial: str, relative: str) -> DeviceFile:
    path = located(relative)
    async with await _Sync.open(serial) as sync:
        found = await sync.stat(path, await _supports(serial, _STAT_V2))
    if found is None or found[0] & _TYPE_MASK != _REGULAR:
        raise DeviceError(MISSING, relative)
    return DeviceFile(serial, relative, found[1], found[2])


async def read(serial: str, relative: str) -> AsyncIterator[bytes]:
    path = located(relative)
    async with await _Sync.open(serial) as sync:
        async for chunk in sync.receive(path):
            yield chunk


def _range_command(relative: str, start: int, length: int) -> str:
    path = shlex.quote(located(relative))
    return f"dd if={path} bs={CHUNK} iflag=skip_bytes,count_bytes skip={start} count={length} 2>/dev/null"


def read_range(serial: str, relative: str, start: int, length: int) -> AsyncIterator[bytes]:
    return adb.exec_stream(serial, _range_command(relative, start, length))


async def save_upload(serial: str, relative: str, chunks: AsyncIterator[bytes], policy: str = file_tree.KEEP) -> str:
    target = _named(relative)
    async with await _Sync.open(serial) as sync:
        phone = await _phone(serial, sync)
        folder, name = phone.parent(target), phone.name(target)
        taken = await phone.taken(folder, name)
        if taken is not None:
            if policy == file_tree.SKIP:
                return _relative(taken)
            if policy == file_tree.REPLACE and await phone.is_dir(taken):
                await phone.remove(taken)
            elif policy == file_tree.KEEP:
                target = await phone.free(folder, name)
        await sync.send(target, chunks)
    return _relative(target)


async def create_folder(serial: str, relative: str) -> None:
    path = _named(relative)
    async with await _Sync.open(serial) as sync:
        phone = await _phone(serial, sync)
        if await phone.taken(phone.parent(path), phone.name(path)) is not None:
            raise DeviceError(INVALID, relative)
    await _shell(serial, f"mkdir -p -- {shlex.quote(path)}")


async def rename(serial: str, relative: str, name: str) -> None:
    path = _named(relative)
    target = _named(posixpath.join(posixpath.dirname(_relative(path)), name))
    async with await _Sync.open(serial) as sync:
        phone = await _phone(serial, sync)
        if await phone.taken(phone.parent(path), phone.name(path)) is None:
            raise DeviceError(MISSING, relative)
        if target != path and await phone.taken(phone.parent(target), phone.name(target)) is not None:
            raise DeviceError(INVALID, name)
    await _shell(serial, f"mv -- {shlex.quote(path)} {shlex.quote(target)}")


def absolute_paths(relatives: list[str]) -> list[str]:
    return [located(relative) for relative in relatives]


async def delete(serial: str, relatives: list[str]) -> None:
    targets = [_named(relative) for relative in relatives]
    if targets:
        await _shell(serial, "rm -rf -- " + " ".join(shlex.quote(target) for target in targets))


async def _sources(phone: _Phone, relatives: list[str], dest: str) -> tuple[list[str], str]:
    folder = located(dest)
    if not _is_unit(folder) and not await phone.is_dir(folder):
        raise DeviceError(INVALID, dest)
    sources = []
    for relative in relatives:
        source = _named(relative)
        if await phone.taken(phone.parent(source), phone.name(source)) is None:
            continue
        if await phone.is_dir(source) and (folder == source or folder.startswith(f"{source}/")):
            raise DeviceError(INVALID, relative)
        sources.append(source)
    return sources, folder


async def transfer_clashes(serial: str, relatives: list[str], dest: str) -> list[str]:
    async with await _Sync.open(serial) as sync:
        phone = await _phone(serial, sync)
        return await file_tree.transfer_clashes(phone, *await _sources(phone, relatives, dest))


async def transfer(serial: str, relatives: list[str], dest: str, policy: str, move: bool) -> int:
    async with await _Sync.open(serial) as sync:
        phone = await _phone(serial, sync)
        return await file_tree.transfer(phone, *await _sources(phone, relatives, dest), policy, move)


async def save_to_shared(serial: str, relative: str, size: int, project: str) -> AsyncIterator[str]:
    """Copies a file into Shared, a line for each percent of its size and a last one with its path."""
    folder = shared.project_dir(project) / shared.DEVICES_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    received = told = 0
    with shared.arriving(folder, posixpath.basename(relative)) as (landed, handle):
        async for chunk in read(serial, relative):
            handle.write(chunk)
            received += len(chunk)
            percent = min(received * 100 // max(size, 1), 100)
            if percent > told:
                told = percent
                yield f"{json.dumps({'percent': percent})}\n"
    yield f"{json.dumps({'path': shared.relative(landed)})}\n"
