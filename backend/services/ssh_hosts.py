"""SSH hosts saved on the server and what runs on them: commands, terminals and tunnels."""

import asyncio
import queue
import uuid
from collections.abc import AsyncIterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from core.db import Session
from core.models import SshHost
from core.ports import LOOPBACK
from services import ssh, ssh_keys, terminal, vpns
from services.ssh import DEFAULT_PORT, INVALID, MISSING, NOT_ALLOWED, PROXY_FAILED, SshError, asyncssh

PASSWORD = "password"
KEY = "key"
CLAUDE = "claude"
USER = "user"

MAX_PORT = 65535
OUTPUT_CHARS = 30_000
STDOUT = "stdout"
STDERR = "stderr"
_READ_SIZE = 65536


def _announce() -> None:
    from services import connections

    connections.hub.changed()


def _entry(row: SshHost) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "host": row.host,
        "port": row.port,
        "user": row.user,
        "auth": KEY if row.key_id else PASSWORD,
        "key_id": row.key_id,
        "vpn_id": row.vpn_id,
        "claude": row.claude,
        "os": row.os,
    }


def _required(row: Optional[SshHost], host_id: str) -> SshHost:
    if row is None:
        raise SshError(MISSING, host_id)
    return row


def listed() -> list[dict]:
    with Session() as session:
        return [_entry(row) for row in session.query(SshHost).order_by(SshHost.name).all()]


def find(host_id: str) -> dict:
    with Session() as session:
        return _entry(_required(session.get(SshHost, host_id), host_id))


def password(host_id: str) -> Optional[str]:
    with Session() as session:
        return _required(session.get(SshHost, host_id), host_id).password


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _port(value: Any) -> int:
    try:
        number = int(value) if value not in (None, "") else DEFAULT_PORT
    except (TypeError, ValueError) as exc:
        raise SshError(INVALID, "port") from exc
    if not 0 < number <= MAX_PORT:
        raise SshError(INVALID, "port")
    return number


def _accepted(host_id: str, trust: bool | str | None) -> Optional[str]:
    """The key a host offered last, when that is the one the person accepts."""
    fingerprint, key = _offered.get(host_id, ("", ""))
    return key or None if trust is True or (trust and trust == fingerprint) else None


def save(fields: dict) -> dict:
    """Adds a host or changes one: a password replaces its key and a key its password."""
    host, user = _text(fields.get("host")), _text(fields.get("user"))
    if not host or not user:
        raise SshError(INVALID, "host" if not host else "user")
    key_id = _text(fields.get("key_id")) or None
    if key_id is not None and not ssh_keys.exists(key_id):
        raise SshError(INVALID, key_id)
    vpn_id = _text(fields.get("vpn_id")) or None
    host_id = _text(fields.get("id")) or uuid.uuid4().hex
    given = fields.get("password")
    with Session() as session:
        row = session.get(SshHost, host_id)
        if row is None:
            row = SshHost(id=host_id, created_at=datetime.now(timezone.utc))
            session.add(row)
        moved = (row.host, row.port, row.user) != (host, _port(fields.get("port")), user)
        row.name = _text(fields.get("name")) or host
        row.host, row.port, row.user = host, _port(fields.get("port")), user
        row.key_id, row.vpn_id = key_id, vpn_id
        row.password = None if key_id else (given if isinstance(given, str) and given else row.password)
        if not row.key_id and not row.password:
            raise SshError(INVALID, PASSWORD)
        row.claude = fields.get(CLAUDE) is not False
        accepted = _accepted(host_id, fields.get("trust"))
        if moved or accepted:
            row.host_key, row.os = None if moved else accepted, None
        row.updated_at = datetime.now(timezone.utc)
        session.commit()
        entry = _entry(row)
    _forget_connection(host_id)
    _announce()
    return entry


def remove(host_id: str) -> None:
    with Session() as session:
        session.delete(_required(session.get(SshHost, host_id), host_id))
        session.commit()
    _forget_connection(host_id)
    _announce()


def _snapshot(host_id: str) -> dict:
    with Session() as session:
        row = _required(session.get(SshHost, host_id), host_id)
        return {**_entry(row), "password": row.password, "host_key": row.host_key}


def _remember(host_id: str, field: str, value: str) -> None:
    with Session() as session:
        row = session.get(SshHost, host_id)
        if row is not None:
            setattr(row, field, value)
            session.commit()
    _announce()


_pool: dict[str, tuple[asyncssh.SSHClientConnection, asyncio.AbstractEventLoop]] = {}
_locks: dict[str, asyncio.Lock] = {}
_probe_closed: set[str] = set()
_offered: dict[str, tuple[str, str]] = {}


def _forget_connection(host_id: str) -> None:
    _probe_closed.discard(host_id)
    _offered.pop(host_id, None)
    held = _pool.pop(host_id, None)
    if held is not None:
        connection, loop = held
        loop.call_soon_threadsafe(connection.close)


async def _proxy(vpn_id: Optional[str]) -> Optional[int]:
    if vpn_id is None:
        return None
    try:
        return await asyncio.to_thread(vpns.connect, vpn_id)
    except vpns.VpnError as exc:
        raise SshError(PROXY_FAILED, exc.detail or exc.reason) from exc
    finally:
        _announce()


async def connection(host_id: str, for_claude: bool) -> asyncssh.SSHClientConnection:
    """The open connection to a host, made the first time it is needed and shared afterwards."""
    async with _locks.setdefault(host_id, asyncio.Lock()):
        target = await asyncio.to_thread(_snapshot, host_id)
        if for_claude and not target[CLAUDE]:
            raise SshError(NOT_ALLOWED, target["name"])
        if for_claude and target["vpn_id"] and not await asyncio.to_thread(vpns.allowed, target["vpn_id"]):
            raise SshError(NOT_ALLOWED, f"the VPN of {target['name']}")
        held = _pool.get(host_id)
        if held is not None and not held[0].is_closed():
            return held[0]
        key = await asyncio.to_thread(ssh_keys.private, target["key_id"])

        def trusted(presented: str) -> None:
            target["host_key"] = presented
            _remember(host_id, "host_key", presented)

        async def opening() -> asyncssh.SSHClientConnection:
            try:
                return await ssh.connect(target, key, await _proxy(target["vpn_id"]), trusted)
            except SshError as exc:
                if exc.offered:
                    _offered[host_id] = (exc.detail, exc.offered)
                raise

        opened = await opening()
        if target["os"] is None and host_id not in _probe_closed:
            found = await ssh.probe_os(opened)
            if found:
                await asyncio.to_thread(_remember, host_id, "os", found)
            if opened.is_closed():
                _probe_closed.add(host_id)
                opened = await opening()
        _pool[host_id] = (opened, asyncio.get_running_loop())
        return opened


class Command:
    def __init__(self, host_id: str, command: str, limit: int = OUTPUT_CHARS):
        self.exit_status: Optional[int] = None
        self.printed = {STDOUT: "", STDERR: ""}
        self._host_id = host_id
        self._command = command
        self._limit = limit
        self._process: Optional[asyncssh.SSHClientProcess] = None

    async def start(self, given: str = "") -> None:
        opened = await connection(self._host_id, True)
        try:
            self._process = await opened.create_process(self._command, errors="replace")
            self._process.stdin.write(given)
            self._process.stdin.write_eof()
        except (OSError, asyncssh.Error) as exc:
            raise SshError(ssh.CONNECT_FAILED, str(exc)) from exc

    async def _keep(self, stream: str) -> None:
        async for chunk in self.chunks(stream):
            self.printed[stream] = (self.printed[stream] + chunk)[-self._limit:]

    async def chunks(self, stream: str) -> AsyncIterator[str]:
        try:
            while chunk := await getattr(self._process, stream).read(_READ_SIZE):
                yield chunk
        except (OSError, asyncssh.Error) as exc:
            raise SshError(ssh.CONNECT_FAILED, str(exc)) from exc

    async def finish(self) -> None:
        try:
            await asyncio.gather(self._keep(STDOUT), self._keep(STDERR))
            await self.ended()
        finally:
            self.stop()

    async def ended(self) -> None:
        await self._process.wait_closed()
        self.exit_status = self._process.exit_status
        if self.exit_status is None:
            raise SshError(ssh.CONNECT_FAILED, "the connection was lost before the command ended")

    def stop(self) -> None:
        if self._process is None or self.exit_status is not None:
            return
        with suppress(OSError):
            self._process.terminate()
        self._process.close()


class _RemoteShell:
    """An SSH session shaped like the pseudo-terminal process the terminal service reads and writes."""

    pid = None

    def __init__(self, process: asyncssh.SSHClientProcess) -> None:
        self._process = process
        self._loop = asyncio.get_running_loop()
        self._chunks: queue.Queue = queue.Queue()
        self._status: Optional[int] = None
        self._loop.create_task(self._pump())

    async def _pump(self) -> None:
        with suppress(OSError, asyncssh.Error):
            while True:
                data = await self._process.stdout.read(_READ_SIZE)
                if not data:
                    break
                self._chunks.put(data)
        self._status = self._process.exit_status
        self._chunks.put(None)

    def read(self, _size: int) -> bytes:
        chunk = self._chunks.get()
        if chunk is None:
            self._chunks.put(None)
            raise EOFError
        return chunk

    def write(self, data: Any) -> None:
        payload = data.encode("utf-8") if isinstance(data, str) else data
        self._loop.call_soon_threadsafe(self._process.stdin.write, payload)

    def setwinsize(self, rows: int, cols: int) -> None:
        self._loop.call_soon_threadsafe(self._process.change_terminal_size, cols, rows)

    def terminate(self, force: bool = False) -> None:
        self._loop.call_soon_threadsafe(self._process.close)

    def wait(self) -> Optional[int]:
        return self._status


async def open_terminal(host_id: str, cols: int, rows: int) -> dict:
    opened = await connection(host_id, False)
    target = await asyncio.to_thread(find, host_id)
    size = (cols or terminal.DEFAULT_COLS, rows or terminal.DEFAULT_ROWS)
    try:
        process = await opened.create_process(term_type=ssh.TERM, term_size=size, encoding=None)
    except (OSError, asyncssh.Error) as exc:
        raise SshError(ssh.CONNECT_FAILED, str(exc)) from exc
    address = f"{target['user']}@{target['host']}"
    return terminal.listed(terminal.remote(target["name"], ["ssh", address], _RemoteShell(process), *size))


@dataclass
class Forward:
    id: str
    host_id: str
    target_host: str
    target_port: int
    port: int
    opened_by: str
    listener: Any
    connection: asyncssh.SSHClientConnection
    loop: asyncio.AbstractEventLoop


_forwards: dict[str, Forward] = {}


def _alive(forward: Forward) -> bool:
    return not forward.connection.is_closed()


def forwards() -> list[dict]:
    for gone in [key for key, forward in _forwards.items() if not _alive(forward)]:
        _forwards.pop(gone)
    return [
        {"id": item.id, "host_id": item.host_id, "host": item.target_host, "port": item.target_port, "local": item.port, "opened_by": item.opened_by}
        for item in _forwards.values()
    ]


async def forward(host_id: str, target_host: str, target_port: int, local_port: int, opened_by: str) -> dict:
    """Opens a port on the server's loopback that reaches target_host:target_port from the host."""
    opened = await connection(host_id, opened_by == CLAUDE)
    try:
        listener = await opened.forward_local_port(LOOPBACK, local_port, target_host or "localhost", target_port)
    except (OSError, asyncssh.Error) as exc:
        raise SshError(ssh.CONNECT_FAILED, str(exc)) from exc
    made = Forward(
        uuid.uuid4().hex[:12], host_id, target_host or "localhost", target_port, listener.get_port(), opened_by, listener, opened, asyncio.get_running_loop()
    )
    _forwards[made.id] = made
    _announce()
    return next(item for item in forwards() if item["id"] == made.id)


def close_forward(forward_id: str) -> bool:
    found = _forwards.pop(forward_id, None)
    if found is None:
        return False
    found.loop.call_soon_threadsafe(found.listener.close)
    _announce()
    return True
