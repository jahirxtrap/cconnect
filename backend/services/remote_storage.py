"""What the files of another machine share, whichever way they are reached: a device or an SSH host."""

import asyncio
import io
import json
import os
import posixpath
from collections.abc import AsyncIterator, Awaitable, Callable
from types import SimpleNamespace
from typing import BinaryIO, Optional, Protocol

from services import file_tree, shared
from services.files import StoredStat

SEARCH_LIMIT = 200
_READ_AHEAD = 512 * 1024
_NANOSECONDS = 1_000_000_000

Ranged = Callable[[int, int], Awaitable[bytes]]


class _Reader(io.RawIOBase):
    """A remote file read by position from a worker thread, each read a range asked of its machine."""

    def __init__(self, name: str, size: int, ranged: Ranged, loop: asyncio.AbstractEventLoop):
        super().__init__()
        self.name = name
        self._size = size
        self._ranged = ranged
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
        data = asyncio.run_coroutine_threadsafe(self._ranged(self._at, length), self._loop).result()
        buffer[:len(data)] = data
        self._at += len(data)
        return len(data)


class RemoteFile:
    """A file on another machine, read like one on disk; opened only in a worker thread."""

    def __init__(self, name: str, size: int, modified: int, ranged: Ranged):
        self.name = name
        self.size = size
        self.modified = modified
        self._ranged = ranged
        self._loop = asyncio.get_running_loop()

    def stat(self) -> StoredStat:
        return SimpleNamespace(st_size=self.size, st_mtime=self.modified, st_mtime_ns=self.modified * _NANOSECONDS)

    def open(self, _mode: str) -> BinaryIO:
        return io.BufferedReader(_Reader(self.name, self.size, self._ranged, self._loop), _READ_AHEAD)


class PosixNames:
    """The part of a `file_tree.Tree` that only handles paths spelled with slashes."""

    def name(self, node: str) -> str:
        return posixpath.basename(node)

    def parent(self, node: str) -> str:
        return posixpath.dirname(node)

    def label(self, node: str) -> str:
        return posixpath.basename(node)

    def child(self, folder: str, name: str) -> str:
        return posixpath.join(folder, name)


class RemoteTree(file_tree.Tree[str], Protocol):
    def invalid(self, node: str) -> Exception: ...

    def missing(self, node: str) -> Exception: ...


async def landing(tree: RemoteTree, target: str, policy: str) -> Optional[str]:
    """Where an upload goes under a policy, None when it is skipped."""
    folder, name = tree.parent(target), tree.name(target)
    taken = await tree.taken(folder, name)
    if taken is None:
        return target
    if policy == file_tree.SKIP:
        return None
    if policy == file_tree.KEEP:
        return await tree.free(folder, name)
    if await tree.is_dir(taken):
        await tree.remove(taken)
    return target


async def ensure_free(tree: RemoteTree, path: str) -> None:
    if await tree.taken(tree.parent(path), tree.name(path)) is not None:
        raise tree.invalid(path)


async def ensure_present(tree: RemoteTree, path: str) -> None:
    if await tree.taken(tree.parent(path), tree.name(path)) is None:
        raise tree.missing(path)


async def sources(tree: RemoteTree, nodes: list[str], folder: str) -> list[str]:
    """The nodes that still exist, refusing a folder that would land inside itself."""
    found = []
    for node in nodes:
        if await tree.taken(tree.parent(node), tree.name(node)) is None:
            continue
        if f"{folder}/".startswith(f"{node}/") and await tree.is_dir(node):
            raise tree.invalid(node)
        found.append(node)
    return found


async def exactly(chunks: AsyncIterator[bytes], size: int) -> AsyncIterator[bytes]:
    """A file's first bytes, as many as it had when it was looked up, however much it grew since."""
    left = size
    async for chunk in chunks:
        if left <= 0:
            return
        yield chunk[:left]
        left -= len(chunk)


async def save_to_shared(chunks: AsyncIterator[bytes], file: RemoteFile, project: str, role: str) -> AsyncIterator[str]:
    """Copies a file into Shared, a line for each percent of its size and a last one with its path."""
    folder = shared.project_dir(project) / role
    folder.mkdir(parents=True, exist_ok=True)
    received = told = 0
    with shared.arriving(folder, shared.local_name(file.name)) as (landed, handle):
        async for chunk in chunks:
            handle.write(chunk)
            received += len(chunk)
            percent = min(received * 100 // max(file.size, 1), 100)
            if percent > told:
                told = percent
                yield f"{json.dumps({'percent': percent})}\n"
    yield f"{json.dumps({'path': shared.relative(landed)})}\n"
