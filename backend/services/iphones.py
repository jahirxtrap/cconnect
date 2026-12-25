import asyncio
import hmac
import json
import os
import secrets
import socket
import ssl
import string
import subprocess
import sys
import tempfile
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable, NoReturn, Optional, TypeVar
from urllib.parse import parse_qs, urlsplit

import httpx2

from core import paths
from core.packages import NO_WINDOW
from services import app_store_connect, bridge_pairing, bridge_tls, device_tools, devices, frames, usbmux, wda
from services.devices import UNPAIRED, DeviceError, hub
from services.device_screen import FRAME, STATE
from services.iphone_screen import SIZE_PARAM, IphoneScreen

NETWORK = "network"
UNTRUSTED = "untrusted"
DEVELOPER = "developer"
CONTROL = "control"
TOOLS = "tools"
INSTALLING = "installing"
GO_IOS_FAILED = "go-ios"
WDA_FAILED = "wda"
SIGNING_FAILED = "signing"

WDA_PORT = 8100
MJPEG_PORT = 9100
RUNNER_SUFFIX = ".xctrunner"
XCTEST_CONFIG = "WebDriverAgentRunner.xctest"
READY_MARKER = "ServerURLHere->"
UNPAIRED_MARKER = "is the device paired"
DEVELOPER_MODE_SINCE = 16
AGENT_ENV = {"ENABLE_GO_IOS_AGENT": "user"}

DEVICE_PATH = "/cconnect/device"
SCREEN_PATH = "/cconnect/screen"
CAPTURE_PATH = "/cconnect/capture"
PAIR_PATH = "/cconnect/pair"
PAIR_START_PATH = f"{PAIR_PATH}/start"
PAIR_FINISH_PATH = f"{PAIR_PATH}/finish"
PAKE_HEADER = "X-CConnect-Pake"
SESSION_HEADER = "X-CConnect-Session"
PROOF_HEADER = "X-CConnect-Proof"
LOOPBACK = "127.0.0.1"
EVERYWHERE = "0.0.0.0"
ATTACHED = "Attached"
DETACHED = "Detached"
USB_CONNECTION = "USB"

_RECONNECT_SECONDS = 2
_PROBE_TIMEOUT = 5.0
_READY_DEADLINE = 90.0
_LOG_WINDOW = 3.0
_TAIL_LINES = 20
_SCHEME = "https://"
_KEYSTORE_FILE = "control.p12"
_PROFILE_FILE = "control.mobileprovision"
_HEAD_END = b"\r\n\r\n"
_PIPE_CHUNK = 65536
_ERROR_LEVEL = "ERROR"
_CODE_DIGITS = 6
_PAIR_ATTEMPTS = 5
_TOKEN_BYTES = 32
_SESSION_BYTES = 16
_AUTHORIZATION = b"authorization"
_DEVICE_HEAD = b"HTTP/1.0 200 OK\r\nContent-Type: application/x-ndjson\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n"
_SCREEN_HEAD = b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=cconnect\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n"
_PART_HEAD = "--cconnect\r\nContent-Type: image/jpeg\r\nContent-Length: {}\r\n\r\n"
_PART_END = b"\r\n"
_UNAVAILABLE = b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
_JSON_HEAD = b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n"
_UNAUTHORIZED = b"HTTP/1.0 401 Unauthorized\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
_FORBIDDEN = b"HTTP/1.0 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"

Result = TypeVar("Result")


class NotIphone(Exception):
    pass


@dataclass
class Cable:
    udid: str
    device_id: int
    name: str = ""
    model: str = ""
    version: str = ""
    state: str = devices.BOOTING
    detail: str = ""
    shared: bool = False
    port: Optional[int] = None
    token: str = ""
    certificate: str = ""
    tls: Optional[ssl.SSLContext] = None
    code: str = ""
    misses: int = 0
    locked: bool = False
    pending: Optional[bridge_pairing.Pending] = None
    renewal: Optional[asyncio.TimerHandle] = None
    setup: Optional[asyncio.Task] = None
    runner: Optional[asyncio.subprocess.Process] = None
    bridge: Optional[asyncio.AbstractServer] = None
    connections: set[asyncio.StreamWriter] = field(default_factory=set)
    gone: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class Remote:
    udid: str
    address: str
    name: str
    model: str
    version: str
    token: str
    certificate: str
    task: Optional[asyncio.Task] = None


def _text(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")


def _last_json(output: str) -> object:
    for line in reversed(output.strip().splitlines()):
        with suppress(ValueError):
            return json.loads(line)
    return None


def _failure_text(output: str) -> str:
    lines = output.strip().splitlines()
    for line in reversed(lines):
        with suppress(ValueError):
            entry = json.loads(line)
            if isinstance(entry, dict) and entry.get("level") == _ERROR_LEVEL:
                return str(entry.get("err") or entry.get("msg") or "")
    return lines[-1] if lines else ""


def _major(version: str) -> int:
    head = version.split(".", 1)[0]
    return int(head) if head.isdigit() else 0


def _environment() -> dict[str, str]:
    return {**os.environ, **AGENT_ENV}


async def _spawn(*args: str, merged: bool = False) -> asyncio.subprocess.Process:
    executable = device_tools.go_ios_path()
    if executable is None:
        raise device_tools.ToolsError(device_tools.MISSING)
    paths.IOS_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    return await asyncio.create_subprocess_exec(
        executable, *args,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merged else subprocess.PIPE,
        cwd=paths.IOS_TOOLS_DIR, env=_environment(), creationflags=NO_WINDOW,
    )


async def _go_ios(*args: str) -> tuple[int, str, str]:
    process = await _spawn(*args)
    output, errors = await process.communicate()
    return process.returncode or 0, _text(output), _text(errors)


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    with suppress(OSError, asyncio.IncompleteReadError):
        while chunk := await reader.read(_PIPE_CHUNK):
            writer.write(chunk)
            await writer.drain()
    with suppress(OSError):
        writer.close()


def _request_path(head: bytes) -> str:
    parts = head.split(b"\r\n", 1)[0].split(b" ")
    return _text(parts[1]) if len(parts) > 1 else ""


def _peer_is_local(writer: asyncio.StreamWriter) -> bool:
    peer = writer.get_extra_info("peername")
    return bool(peer) and peer[0] in (LOOPBACK, "::1")


def _header(head: bytes, name: bytes) -> bytes:
    for line in head.split(b"\r\n")[1:]:
        key, _, value = line.partition(b":")
        if key.strip().lower() == name:
            return value.strip()
    return b""


def _header_text(head: bytes, name: str) -> str:
    return _header(head, name.lower().encode()).decode("ascii", errors="replace")


def _pairing_answer(response: httpx2.Response, target: str) -> dict:
    if response.status_code == httpx2.codes.FORBIDDEN:
        raise DeviceError(devices.PAIR_FAILED, target)
    try:
        answer = response.json() if response.status_code == httpx2.codes.OK else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise NotIphone(f"{target}: {response.status_code}")
    return answer


def _authorized(head: bytes, token: str) -> bool:
    return bool(token) and hmac.compare_digest(_header(head, _AUTHORIZATION), f"Bearer {token}".encode())


def _new_code() -> str:
    return "".join(secrets.choice(string.digits) for _ in range(_CODE_DIGITS))


class Iphones:
    def __init__(self):
        self._cables: dict[str, Cable] = {}
        self._ids: dict[int, str] = {}
        self._remotes: dict[str, Remote] = {}
        self._screens: dict[str, IphoneScreen] = {}
        self._listener: Optional[asyncio.Task] = None
        self._failure: Optional[str] = None
        self._signing: Optional[dict] = None
        self._recalled = False

    def start(self) -> None:
        if not self._recalled:
            self._recalled = True
            self._signing = app_store_connect.configured()
            for entry in devices.saved():
                if entry["platform"] == devices.IOS and entry["address"]:
                    asyncio.create_task(self._recall(entry["address"]))
        if (self._listener is None or self._listener.done()) and usbmux.present():
            self._listener = asyncio.create_task(self._listen())
        if not device_tools.ios_missing():
            for cable in self._cables.values():
                if cable.state == TOOLS:
                    self._setup(cable)

    def close(self) -> None:
        if self._listener is not None:
            self._listener.cancel()
        for cable in list(self._cables.values()):
            self._forget_cable(cable)
        for remote in list(self._remotes.values()):
            if remote.task is not None:
                remote.task.cancel()

    def failure(self) -> Optional[str]:
        return self._failure if sys.platform == "win32" else None

    def signing(self) -> Optional[dict]:
        return self._signing

    async def set_signing(self, key_id: str, issuer_id: str, private_key: str) -> None:
        try:
            await app_store_connect.save(key_id, issuer_id, private_key)
        except app_store_connect.AppleError as exc:
            raise DeviceError(SIGNING_FAILED, exc.detail) from exc
        self._signing = await asyncio.to_thread(app_store_connect.configured)
        hub.changed()
        for cable in list(self._cables.values()):
            if cable.state == CONTROL:
                self.prepare(cable.udid)

    async def forget_signing(self) -> None:
        await asyncio.to_thread(app_store_connect.forget)
        self._signing = None
        for cable in self._cables.values():
            if cable.renewal is not None:
                cable.renewal.cancel()
                cable.renewal = None
        hub.changed()

    def owns(self, serial: str) -> bool:
        return serial in self._cables or serial in self._remotes

    def rows(self) -> list[dict]:
        listed = [self._cable_row(cable) for cable in self._cables.values()]
        return listed + [self._remote_row(remote) for remote in self._remotes.values() if remote.udid not in self._cables]

    def _kept(self, udid: str) -> dict:
        return hub.saved_for(udid) or {}

    def _base_row(self, udid: str, name: str, model: str, version: str) -> dict:
        kept = self._kept(udid)
        return {
            "serial": udid,
            "platform": devices.IOS,
            "name": kept.get("name") or name,
            "model": model,
            "version": version,
            "sdk": None,
            "saved": kept.get("id"),
            "avd": None,
        }

    def _cable_row(self, cable: Cable) -> dict:
        offered = f"{socket.gethostname().lower()}:{cable.port}" if cable.shared and cable.port else None
        return {
            **self._base_row(cable.udid, cable.name, cable.model, cable.version),
            "state": cable.state,
            "kind": devices.USB,
            "address": None,
            "shared": cable.shared,
            "share_address": offered,
            "share_code": cable.code if offered else None,
            "detail": cable.detail,
        }

    def _remote_row(self, remote: Remote) -> dict:
        return {
            **self._base_row(remote.udid, remote.name, remote.model, remote.version),
            "state": devices.READY,
            "kind": NETWORK,
            "address": remote.address,
            "shared": False,
            "share_address": None,
            "share_code": None,
            "detail": "",
        }

    async def _listen(self) -> None:
        while True:
            try:
                async for event in usbmux.listen():
                    self._event(event)
            except usbmux.UsbmuxError as exc:
                if exc.detail != self._failure:
                    self._failure = exc.detail
                    hub.changed()
            await asyncio.sleep(_RECONNECT_SECONDS)

    def _setup(self, cable: Cable) -> None:
        cable.state = devices.BOOTING
        cable.setup = asyncio.create_task(self._prepare(cable))

    def _event(self, event: dict) -> None:
        kind = event.get("MessageType")
        device_id = event.get("DeviceID")
        properties = event.get("Properties") or {}
        if kind == ATTACHED and properties.get("ConnectionType") == USB_CONNECTION:
            udid = str(properties.get("SerialNumber") or "")
            self._failure = None
            if udid and udid not in self._cables:
                cable = Cable(udid=udid, device_id=int(device_id))
                self._cables[udid] = cable
                self._ids[int(device_id)] = udid
                self._setup(cable)
        elif kind == DETACHED and device_id in self._ids:
            cable = self._cables.get(self._ids.pop(device_id))
            if cable is not None:
                self._forget_cable(cable)
        hub.changed()

    def _forget_cable(self, cable: Cable) -> None:
        self._cables.pop(cable.udid, None)
        cable.gone.set()
        if cable.setup is not None:
            cable.setup.cancel()
        if cable.renewal is not None:
            cable.renewal.cancel()
        if cable.runner is not None and cable.runner.returncode is None:
            cable.runner.terminate()
        self._close_bridge(cable, everyone=True)
        screen = self._screens.pop(cable.udid, None)
        if screen is not None:
            asyncio.create_task(screen.close())

    async def _prepare(self, cable: Cable) -> None:
        cable.state = devices.BOOTING
        cable.detail = ""
        hub.changed()
        try:
            cable.state = await self._readiness(cable)
        except (device_tools.ToolsError, DeviceError, usbmux.UsbmuxError, wda.WdaError, OSError) as exc:
            cable.state = devices.OFFLINE
            cable.detail = getattr(exc, "detail", "") or str(exc)
        hub.changed()

    async def _readiness(self, cable: Cable) -> str:
        if device_tools.ios_missing():
            return TOOLS
        code, output, errors = await _go_ios("info", "--udid", cable.udid)
        if code:
            if UNPAIRED_MARKER not in errors:
                raise DeviceError(GO_IOS_FAILED, _failure_text(errors))
            await _go_ios("pair", "--udid", cable.udid)
            return UNTRUSTED
        info = _last_json(output)
        info = info if isinstance(info, dict) else {}
        cable.name = str(info.get("DeviceName") or "")
        cable.model = str(info.get("ProductType") or "")
        cable.version = str(info.get("ProductVersion") or "")
        await asyncio.to_thread(devices.remember, cable.udid, cable.name, cable.model, None, devices.IOS)
        hub.reload_saved()
        await self._credentials(cable)
        if cable.shared and not cable.code and not cable.locked:
            cable.code = _new_code()
        if _major(cable.version) >= DEVELOPER_MODE_SINCE:
            _code, output, _errors = await _go_ios("devmode", "get", "--udid", cable.udid)
            mode = _last_json(output)
            if not (isinstance(mode, dict) and mode.get("DeveloperModeEnabled")):
                await _go_ios("devmode", "reveal", "--udid", cable.udid)
                return DEVELOPER
        await self._open_bridge(cable)
        if self._signing is not None:
            try:
                await self._maintain_control(cable)
            except DeviceError as exc:
                cable.detail = exc.detail
                return CONTROL
        if not await self._answers(cable):
            runner = await self._runner(cable)
            if runner is None:
                return CONTROL
            await _go_ios("image", "auto", f"--basedir={paths.IOS_IMAGES_DIR}", "--udid", cable.udid)
            await self._run_control(cable, runner)
        await self._schedule_renewal(cable)
        return devices.READY

    async def _maintain_control(self, cable: Cable) -> None:
        runner = await self._runner(cable)
        if runner is not None and not await self._expiring(cable):
            return
        try:
            await self._install_control(cable)
        except DeviceError:
            if runner is None:
                raise

    async def _expiring(self, cable: Cable) -> bool:
        expires = await asyncio.to_thread(devices.control_expiry, cable.udid)
        return expires is not None and expires - app_store_connect.RENEW_BEFORE <= datetime.now(timezone.utc)

    async def _install_control(self, cable: Cable) -> None:
        package = device_tools.webdriveragent_package()
        if package is None:
            raise device_tools.ToolsError(device_tools.MISSING, device_tools.WEBDRIVERAGENT)
        cable.state = INSTALLING
        hub.changed()
        try:
            signing = await app_store_connect.provision(cable.udid, cable.name)
        except app_store_connect.AppleError as exc:
            raise DeviceError(SIGNING_FAILED, exc.detail) from exc
        running, cable.runner = cable.runner, None
        if running is not None and running.returncode is None:
            running.terminate()
        password = secrets.token_urlsafe(_TOKEN_BYTES)
        with tempfile.TemporaryDirectory() as folder:
            keystore = Path(folder) / _KEYSTORE_FILE
            profile = Path(folder) / _PROFILE_FILE
            keystore.write_bytes(app_store_connect.keystore(signing.identity, password))
            profile.write_bytes(signing.profile)
            code, output, errors = await _go_ios(
                "ui", "install", "wda", f"--path={package}", f"--p12file={keystore}", f"--p12password={password}",
                f"--profile={profile}", f"--bundleid={signing.bundle_id}", "--udid", cable.udid,
            )
        if code:
            raise DeviceError(SIGNING_FAILED, _failure_text(errors) or _failure_text(output))
        await asyncio.to_thread(devices.control_installed, cable.udid, signing.expires)
        cable.state = devices.BOOTING
        hub.changed()

    async def _schedule_renewal(self, cable: Cable) -> None:
        if cable.renewal is not None:
            cable.renewal.cancel()
            cable.renewal = None
        expires = await asyncio.to_thread(devices.control_expiry, cable.udid)
        if self._signing is None or expires is None:
            return
        delay = (expires - app_store_connect.RENEW_BEFORE - datetime.now(timezone.utc)).total_seconds()
        if delay > 0:
            cable.renewal = asyncio.get_running_loop().call_later(delay, self.prepare, cable.udid)

    async def _credentials(self, cable: Cable) -> None:
        offered = await asyncio.to_thread(devices.offering, cable.udid)
        cable.shared, cable.port = offered.shared, offered.port
        cable.token = offered.token or secrets.token_urlsafe(_TOKEN_BYTES)
        if cable.token != offered.token:
            await asyncio.to_thread(devices.offer, cable.udid, cable.shared, cable.port, cable.token)
        certificate, private_key = offered.certificate, offered.private_key
        if not (certificate and private_key):
            certificate, private_key = bridge_tls.issue()
            await asyncio.to_thread(devices.certify, cable.udid, certificate, private_key)
        cable.certificate = certificate
        cable.tls = bridge_tls.serving(certificate, private_key)

    async def _answers(self, cable: Cable) -> bool:
        control = wda.Wda(self._link(cable.udid))
        try:
            return (await control.status()).get("ready") is True
        except wda.WdaError:
            return False
        finally:
            await control.close()

    async def _runner(self, cable: Cable) -> Optional[str]:
        code, output, errors = await _go_ios("apps", "--udid", cable.udid)
        if code:
            raise DeviceError(GO_IOS_FAILED, _failure_text(errors))
        listed = _last_json(output)
        bundles = [str(app.get("CFBundleIdentifier") or "") for app in listed if isinstance(app, dict)] if isinstance(listed, list) else []
        runners = [bundle for bundle in bundles if bundle.endswith(RUNNER_SUFFIX)]
        return next((bundle for bundle in runners if bundle.startswith(app_store_connect.BUNDLE_PREFIX)), runners[0] if runners else None)

    async def _run_control(self, cable: Cable, runner: str) -> None:
        process = await _spawn(
            "runwda", f"--bundleid={runner}", f"--testrunnerbundleid={runner}", f"--xctestconfig={XCTEST_CONFIG}",
            "--log-output=-", f"--env=USE_PORT={WDA_PORT}", f"--env=MJPEG_SERVER_PORT={MJPEG_PORT}", "--udid", cable.udid,
            merged=True,
        )
        cable.runner = process
        ready = asyncio.get_running_loop().create_future()
        asyncio.create_task(self._follow(cable, process, ready))
        try:
            await asyncio.wait_for(asyncio.shield(ready), _READY_DEADLINE)
        except asyncio.TimeoutError:
            if not await self._answers(cable):
                raise DeviceError(WDA_FAILED, "WebDriverAgent did not start") from None

    async def _follow(self, cable: Cable, process: asyncio.subprocess.Process, ready: asyncio.Future) -> None:
        tail: deque[str] = deque(maxlen=_TAIL_LINES)
        async for raw in process.stdout:
            line = _text(raw).strip()
            tail.append(line)
            if not ready.done() and READY_MARKER in line:
                ready.set_result(None)
        await process.wait()
        if not ready.done():
            ready.set_exception(DeviceError(WDA_FAILED, _failure_text("\n".join(tail))))
        elif cable.runner is process and self._cables.get(cable.udid) is cable:
            cable.state = devices.OFFLINE
            cable.detail = _failure_text("\n".join(tail))
            hub.changed()

    async def _open_bridge(self, cable: Cable) -> None:
        if cable.bridge is not None:
            return
        host = EVERYWHERE if cable.shared else LOOPBACK
        serve = lambda reader, writer: self._serve(cable, reader, writer)
        try:
            server = await asyncio.start_server(serve, host, cable.port or 0, ssl=cable.tls)
        except OSError:
            server = await asyncio.start_server(serve, host, 0, ssl=cable.tls)
        port = server.sockets[0].getsockname()[1]
        if port != cable.port:
            cable.port = port
            await asyncio.to_thread(devices.offer, cable.udid, cable.shared, port, cable.token)
        cable.bridge = server

    def _close_bridge(self, cable: Cable, everyone: bool) -> None:
        if cable.bridge is not None:
            cable.bridge.close()
            cable.bridge = None
        for writer in list(cable.connections):
            if everyone or not _peer_is_local(writer):
                with suppress(OSError):
                    writer.close()
                cable.connections.discard(writer)

    async def _serve(self, cable: Cable, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        cable.connections.add(writer)
        try:
            head = await reader.readuntil(_HEAD_END)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError):
            cable.connections.discard(writer)
            writer.close()
            return
        path = _request_path(head)
        try:
            if path.startswith(PAIR_PATH):
                await self._answer_pairing(cable, path, head, writer)
                return
            if not _authorized(head, cable.token):
                writer.write(_UNAUTHORIZED)
                await writer.drain()
                return
            target = urlsplit(path)
            if target.path == DEVICE_PATH:
                await self._announce(cable, reader, writer)
                return
            if target.path == SCREEN_PATH:
                size = parse_qs(target.query).get(SIZE_PARAM, [""])[0]
                await self._relay_screen(cable, int(size) if size.isdigit() else 0, reader, writer)
                return
            port = MJPEG_PORT if target.path == CAPTURE_PATH else WDA_PORT
            if port == MJPEG_PORT:
                head = head.replace(CAPTURE_PATH.encode(), b"/", 1)
            upstream_reader, upstream_writer = await usbmux.connect(cable.device_id, port)
            upstream_writer.write(head)
            await asyncio.gather(_pipe(reader, upstream_writer), _pipe(upstream_reader, writer))
        except (usbmux.UsbmuxError, OSError):
            pass
        finally:
            cable.connections.discard(writer)
            with suppress(OSError):
                writer.close()

    async def _answer_pairing(self, cable: Cable, path: str, head: bytes, writer: asyncio.StreamWriter) -> None:
        if path == PAIR_START_PATH:
            answer = await self._pairing_started(cable, _header_text(head, PAKE_HEADER))
        elif path == PAIR_FINISH_PATH:
            answer = self._pairing_finished(cable, _header_text(head, SESSION_HEADER), _header_text(head, PROOF_HEADER))
        else:
            answer = None
        writer.write(_JSON_HEAD + json.dumps(answer).encode() if answer is not None else _FORBIDDEN)
        hub.changed()
        await writer.drain()

    async def _pairing_started(self, cable: Cable, message: str) -> Optional[dict]:
        if not (cable.shared and cable.code):
            return None
        try:
            key, reply = await asyncio.to_thread(bridge_pairing.answered, cable.code, message)
        except bridge_pairing.PairingError:
            return None
        cable.pending = bridge_pairing.Pending(secrets.token_urlsafe(_SESSION_BYTES), key)
        return {"session": cable.pending.session, "message": reply}

    def _pairing_finished(self, cable: Cable, session: str, offered: str) -> Optional[dict]:
        pending = cable.pending
        if pending is None or not cable.code or not hmac.compare_digest(session.encode(), pending.session.encode()):
            return None
        cable.pending = None
        if not bridge_pairing.proven(pending.key, bridge_pairing.CLIENT, cable.certificate, offered):
            cable.misses += 1
            if cable.misses >= _PAIR_ATTEMPTS:
                cable.code = ""
                cable.locked = True
            return None
        cable.misses = 0
        cable.code = _new_code()
        return {"token": cable.token, "proof": bridge_pairing.proof(pending.key, bridge_pairing.BRIDGE, cable.certificate)}

    async def _relay_screen(self, cable: Cable, size: int, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        screen = self.screen(cable.udid)
        viewer: asyncio.Queue = asyncio.Queue()
        closed = asyncio.create_task(reader.read())
        try:
            try:
                await screen.watch(viewer, False, size, size)
            except DeviceError:
                writer.write(_UNAVAILABLE)
                await writer.drain()
                return
            writer.write(_SCREEN_HEAD)
            while not closed.done():
                item = asyncio.create_task(viewer.get())
                await asyncio.wait({item, closed}, return_when=asyncio.FIRST_COMPLETED)
                if not item.done():
                    item.cancel()
                    return
                kind, payload = item.result()
                if kind == STATE and payload.get("failure"):
                    return
                if kind == FRAME:
                    jpeg = payload[len(frames.JPEG_KIND):]
                    writer.write(_PART_HEAD.format(len(jpeg)).encode() + jpeg + _PART_END)
                    await writer.drain()
        finally:
            closed.cancel()
            await screen.unwatch(viewer)

    async def _announce(self, cable: Cable, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        line = json.dumps({"udid": cable.udid, "name": cable.name, "model": cable.model, "version": cable.version})
        writer.write(_DEVICE_HEAD + line.encode("utf-8") + b"\n")
        await writer.drain()
        closed = asyncio.create_task(reader.read())
        gone = asyncio.create_task(cable.gone.wait())
        await asyncio.wait({closed, gone}, return_when=asyncio.FIRST_COMPLETED)
        closed.cancel()
        gone.cancel()

    def _link(self, serial: str) -> wda.Link:
        cable = self._cables.get(serial)
        if cable is not None and cable.port:
            return wda.Link(f"{_SCHEME}{LOOPBACK}:{cable.port}", cable.token, bridge_tls.pinned(cable.certificate))
        remote = self._remotes.get(serial)
        if remote is not None:
            return wda.Link(f"{_SCHEME}{remote.address}", remote.token, bridge_tls.pinned(remote.certificate))
        raise DeviceError(devices.MISSING, serial)

    def _cable(self, serial: str) -> Cable:
        cable = self._cables.get(serial)
        if cable is None:
            raise DeviceError(devices.INVALID, f"{serial} is not connected by cable here")
        return cable

    def screen(self, serial: str) -> IphoneScreen:
        found = self._screens.get(serial)
        if found is None:
            cabled = serial in self._cables
            found = self._screens[serial] = IphoneScreen(serial, self._link(serial), CAPTURE_PATH if cabled else SCREEN_PATH, cabled)
        return found

    async def drive(self, serial: str, work: Callable[[wda.Wda, float], Awaitable[Result]]) -> Result:
        hub.ready_device(serial)
        control = wda.Wda(self._link(serial))
        try:
            scale = float((await control.screen()).get("scale") or 1)
            return await work(control, scale)
        except wda.WdaError as exc:
            raise DeviceError(WDA_FAILED, exc.detail) from exc
        finally:
            await control.close()

    async def screenshot(self, serial: str) -> bytes:
        image = await self.drive(serial, lambda control, _scale: control.screenshot())
        if not image.startswith(devices.PNG_SIGNATURE):
            raise DeviceError(devices.SCREENSHOT_FAILED, serial)
        return image

    async def install(self, serial: str, path: str) -> str:
        cable = self._cable(serial)
        code, output, errors = await _go_ios("install", f"--path={path}", "--udid", cable.udid)
        if code:
            raise DeviceError(GO_IOS_FAILED, _failure_text(errors) or _failure_text(output))
        if cable.state == CONTROL:
            self.prepare(serial)
        return output.strip()

    def prepare(self, serial: str) -> None:
        cable = self._cable(serial)
        if cable.setup is None or cable.setup.done():
            cable.setup = asyncio.create_task(self._prepare(cable))

    def syslog_command(self, serial: str) -> tuple[list[str], dict[str, str]]:
        cable = self._cable(serial)
        executable = device_tools.go_ios_path()
        if executable is None:
            raise device_tools.ToolsError(device_tools.MISSING)
        return [executable, "syslog", "--udid", cable.udid, "--nojson"], _environment()

    async def log_lines(self, serial: str, count: int, wanted: str) -> list[str]:
        cable = self._cable(serial)
        process = await _spawn("syslog", "--udid", cable.udid, "--nojson")
        found: deque[str] = deque(maxlen=count)

        async def gather() -> None:
            async for raw in process.stdout:
                line = _text(raw).rstrip()
                if not wanted or wanted in line:
                    found.append(line)

        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(gather(), _LOG_WINDOW)
        if process.returncode is None:
            process.kill()
        await process.wait()
        return list(found)

    async def share(self, serial: str, shared: bool) -> None:
        cable = self._cable(serial)
        if cable.shared == shared:
            return
        cable.shared = shared
        cable.code = _new_code() if shared else ""
        cable.misses = 0
        cable.locked = False
        cable.pending = None
        if not shared:
            cable.token = secrets.token_urlsafe(_TOKEN_BYTES)
            screen = self._screens.get(cable.udid)
            if screen is not None:
                screen.use_token(cable.token)
        await asyncio.to_thread(devices.offer, cable.udid, shared, cable.port, cable.token)
        if cable.bridge is not None:
            self._close_bridge(cable, everyone=False)
            await self._open_bridge(cable)
        hub.changed()

    async def pair(self, address: str, code: str) -> None:
        target = devices.checked_address(address)
        try:
            async with httpx2.AsyncClient(timeout=_PROBE_TIMEOUT, verify=bridge_tls.unverified()) as client:
                token, certificate = await self._exchange(client, target, code.strip())
        except httpx2.HTTPError as exc:
            raise NotIphone(str(exc) or type(exc).__name__) from exc
        await self.connect(target, token, certificate)

    async def _exchange(self, client: httpx2.AsyncClient, target: str, code: str) -> tuple[str, str]:
        side, opening = await asyncio.to_thread(bridge_pairing.opening, code)
        started = await client.post(f"{_SCHEME}{target}{PAIR_START_PATH}", headers={PAKE_HEADER: opening})
        answer = _pairing_answer(started, target)
        certificate = bridge_tls.presented(started)
        try:
            key = await asyncio.to_thread(bridge_pairing.concluded, side, str(answer.get("message") or ""))
        except bridge_pairing.PairingError as exc:
            raise DeviceError(devices.PAIR_FAILED, target) from exc
        proof = bridge_pairing.proof(key, bridge_pairing.CLIENT, certificate)
        finished = await client.post(
            f"{_SCHEME}{target}{PAIR_FINISH_PATH}", headers={SESSION_HEADER: str(answer.get("session") or ""), PROOF_HEADER: proof},
        )
        reply = _pairing_answer(finished, target)
        token = str(reply.get("token") or "")
        genuine = bridge_tls.presented(finished) == certificate and bridge_pairing.proven(key, bridge_pairing.BRIDGE, certificate, str(reply.get("proof") or ""))
        if not (genuine and token):
            raise DeviceError(devices.PAIR_FAILED, target)
        return token, certificate

    async def connect_saved(self, entry: dict, address: str) -> None:
        held = await asyncio.to_thread(devices.credentials_at, devices.checked_address(address))
        if not all(held):
            held = await asyncio.to_thread(devices.credentials_of, entry["id"])
        remote = await self.connect(address, held[0] or "", held[1] or "")
        devices.expect(entry, remote.udid, remote.name)

    async def connect(self, address: str, token: str = "", certificate: str = "") -> Remote:
        target = devices.checked_address(address)
        connected = next((remote for remote in self._remotes.values() if remote.address == target), None)
        if connected is not None:
            return connected
        if not (token and certificate):
            saved_token, saved_certificate = await asyncio.to_thread(devices.credentials_at, target)
            token, certificate = saved_token or "", saved_certificate or ""
        if not (token and certificate):
            await self._unpaired(target)
        opened: asyncio.Future = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(self._hold(target, token, certificate, opened))
        udid = await opened
        remote = self._remotes[udid]
        remote.task = task
        await asyncio.to_thread(devices.remember, udid, remote.name, remote.model, target, devices.IOS, token, certificate)
        hub.reload_saved()
        return remote

    async def _unpaired(self, address: str) -> NoReturn:
        try:
            async with httpx2.AsyncClient(timeout=_PROBE_TIMEOUT, verify=bridge_tls.unverified()) as client:
                response = await client.get(f"{_SCHEME}{address}{DEVICE_PATH}")
        except httpx2.HTTPError as exc:
            raise NotIphone(str(exc) or type(exc).__name__) from exc
        if response.status_code == httpx2.codes.UNAUTHORIZED:
            raise DeviceError(UNPAIRED, address)
        raise NotIphone(f"{address}: {response.status_code}")

    async def _recall(self, address: str) -> None:
        with suppress(NotIphone, DeviceError):
            await self.connect(address)

    async def _hold(self, address: str, token: str, certificate: str, opened: asyncio.Future) -> None:
        udid = ""
        timeout = httpx2.Timeout(_PROBE_TIMEOUT, read=None)
        try:
            async with httpx2.AsyncClient(timeout=timeout, headers=wda.bearer(token), verify=bridge_tls.pinned(certificate)) as client:
                async with client.stream("GET", f"{_SCHEME}{address}{DEVICE_PATH}") as response:
                    if response.status_code == httpx2.codes.UNAUTHORIZED:
                        raise DeviceError(UNPAIRED, address)
                    if response.status_code != httpx2.codes.OK:
                        raise NotIphone(f"{address}: {response.status_code}")
                    lines = response.aiter_lines()
                    info = json.loads(await asyncio.wait_for(anext(lines), _PROBE_TIMEOUT))
                    claimed = str(info["udid"])
                    kept = hub.saved_for(claimed)
                    taken = claimed in self._cables or claimed in self._remotes or hub.has_android(claimed)
                    if taken or (kept is not None and kept["platform"] != devices.IOS):
                        raise DeviceError(devices.INVALID, claimed)
                    udid = claimed
                    name, model, version = (str(info.get(key) or "") for key in ("name", "model", "version"))
                    self._remotes[udid] = Remote(udid, address, name, model, version, token, certificate)
                    opened.set_result(udid)
                    hub.changed()
                    async for _line in lines:
                        pass
        except DeviceError as exc:
            if not opened.done():
                opened.set_exception(exc)
        except httpx2.HTTPError as exc:
            if not opened.done():
                opened.set_exception(DeviceError(UNPAIRED, address) if bridge_tls.rejected(exc) else NotIphone(str(exc) or type(exc).__name__))
        except (ValueError, KeyError, TypeError, StopAsyncIteration, asyncio.TimeoutError, NotIphone) as exc:
            if not opened.done():
                opened.set_exception(NotIphone(str(exc) or type(exc).__name__))
        finally:
            if udid and self._remotes.pop(udid, None) is not None:
                screen = self._screens.pop(udid, None)
                if screen is not None:
                    await screen.close()
                hub.changed()

    async def disconnect(self, serial: str) -> None:
        remote = self._remotes.get(serial)
        if remote is None or remote.task is None:
            raise DeviceError(devices.INVALID, serial)
        remote.task.cancel()
        with suppress(asyncio.CancelledError):
            await remote.task


iphones = Iphones()
hub.add_source(iphones)
