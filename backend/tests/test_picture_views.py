import base64
import io
from pathlib import Path

import pytest
from fastapi import HTTPException
from PIL import Image

from services import attachments, file_info, media_formats
from services.attachments import Asked

RED = (220, 30, 40)
ORIENTATION = 0x0112
TURNED = 6
PHONE_PHOTO = (
    "AAAAHGZ0eXBoZWljAAAAAG1pZjFoZWljbWlhZgAAAX1tZXRhAAAAAAAAACFoZGxyAAAAAAAAAABwaWN0AAAAAAAAAAAAAAAAAAAAACJpbG9jAAAAAERAAAEA"
    "AQAAAAABoQABAAAAAAAAABgAAAAjaWluZgAAAAAAAQAAABVpbmZlAgAAAAABAABodmMxAAAAAA5waXRtAAAAAAABAAAA/WlwcnAAAADdaXBjbwAAAHZodmND"
    "AQNwAAAAkAAAAAAAHvAA/P34+AAADwNgAAEAGEABDAH//wNwAAADAJAAAAMAAAMAHroCQGEAAQAqQgEBA3AAAAMAkAAAAwAAAwAeoCCBBZbq5Ka5uAhoMCAA"
    "AAMDIAAAAwAhYgABAAZEAcFzwIkAAAATY29scm5jbHgAAQANAAaAAAAAFGlzcGUAAAAAAAAAQAAAAEAAAAAoY2xhcAAAAEAAAAABAAAAMAAAAAEAAAAAAAAA"
    "Av////AAAAACAAAAEHBpeGkAAAAAAwgICAAAABhpcG1hAAAAAAAAAAEAAQWBAgMFhAAAACBtZGF0AAAAFCgBrwQY+Mpx1//w2R+QgLgBkhHn"
)


def _drawn(path, **asked) -> Image.Image:
    kind, body = attachments.rendering(path, Asked(**asked))[1]()
    image = Image.open(io.BytesIO(body))
    assert kind == Image.MIME[image.format]
    return image


@pytest.mark.parametrize("extension", ["tif", "tga", "jp2", "dds", "pcx", "ppm", "qoi", "sgi", "dib"])
def test_a_picture_no_browser_draws_is_viewed_and_scaled(tmp_path, extension):
    path = tmp_path / f"photo.{extension}"
    Image.new("RGB", (64, 64), RED).save(path)
    assert media_formats.needs_rendering(path.name)
    seen = _drawn(path, view=True)
    assert seen.size == (64, 64)
    assert all(abs(got - wanted) < 12 for got, wanted in zip(seen.convert("RGB").getpixel((32, 32)), RED))
    assert _drawn(path, size=512).size == (64, 64)
    assert max(_drawn(path, fit=16).size) == 16
    assert file_info.describe(path)["image"]["width"] == 64


def test_a_phone_photo_is_viewed_and_scaled(tmp_path):
    path = tmp_path / "photo.heic"
    path.write_bytes(base64.b64decode(PHONE_PHOTO))
    assert _drawn(path, view=True).size == (64, 48)
    assert _drawn(path, fit=32).size == (32, 24)
    assert _drawn(path, size=24).size == (32, 24)


def test_a_picture_inside_an_archive_is_viewed_too():
    body = base64.b64decode(PHONE_PHOTO)
    viewed = attachments.member_response(([body], "photo.heic", len(body)), True, "inline")
    assert viewed.media_type == "image/jpeg"
    assert Image.open(io.BytesIO(viewed.body)).size == (64, 48)
    saved = attachments.member_response(([body], "photo.heic", len(body)), False, "attachment")
    assert saved.headers["content-disposition"].startswith("attachment") and saved.headers["content-length"] == str(len(body))
    with pytest.raises(HTTPException):
        attachments.member_response(None, True, "inline")


def test_a_deep_scan_keeps_its_shades(tmp_path):
    path = tmp_path / "scan.tif"
    scan = Image.new("I;16", (2, 1))
    scan.putpixel((0, 0), 1000)
    scan.putpixel((1, 0), 60000)
    scan.resize((64, 32), Image.Resampling.NEAREST).save(path)
    seen = _drawn(path, view=True).convert("L")
    assert seen.getpixel((4, 4)) < 10 and seen.getpixel((60, 4)) > 245


def test_a_picture_turned_by_its_camera_is_drawn_upright(tmp_path):
    path = tmp_path / "phone.jpg"
    exif = Image.Exif()
    exif[ORIENTATION] = TURNED
    Image.effect_noise((2000, 1000), 90).save(path, exif=exif)
    turned = _drawn(path, fit=200)
    assert turned.height > turned.width


def test_what_a_browser_draws_is_served_as_it_is(tmp_path):
    path = tmp_path / "photo.png"
    Image.new("RGBA", (8, 8), RED).save(path)
    assert attachments.rendering(path, Asked(view=True)) is None
    assert attachments.rendering(path, Asked()) is None
    render, original_allowed = attachments.rendering(path, Asked(size=512))[1:]
    assert render() is None and original_allowed


def test_the_kinds_follow_the_table_the_apps_share():
    assert media_formats.is_image("A.HEIC") and media_formats.is_image("a.avif") and not media_formats.is_image("a.svg")
    assert [media_formats.kind_of(Path(name)) for name in ("a.WMV", "a.mkv", "a.wma", "a.jxl")] == ["video", "video", "audio", "image"]
    assert media_formats.is_audio("a.ape") and not media_formats.is_audio("a")
