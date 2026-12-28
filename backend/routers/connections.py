import asyncio
import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

from fastapi import APIRouter, Header, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field

from core.keyed import Answer, KeyedAnswers
from core.pinned_tools import ToolsError
from core.ws import keyed_opening, send_event
from routers.storage_routes import add_storage_routes
from services import clients, databases, public_tunnels, server_ports, ssh_files, ssh_hosts, ssh_keys, vpns
from services.connections import hub
from services.ssh import SshError

router = APIRouter(tags=["Connections"])

_answers = KeyedAnswers(SshError, vpns.VpnError, public_tunnels.TunnelError, ToolsError)
_keyed = _answers.data

MAX_PORT = 65535
PORTS = "ports"
_RELAY_CHUNK = 65536


class VpnRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    config: str | None = Field(default=None, max_length=vpns.MAX_CONFIG_BYTES)
    claude: bool = True


class KeyRequest(BaseModel):
    name: str = Field(default="", max_length=120)


class KeyImportRequest(BaseModel):
    name: str = Field(default="", max_length=120)
    private_key: str = Field(default="", max_length=ssh_keys.MAX_KEY_BYTES)
    path: str = Field(default="", max_length=4096)
    passphrase: str = Field(default="", max_length=1024)


class HostRequest(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=120)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=22, ge=1, le=MAX_PORT)
    user: str = Field(min_length=1, max_length=120)
    password: str | None = Field(default=None, max_length=1024)
    key_id: str | None = Field(default=None, max_length=120)
    vpn_id: str | None = Field(default=None, max_length=120)
    claude: bool = True
    trust: bool | str = False


class TerminalRequest(BaseModel):
    cols: int = Field(default=0, ge=0, le=1000)
    rows: int = Field(default=0, ge=0, le=1000)


class TunnelRequest(BaseModel):
    host_id: str = Field(min_length=1, max_length=64)
    host: str = Field(default="localhost", max_length=255)
    port: int = Field(ge=1, le=MAX_PORT)
    local: int = Field(default=0, ge=0, le=MAX_PORT)


class PublicTunnelRequest(BaseModel):
    port: int = Field(ge=1, le=MAX_PORT)


async def _changed(work: Callable[[], Any]) -> dict:
    await asyncio.to_thread(work)
    return hub.snapshot()


async def _after(work: Awaitable[Any]) -> dict:
    await work
    return hub.snapshot()


@router.get("/connections")
async def connections_state(x_security_key: str = Header("")):
    return await _keyed(x_security_key, hub.state)


@router.post("/connections/tools/install")
async def install_tools(x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _after(hub.install(vpns.TOOL)))


@router.post("/connections/tunnel-tools/install")
async def install_tunnel_tools(x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _after(hub.install(public_tunnels.TOOL)))


@router.get("/connections/vpn-config")
async def vpn_config(path: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: asyncio.to_thread(lambda: {"config": vpns.config_at(path)}))


@router.post("/connections/vpns")
async def add_vpn(body: VpnRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: vpns.add(body.name, body.config or "", body.claude)))


@router.patch("/connections/vpns/{vpn_id}")
async def update_vpn(vpn_id: str, body: VpnRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: vpns.update(vpn_id, body.name, body.config, body.claude)))


@router.delete("/connections/vpns/{vpn_id}")
async def remove_vpn(vpn_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: vpns.remove(vpn_id)))


@router.post("/connections/vpns/{vpn_id}/connect")
async def connect_vpn(vpn_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: vpns.connect(vpn_id)))


@router.post("/connections/vpns/{vpn_id}/disconnect")
async def disconnect_vpn(vpn_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: vpns.disconnect(vpn_id)))


@router.post("/connections/keys")
async def create_key(body: KeyRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: ssh_keys.create(body.name)))


@router.post("/connections/keys/import")
async def import_key(body: KeyImportRequest, x_security_key: str = Header("")):
    return await _keyed(
        x_security_key,
        lambda: _changed(lambda: ssh_keys.import_key(body.name, body.private_key, body.path, body.passphrase)),
    )


@router.delete("/connections/keys/{key_id}")
async def remove_key(key_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: ssh_keys.remove(key_id)))


@router.put("/connections/hosts")
async def save_host(body: HostRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: ssh_hosts.save(body.model_dump())))


@router.delete("/connections/hosts/{host_id}")
async def remove_host(host_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: ssh_hosts.remove(host_id)))


@router.get("/connections/hosts/{host_id}/password")
async def host_password(host_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: asyncio.to_thread(lambda: {"password": ssh_hosts.password(host_id)}))


@router.post("/connections/hosts/{host_id}/terminal")
async def open_host_terminal(host_id: str, body: TerminalRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: ssh_hosts.open_terminal(host_id, body.cols, body.rows))


@router.get("/connections/hosts/{host_id}/home")
async def host_home(host_id: str, x_security_key: str = Header("")):
    async def found() -> dict:
        return {"path": await ssh_files.home(host_id)}

    return await _keyed(x_security_key, found)


async def _on_host(key: str, _host_id: str, answer: Answer) -> Response:
    return await _answers.guarded(key, answer)


add_storage_routes(router, "/connections/hosts/{place}/files", ssh_files, _on_host)


@router.delete("/connections/ports/{port}")
async def stop_port(port: int, x_security_key: str = Header("")):
    async def stopped() -> None:
        await server_ports.stop(port)
        await hub.read_ports()

    return await _keyed(x_security_key, lambda: _after(stopped()))


@router.post("/connections/tunnels")
async def open_tunnel(body: TunnelRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _after(ssh_hosts.forward(body.host_id, body.host, body.port, body.local, ssh_hosts.USER)))


@router.delete("/connections/tunnels/{tunnel_id}")
async def close_tunnel(tunnel_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: ssh_hosts.close_forward(tunnel_id)))


@router.post("/connections/public-tunnels")
async def open_public_tunnel(body: PublicTunnelRequest, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _after(public_tunnels.open_tunnel(body.port, ssh_hosts.USER)))


@router.delete("/connections/public-tunnels/{tunnel_id}")
async def close_public_tunnel(tunnel_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _after(public_tunnels.close_tunnel(tunnel_id)))


@router.delete("/connections/database-tunnels/{connection_id}")
async def close_database_tunnel(connection_id: str, x_security_key: str = Header("")):
    return await _keyed(x_security_key, lambda: _changed(lambda: databases.close(connection_id)))


@router.websocket("/connections/ws")
async def connections_ws(ws: WebSocket):
    if await keyed_opening(ws) is None:
        return
    queue = hub.subscribe()

    async def outgoing():
        await send_event(ws, {"type": "viewer", "on_server": clients.on_this_machine(ws)})
        while True:
            await send_event(ws, await queue.get())

    pump = asyncio.create_task(outgoing())
    try:
        while True:
            if (await ws.receive_json()).get("read") == PORTS:
                await hub.read_ports()
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        pump.cancel()
        hub.unsubscribe(queue)


@router.websocket("/connections/ports/{port}")
async def port_relay(ws: WebSocket, port: int):
    """One TCP connection to a port of the server, carried in binary frames for an app that opened it locally."""
    if await keyed_opening(ws) is None:
        return
    if not 0 < port <= MAX_PORT:
        await ws.close()
        return
    opened = await server_ports.reach(port)
    if opened is None:
        await ws.close()
        return
    reader, writer = opened

    async def upstream():
        with suppress(OSError, RuntimeError, WebSocketDisconnect):
            while chunk := await reader.read(_RELAY_CHUNK):
                await ws.send_bytes(chunk)
            await ws.close()

    pump = asyncio.create_task(upstream())
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes"):
                writer.write(message["bytes"])
                await writer.drain()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        pump.cancel()
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()
