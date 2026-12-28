"""What each media file is and whether an app shows it as it is, by the table both are built with."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, BinaryIO, Optional

from core.paths import MEDIA_FORMATS_FILE
from services import files, foreign_pictures

IMAGE = "image"
VIDEO = "video"
AUDIO = "audio"

VECTOR = "svg"
_COMMON_SOUND = ("aac", "mp3", "opus", "vorbis", "flac")
_FORMATS: dict[str, dict[str, list[str]]] = json.loads(MEDIA_FORMATS_FILE.read_text(encoding="utf-8"))
_PICTURES = _FORMATS[IMAGE]


def _extension(name: str) -> str:
    return Path(name).suffix[1:].lower()


def _any(kind: str, name: str) -> bool:
    return any(_extension(name) in extensions for extensions in _FORMATS[kind].values())


def is_image(name: str) -> bool:
    """Whether it is a picture made of pixels, the ones the server can scale."""
    return _any(IMAGE, name) and _extension(name) != VECTOR


def is_audio(name: str) -> bool:
    return _any(AUDIO, name)


def kind_of(source: files.StoredFile) -> Optional[str]:
    """Whether a file is a picture, a video or sound, by its name or else by its first bytes."""
    if _extension(source.name) == VECTOR:
        return None
    named = next((kind for kind in _FORMATS if _any(kind, source.name)), None)
    found = named or files.kind_of(source)
    return found if found in _FORMATS else None


def needs_rendering(name: str) -> bool:
    """Whether a browser cannot draw this picture, so an app only sees what the server makes of it."""
    return _extension(name) in (*_PICTURES["rendered"], *_PICTURES["raw"])


def is_drawn(source: files.StoredFile) -> bool:
    """Whether an app draws this picture as it is, by its name or else by its format."""
    if _any(IMAGE, source.name):
        return not needs_rendering(source.name)
    try:
        with source.open("rb") as handle, open_picture(handle) as picture:
            return picture.format.lower() in _PICTURES["native"]
    except Exception:
        return True


def is_common_sound(codec: str) -> bool:
    """Whether every browser decodes this sound inside a video; one that does not plays it silent."""
    return codec in _COMMON_SOUND


@lru_cache(maxsize=1)
def _pictures() -> Any:
    from PIL import Image
    from pillow_heif import register_heif_opener

    register_heif_opener()
    return Image


def open_picture(handle: BinaryIO, name: str = "") -> Any:
    """The picture in a file, read only as far as its header when its format allows it."""
    pictures = _pictures()
    if _extension(name) in _PICTURES["raw"]:
        return foreign_pictures.open_raw(handle, _extension(name).upper())
    light = foreign_pictures.light_format(handle)
    return foreign_pictures.open_light(handle, light) if light else pictures.open(handle)
