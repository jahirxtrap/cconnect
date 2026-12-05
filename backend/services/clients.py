"""The apps connected right now, one per running app."""

import ipaddress
import itertools
import re
import time

from fastapi import WebSocket

SYSTEM_NAMES = {"windows": "Windows", "macos": "macOS", "linux": "Linux", "android": "Android", "ios": "iOS"}
WEB = "web"

_TOKEN = re.compile(r"^[\w.+-]{1,64}$")

_connected: dict[int, dict] = {}
_keys = itertools.count(1)


def _token(value: str | None) -> str | None:
    return value if value and _TOKEN.match(value) else None


def _address(ws: WebSocket) -> str:
    peer = ws.client.host if ws.client else ""
    forwarded = ws.headers.get("x-forwarded-for", "").split(",")[0].strip()
    try:
        behind_proxy = ipaddress.ip_address(peer).is_loopback
    except ValueError:
        behind_proxy = False
    return forwarded if forwarded and behind_proxy else peer


def _announce() -> None:
    from services import chat_list

    chat_list.hub.publish([{"type": "clients", "clients": listed()}])


def listed() -> list[dict]:
    newest = {client["id"] or key: client for key, client in _connected.items()}
    return sorted(newest.values(), key=lambda client: client["since"])


def connect(ws: WebSocket) -> int:
    query = ws.query_params
    system = query.get("system") if query.get("system") in SYSTEM_NAMES else None
    key = next(_keys)
    _connected[key] = {
        "id": _token(query.get("client")),
        "web": query.get("platform") == WEB,
        "system": system,
        "name": SYSTEM_NAMES.get(system or ""),
        "version": _token(query.get("version")),
        "address": _address(ws),
        "since": int(time.time()),
    }
    _announce()
    return key


def disconnect(key: int) -> None:
    if _connected.pop(key, None) is not None:
        _announce()
