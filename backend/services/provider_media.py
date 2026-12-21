"""The models a provider serves that make pictures, videos or sound, and what they make."""

from __future__ import annotations

import asyncio
import time
from base64 import b64decode, b64encode
from pathlib import Path
from typing import Any, NamedTuple, Optional

import httpx2

from services import accounts, providers

IMAGE = "image"
VIDEO = "video"
AUDIO = "audio"
KINDS = (IMAGE, VIDEO, AUDIO)
SIZE = "size"
COUNT = "count"
VOICE = "voice"

_IMAGES = "images"
_GENERATIONS = "images/generations"
_VIDEOS = "videos"
_SPEECH = "audio/speech"
_LISTINGS = {
    IMAGE: ((f"{_IMAGES}/models", _IMAGES), ("models", _GENERATIONS)),
    VIDEO: ((f"{_VIDEOS}/models", _VIDEOS),),
    AUDIO: ((f"{_SPEECH}/models", _SPEECH), ("audio-models", _SPEECH), ("models", _SPEECH)),
}
_SIZE_FIELDS = (("aspect_ratio", "aspect_ratio"), ("resolution", "resolution"), ("resolutions", "resolution"))
_COUNT_FIELDS = ("n", "max_output_images", "max_images")
_COUNT_LIMIT = 4
_SOUNDS = {"audio", "music", "speech"}
_CHOICES = ("resolution", "aspect_ratio", "duration", VOICE)
_TEXT = "text"
_DONE = "completed"
_ENDED = {"failed", "cancelled", "expired"}
_POLL_SECONDS = 10.0
_VIDEO_WAIT_SECONDS = 1800.0
_LIST_TIMEOUT = httpx2.Timeout(5.0, read=15.0)
_TIMEOUT = httpx2.Timeout(15.0, read=600.0, write=120.0)
_SIGNATURES = (
    (b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"), (b"<svg", "svg"), (b"<?xml", "svg"),
    (b"ID3", "mp3"), (b"\xff\xfb", "mp3"), (b"\xff\xf3", "mp3"), (b"\xff\xf2", "mp3"), (b"\xff\xf1", "aac"), (b"\xff\xf9", "aac"),
    (b"OggS", "ogg"), (b"fLaC", "flac"), (b"\x1aE\xdf\xa3", "webm"),
)
_CONTAINERS = {b"WEBP": "webp", b"WAVE": "wav"}
_BRANDS = {b"M4A ": "m4a", b"qt  ": "mov"}


class Generated(NamedTuple):
    files: list[tuple[bytes, str]]
    cost: Optional[float]


class Refused(Exception):
    """What the provider answered in place of what was asked."""


def _values(raw: Any) -> list[str]:
    listed = raw.get("values") if isinstance(raw, dict) else raw
    return [str(value) for value in listed if isinstance(value, (str, int, float)) and not isinstance(value, bool)] if isinstance(listed, list) else []


def _highest(raw: Any) -> int:
    most = raw.get("max") if isinstance(raw, dict) else raw
    return most if isinstance(most, int) and most > 0 else 0


def _prices(raw: Any) -> dict[str, float]:
    listed = raw.get("per_image") if isinstance(raw, dict) else None
    return {size: float(price) for size, price in listed.items() if isinstance(price, (int, float))} if isinstance(listed, dict) else {}


def _option(name: str, values: list[str]) -> list[dict]:
    return [{"name": name, "values": values}] if values else []


def _entry(raw: dict, route: str, options: list[dict], **extra: Any) -> dict:
    return {"id": raw["id"], "label": raw.get("name") or raw["id"], "route": route, "options": options, "reference": False, "price": None, "prices": {}, **extra}


def _modalities(raw: dict) -> tuple[list[str], list[str]]:
    shape = raw.get("architecture") or {}
    return shape.get("input_modalities") or [], shape.get("output_modalities") or []


def _read_image(raw: dict, route: str) -> Optional[dict]:
    """A listed model that draws from a description, none for any other."""
    takes, gives = _modalities(raw)
    if not raw.get("id") or IMAGE not in gives or _TEXT not in takes:
        return None
    parameters = raw.get("supported_parameters")
    parameters = parameters if isinstance(parameters, dict) else {}
    field, sizes = next(((sent, _values(parameters.get(name))) for name, sent in _SIZE_FIELDS if _values(parameters.get(name))), ("", []))
    count = min(max(max((_highest(parameters.get(name)) for name in _COUNT_FIELDS), default=0), 1), _COUNT_LIMIT)
    prices = _prices(raw.get("pricing"))
    return _entry(
        raw,
        route,
        [*_option(SIZE, sizes), *_option(COUNT, [str(number) for number in range(1, count + 1)])],
        reference=route == _IMAGES and IMAGE in takes,
        prices={size: prices[size] for size in sizes if size in prices},
        price=min(prices.values(), default=None),
        size_field=field if route == _IMAGES else SIZE,
    )


def _catalog(raw: dict, wanted: set[str]) -> Optional[dict]:
    """The parameters a media catalog entry declares for its first wanted output, when text alone drives it."""
    outputs = [item for item in raw.get("output_modalities") or [] if isinstance(item, dict) and item.get("type") in wanted]
    taken = [item.get("type") for item in raw.get("input_modalities") or [] if isinstance(item, dict)]
    if not raw.get("id") or not outputs or (raw.get("required_input_modalities") or taken or [_TEXT]) != [_TEXT]:
        return None
    parameters = outputs[0].get("supported_parameters")
    return parameters if isinstance(parameters, dict) else {}


def _from_catalog(raw: dict, route: str, parameters: dict) -> dict:
    known = {name: parameters[name] for name in _CHOICES if name in parameters}
    return _entry(raw, route, [option for name, declared in known.items() for option in _option(name, _values(declared))], declared=known)


def _read_video(raw: dict, route: str) -> Optional[dict]:
    """A listed model that films a description, with the choices it declares."""
    parameters = _catalog(raw, {VIDEO})
    return None if parameters is None else _from_catalog(raw, route, parameters)


def _read_audio(raw: dict, route: str) -> Optional[dict]:
    """A listed model that speaks a text or plays a description, with its voices."""
    parameters = _catalog(raw, _SOUNDS)
    if parameters is not None:
        return _from_catalog(raw, route, parameters)
    takes, gives = _modalities(raw)
    if not raw.get("id") or takes != [_TEXT] or not _SOUNDS & set(gives):
        return None
    listed = raw.get("supported_parameters")
    return _entry(raw, route, _option(VOICE, _values(listed.get("voices")) if isinstance(listed, dict) else []))


_READERS = {IMAGE: _read_image, VIDEO: _read_video, AUDIO: _read_audio}


async def _listed(client: httpx2.AsyncClient, root: str, kind: str) -> list[dict]:
    for path, route in _LISTINGS[kind]:
        found = await providers.listing(client, providers.endpoint(root, path), lambda raw: _READERS[kind](raw, route))
        if found:
            return sorted(found, key=lambda entry: entry["label"].lower())
    return []


async def models(provider: dict) -> dict[str, list[dict]]:
    """The models of a provider that make each kind of media, from the first listing that declares any."""
    root, headers = providers.api_root(provider), accounts.auth_headers(provider.get("auth") or {})
    async with httpx2.AsyncClient(timeout=_LIST_TIMEOUT, headers=headers) as client:
        found = await asyncio.gather(*(_listed(client, root, kind) for kind in KINDS))
    return dict(zip(KINDS, found))


def kind_of(data: bytes) -> Optional[str]:
    """The format of a picture, a video or a sound, from its own first bytes."""
    if data[:4] == b"RIFF" and data[8:12] in _CONTAINERS:
        return _CONTAINERS[data[8:12]]
    if data[4:8] == b"ftyp":
        return _BRANDS.get(data[8:12], "mp4")
    start = data[:256].lstrip()
    return next((kind for mark, kind in _SIGNATURES if start.startswith(mark)), None)


def _reference(path: Path) -> dict:
    data = path.read_bytes()
    url = f"data:image/{kind_of(data) or 'png'};base64,{b64encode(data).decode()}"
    return {"type": "image_url", "image_url": {"url": url}}


async def _picture(client: httpx2.AsyncClient, item: dict) -> bytes:
    if item.get("b64_json"):
        return b64decode(item["b64_json"])
    answer = await client.get(item.get("url") or "")
    answer.raise_for_status()
    return answer.content


def chosen(model: dict, options: dict[str, str]) -> dict[str, str]:
    """The options a request takes: only values the model lists, so nothing else reaches the provider."""
    return {option["name"]: options[option["name"]] for option in model["options"] if options.get(option["name"]) in option["values"]}


def _cost(body: dict) -> Optional[float]:
    cost = (body.get("usage") or {}).get("cost") if isinstance(body, dict) else None
    return float(cost) if isinstance(cost, (int, float)) else None


async def _draw(client: httpx2.AsyncClient, root: str, auth: dict, model: dict, prompt: str, picked: dict[str, str], references: list[Path]) -> Generated:
    payload: dict[str, Any] = {"model": model["id"], "prompt": prompt, "n": int(picked.get(COUNT, "1"))}
    if SIZE in picked:
        payload[model["size_field"]] = picked[SIZE]
    if references and model["reference"]:
        payload["input_references"] = await asyncio.to_thread(lambda: [_reference(path) for path in references])
    answer = await client.post(providers.endpoint(root, model["route"]), json=payload, headers=accounts.auth_headers(auth))
    if not answer.is_success:
        raise Refused(providers.error_text(answer, auth))
    body = answer.json()
    pictures = await asyncio.gather(*(_picture(client, item) for item in body.get("data") or []))
    if not pictures and body.get("error"):
        raise Refused(providers.error_text(answer, auth))
    return Generated([(data, kind) for data in pictures if (kind := kind_of(data))], _cost(body))


async def _speak(client: httpx2.AsyncClient, root: str, auth: dict, model: dict, prompt: str, picked: dict[str, str]) -> Generated:
    answer = await client.post(providers.endpoint(root, model["route"]), json={"model": model["id"], "input": prompt, **picked}, headers=accounts.auth_headers(auth))
    if not answer.is_success:
        raise Refused(providers.error_text(answer, auth))
    kind = kind_of(answer.content)
    return Generated([(answer.content, kind)] if kind else [], None)


def _declared(model: dict, name: str, shown: str) -> Any:
    """A picked value as the model lists it, a number where it lists numbers."""
    raw = model["declared"][name]
    return next(value for value in (raw.get("values") if isinstance(raw, dict) else raw) if str(value) == shown)


async def _film(client: httpx2.AsyncClient, root: str, auth: dict, model: dict, prompt: str, picked: dict[str, str]) -> Generated:
    headers = accounts.auth_headers(auth)
    declared = {name: _declared(model, name, shown) for name, shown in picked.items()}
    answer = await client.post(providers.endpoint(root, model["route"]), json={"model": model["id"], "prompt": prompt, **declared}, headers=headers)
    if not answer.is_success:
        raise Refused(providers.error_text(answer, auth))
    job = str(answer.json().get("id") or "")
    if not job:
        raise Refused("The provider answered without a job.")
    status, deadline = answer, time.monotonic() + _VIDEO_WAIT_SECONDS
    while (body := status.json()).get("status") != _DONE:
        if body.get("status") in _ENDED:
            raise Refused(providers.read_error(body)[0] or f"The video {body['status']}.")
        if time.monotonic() > deadline:
            raise Refused("The video was not ready in time.")
        await asyncio.sleep(_POLL_SECONDS)
        status = await client.get(providers.endpoint(root, f"{model['route']}/{job}"), headers=headers)
        if not status.is_success:
            raise Refused(providers.error_text(status, auth))
    content = await client.get(providers.endpoint(root, f"{model['route']}/{job}/content"), headers=headers)
    if not content.is_success:
        raise Refused(providers.error_text(content, auth))
    kind = kind_of(content.content)
    return Generated([(content.content, kind)] if kind else [], _cost(body))


async def generate(provider: dict, kind: str, model: dict, prompt: str, options: dict[str, str], references: list[Path]) -> Generated:
    """What a model makes of a description, already downloaded."""
    auth, root, picked = provider.get("auth") or {}, providers.api_root(provider), chosen(model, options)
    async with httpx2.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        try:
            if kind == IMAGE:
                made = await _draw(client, root, auth, model, prompt, picked, references)
            elif kind == VIDEO:
                made = await _film(client, root, auth, model, prompt, picked)
            else:
                made = await _speak(client, root, auth, model, prompt, picked)
        except (httpx2.HTTPError, ValueError) as exc:
            raise Refused(f"The provider could not be reached: {type(exc).__name__}") from exc
    if not made.files:
        raise Refused("The provider answered without a file.")
    return made
