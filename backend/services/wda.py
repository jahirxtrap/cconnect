import base64
import ssl
from collections.abc import AsyncIterator
from typing import NamedTuple

import httpx2

STATUS = "/status"
DEVICE_INFO = "/wda/device/info"
SCREEN = "/wda/screen"
WINDOW_SIZE = "/window/size"
SCREENSHOT = "/screenshot"
SOURCE = "/source"
LOCK = "/wda/lock"
UNLOCK = "/wda/unlock"
LOCKED = "/wda/locked"
ORIENTATION = "/orientation"
SESSION = "/session"
ACTIONS = "/actions"
KEYS = "/wda/keys"
PRESS_BUTTON = "/wda/pressButton"
SETTINGS = "/appium/settings"

PORTRAIT = "PORTRAIT"
LANDSCAPE = "LANDSCAPE"
HOME = "home"
VOLUME_UP = "volumeup"
VOLUME_DOWN = "volumedown"

_TIMEOUT = 15.0
_MISSING_SESSION = (httpx2.codes.NOT_FOUND,)
_POINTER = "touch"
_PART_HEADERS_END = b"\r\n\r\n"
_LENGTH_HEADER = b"content-length:"
_MAX_PART_HEADERS = 8192
_MAX_PART = 16 * 1024 * 1024
_OVERSIZED_PART = "MJPEG part too large"


class WdaError(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _value(response: httpx2.Response) -> object:
    try:
        payload = response.json()
    except ValueError as exc:
        raise WdaError(f"{response.request.url.path}: {response.status_code}") from exc
    value = payload.get("value") if isinstance(payload, dict) else None
    if response.is_error or (isinstance(value, dict) and value.get("error")):
        detail = value.get("message") or value.get("error") if isinstance(value, dict) else response.reason_phrase
        raise WdaError(str(detail or response.status_code))
    return value


class TouchPoint(NamedTuple):
    millis_since_previous: int
    x: float
    y: float


def gesture(pointers: list[list[TouchPoint]]) -> dict:
    sources = []
    for index, points in enumerate(pointers):
        steps: list[dict] = []
        for position, point in enumerate(points):
            duration = 0 if position == 0 else max(point.millis_since_previous, 0)
            steps.append({"type": "pointerMove", "duration": duration, "x": round(point.x), "y": round(point.y)})
            if position == 0:
                steps.append({"type": "pointerDown", "button": 0})
        steps.append({"type": "pointerUp", "button": 0})
        sources.append({"type": "pointer", "id": f"finger{index + 1}", "parameters": {"pointerType": _POINTER}, "actions": steps})
    return {"actions": sources}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


class Link(NamedTuple):
    base_url: str
    token: str
    tls: ssl.SSLContext


class Wda:
    def __init__(self, link: Link):
        self._client = httpx2.AsyncClient(base_url=link.base_url, timeout=_TIMEOUT, headers=bearer(link.token), verify=link.tls)
        self._session: str | None = None

    def use_token(self, token: str) -> None:
        self._client.headers.update(bearer(token))

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str) -> object:
        try:
            return _value(await self._client.get(path))
        except httpx2.HTTPError as exc:
            raise WdaError(str(exc) or type(exc).__name__) from exc

    async def _post(self, path: str, body: dict | None = None) -> object:
        try:
            return _value(await self._client.post(path, json=body or {}))
        except httpx2.HTTPError as exc:
            raise WdaError(str(exc) or type(exc).__name__) from exc

    async def status(self) -> dict:
        try:
            response = await self._client.get(STATUS)
            payload = response.json()
        except (httpx2.HTTPError, ValueError) as exc:
            raise WdaError(str(exc) or type(exc).__name__) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("value"), dict):
            raise WdaError("not WebDriverAgent")
        self._session = self._session or payload.get("sessionId")
        return payload["value"]

    async def device_info(self) -> dict:
        found = await self._get(DEVICE_INFO)
        return found if isinstance(found, dict) else {}

    async def screen(self) -> dict:
        found = await self._get(SCREEN)
        return found if isinstance(found, dict) else {}

    async def window_size(self) -> tuple[float, float]:
        found = await self._get(WINDOW_SIZE)
        size = found if isinstance(found, dict) else {}
        return float(size.get("width") or 0), float(size.get("height") or 0)

    async def source(self, form: str) -> object:
        return await self._get(f"{SOURCE}?format={form}")

    async def screenshot(self) -> bytes:
        found = await self._get(SCREENSHOT)
        return base64.b64decode(found if isinstance(found, str) else "")

    async def home(self) -> None:
        await self.press_button(HOME)

    async def lock(self) -> None:
        await self._post(LOCK)

    async def unlock(self) -> None:
        await self._post(UNLOCK)

    async def locked(self) -> bool:
        return await self._get(LOCKED) is True

    async def orientation(self) -> str:
        return str(await self._get(ORIENTATION) or PORTRAIT)

    async def set_orientation(self, value: str) -> None:
        await self._post(ORIENTATION, {"orientation": value})

    async def _session_id(self) -> str:
        if self._session is None:
            await self.status()
        if self._session is None:
            created = await self._post(SESSION, {"capabilities": {"alwaysMatch": {}, "firstMatch": [{}]}})
            self._session = str((created or {}).get("sessionId") or "") if isinstance(created, dict) else ""
            if not self._session:
                raise WdaError("no session")
        return self._session

    async def _in_session(self, path: str, body: dict) -> object:
        for _attempt in range(2):
            session = await self._session_id()
            try:
                response = await self._client.post(f"{SESSION}/{session}{path}", json=body)
            except httpx2.HTTPError as exc:
                raise WdaError(str(exc) or type(exc).__name__) from exc
            if response.status_code not in _MISSING_SESSION:
                return _value(response)
            self._session = None
        raise WdaError("the session ended")

    async def perform(self, pointers: list[list[TouchPoint]]) -> None:
        await self._in_session(ACTIONS, gesture(pointers))

    async def type_text(self, text: str) -> None:
        await self._in_session(KEYS, {"value": list(text)})

    async def press_button(self, name: str) -> None:
        await self._in_session(PRESS_BUTTON, {"name": name})

    async def apply_settings(self, settings: dict) -> None:
        await self._in_session(SETTINGS, {"settings": settings})


def _parts(buffer: bytearray) -> list[bytes]:
    found = []
    while (end := buffer.find(_PART_HEADERS_END)) >= 0:
        if end > _MAX_PART_HEADERS:
            raise WdaError(_OVERSIZED_PART)
        headers = bytes(buffer[:end]).lower()
        start = headers.find(_LENGTH_HEADER)
        body_start = end + len(_PART_HEADERS_END)
        if start < 0:
            del buffer[:body_start]
            continue
        value = headers[start + len(_LENGTH_HEADER):].split(b"\r\n", 1)[0].strip()
        length = int(value) if value.isdigit() else 0
        if length > _MAX_PART:
            raise WdaError(_OVERSIZED_PART)
        if len(buffer) < body_start + length:
            return found
        found.append(bytes(buffer[body_start:body_start + length]))
        del buffer[:body_start + length]
    if len(buffer) > _MAX_PART_HEADERS:
        raise WdaError(_OVERSIZED_PART)
    return found


async def mjpeg_frames(link: Link, path: str) -> AsyncIterator[bytes]:
    url = f"{link.base_url}{path}"
    try:
        async with httpx2.AsyncClient(timeout=httpx2.Timeout(_TIMEOUT, read=None), headers=bearer(link.token), verify=link.tls) as client:
            async with client.stream("GET", url) as response:
                if response.is_error:
                    raise WdaError(f"{url}: {response.status_code}")
                buffer = bytearray()
                async for chunk in response.aiter_raw():
                    buffer += chunk
                    for frame in _parts(buffer):
                        yield frame
    except httpx2.HTTPError as exc:
        raise WdaError(str(exc) or type(exc).__name__) from exc
