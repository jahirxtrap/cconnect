"""WireGuard VPNs the server joins through wireproxy, and the system's own VPNs, read only."""

import hashlib
import io
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psutil

from core import paths, process_job
from core.db import Session
from core.models import SshHost, Vpn
from core.packages import NO_WINDOW
from core.ports import LOOPBACK, free_port, listening
from core.slugs import slug, unique
from services import project_files

MISSING = "missing"
INVALID = "invalid"
MAX_CONFIG_BYTES = 16384
TOOL_MISSING = "tools"
DOWNLOAD_FAILED = "install"
START_FAILED = "start"

WIREPROXY = "wireproxy"
WIREGUARD = "WireGuard"
OPENVPN = "OpenVPN"

_CATALOG = json.loads(paths.CONNECTION_TOOLS_FILE.read_text(encoding="utf-8"))[WIREPROXY]
_MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64", "armv7l": "arm", "armv6l": "arm"}
_ARCHIVE: Optional[dict] = _CATALOG["archives"].get(sys.platform, {}).get(_MACHINES.get(platform.machine().lower(), ""))
_FOLDER = paths.CONNECTION_TOOLS_DIR / f"{_CATALOG['folder']}-{_CATALOG['version']}"
_WINDOWS = sys.platform == "win32"
_MACOS = sys.platform == "darwin"
_DOWNLOAD_TIMEOUT = 300
_START_SECONDS = 15
_STEP_SECONDS = 0.1
_PROBE_SECONDS = 0.2
_STOP_SECONDS = 5
_COMMAND_SECONDS = 10
_ERROR_CHARS = 600
_EXECUTABLE_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH

_SECTION = re.compile(r"^\s*\[(\w+)\]\s*$")
_SETTING = re.compile(r"^\s*(\w+)\s*=\s*(.*?)\s*$")
_REQUIRED = {"Interface": ("PrivateKey", "Address"), "Peer": ("PublicKey", "Endpoint")}
_SYSTEM_KINDS = (
    (re.compile(r"wireguard|^wg\d*$|nordlynx|mullvad", re.I), WIREGUARD),
    (re.compile(r"openvpn|tap-windows|ovpn|data channel offload|^tun\d+$|^tap\d+$", re.I), OPENVPN),
    (re.compile(r"^ppp\d+$|ipsec|anyconnect|globalprotect|fortinet|forticlient|pangp|cisco", re.I), "VPN"),
)
_NM_VPN_TYPES = {"vpn", "wireguard"}
_NM_SERVICES = {"openvpn": OPENVPN, "wireguard": WIREGUARD, "openconnect": "OpenConnect", "l2tp": "L2TP", "pptp": "PPTP", "strongswan": "IPsec", "libreswan": "IPsec"}
_SCUTIL_ENTRY = re.compile(r"\((?P<state>[^)]+)\).*?\"(?P<name>[^\"]+)\"\s*\[(?P<kind>[^\]]+)\]")


class VpnError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


@dataclass
class _Running:
    process: subprocess.Popen
    port: int


_running: dict[str, _Running] = {}


def wireproxy_path() -> Optional[Path]:
    candidate = _FOLDER / _ARCHIVE["executable"] if _ARCHIVE else None
    return candidate if candidate and candidate.is_file() else None


def tools() -> dict:
    return {"supported": _ARCHIVE is not None, "installed": wireproxy_path() is not None, "download": (_ARCHIVE or {}).get("size", 0)}


def install_tools() -> None:
    if _ARCHIVE is None:
        raise VpnError(DOWNLOAD_FAILED, f"no {WIREPROXY} build for {sys.platform} {platform.machine()}")
    try:
        with urllib.request.urlopen(_ARCHIVE["url"], timeout=_DOWNLOAD_TIMEOUT) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != _ARCHIVE["sha256"]:
            raise VpnError(DOWNLOAD_FAILED, f"{_ARCHIVE['url']} does not match its checksum")
        _FOLDER.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            member = archive.getmember(_ARCHIVE["executable"])
            (_FOLDER / member.name).write_bytes(archive.extractfile(member).read())
    except (urllib.error.URLError, OSError, tarfile.TarError, KeyError) as exc:
        raise VpnError(DOWNLOAD_FAILED, str(exc)) from exc
    executable = _FOLDER / _ARCHIVE["executable"]
    if not _WINDOWS:
        executable.chmod(executable.stat().st_mode | _EXECUTABLE_BITS)


def _sections(config: str) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    current: Optional[dict[str, str]] = None
    for line in config.splitlines():
        text = line.split("#", 1)[0]
        if not text.strip():
            continue
        header = _SECTION.match(text)
        if header:
            current = found.setdefault(header.group(1), {})
            continue
        setting = _SETTING.match(text)
        if setting is None or current is None:
            raise VpnError(INVALID, line.strip())
        current.setdefault(setting.group(1), setting.group(2))
    return found


def _checked(config: str) -> str:
    """The configuration as given: an [Interface] and a [Peer], nothing that opens a port."""
    sections = _sections(config)
    extra = sorted(set(sections) - set(_REQUIRED))
    if extra:
        raise VpnError(INVALID, ", ".join(f"[{name}]" for name in extra))
    for section, keys in _REQUIRED.items():
        missing = [key for key in keys if not sections.get(section, {}).get(key)]
        if missing:
            raise VpnError(INVALID, ", ".join(f"[{section}] {key}" for key in missing))
    return config.strip() + "\n"


def config_at(path: str) -> str:
    """The WireGuard configuration in a file on the server or in Shared, only when it is one."""
    direct = Path(path).expanduser()
    try:
        file = direct if direct.is_absolute() else project_files.located(None, path, True)
    except ValueError as exc:
        raise VpnError(INVALID, path) from exc
    try:
        if file is None or not file.is_file() or file.stat().st_size > MAX_CONFIG_BYTES:
            raise VpnError(INVALID, path)
        return _checked(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        raise VpnError(MISSING, path)


def _address(config: str) -> Optional[str]:
    with suppress(VpnError):
        value = _sections(config).get("Interface", {}).get("Address", "")
        return value.split(",")[0].split("/")[0].strip() or None
    return None


def _alive(vpn_id: str) -> Optional[_Running]:
    running = _running.get(vpn_id)
    if running is not None and running.process.poll() is None:
        return running
    _running.pop(vpn_id, None)
    return None


def _entry(row: Vpn) -> dict:
    return {"id": row.id, "name": row.name, "address": _address(row.config), "claude": row.claude, "connected": _alive(row.id) is not None}


def _required(row: Optional[Vpn], vpn_id: str) -> Vpn:
    if row is None:
        raise VpnError(MISSING, vpn_id)
    return row


def listed() -> list[dict]:
    with Session() as session:
        return [_entry(row) for row in session.query(Vpn).order_by(Vpn.name).all()]


def find(vpn_id: str) -> dict:
    with Session() as session:
        return _entry(_required(session.get(Vpn, vpn_id), vpn_id))


def _name(name: str) -> str:
    clean = name.strip()
    if not clean:
        raise VpnError(INVALID, "name")
    return clean


def add(name: str, config: str, claude: bool) -> dict:
    checked = _checked(config)
    with Session() as session:
        row = Vpn(id=unique(slug(_name(name)) or WIREPROXY, {item for (item,) in session.query(Vpn.id)}), name=_name(name), config=checked, claude=claude)
        session.add(row)
        session.commit()
        return _entry(row)


def update(vpn_id: str, name: str, config: Optional[str], claude: bool) -> dict:
    with Session() as session:
        row = _required(session.get(Vpn, vpn_id), vpn_id)
        row.name = _name(name)
        row.claude = claude
        if config is not None and config.strip():
            checked = _checked(config)
            if checked != row.config:
                row.config = checked
                disconnect(vpn_id)
        session.commit()
        return _entry(row)


def remove(vpn_id: str) -> None:
    disconnect(vpn_id)
    with Session() as session:
        session.delete(_required(session.get(Vpn, vpn_id), vpn_id))
        session.query(SshHost).filter(SshHost.vpn_id == vpn_id).update({SshHost.vpn_id: None})
        session.commit()


def allowed(vpn_id: str) -> bool:
    with Session() as session:
        row = session.get(Vpn, vpn_id)
        return row is not None and row.claude


def _failure(process: subprocess.Popen) -> str:
    with suppress(Exception):
        return (process.stderr.read() or "").strip()[-_ERROR_CHARS:]
    return ""


def connect(vpn_id: str) -> int:
    """Starts the VPN's wireproxy, if it is not running yet, and answers the port of its SOCKS5 proxy."""
    running = _alive(vpn_id)
    if running is not None:
        return running.port
    executable = wireproxy_path()
    if executable is None:
        raise VpnError(TOOL_MISSING)
    with Session() as session:
        config = _required(session.get(Vpn, vpn_id), vpn_id).config
    port = free_port()
    paths.CONNECTION_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    handle, file = tempfile.mkstemp(suffix=".conf", dir=paths.CONNECTION_TOOLS_DIR)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as written:
            written.write(f"{config}\n[Socks5]\nBindAddress = {LOOPBACK}:{port}\n")
        process = subprocess.Popen(
            [str(executable), "-s", "-c", file],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
        )
        process_job.tie(process.pid)
        deadline = time.monotonic() + _START_SECONDS
        while process.poll() is None and time.monotonic() < deadline and not listening(port, _PROBE_SECONDS):
            time.sleep(_STEP_SECONDS)
    finally:
        with suppress(OSError):
            os.remove(file)
    if process.poll() is not None or not listening(port, _PROBE_SECONDS):
        process.kill()
        raise VpnError(START_FAILED, _failure(process))
    _running[vpn_id] = _Running(process, port)
    return port


def disconnect(vpn_id: str) -> None:
    running = _running.pop(vpn_id, None)
    if running is None or running.process.poll() is not None:
        return
    running.process.terminate()
    try:
        running.process.wait(_STOP_SECONDS)
    except subprocess.TimeoutExpired:
        running.process.kill()


def proxy_port(vpn_id: str) -> Optional[int]:
    running = _alive(vpn_id)
    return running.port if running is not None else None


def _run(args: list[str]) -> str:
    if shutil.which(args[0]) is None:
        return ""
    try:
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_COMMAND_SECONDS, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _kind_of(name: str) -> Optional[str]:
    return next((kind for pattern, kind in _SYSTEM_KINDS if pattern.search(name)), None)


def _adapters() -> list[dict]:
    """VPN adapters by kind, one row each, connected when any of them is up."""
    try:
        stats = psutil.net_if_stats()
    except OSError:
        return []
    kinds: dict[str, bool] = {}
    for name, stat_row in stats.items():
        kind = _kind_of(name)
        if kind is not None:
            kinds[kind] = kinds.get(kind, False) or stat_row.isup
    return [{"name": kind, "kind": kind, "connected": up} for kind, up in kinds.items()]


def _network_manager() -> list[dict]:
    found = []
    for line in _run(["nmcli", "-t", "-f", "NAME,TYPE,ACTIVE", "connection", "show"]).splitlines():
        name, _, rest = line.rpartition(":")
        name, _, kind = name.rpartition(":")
        if kind not in _NM_VPN_TYPES:
            continue
        plain = name.replace("\\:", ":")
        service = _run(["nmcli", "-g", "vpn.service-type", "connection", "show", plain]) if kind == "vpn" else ""
        label = next((label for key, label in _NM_SERVICES.items() if key in service.lower()), WIREGUARD if kind == "wireguard" else "VPN")
        found.append({"name": plain, "kind": label, "connected": rest == "yes"})
    return found


def _macos() -> list[dict]:
    found = []
    for line in _run(["scutil", "--nc", "list"]).splitlines():
        match = _SCUTIL_ENTRY.search(line)
        if match:
            kind = match.group("kind").split("/")[-1]
            found.append({"name": match.group("name"), "kind": WIREGUARD if "wireguard" in kind.lower() else kind, "connected": match.group("state") == "Connected"})
    return found


def system() -> list[dict]:
    """The system's own VPN connections, which the server only reads: name, kind and whether one is up."""
    if _MACOS:
        return _macos()
    if not _WINDOWS:
        return _network_manager() or _adapters()
    return _adapters()
