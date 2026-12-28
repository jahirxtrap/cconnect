"""SSH connections the server opens to its saved hosts, through a VPN's proxy when one is set."""

import re
import socket
import warnings
from collections.abc import Callable

from cryptography.utils import CryptographyDeprecationWarning
from python_socks import ProxyError, ProxyType
from python_socks.async_.asyncio import Proxy

from core.ports import LOOPBACK

with warnings.catch_warnings():
    warnings.simplefilter("ignore", CryptographyDeprecationWarning)
    import asyncssh

DEFAULT_PORT = 22
CONNECT_SECONDS = 15
KEEPALIVE_SECONDS = 30
OLD_RSA = "ssh-rsa"
TERM = "xterm-256color"

MISSING = "missing"
INVALID = "invalid"
NOT_KEY = "not_key"
PASSPHRASE = "passphrase"
NOT_ALLOWED = "not_allowed"
CONNECT_FAILED = "connect"
AUTH_FAILED = "auth"
HOST_KEY_CHANGED = "host_key"
PROXY_FAILED = "proxy"

WINDOWS = "windows"
MACOS = "macos"

_PROBE_PASSPHRASE = "probe"
_PROBE_COMMAND = "sh -c 'uname -s 2>/dev/null; cat /etc/os-release /etc/lsb-release /etc/system-release 2>/dev/null'"
_PROBE_SECONDS = 10
_OS_PREFIXES = ("ID=", "DISTRIB_ID=")
_OS_ID = re.compile(r"[a-z0-9._-]{1,32}")
_LINUX = "linux"


class SshError(Exception):
    def __init__(self, reason: str, detail: str = "", offered: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail
        self.offered = offered


def _pattern(host: str, port: int) -> str:
    return host if port == DEFAULT_PORT else f"[{host}]:{port}"


def _options(target: dict, key: asyncssh.SSHKey | None) -> dict:
    known = asyncssh.import_known_hosts(f"{_pattern(target['host'], target['port'])} {target['host_key']}\n") if target.get("host_key") else None
    return {
        "username": target["user"],
        "password": target.get("password") or None,
        "client_keys": [key] if key is not None else None,
        "agent_path": None,
        "config": None,
        "known_hosts": known,
        "server_host_key_algs": f"+{OLD_RSA}",
        "connect_timeout": CONNECT_SECONDS,
        "keepalive_interval": KEEPALIVE_SECONDS,
    }


async def _socket(target: dict, proxy_port: int | None) -> socket.socket | None:
    if proxy_port is None:
        return None
    proxy = Proxy(ProxyType.SOCKS5, LOOPBACK, proxy_port, rdns=True)
    try:
        return await proxy.connect(target["host"], target["port"], timeout=CONNECT_SECONDS)
    except (ProxyError, OSError) as exc:
        raise SshError(PROXY_FAILED, str(exc)) from exc


def _line(key: asyncssh.SSHKey) -> str:
    return key.export_public_key().decode().strip()


async def _key_changed(target: dict, proxy_port: int | None) -> SshError:
    """What says a host changed its key, with the fingerprint and the key it presents now."""
    try:
        found = await asyncssh.get_server_host_key(
            target["host"], target["port"], sock=await _socket(target, proxy_port), server_host_key_algs=f"+{OLD_RSA}", config=None
        )
    except (OSError, asyncssh.Error, SshError):
        found = None
    return SshError(HOST_KEY_CHANGED, found.get_fingerprint(), _line(found)) if found is not None else SshError(HOST_KEY_CHANGED)


async def _sign_in(target: dict, key: asyncssh.SSHKey | None, proxy_port: int | None) -> asyncssh.SSHClientConnection:
    async def dial(**signing: str) -> asyncssh.SSHClientConnection:
        return await asyncssh.connect(target["host"], target["port"], sock=await _socket(target, proxy_port), **_options(target, key), **signing)

    try:
        return await dial()
    except asyncssh.PermissionDenied:
        if key is None or key.get_algorithm() != OLD_RSA:
            raise
        return await dial(pubkey_signature_algs=f"^{OLD_RSA}")


async def connect(
    target: dict,
    key: asyncssh.SSHKey | None,
    proxy_port: int | None,
    trusted: Callable[[str], None],
) -> asyncssh.SSHClientConnection:
    """Signs in to a host, trusting the key it presents the first time and only that key afterwards."""
    try:
        connection = await _sign_in(target, key, proxy_port)
    except asyncssh.HostKeyNotVerifiable as exc:
        raise await _key_changed(target, proxy_port) from exc
    except asyncssh.PermissionDenied as exc:
        raise SshError(AUTH_FAILED, str(exc)) from exc
    except (OSError, asyncssh.Error) as exc:
        raise SshError(CONNECT_FAILED, str(exc) or type(exc).__name__) from exc
    if not target.get("host_key"):
        presented = connection.get_server_host_key()
        if presented is not None:
            trusted(_line(presented))
    return connection


def _os_of_banner(version: str) -> str | None:
    return WINDOWS if WINDOWS in version.lower() else None


def _os_of(text: str) -> str | None:
    if not text.strip():
        return WINDOWS
    upper = text.upper()
    if "DARWIN" in upper:
        return MACOS
    if any(marker in upper for marker in ("MINGW", "MSYS", "CYGWIN")):
        return WINDOWS
    for line in text.splitlines():
        stripped = line.strip()
        for prefix in _OS_PREFIXES:
            name = stripped[len(prefix):].strip('"').strip().lower() if stripped.startswith(prefix) else ""
            if name:
                return name if _OS_ID.fullmatch(name) else _LINUX
    return _LINUX if "LINUX" in upper else None


async def probe_os(connection: asyncssh.SSHClientConnection) -> str | None:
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


def _encrypted(private_key: str) -> bool:
    try:
        asyncssh.import_private_key(private_key, _PROBE_PASSPHRASE)
    except asyncssh.KeyEncryptionError:
        return True
    except asyncssh.KeyImportError:
        return False
    return False


def imported_key(private_key: str, passphrase: str) -> tuple[str, str, str, str]:
    """An existing private key: its algorithm, public half, private half without passphrase and comment."""
    try:
        key = asyncssh.import_private_key(private_key, passphrase or None)
    except asyncssh.KeyEncryptionError as exc:
        raise SshError(PASSPHRASE) from exc
    except asyncssh.KeyImportError as exc:
        raise SshError(PASSPHRASE if not passphrase and _encrypted(private_key) else NOT_KEY) from exc
    return key.get_algorithm(), key.export_public_key().decode().strip(), key.export_private_key().decode(), key.get_comment() or ""
