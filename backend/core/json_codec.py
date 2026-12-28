import json
from collections.abc import Callable
from typing import Any

from fastapi.encoders import jsonable_encoder
from pydantic_core import PydanticSerializationError, from_json, to_json


def encode(value: Any, fallback: Callable[[Any], Any] = jsonable_encoder) -> bytes:
    try:
        return to_json(value, inf_nan_mode="null", fallback=fallback)
    except PydanticSerializationError:
        return json.dumps(value, default=fallback, allow_nan=False, separators=(",", ":")).encode()


def decode(raw: bytes | str) -> Any:
    return from_json(raw, allow_inf_nan=False, cache_strings="keys")
