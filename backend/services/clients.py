"""The apps connected right now, one per running app."""

import ipaddress
import itertools
import re
import time

import psutil
from fastapi import WebSocket

from core.access import gated, key_matches
lazy from services import chat_list

SYSTEM_NAMES = {"windows": "Windows", "macos": "macOS", "linux": "Linux", "android": "Android", "ios": "iOS"}
WEB = "web"
DEVELOP = "dev"
APP_NAME = "CConnect"
DEVELOP_NAME = f"{APP_NAME} Dev"
BROWSERS = (
    (("Edg/", "EdgA/", "EdgiOS/"), "Edge"),
    (("OPR/", "OPiOS/"), "Opera"),
    (("SamsungBrowser/",), "Samsung Internet"),
    (("Firefox/", "FxiOS/"), "Firefox"),
    (("Chrome/", "CriOS/"), "Chrome"),
    (("Safari/",), "Safari"),
)

_TOKEN = re.compile(r"^[\w.+-]{1,64}$")
LABEL_LIMIT = 200
COUNT_LIMIT = 10_000
MODELS_LIMIT = 20
OPEN_LIMIT = 500

TAILNETS = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
NETWORK_SAME = "same"
NETWORK_TAILNET = "tailnet"
NETWORK_LAN = "lan"
NETWORK_INTERNET = "internet"

CLIENTS = "clients"
NOTIFICATION = "notification"

_connected: dict[int, dict] = {}
_unlocked: set[int] = set()
_described: set[int] = set()
_open: dict[int, frozenset[str]] = {}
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


def _own_addresses() -> set[str]:
    return {item.address.split("%")[0] for items in psutil.net_if_addrs().values() for item in items}


def _network(address: str) -> str | None:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_loopback or str(ip) in _own_addresses():
        return NETWORK_SAME
    if any(ip in network for network in TAILNETS):
        return NETWORK_TAILNET
    if ip.is_private or ip.is_link_local:
        return NETWORK_LAN
    return NETWORK_INTERNET


def on_this_machine(ws: WebSocket) -> bool:
    return _network(_address(ws)) == NETWORK_SAME


def _browser(agent: str) -> str | None:
    return next((name for tokens, name in BROWSERS if any(token in agent for token in tokens)), None)


def _name(web: bool, system: str | None, agent: str, develop: bool) -> str | None:
    browser = _browser(agent) if web else None
    program = DEVELOP_NAME if develop else browser if web else APP_NAME
    place = ", ".join(part for part in (develop and browser, SYSTEM_NAMES.get(system or "")) if part)
    return f"{program} ({place})" if program and place else program or place or None


def _announce() -> None:
    chat_list.hub.publish([listing()])


def _speaking() -> list[int]:
    speaking: dict[object, int] = {}
    for key, client in _connected.items():
        app = client["id"] or key
        if app not in speaking or key in _described or speaking[app] not in _described:
            speaking[app] = key
    return list(speaking.values())


def listed() -> list[dict]:
    return sorted((_connected[key] for key in _speaking()), key=lambda client: client["since"])


def listing() -> dict:
    return {"type": CLIENTS, "clients": listed()}


def unlock(key: int, candidate: str) -> None:
    if key_matches(candidate):
        _unlocked.add(key)
    else:
        _unlocked.discard(key)


def takes(key: int, project_key: str) -> bool:
    client = _connected.get(key)
    if client is None or key not in _described:
        return False
    return client["notify_claude"] and client["project"] in (None, _label(project_key))


def _addressed(session_id: str, project_key: str) -> set[int]:
    takers = {key for key in _connected if takes(key, project_key)}
    return {key for key in takers if session_id in _open.get(key, ())} or takers


def reached(session_id: str, project_key: str) -> int:
    return len({_connected[key]["id"] or key for key in _addressed(session_id, project_key)})


def seen_by(key: int, event: dict) -> dict | None:
    """A list socket's event as its app may see it: without the security key, only that app itself."""
    if event.get("type") == NOTIFICATION:
        return event if key in _addressed(event["session_id"], event["project_key"]) else None
    if event.get("type") != CLIENTS:
        return event
    if not gated() or key in _unlocked:
        return {**event, "locked": False}
    own = _connected.get(key)
    mine = [client for client in event["clients"] if own is not None and _same(client, own)]
    return {**event, "clients": mine, "locked": True}


def _same(client: dict, own: dict) -> bool:
    return client is own or (own["id"] is not None and client["id"] == own["id"])


def connect(ws: WebSocket) -> int:
    query = ws.query_params
    system = query.get("system") if query.get("system") in SYSTEM_NAMES else None
    web = query.get("platform") == WEB
    key = next(_keys)
    address = _address(ws)
    _connected[key] = {
        "id": _token(query.get("client")),
        "web": web,
        "system": system,
        "name": _name(web, system, ws.headers.get("user-agent", ""), query.get("build") == DEVELOP),
        "version": _token(query.get("version")),
        "address": address,
        "network": _network(address),
        "since": int(time.time()),
        **_presence({}),
    }
    _announce()
    return key


def describe(key: int, said: dict) -> None:
    """Keep what the app reports of itself: what it has locked and what its chats are doing."""
    client = _connected.get(key)
    if client is None:
        return
    told = _presence(said)
    first = key not in _described
    _described.add(key)
    _open[key] = frozenset(_labels(said.get("open"), OPEN_LIMIT))
    if first or any(client.get(field) != value for field, value in told.items()):
        client.update(told)
        _announce()


def _presence(said: dict) -> dict:
    simple = said.get("simple")
    return {
        "environment": _label(said.get("environment")),
        "project": _label(said.get("project")),
        "chats": _count(said.get("chats")),
        "working": _count(said.get("working")),
        "models": _labels(said.get("models"), MODELS_LIMIT),
        "simple": simple if isinstance(simple, bool) else None,
        "notify_claude": said.get("notify_claude") is not False,
    }


def _label(value: object) -> str | None:
    return value.strip()[:LABEL_LIMIT] or None if isinstance(value, str) else None


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= COUNT_LIMIT else None


def _labels(value: object, limit: int) -> list[str]:
    labels = [label for label in map(_label, value if isinstance(value, list) else []) if label]
    return list(dict.fromkeys(labels))[:limit]


def disconnect(key: int) -> None:
    _open.pop(key, None)
    _unlocked.discard(key)
    _described.discard(key)
    if _connected.pop(key, None) is not None:
        _announce()
