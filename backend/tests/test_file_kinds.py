import io
import struct
import zipfile
from fractions import Fraction

import av
import pytest
from PIL import ExifTags, Image

from services import attachments, file_info, file_kinds, files, media_formats
from services.attachments import Asked

LIT = (200, 120, 40)


def _zip(*names: str, first: bytes = b"") -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as archive:
        if first:
            archive.writestr("mimetype", first)
        for name in names:
            archive.writestr(name, b"x")
    return held.getvalue()


def _picture(kind: str) -> bytes:
    held = io.BytesIO()
    Image.new("RGB", (48, 32), LIT).save(held, kind)
    return held.getvalue()


HEADS = [
    ("notes", b"MAC address list\nBM and GIF8 are plain words here\n", None),
    ("code.ts", b"export const a = 1;\n", None),
    ("video.ts", (b"G" + bytes(187)) * 4, "video"),
    ("video.mts", (bytes(4) + b"G" + bytes(187)) * 4, "video"),
    ("photo", _picture("PNG"), "image"),
    ("photo", _picture("JPEG"), "image"),
    ("photo", b"\xff\x0a\x52\x21", "image"),
    ("phone", b"\x00\x00\x00\x1cftypheic\x00\x00\x00\x00mif1", "image"),
    ("song", b"ID3\x04\x00\x00", "audio"),
    ("song", b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00", "audio"),
    ("clip", b"\x00\x00\x00\x20ftypisom\x00\x00\x00\x00", "video"),
    ("paper", b"%PDF-1.7\n", "pdf"),
    ("paper", _zip("[Content_Types].xml", "word/document.xml"), "document"),
    ("sums", _zip("[Content_Types].xml", "xl/workbook.xml"), "sheet"),
    ("talk", _zip("[Content_Types].xml", "ppt/presentation.xml"), "slides"),
    ("talk.pot", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "slides"),
    ("paper.dot", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "document"),
    ("tale", _zip(first=b"application/epub+zip"), "book"),
    ("things", _zip("a.txt"), "archive"),
    ("things", b"7z\xbc\xaf\x27\x1c\x00\x04", "archive"),
]


@pytest.mark.parametrize("name, head, kind", HEADS)
def test_a_file_is_told_by_its_first_bytes(tmp_path, name, head, kind):
    path = tmp_path / name
    path.write_bytes(head)
    assert files.kind_of(path) == kind
    assert files.entry(path, path.stat(), False)["kind"] == (kind if file_kinds.is_ambiguous(name) else None)


def test_only_a_file_with_an_ambiguous_extension_is_read_to_list_it(tmp_path, monkeypatch):
    read = []
    monkeypatch.setattr(files, "kind_of", lambda path: read.append(path.name))
    for name in ("photo.png", "thing", "clip.ts", "clip.ts"):
        path = tmp_path / name
        path.write_bytes(b"%PDF-1.7\n")
        files.entry(path, path.stat(), False)
    files.entry(tmp_path, tmp_path.stat(), True)
    assert read[:1] == ["clip.ts"] and set(read) == {"clip.ts"}


def test_a_rewritten_file_is_told_again(tmp_path):
    path = tmp_path / "clip.ts"
    path.write_bytes((b"G" + bytes(187)) * 4)
    assert files.entry(path, path.stat(), False)["kind"] == "video"
    path.write_bytes(b"export const a = 1;\n")
    assert files.entry(path, path.stat(), False)["kind"] is None


def _shown(path, **asked) -> Image.Image:
    return Image.open(io.BytesIO(attachments.rendering(path, Asked(**asked))[1]()[1])).convert("RGB")


@pytest.mark.parametrize("codec, extension", [("exr", "exr"), ("hdr", "hdr")])
def test_a_picture_made_of_light_is_shown_with_the_shades_of_a_screen(tmp_path, codec, extension):
    frame = av.VideoFrame(48, 32, "gbrpf32le")
    for plane, shade in zip(frame.planes, (LIT[1], LIT[2], LIT[0])):
        plane.update(struct.pack("<f", (shade / 255) ** 2.2) * (plane.buffer_size // 4))
    encoder = av.CodecContext.create(codec, "w")
    encoder.width, encoder.height, encoder.pix_fmt, encoder.time_base = 48, 32, "gbrpf32le", Fraction(1)
    path = tmp_path / f"light.{extension}"
    path.write_bytes(b"".join(bytes(packet) for packet in [*encoder.encode(frame), *encoder.encode(None)]))
    seen = _shown(path, view=True)
    assert seen.size == (48, 32)
    assert all(abs(got - wanted) < 12 for got, wanted in zip(seen.getpixel((24, 16)), LIT))
    assert file_info.describe(path)["image"]["format"] == extension.upper()


def test_a_raw_photo_shows_the_largest_picture_the_camera_left_in_it(tmp_path):
    held = io.BytesIO()
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation], exif[ExifTags.Base.Model] = 6, "Camera One"
    Image.new("RGB", (16, 8)).save(held, "TIFF", exif=exif)
    for size in ((16, 8), (320, 160)):
        Image.new("RGB", size, LIT).save(held, "JPEG")
    path = tmp_path / "photo.nef"
    path.write_bytes(held.getvalue())
    assert _shown(path, view=True).size == (160, 320)
    assert _shown(path, fit=64).size == (32, 64)
    assert file_info.describe(path)["image"]["camera"] == "Camera One"


def test_pictures_and_videos_without_a_name_that_says_it_are_drawn_too(tmp_path):
    drawn = tmp_path / "photo"
    drawn.write_bytes(_picture("PNG"))
    assert media_formats.is_drawn(drawn) and attachments.rendering(drawn, Asked(view=True)) is None
    scan = tmp_path / "scan"
    scan.write_bytes(_picture("TIFF"))
    assert not media_formats.is_drawn(scan) and _shown(scan, view=True).size == (48, 32)
    clip = tmp_path / "clip"
    clip.write_bytes((b"G" + bytes(187)) * 4)
    assert attachments.rendering(clip, Asked(size=64))[0] == "still64"
    assert attachments.rendering(clip, Asked(view=True)) is None
