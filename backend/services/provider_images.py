"""The image models a provider serves and the pictures they make."""

from __future__ import annotations

import asyncio
from base64 import b64decode, b64encode
from pathlib import Path
from typing import Any, NamedTuple, Optional

import httpx

from services import accounts, providers

IMAGES = "images"
GENERATIONS = "images/generations"

_LISTINGS = ((f"{IMAGES}/models", IMAGES), ("models", GENERATIONS))
_SIZE_FIELDS = (("aspect_ratio", "aspect_ratio"), ("resolution", "resolution"), ("resolutions", "resolution"))
_COUNT_FIELDS = ("n", "max_output_images", "max_images")
_COUNT_LIMIT = 4
_LIST_TIMEOUT = httpx.Timeout(5.0, read=15.0)
_TIMEOUT = httpx.Timeout(15.0, read=600.0, write=120.0)
_KINDS = ((b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"), (b"<svg", "svg"), (b"<?xml", "svg"))


class Generated(NamedTuple):
    images: list[tuple[bytes, str]]
    cost: Optional[float]


class Refused(Exception):
    """What the provider answered in place of a picture."""


def _values(raw: Any) -> list[str]:
    listed = raw.get("values") if isinstance(raw, dict) else raw
    return [value for value in listed if isinstance(value, str)] if isinstance(listed, list) else []


def _highest(raw: Any) -> int:
    most = raw.get("max") if isinstance(raw, dict) else raw
    return most if isinstance(most, int) and most > 0 else 0


def _prices(raw: Any) -> dict[str, float]:
    listed = raw.get("per_image") if isinstance(raw, dict) else None
    return {size: float(price) for size, price in listed.items() if isinstance(price, (int, float))} if isinstance(listed, dict) else {}


def _read(raw: dict, route: str) -> Optional[dict]:
    """A listed model that draws from a description, none for any other."""
    shape = raw.get("architecture") or {}
    takes, gives = shape.get("input_modalities") or [], shape.get("output_modalities") or []
    if not raw.get("id") or "image" not in gives or "text" not in takes:
        return None
    parameters = raw.get("supported_parameters")
    parameters = parameters if isinstance(parameters, dict) else {}
    field, sizes = next(((sent, _values(parameters.get(name))) for name, sent in _SIZE_FIELDS if _values(parameters.get(name))), ("", []))
    count = max((_highest(parameters.get(name)) for name in _COUNT_FIELDS), default=0)
    prices = _prices(raw.get("pricing"))
    return {
        "id": raw["id"],
        "label": raw.get("name") or raw["id"],
        "sizes": sizes,
        "count": min(max(count, 1), _COUNT_LIMIT),
        "reference": route == IMAGES and "image" in takes,
        "prices": {size: prices[size] for size in sizes if size in prices},
        "price": min(prices.values(), default=None),
        "route": route,
        "size_field": field if route == IMAGES else "size",
    }


async def models(provider: dict) -> list[dict]:
    """The models of a provider that make images from a text, from the first listing that declares any."""
    root, headers = providers.api_root(provider), accounts.auth_headers(provider.get("auth") or {})
    async with httpx.AsyncClient(timeout=_LIST_TIMEOUT, headers=headers) as client:
        for path, route in _LISTINGS:
            found = await providers.listing(client, providers.endpoint(root, path), lambda raw: _read(raw, route))
            if found:
                return sorted(found, key=lambda entry: entry["label"].lower())
    return []


def kind_of(data: bytes) -> Optional[str]:
    """The format of a picture, from its own first bytes."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    start = data[:256].lstrip()
    return next((kind for mark, kind in _KINDS if start.startswith(mark)), None)


def _reference(path: Path) -> dict:
    data = path.read_bytes()
    url = f"data:image/{kind_of(data) or 'png'};base64,{b64encode(data).decode()}"
    return {"type": "image_url", "image_url": {"url": url}}


async def _picture(client: httpx.AsyncClient, item: dict) -> bytes:
    if item.get("b64_json"):
        return b64decode(item["b64_json"])
    answer = await client.get(item.get("url") or "")
    answer.raise_for_status()
    return answer.content


async def generate(provider: dict, model: dict, prompt: str, size: str, count: int, references: list[Path]) -> Generated:
    """The pictures a model makes of a description, already downloaded."""
    payload: dict[str, Any] = {"model": model["id"], "prompt": prompt, "n": min(max(count, 1), model["count"])}
    if size in model["sizes"]:
        payload[model["size_field"]] = size
    if references and model["reference"]:
        payload["input_references"] = await asyncio.to_thread(lambda: [_reference(path) for path in references])
    auth = provider.get("auth") or {}
    url = providers.endpoint(providers.api_root(provider), model["route"])
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        try:
            answer = await client.post(url, json=payload, headers=accounts.auth_headers(auth))
            if not answer.is_success:
                raise Refused(providers.error_text(answer, auth))
            body = answer.json()
            pictures = await asyncio.gather(*(_picture(client, item) for item in body.get("data") or []))
        except (httpx.HTTPError, ValueError) as exc:
            raise Refused(f"The provider could not be reached: {type(exc).__name__}") from exc
    images = [(data, kind) for data in pictures if (kind := kind_of(data))]
    if not images:
        raise Refused(providers.error_text(answer, auth) if body.get("error") else "The provider answered without an image.")
    cost = (body.get("usage") or {}).get("cost")
    return Generated(images, float(cost) if isinstance(cost, (int, float)) else None)
