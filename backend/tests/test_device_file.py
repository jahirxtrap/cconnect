import asyncio
import re

import pytest
from PIL import Image

from services import adb, attachments, device_storage, file_info
from services.attachments import Asked

RANGE = re.compile(r"skip=(\d+) count=(\d+)")


@pytest.fixture
def on_device(monkeypatch):
    """Serves a local file as a device would, one range per request."""
    asked = []

    def placed(path):
        async def exec_out(_serial, command, *_):
            start, length = map(int, RANGE.search(command).groups())
            asked.append(length)
            return path.read_bytes()[start:start + length]

        monkeypatch.setattr(adb, "exec_out", exec_out)
        stat = path.stat()
        return device_storage.device_file("serial", f"internal/{path.name}", stat.st_size, int(stat.st_mtime))

    placed.asked = asked
    return placed


def _photo(folder):
    path = folder / "photo.jpg"
    Image.effect_noise((2400, 1600), 90).save(path)
    return path


def test_a_device_file_is_described_and_drawn_like_a_local_one(tmp_path, on_device):
    path = _photo(tmp_path)

    async def both():
        source = on_device(path)
        return await asyncio.to_thread(lambda: (file_info.describe(source), attachments.rendering(source, Asked(size=96))[1]()))

    info, still = asyncio.run(both())
    expected = file_info.describe(path)
    assert {**info, "modified": None} == {**expected, "modified": None}
    assert still == attachments.rendering(path, Asked(size=96))[1]()


def test_describing_reads_only_part_of_a_large_file(tmp_path, on_device):
    path = _photo(tmp_path)

    async def described():
        return await asyncio.to_thread(file_info.describe, on_device(path))

    asyncio.run(described())
    assert path.stat().st_size > sum(on_device.asked)


def test_a_device_file_reads_from_any_place(tmp_path, on_device):
    path = tmp_path / "data.bin"
    path.write_bytes(bytes(range(256)) * 10)

    async def read():
        source = on_device(path)

        def steps():
            with source.open("rb") as handle:
                handle.seek(-6, 2)
                tail = handle.read()
                handle.seek(300)
                return tail, handle.read(4), handle.seek(0, 2), handle.read()

        return await asyncio.to_thread(steps)

    assert asyncio.run(read()) == (bytes(range(250, 256)), bytes([44, 45, 46, 47]), 2560, b"")


@pytest.mark.parametrize("name", ["notes.txt", "table.csv"])
def test_text_is_never_described_as_media(tmp_path, name):
    path = tmp_path / name
    path.write_text("a,b,c\n1,2,3\n" * 2000, encoding="utf-8")
    assert "media" not in file_info.describe(path)
