"""What each media file is and whether an app shows it as it is, by the table both are built with."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, BinaryIO

from core.paths import MEDIA_FORMATS_FILE

VECTOR = "svg"
_COMMON_SOUND = ("aac", "mp3", "opus", "vorbis", "flac")
_FORMATS: dict[str, dict[str, list[str]]] = json.loads(MEDIA_FORMATS_FILE.read_text(encoding="utf-8"))


def _extension(name: str) -> str:
    return Path(name).suffix[1:].lower()


def _any(kind: str, name: str) -> bool:
    return any(_extension(name) in extensions for extensions in _FORMATS[kind].values())


def is_image(name: str) -> bool:
    """Whether it is a picture made of pixels, the ones the server can scale."""
    return _any("image", name) and _extension(name) != VECTOR


def is_video(name: str) -> bool:
    return _any("video", name)


def is_audio(name: str) -> bool:
    return _any("audio", name)


def needs_rendering(name: str) -> bool:
    """Whether a browser cannot draw this picture, so an app only sees what the server makes of it."""
    return _extension(name) in _FORMATS["image"]["rendered"]


def is_common_sound(codec: str) -> bool:
    """Whether every browser decodes this sound inside a video; one that does not plays it silent."""
    return codec in _COMMON_SOUND


@lru_cache(maxsize=1)
def _pictures() -> Any:
    from pi_heif import register_heif_opener
    from PIL import Image

    register_heif_opener()
    return Image


def open_picture(handle: BinaryIO) -> Any:
    """The picture in a file, read only as far as its header."""
    return _pictures().open(handle)
