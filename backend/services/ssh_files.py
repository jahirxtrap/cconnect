"""The files of a saved SSH host, over SFTP on the connection its terminals and tunnels share."""

import asyncio
import posixpath
import re
import shlex
import sys
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager, suppress

from services import file_tree, files, remote_storage, shared, ssh_hosts
from services.remote_storage import SEARCH_LIMIT, PosixNames, RemoteFile
from services.ssh import CONNECT_FAILED, INVALID, MISSING, WINDOWS, SshError, asyncssh

FAILED = "files"
DENIED = "denied"
SHARED_FOLDER = shared.HOSTS_FOLDER

BLOCK = 4 * 1024 * 1024
_ROOT = "/"
_DRIVE = re.compile(r"[A-Za-z]:")
_LISTED = (asyncssh.FILEXFER_TYPE_DIRECTORY, asyncssh.FILEXFER_TYPE_REGULAR)
_SEARCH_SECONDS = 10
_ANSWER_SECONDS = 5
_SEARCH_FOLDERS = 16
_KERNEL_FOLDERS = ("/proc", "/sys", "/dev")
_ANSWERED = "cconnect"

_sessions: dict[str, tuple[asyncssh.SSHClientConnection, asyncssh.SFTPClient]] = {}
_locks: dict[str, asyncio.Lock] = {}


def located(relative: str) -> str:
    """The host's path of one that starts at its root, or at a drive on Windows."""
    parts = [part for part in relative.split("/") if part not in ("", ".")]
    if ".." in parts or "\0" in relative:
        raise SshError(INVALID, relative)
    path = _ROOT + "/".join(parts)
    return f"{path}/" if len(parts) == 1 and _DRIVE.fullmatch(parts[0]) else path


def _relative(path: str) -> str:
    return path.strip("/")


def _named(relative: str) -> str:
    path = located(relative)
    if path.endswith("/") or not file_tree.valid_name(posixpath.basename(path)):
        raise SshError(INVALID, relative)
    return path


def failure(exc: Exception) -> SshError:
    if isinstance(exc, (asyncssh.SFTPNoSuchFile, asyncssh.SFTPNoSuchPath)):
        return SshError(MISSING, str(exc))
    if isinstance(exc, asyncssh.SFTPPermissionDenied):
        return SshError(DENIED, str(exc))
    lost = isinstance(exc, (OSError, asyncssh.ConnectionLost, asyncssh.SFTPConnectionLost, asyncssh.SFTPNoConnection))
    return SshError(CONNECT_FAILED if lost else FAILED, str(exc) or type(exc).__name__)


async def _client(host_id: str, for_claude: bool) -> asyncssh.SFTPClient:
    connection = await ssh_hosts.connection(host_id, for_claude)
    async with _locks.setdefault(host_id, asyncio.Lock()):
        held = _sessions.get(host_id)
        if held is not None and held[0] is connection:
            return held[1]
        client = await connection.start_sftp_client(path_errors="replace")
        _sessions[host_id] = (connection, client)
        return client


@asynccontextmanager
async def session(host_id: str, for_claude: bool = False) -> AsyncGenerator[asyncssh.SFTPClient]:
    """The host's SFTP session, one per connection, opened again after one that failed for good."""
    try:
        yield await _client(host_id, for_claude)
    except (OSError, asyncssh.Error) as exc:
        failed = failure(exc)
        if failed.reason == CONNECT_FAILED:
            _sessions.pop(host_id, None)
        raise failed from exc


async def _attrs(sftp: asyncssh.SFTPClient, path: str) -> asyncssh.SFTPAttrs | None:
    """What is at a path, a link as itself, or None when nothing is."""
    try:
        return await sftp.lstat(path)
    except (asyncssh.SFTPNoSuchFile, asyncssh.SFTPNoSuchPath):
        return None


def _is_dir(attrs: asyncssh.SFTPAttrs | None) -> bool:
    return attrs is not None and attrs.type == asyncssh.FILEXFER_TYPE_DIRECTORY


class _Host(PosixNames):
    """The host's files seen as a tree; a link is what it is, never what it points at."""

    def __init__(self, sftp: asyncssh.SFTPClient):
        self._sftp = sftp

    def invalid(self, node: str) -> SshError:
        return SshError(INVALID, _relative(node))

    def missing(self, node: str) -> SshError:
        return SshError(MISSING, _relative(node))

    async def is_dir(self, node: str) -> bool:
        return _is_dir(await _attrs(self._sftp, node))

    async def children(self, folder: str) -> list[str]:
        return [self.child(folder, name) for name in await self._sftp.listdir(folder) if name not in file_tree.NO_NAMES]

    async def taken(self, folder: str, name: str) -> str | None:
        node = self.child(folder, name)
        return node if await _attrs(self._sftp, node) is not None else None

    async def free(self, folder: str, name: str) -> str:
        for candidate in file_tree.numbered(name):
            if await self.taken(folder, candidate) is None:
                return self.child(folder, candidate)
        raise self.invalid(folder)

    async def remove(self, node: str) -> None:
        await (self._sftp.rmtree(node) if await self.is_dir(node) else self._sftp.remove(node))

    async def move(self, source: str, target: str) -> None:
        try:
            await self._sftp.rename(source, target)
        except asyncssh.SFTPFailure:
            await self.copy(source, target)
            await self.remove(source)

    async def copy(self, source: str, target: str) -> None:
        await self._sftp.copy(source, target, recurse=True, preserve=True)

    async def prune(self, folder: str) -> None:
        with suppress(asyncssh.SFTPError):
            await self._sftp.rmdir(folder)


async def _entry(sftp: asyncssh.SFTPClient, path: str, name: str, attrs: asyncssh.SFTPAttrs) -> dict | None:
    """One row of a listing: a link shows what it points at and where, or that it leads nowhere."""
    link, missing = "", False
    if attrs.type == asyncssh.FILEXFER_TYPE_SYMLINK:
        try:
            link = await sftp.readlink(path)
            attrs = await sftp.stat(path)
        except asyncssh.SFTPError:
            missing = True
    if attrs.type not in _LISTED and not missing:
        return None
    listed = files.listed(name, _is_dir(attrs), attrs.size or 0, attrs.mtime or 0)
    return {**listed, "link": link, "missing": missing}


async def _entries(sftp: asyncssh.SFTPClient, found: list[tuple[str, str, asyncssh.SFTPAttrs]]) -> list[dict]:
    rows = await asyncio.gather(*(_entry(sftp, path, name, attrs) for path, name, attrs in found))
    return [row for row in rows if row is not None]


async def home(host_id: str) -> str:
    """The folder a session starts in, seen from the root."""
    async with session(host_id) as sftp:
        return _relative(await sftp.realpath("."))


async def listing(host_id: str, relative: str) -> list[dict]:
    path = located(relative)
    async with session(host_id) as sftp:
        found = [
            (posixpath.join(path, row.filename), row.filename, row.attrs)
            for row in await sftp.readdir(path)
            if file_tree.listable(row.filename)
        ]
        return file_tree.ordered(await _entries(sftp, found))


def _find_command(base: str, query: str, hidden: bool) -> str:
    """A `find` that tells each path as it finds it, and ends when its input closes or its time is over."""
    pattern = "*" + "".join(f"\\{char}" if char in "\\*?[" else char for char in query) + "*"
    skipped = " -o ".join([*([] if hidden else ["-name '.?*'"]), *(f"-path {folder}" for folder in _KERNEL_FOLDERS)])
    find = f"find {shlex.quote(base)} \\( {skipped} \\) -prune -o -iname {shlex.quote(pattern)} -exec printf '%s\\n' {{}} \\;"
    script = (
        f"exec 3<&0 2>/dev/null; echo {_ANSWERED}; {find} & found=$!; "
        "(cat <&3; kill $found) >/dev/null & left=$!; "
        f"(sleep {_SEARCH_SECONDS}; kill $found) >/dev/null & late=$!; "
        "wait $found; kill $left; kill $late"
    )
    return f"sh -c {shlex.quote(script)}"


async def _found_by_shell(host_id: str, base: str, query: str, hidden: bool) -> list[str] | None:
    """The paths the host's own `find` gives, None where it has no shell that runs it."""
    if (await asyncio.to_thread(ssh_hosts.find, host_id))["os"] == WINDOWS:
        return None
    connection = await ssh_hosts.connection(host_id, False)
    try:
        process = await connection.create_process(_find_command(base, query, hidden), errors="replace")
    except asyncssh.ChannelOpenError:
        return None
    found: list[str] = []
    try:
        async with asyncio.timeout(_ANSWER_SECONDS):
            if (await process.stdout.readline()).strip() != _ANSWERED:
                return None
        while len(found) < SEARCH_LIMIT and (line := await process.stdout.readline()):
            path = line.rstrip("\n")
            if path != base:
                found.append(path)
        return found
    except TimeoutError:
        return None
    finally:
        process.close()


async def _found_by_walking(sftp: asyncssh.SFTPClient, base: str, query: str, hidden: bool) -> list[str]:
    wanted = query.lower()
    found: list[str] = []
    pending = [base]
    with suppress(TimeoutError):
        async with asyncio.timeout(_SEARCH_SECONDS):
            while pending and len(found) < SEARCH_LIMIT:
                folders, pending = pending[:_SEARCH_FOLDERS], pending[_SEARCH_FOLDERS:]
                read = await asyncio.gather(*(sftp.readdir(folder) for folder in folders), return_exceptions=True)
                for folder, rows in zip(folders, read):
                    for row in rows if isinstance(rows, list) else []:
                        if not file_tree.listable(row.filename) or (file_tree.hidden(row.filename) and not hidden):
                            continue
                        path = posixpath.join(folder, row.filename)
                        if wanted in row.filename.lower():
                            found.append(path)
                        if _is_dir(row.attrs):
                            pending.append(path)
    return found


async def search(host_id: str, relative: str, query: str, hidden: bool) -> list[dict]:
    base, wanted = located(relative), query.strip()
    async with session(host_id) as sftp:
        paths = await _found_by_shell(host_id, base, wanted, hidden)
        if paths is None:
            paths = await _found_by_walking(sftp, base, wanted, hidden)
        paths = paths[:SEARCH_LIMIT]
        looked = await asyncio.gather(*(_attrs(sftp, path) for path in paths), return_exceptions=True)
        found = [
            (path, posixpath.relpath(path, base), attrs)
            for path, attrs in zip(paths, looked)
            if isinstance(attrs, asyncssh.SFTPAttrs)
        ]
        return [{**row, "file": row["name"]} for row in await _entries(sftp, found)]


async def stored(host_id: str, relative: str) -> RemoteFile:
    path = located(relative)
    async with session(host_id) as sftp:
        attrs = await sftp.stat(path)
    if attrs.type != asyncssh.FILEXFER_TYPE_REGULAR:
        raise SshError(MISSING, relative)

    async def ranged(start: int, length: int) -> bytes:
        return b"".join([chunk async for chunk in read_range(host_id, relative, start, length)])

    return RemoteFile(posixpath.basename(path), attrs.size or 0, int(attrs.mtime or 0), ranged)


async def reading(sftp: asyncssh.SFTPClient, path: str, start: int = 0, length: int = sys.maxsize) -> AsyncIterator[bytes]:
    async with sftp.open(path, "rb") as handle:
        at, end = start, start + length
        while at < end and (chunk := await handle.read(min(BLOCK, end - at), at)):
            yield chunk
            at += len(chunk)


async def read_range(host_id: str, relative: str, start: int, length: int) -> AsyncIterator[bytes]:
    async with session(host_id) as sftp:
        async for chunk in reading(sftp, located(relative), start, length):
            yield chunk


def read(host_id: str, relative: str) -> AsyncIterator[bytes]:
    return read_range(host_id, relative, 0, sys.maxsize)


async def _blocks(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """The same bytes in pieces large enough for SFTP to send many requests at once."""
    held = bytearray()
    async for chunk in chunks:
        held += chunk
        if len(held) >= BLOCK:
            yield held.take_bytes()
    if held:
        yield held.take_bytes()


async def write(sftp: asyncssh.SFTPClient, path: str, chunks: AsyncIterator[bytes], fresh: bool, mode: int | None = None) -> None:
    """Fills a file, one the host did not have taking the mode and going away when it breaks."""
    try:
        async with sftp.open(path, "wb", asyncssh.SFTPAttrs(permissions=mode)) as handle:
            async for block in _blocks(chunks):
                await handle.write(block)
    except BaseException:
        if fresh:
            with suppress(asyncssh.Error, OSError):
                await sftp.remove(path)
        raise


async def save_upload(host_id: str, relative: str, chunks: AsyncIterator[bytes], policy: str = file_tree.KEEP) -> str:
    target = _named(relative)
    async with session(host_id) as sftp:
        landed = await remote_storage.landing(_Host(sftp), target, policy)
        if landed is None:
            return _relative(target)
        await write(sftp, landed, chunks, await _attrs(sftp, landed) is None)
    return _relative(landed)


async def create_folder(host_id: str, relative: str) -> None:
    path = _named(relative)
    async with session(host_id) as sftp:
        await remote_storage.ensure_free(_Host(sftp), path)
        await sftp.mkdir(path)


async def rename(host_id: str, relative: str, name: str) -> None:
    path = _named(relative)
    target = _named(posixpath.join(posixpath.dirname(path), name))
    async with session(host_id) as sftp:
        host = _Host(sftp)
        await remote_storage.ensure_present(host, path)
        if target.lower() != path.lower():
            await remote_storage.ensure_free(host, target)
        await sftp.rename(path, target)


def shown(relative: str) -> str:
    path = located(relative)
    return path[1:].replace("/", "\\") if _DRIVE.fullmatch(path[1:3]) else path


def absolute_paths(relatives: list[str]) -> list[str]:
    return [shown(relative) for relative in relatives]


async def delete(host_id: str, relatives: list[str]) -> None:
    targets = [_named(relative) for relative in relatives]
    async with session(host_id) as sftp:
        host = _Host(sftp)
        for target in targets:
            await host.remove(target)


async def _sources(sftp: asyncssh.SFTPClient, relatives: list[str], dest: str) -> tuple[_Host, list[str], str]:
    host, folder = _Host(sftp), located(dest)
    if not await sftp.isdir(folder):
        raise SshError(INVALID, dest)
    return host, await remote_storage.sources(host, [_named(relative) for relative in relatives], folder), folder


async def transfer_clashes(host_id: str, relatives: list[str], dest: str) -> list[str]:
    async with session(host_id) as sftp:
        return await file_tree.transfer_clashes(*await _sources(sftp, relatives, dest))


async def transfer(host_id: str, relatives: list[str], dest: str, policy: str, move: bool) -> int:
    async with session(host_id) as sftp:
        return await file_tree.transfer(*await _sources(sftp, relatives, dest), policy, move)
