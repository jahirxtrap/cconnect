"""SSH connections the server opens to its saved hosts, through a VPN's proxy when one is set."""

import asyncio
import re
import socket
import warnings
from typing import Callable, Optional

from cryptography.utils import CryptographyDeprecationWarning

from core.ports import LOOPBACK

with warnings.catch_warnings():
    warnings.simplefilter("ignore", CryptographyDeprecationWarning)
    import asyncssh

DEFAULT_PORT = 22
CONNECT_SECONDS = 15
KEEPALIVE_SECONDS = 30
TERM = "xterm-256color"

MISSING = "missing"
INVALID = "invalid"
NOT_ALLOWED = "not_allowed"
CONNECT_FAILED = "connect"
AUTH_FAILED = "auth"
HOST_KEY_CHANGED = "host_key"
PROXY_FAILED = "proxy"

_SOCKS_VERSION = 5
_SOCKS_CONNECT = 1
_SOCKS_DOMAIN = 3
_SOCKS_ADDRESS_SIZES = {1: 4, 4: 16}
_PROBE_COMMAND = "sh -c 'uname -s 2>/dev/null; cat /etc/os-release /etc/lsb-release /etc/system-release 2>/dev/null'"
_PROBE_SECONDS = 10
_OS_PREFIXES = ("ID=", "DISTRIB_ID=")
_OS_ID = re.compile(r"[a-z0-9._-]{1,32}")
_WINDOWS = "windows"
_LINUX = "linux"


class SshError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


def _exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise SshError(PROXY_FAILED, "the VPN proxy closed the connection")
        data += chunk
    return data


def _through_socks(proxy_port: int, host: str, port: int) -> socket.socket:
    """A socket connected to host:port through a SOCKS5 proxy on loopback, without authentication."""
    sock = socket.create_connection((LOOPBACK, proxy_port), CONNECT_SECONDS)
    try:
        sock.sendall(bytes([_SOCKS_VERSION, 1, 0]))
        if _exact(sock, 2) != bytes([_SOCKS_VERSION, 0]):
            raise SshError(PROXY_FAILED, "the VPN proxy refused the handshake")
        name = host.encode("idna")
        sock.sendall(bytes([_SOCKS_VERSION, _SOCKS_CONNECT, 0, _SOCKS_DOMAIN, len(name)]) + name + port.to_bytes(2, "big"))
        reply = _exact(sock, 4)
        if reply[1] != 0:
            raise SshError(PROXY_FAILED, f"the VPN could not reach {host}:{port} (SOCKS error {reply[1]})")
        bound = _exact(sock, 1)[0] if reply[3] == _SOCKS_DOMAIN else _SOCKS_ADDRESS_SIZES.get(reply[3], 0)
        _exact(sock, bound + 2)
        sock.settimeout(None)
        return sock
    except BaseException:
        sock.close()
        raise


def _pattern(host: str, port: int) -> str:
    return host if port == DEFAULT_PORT else f"[{host}]:{port}"


def _options(target: dict, key: Optional[asyncssh.SSHKey]) -> dict:
    known = asyncssh.import_known_hosts(f"{_pattern(target['host'], target['port'])} {target['host_key']}\n") if target.get("host_key") else None
    return {
        "username": target["user"],
        "password": target.get("password") or None,
        "client_keys": [key] if key is not None else None,
        "agent_path": None,
        "config": None,
        "known_hosts": known,
        "connect_timeout": CONNECT_SECONDS,
        "keepalive_interval": KEEPALIVE_SECONDS,
    }


async def _socket(target: dict, proxy_port: Optional[int]) -> Optional[socket.socket]:
    if proxy_port is None:
        return None
    try:
        return await asyncio.to_thread(_through_socks, proxy_port, target["host"], target["port"])
    except OSError as exc:
        raise SshError(PROXY_FAILED, str(exc)) from exc


async def _presented(target: dict, proxy_port: Optional[int]) -> str:
    try:
        found = await asyncssh.get_server_host_key(target["host"], target["port"], sock=await _socket(target, proxy_port), config=None)
    except (OSError, asyncssh.Error, SshError):
        return ""
    return found.get_fingerprint() if found is not None else ""


async def connect(
    target: dict,
    key: Optional[asyncssh.SSHKey],
    proxy_port: Optional[int],
    trusted: Callable[[str], None],
) -> asyncssh.SSHClientConnection:
    """Signs in to a host, trusting the key it presents the first time and only that key afterwards."""
    try:
        connection = await asyncssh.connect(target["host"], target["port"], sock=await _socket(target, proxy_port), **_options(target, key))
    except asyncssh.HostKeyNotVerifiable as exc:
        raise SshError(HOST_KEY_CHANGED, await _presented(target, proxy_port)) from exc
    except asyncssh.PermissionDenied as exc:
        raise SshError(AUTH_FAILED, str(exc)) from exc
    except (OSError, asyncssh.Error) as exc:
        raise SshError(CONNECT_FAILED, str(exc) or type(exc).__name__) from exc
    if not target.get("host_key"):
        presented = connection.get_server_host_key()
        if presented is not None:
            trusted(presented.export_public_key().decode().strip())
    return connection


def _os_of_banner(version: str) -> Optional[str]:
    return _WINDOWS if _WINDOWS in version.lower() else None


def _os_of(text: str) -> Optional[str]:
    if not text.strip():
        return _WINDOWS
    upper = text.upper()
    if "DARWIN" in upper:
        return "macos"
    if any(marker in upper for marker in ("MINGW", "MSYS", "CYGWIN")):
        return _WINDOWS
    for line in text.splitlines():
        stripped = line.strip()
        for prefix in _OS_PREFIXES:
            name = stripped[len(prefix):].strip('"').strip().lower() if stripped.startswith(prefix) else ""
            if name:
                return name if _OS_ID.fullmatch(name) else _LINUX
    return _LINUX if "LINUX" in upper else None


async def probe_os(connection: asyncssh.SSHClientConnection) -> Optional[str]:
    """The host's system, from its SSH banner when it names Windows, else from a POSIX command."""
    named = _os_of_banner(connection.get_extra_info("server_version") or "")
    if named:
        return named
    try:
        result = await connection.run(_PROBE_COMMAND, check=False, timeout=_PROBE_SECONDS)
    except (OSError, asyncssh.Error):
        return None
    output = result.stdout if isinstance(result.stdout, str) else ""
    return _os_of(output)


def generate_key(name: str) -> tuple[str, str, str]:
    """A new Ed25519 key: its algorithm, its public half in OpenSSH format and its private half."""
    key = asyncssh.generate_private_key("ssh-ed25519", comment=name)
    return key.get_algorithm(), key.export_public_key().decode().strip(), key.export_private_key().decode()


def loaded_key(private_key: str) -> asyncssh.SSHKey:
    return asyncssh.import_private_key(private_key)
