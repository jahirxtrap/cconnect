"""Files and whole folders copied between the server and a saved SSH host."""

import asyncio
import os
import posixpath
import secrets
import shutil
import stat
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Iterator
from contextlib import aclosing, contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, BinaryIO, Optional, Protocol, TypeVar

from core import paths
from services import file_tree, shared, ssh_files, ssh_hosts
from services.ssh import CONNECT_FAILED, INVALID, MACOS, MISSING, WINDOWS, SshError, asyncssh

UPLOAD = "upload"
DOWNLOAD = "download"
DIRECTIONS = [UPLOAD, DOWNLOAD]
POLICIES = [file_tree.REPLACE, file_tree.KEEP, file_tree.SKIP]
OUTSIDE = "outside"

_FOLDER = "folder"
_FILE = "file"
_OTHER = "other"
_KINDS = {asyncssh.FILEXFER_TYPE_DIRECTORY: _FOLDER, asyncssh.FILEXFER_TYPE_REGULAR: _FILE}
_NO_NAMES = ("", ".", "..")
_AT_ONCE = 8
_PERMISSIONS = 0o777
_NEW_FILE = 0o666

T = TypeVar("T")


@dataclass(frozen=True)
class Entry:
    path: str
    name: str
    kind: str
    mode: Optional[int] = None
    link: bool = False


@dataclass(frozen=True)
class _Step:
    entry: Entry
    target: str
    new: bool


@dataclass
class Report:
    """What a copy did: nothing at all while it has clashes or mismatches."""

    files: int = 0
    size: int = 0
    landed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    clashes: list[str] = field(default_factory=list)
    mismatched: list[str] = field(default_factory=list)


class _Side(Protocol):
    caseless: bool

    def absolute(self, given: str) -> str: ...

    def shown(self, path: str) -> str: ...

    def parent(self, path: str) -> str: ...

    def child(self, folder: str, name: str) -> str: ...

    def named(self, name: str) -> str: ...

    async def look(self, path: str) -> Optional[Entry]: ...

    async def children(self, folder: str) -> list[Entry]: ...

    async def make(self, folder: str) -> None: ...

    def read(self, path: str) -> AsyncIterator[bytes]: ...

    async def write(self, path: str, chunks: AsyncIterator[bytes], new: bool, mode: Optional[int]) -> None: ...


def _named(name: str, windows: bool) -> str:
    """A name from the other side as one this side takes and that names no other folder."""
    kept = shared.local_name(name) if windows else name.replace("/", "_")
    return "_" if kept in _NO_NAMES else kept


async def _on_disk(path: str, work: Callable[..., T], *args: Any) -> T:
    try:
        return await asyncio.to_thread(work, *args)
    except OSError as exc:
        reason = {PermissionError: ssh_files.DENIED, FileNotFoundError: MISSING}.get(type(exc), ssh_files.FAILED)
        raise SshError(reason, f"{path}: {exc.strerror or exc}") from exc


class _Disk:
    """The server's own files, written only inside the limits when it has any."""

    caseless = sys.platform in ("win32", "darwin")

    def __init__(self, cwd: str, limits: Optional[list[str]]):
        self._cwd = cwd
        self._limits = limits

    def absolute(self, given: str) -> str:
        path = os.path.expanduser(given)
        if not os.path.isabs(path) and not self._cwd:
            raise SshError(INVALID, f"{given} is not an absolute path")
        return os.path.normpath(os.path.join(self._cwd, path))

    def allowed(self, path: str) -> str:
        """Where a path really is, refused when that is outside the limits."""
        real = os.path.realpath(path)
        if self._limits is not None and not any(Path(real).is_relative_to(os.path.realpath(limit)) for limit in self._limits):
            raise SshError(OUTSIDE, f"{path} is outside {' and '.join(self._limits)}")
        return real

    def shown(self, path: str) -> str:
        return path

    def parent(self, path: str) -> str:
        return os.path.dirname(path)

    def child(self, folder: str, name: str) -> str:
        return os.path.join(folder, name)

    def named(self, name: str) -> str:
        return _named(name, sys.platform == "win32")

    def _entry(self, path: str, found: os.stat_result, link: bool) -> Entry:
        kind = _FOLDER if stat.S_ISDIR(found.st_mode) else _FILE if stat.S_ISREG(found.st_mode) else _OTHER
        mode = None if sys.platform == "win32" else found.st_mode & _PERMISSIONS
        return Entry(path, os.path.basename(path), kind, mode, link)

    def _child(self, path: str) -> Entry:
        link = paths.is_link(Path(path))
        try:
            return self._entry(path, os.stat(path), link)
        except OSError:
            return Entry(path, os.path.basename(path), _OTHER, link=link)

    def _look(self, path: str) -> Optional[Entry]:
        try:
            return self._entry(path, os.stat(path), False)
        except (FileNotFoundError, NotADirectoryError):
            return None

    async def look(self, path: str) -> Optional[Entry]:
        return await _on_disk(path, self._look, path)

    async def children(self, folder: str) -> list[Entry]:
        return await _on_disk(folder, lambda: [self._child(os.path.join(folder, name)) for name in os.listdir(folder)])

    async def make(self, folder: str) -> None:
        await _on_disk(folder, os.mkdir, self.allowed(folder))

    async def read(self, path: str) -> AsyncIterator[bytes]:
        handle = await _on_disk(path, open, path, "rb")
        try:
            while chunk := await _on_disk(path, handle.read, ssh_files.BLOCK):
                yield chunk
        finally:
            await asyncio.to_thread(handle.close)

    async def write(self, path: str, chunks: AsyncIterator[bytes], new: bool, mode: Optional[int]) -> None:
        """Fills a hidden file that takes the path, and what it replaces' permissions, once whole."""
        target = Path(self.allowed(path))
        part = target.with_name(f".{secrets.token_hex(16)}.part")
        permissions = _NEW_FILE if mode is None or sys.platform == "win32" else mode

        def opened() -> BinaryIO:
            return open(part, "xb", opener=lambda name, flags: os.open(name, flags, permissions))

        def settled() -> None:
            if not new:
                shutil.copymode(target, part)
            part.replace(target)

        try:
            handle = await _on_disk(path, opened)
            try:
                async for chunk in chunks:
                    await _on_disk(path, handle.write, chunk)
            finally:
                await _on_disk(path, handle.close)
            await _on_disk(path, settled)
        except BaseException:
            part.unlink(missing_ok=True)
            raise


@contextmanager
def _on_host(path: str) -> Iterator[None]:
    """Names the path in what the host refuses; a lost connection goes through as it is."""
    try:
        yield
    except (OSError, asyncssh.Error) as exc:
        failed = ssh_files.failure(exc)
        if failed.reason == CONNECT_FAILED:
            raise
        raise SshError(failed.reason, f"{ssh_files.shown(path)}: {failed.detail}") from exc


class _Remote:
    """The host's files over SFTP."""

    def __init__(self, sftp: asyncssh.SFTPClient, system: Optional[str], home: str):
        self._sftp = sftp
        self._windows = system == WINDOWS
        self._home = home
        self.caseless = system in (WINDOWS, MACOS)

    def absolute(self, given: str) -> str:
        path = given.replace("\\", "/") if self._windows else given
        if path == "~" or path.startswith("~/"):
            path = self._home + path[1:]
        elif self._windows and path[1:2] == ":":
            path = f"/{path}"
        return ssh_files.located(posixpath.normpath(posixpath.join(self._home, path)))

    def shown(self, path: str) -> str:
        return ssh_files.shown(path)

    def parent(self, path: str) -> str:
        return ssh_files.located(posixpath.dirname(path.rstrip("/")))

    def child(self, folder: str, name: str) -> str:
        return posixpath.join(folder, name)

    def named(self, name: str) -> str:
        return _named(name, self._windows)

    def _entry(self, path: str, attrs: asyncssh.SFTPAttrs, link: bool) -> Entry:
        mode = None if self._windows or attrs.permissions is None else attrs.permissions & _PERMISSIONS
        return Entry(path, posixpath.basename(path), _KINDS.get(attrs.type, _OTHER), mode, link)

    async def _child(self, path: str, attrs: asyncssh.SFTPAttrs) -> Entry:
        if attrs.type != asyncssh.FILEXFER_TYPE_SYMLINK:
            return self._entry(path, attrs, False)
        try:
            return self._entry(path, await self._sftp.stat(path), True)
        except asyncssh.SFTPError:
            return Entry(path, posixpath.basename(path), _OTHER, link=True)

    async def look(self, path: str) -> Optional[Entry]:
        with _on_host(path):
            try:
                return self._entry(path, await self._sftp.stat(path), False)
            except (asyncssh.SFTPNoSuchFile, asyncssh.SFTPNoSuchPath):
                return None

    async def children(self, folder: str) -> list[Entry]:
        with _on_host(folder):
            rows = [row for row in await self._sftp.readdir(folder) if row.filename not in _NO_NAMES]
            return await asyncio.gather(*(self._child(posixpath.join(folder, row.filename), row.attrs) for row in rows))

    async def make(self, folder: str) -> None:
        with _on_host(folder):
            await self._sftp.mkdir(folder)

    async def read(self, path: str) -> AsyncIterator[bytes]:
        with _on_host(path):
            async with aclosing(ssh_files.reading(self._sftp, path)) as chunks:
                async for chunk in chunks:
                    yield chunk

    async def write(self, path: str, chunks: AsyncIterator[bytes], new: bool, mode: Optional[int]) -> None:
        with _on_host(path):
            await ssh_files.write(self._sftp, path, chunks, new, mode)


async def _spread(items: Iterable[T], work: Callable[[T], Awaitable[None]]) -> None:
    """Does the same to every item, a few at a time, and stops them all when one fails."""
    left = iter(items)

    async def worker() -> None:
        for item in left:
            await work(item)

    workers = [asyncio.create_task(worker()) for _ in range(_AT_ONCE)]
    try:
        await asyncio.gather(*workers)
    finally:
        for running in workers:
            running.cancel()
        await asyncio.gather(*workers, return_exceptions=True)


class _Copy:
    def __init__(self, source: _Side, dest: _Side, policy: Optional[str], report: Report):
        self._source = source
        self._dest = dest
        self._policy = policy
        self._report = report
        self._folders: list[list[str]] = []
        self._files: list[_Step] = []

    def _key(self, name: str) -> str:
        return name.lower() if self._dest.caseless else name

    async def sources(self, given: list[str], name: str) -> list[Entry]:
        found = []
        for path in dict.fromkeys(self._source.absolute(item) for item in given):
            entry = await self._source.look(path)
            if entry is None:
                raise SshError(MISSING, f"{self._source.shown(path)} does not exist")
            if entry.kind == _OTHER or not (name or entry.name):
                raise SshError(INVALID, f"{self._source.shown(path)} is not a file or a folder with a name")
            found.append(replace(entry, name=name or entry.name))
        return found

    async def plan(self, sources: list[Entry], folder: str) -> None:
        """Reads both sides whole, so what is in the way is known before anything changes."""
        at, missing = folder, []
        while (found := await self._dest.look(at)) is None and self._dest.parent(at) != at:
            missing.append(at)
            at = self._dest.parent(at)
        if found is not None and found.kind != _FOLDER:
            raise SshError(INVALID, f"{self._dest.shown(at)} is not a folder")
        self._folders = [[path] for path in reversed(missing)]
        pending = self._placed(sources, folder, [] if missing else await self._dest.children(folder))
        self._report.landed = [self._dest.shown(step.target) for step in (*pending, *self._files)]
        while pending:
            self._folders.append([step.target for step in pending if step.new])
            deeper: list[_Step] = []
            await _spread(pending, partial(self._open, deeper))
            pending = deeper

    async def _open(self, deeper: list[_Step], step: _Step) -> None:
        try:
            inside = await self._source.children(step.entry.path)
        except SshError as exc:
            self._report.failed.append(exc.detail)
            return
        deeper += self._placed(inside, step.target, [] if step.new else await self._dest.children(step.target))

    def _placed(self, entries: list[Entry], folder: str, there: list[Entry]) -> list[_Step]:
        """Where each entry goes: the files join the plan, the folders are answered to be opened."""
        present = {self._key(entry.name): entry for entry in there}
        used = set(present)
        folders = []
        for entry in entries:
            if entry.kind == _OTHER or (entry.link and entry.kind == _FOLDER):
                self._report.passed.append(self._source.shown(entry.path))
                continue
            name = self._dest.named(entry.name)
            taken = present.pop(self._key(name), None)
            merges = taken is not None and taken.kind == entry.kind == _FOLDER
            if taken is not None and not merges and self._policy != file_tree.KEEP:
                if self._policy == file_tree.SKIP:
                    self._report.skipped.append(self._dest.shown(taken.path))
                    continue
                if self._policy is None or taken.kind != entry.kind:
                    (self._report.clashes if self._policy is None else self._report.mismatched).append(self._dest.shown(taken.path))
                    continue
            new = taken is None or not (merges or self._policy == file_tree.REPLACE)
            if new:
                name = next(free for free in file_tree.numbered(name) if self._key(free) not in used)
                used.add(self._key(name))
            step = _Step(entry, self._dest.child(folder, name) if new else taken.path, new)
            (folders if entry.kind == _FOLDER else self._files).append(step)
        return folders

    async def run(self) -> None:
        for level in self._folders:
            await _spread(level, self._dest.make)
        await _spread(self._files, self._file)

    async def _file(self, step: _Step) -> None:
        size = 0

        async def counted(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
            nonlocal size
            async for chunk in chunks:
                size += len(chunk)
                yield chunk

        try:
            async with aclosing(self._source.read(step.entry.path)) as chunks:
                await self._dest.write(step.target, counted(chunks), step.new, step.entry.mode)
        except SshError as exc:
            self._report.failed.append(exc.detail)
            self._report.landed = [path for path in self._report.landed if path != self._dest.shown(step.target)]
            return
        self._report.files += 1
        self._report.size += size


async def copy(
    host_id: str,
    direction: str,
    given: list[str],
    folder: str,
    name: str = "",
    policy: Optional[str] = None,
    cwd: str = "",
    limits: Optional[list[str]] = None,
) -> Report:
    """Copies for Claude; without a policy, a file already there leaves everything as it was."""
    if not all((folder, *given)) or "\0" in "".join((folder, name, *given)):
        raise SshError(INVALID, "a path is empty or holds a null character")
    report = Report()
    try:
        async with ssh_files.session(host_id, True) as sftp:
            system = (await asyncio.to_thread(ssh_hosts.find, host_id))["os"]
            disk, remote = _Disk(cwd, limits), _Remote(sftp, system, await sftp.realpath("."))
            source, dest = (disk, remote) if direction == UPLOAD else (remote, disk)
            job = _Copy(source, dest, policy, report)
            into = dest.absolute(folder)
            if direction == DOWNLOAD:
                disk.allowed(into)
            await job.plan(await job.sources(given, name), into)
            if not report.clashes and not report.mismatched:
                await job.run()
    except SshError as exc:
        if report.files:
            raise SshError(exc.reason, f"{exc.detail}; {report.files} files had been copied before that") from exc
        raise
    return report
