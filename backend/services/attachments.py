"""Composes composer attachments into the prompt: every attachment gets an ``@``-mention
of its absolute host path; images additionally become embedded base64 blocks so the model
can see them."""

import base64
import io
import mimetypes
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
lazy import av
lazy from PIL import ImageOps

from core.responses import LIVE_HEADERS, Rendering, file_response, rendition_response
from services import archives, cross_messages
from services import shared as shared_service
from services.files import StoredFile
from services.media_formats import AUDIO, IMAGE, VIDEO, is_audio, is_drawn, is_image, kind_of, needs_rendering, open_picture
from services.media_stream import PLAYLIST_TYPE, Damaged, NotPlayable, streams

_MAX_DIMENSION = 1568
_VIEW_DIMENSION = 8192
_STILL_AT = 0.1
_DEEP_MODES = ("I", "F")
_WHITE = 255
RENDITION_LIMIT = 1024


@dataclass(frozen=True)
class Asked:
    """What an app asks of a file: a cover, a long side, a picture it can draw or media it can play."""

    size: Annotated[int | None, Query(ge=1)] = None
    fit: Annotated[int | None, Query(ge=1)] = None
    view: bool = False
    stream: bool = False


def thumbnail_size(size: int | None) -> int | None:
    return min(size, RENDITION_LIMIT) if size else None


def _side(img, cover: bool) -> int:
    return min(img.size) if cover else max(img.size)


def _shallow(img):
    """A picture of deep samples, such as a scan or a depth map, stretched over the shades a screen has."""
    whole = img.convert("F")
    low, high = whole.getextrema()
    scale = _WHITE / (high - low) if high > low else 0
    return whole.point(lambda value: value * scale + -low * scale).convert("L")


def _encoded(img, limit: int, cover: bool) -> tuple[str, bytes]:
    side = _side(img, cover)
    target = (ceil(img.width * limit / side), ceil(img.height * limit / side)) if side > limit else None
    if target:
        img.draft(None, target)
    img.load()
    profile = img.info.get("icc_profile") if img.mode in ("RGB", "RGBA", "P") else None
    if img.mode.startswith(_DEEP_MODES):
        img = _shallow(img)
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    if target:
        img = img.copy()
        img.thumbnail(target)
    img = ImageOps.exif_transpose(img)
    buf = io.BytesIO()
    if has_alpha:
        img.convert("RGBA").save(buf, format="PNG", icc_profile=profile)
        return "image/png", buf.getvalue()
    img.convert("RGB").save(buf, format="JPEG", quality=85, icc_profile=profile)
    return "image/jpeg", buf.getvalue()


def shrunk(
    source: StoredFile | bytes,
    limit: int,
    cover: bool = False,
    stills_only: bool = False,
    reduce_only: bool = False,
    name: str = "",
) -> tuple[str, bytes] | None:
    known = name if isinstance(source, bytes) else source.name
    try:
        with io.BytesIO(source) if isinstance(source, bytes) else source.open("rb") as handle, open_picture(handle, known) as img:
            if stills_only and getattr(img, "is_animated", False):
                return None
            if reduce_only and _side(img, cover) <= limit:
                return None
            encoded = _encoded(img, limit, cover)
        original = len(source) if isinstance(source, bytes) else source.stat().st_size
        return None if reduce_only and len(encoded[1]) >= original else encoded
    except Exception:
        return None


def video_still(source: StoredFile, limit: int) -> tuple[str, bytes] | None:
    """A frame a tenth of the way into the video."""
    try:
        with source.open("rb") as handle, av.open(handle) as container:
            stream = container.streams.video[0]
            target = (stream.start_time or 0) + int((stream.duration or 0) * _STILL_AT)
            try:
                container.seek(target, stream=stream)
            except av.FFmpegError:
                target = 0
            still = None
            for frame in container.decode(stream):
                still = frame
                if frame.pts is None or frame.pts >= target:
                    break
            return _encoded(still.to_image(), limit, cover=True) if still else None
    except Exception:
        return None


def audio_cover(source: StoredFile, limit: int) -> tuple[str, bytes] | None:
    """The picture an audio file carries, such as its album cover."""
    try:
        with source.open("rb") as handle, av.open(handle) as container:
            picture = next((s for s in container.streams if s.disposition & av.stream.Disposition.attached_pic), None)
            packet = next(container.demux(picture), None) if picture is not None else None
            return shrunk(bytes(packet), limit, cover=True) if packet is not None and packet.size else None
    except Exception:
        return None


def rendering(source: StoredFile, asked: Asked) -> Rendering | None:
    """What an app gets when it asks for more than the file itself; None serves the file."""
    limit = thumbnail_size(asked.size or asked.fit)
    kind = kind_of(source) if limit or asked.view else None
    if kind == IMAGE:
        drawn = is_drawn(source)
        if not limit:
            return None if drawn else ("view", lambda: shrunk(source, _VIEW_DIMENSION), False)
        cover = asked.size is not None
        variant = f"side{limit}" if cover else f"long{limit}"
        return variant, lambda: shrunk(source, limit, cover=cover, stills_only=drawn, reduce_only=drawn), drawn
    if asked.size and kind == VIDEO:
        return f"still{limit}", lambda: video_still(source, limit), False
    if asked.size and kind == AUDIO:
        return f"cover{limit}", lambda: audio_cover(source, limit), False
    return None


def asked_response(request: Request, source: StoredFile, asked: Asked) -> Response | None:
    """The answer to what an app asked of a file; None serves the file itself."""
    if not asked.stream:
        return rendition_response(request, source, rendering(source, asked))
    try:
        playlist = streams.playlist(source)
    except NotPlayable as exc:
        raise HTTPException(status_code=415, detail="nothing to play in this file") from exc
    except Damaged as exc:
        raise HTTPException(status_code=422, detail="this file is damaged") from exc
    return Response(playlist, media_type=PLAYLIST_TYPE, headers=LIVE_HEADERS)


def local_response(request: Request, source: Path, asked: Asked, filename: str) -> Response:
    return asked_response(request, source, asked) or file_response(
        request, source, filename=filename, content_disposition_type="inline"
    )


@contextmanager
def archive_errors() -> Generator[None]:
    """Turns what an archive refuses into its answer, telling apart the one that asks for a password."""
    try:
        yield
    except archives.Locked as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def member_response(member: tuple[Iterable[bytes], str, int | None] | None, view: bool, disposition: str) -> Response:
    """A file inside an archive, a picture as the app draws it when it asks to view one."""
    if member is None:
        raise HTTPException(status_code=404, detail="member not found")
    chunks, name, size = member
    drawn = shrunk(b"".join(chunks), _VIEW_DIMENSION, name=name) if view and needs_rendering(name) else None
    if drawn is not None:
        return Response(drawn[1], media_type=drawn[0])
    headers = {"Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}"}
    if size:
        headers["Content-Length"] = str(size)
    return StreamingResponse(chunks, headers=headers, media_type="application/octet-stream")


def encode_image(path: Path) -> tuple[str, str] | None:
    encoded = shrunk(path, _MAX_DIMENSION)
    return (encoded[0], base64.b64encode(encoded[1]).decode("ascii")) if encoded else None


def encode_audio(path: Path) -> tuple[str, str] | None:
    mime = mimetypes.guess_type(path.name)[0]
    return (mime, base64.b64encode(path.read_bytes()).decode("ascii")) if mime and is_audio(path.name) else None


def mention(path: Path) -> str:
    text = str(path)
    return f'@"{text}"' if any(character.isspace() for character in text) else f"@{text}"


def image_paths(relpaths: list[str]) -> list[Path]:
    found = (shared_service.resolve_file(rel) for rel in relpaths)
    return [path for path in found if path is not None and is_image(path.name)]


def compose_prompt(text: str, relpaths: list[str]) -> tuple[str, list[dict]]:
    images: list[dict] = []
    mentions: list[str] = []
    for rel in relpaths:
        path = shared_service.resolve_file(rel)
        if path is None:
            continue
        if is_image(path.name):
            encoded = encode_image(path)
            if encoded:
                media, data = encoded
                images.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": media, "data": data},
                })
        mentions.append(mention(path))
    return cross_messages.extended(text, " ".join(mentions)) if mentions else text, images
