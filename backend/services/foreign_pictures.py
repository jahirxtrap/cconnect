"""Pictures Pillow does not read: the ones made of light, and what cameras leave in their raw files."""

import io
import itertools
from collections.abc import Iterator
from contextlib import suppress
from typing import Any, BinaryIO

_LIGHT_MARKS = {b"v/1\x01": "EXR", b"#?RADIANCE": "HDR", b"#?RGBE": "HDR"}
_MARK_BYTES = 10
_SCREEN_CURVE = "maxval*pow(val/maxval,1/2.2)"
_JPEG_MARK = b"\xff\xd8\xff"
_JPEG_HEAD = 1024 * 1024


def light_format(handle: BinaryIO) -> str:
    """The format of a picture that stores light instead of shades; empty for any other."""
    head = handle.read(_MARK_BYTES)
    handle.seek(0)
    return next((name for mark, name in _LIGHT_MARKS.items() if head.startswith(mark)), "")


def open_light(handle: BinaryIO, name: str) -> Any:
    """A picture that stores light, as the shades a screen shows it with."""
    import av
    import av.filter

    with av.open(handle) as container:
        frame = next(container.decode(video=0))
        graph = av.filter.Graph()
        nodes = [
            graph.add_buffer(width=frame.width, height=frame.height, format=frame.format, time_base=container.streams.video[0].time_base),
            graph.add("format", "gbrp16le"),
            graph.add("lutrgb", r=_SCREEN_CURVE, g=_SCREEN_CURVE, b=_SCREEN_CURVE),
            graph.add("format", "rgb24"),
            graph.add("buffersink"),
        ]
        for node, after in itertools.pairwise(nodes):
            node.link_to(after)
        graph.configure()
        graph.vpush(frame)
        picture = graph.vpull().to_image()
    picture.format = name
    return picture


def _jpegs(data: bytes) -> Iterator[tuple[int, int]]:
    """How many pixels each JPEG inside a file has, and where it begins."""
    from PIL import Image

    at = data.find(_JPEG_MARK)
    while at >= 0:
        with suppress(Exception), Image.open(io.BytesIO(data[at : at + _JPEG_HEAD])) as picture:
            yield picture.width * picture.height, at
        at = data.find(_JPEG_MARK, at + len(_JPEG_MARK))


def _keep_shot(picture: Any, shot: Any) -> None:
    """Gives a preview what its raw file says of the shot, such as which side is up."""
    from PIL import ExifTags, Image

    kept = picture.getexif()
    if kept:
        return
    kept.update({tag: value for tag, value in shot.items() if tag not in tuple(ExifTags.IFD)})
    for ifd in (ExifTags.IFD.Exif, ExifTags.IFD.GPSInfo):
        kept.get_ifd(ifd).update(shot.get_ifd(ifd))
    turned = Image.Exif()
    turned[ExifTags.Base.Orientation] = shot.get(ExifTags.Base.Orientation, 1)
    picture.info["exif"] = turned.tobytes()


def open_raw(handle: BinaryIO, name: str) -> Any:
    """The largest picture a camera left ready inside its raw file."""
    from PIL import Image

    data = handle.read()
    _size, at = max(_jpegs(data), default=(0, -1))
    if at < 0:
        raise ValueError("no picture inside this raw file")
    picture = Image.open(io.BytesIO(data[at:]))
    handle.seek(0)
    with suppress(Exception), Image.open(handle) as raw:
        _keep_shot(picture, raw.getexif())
    picture.format = name
    return picture
