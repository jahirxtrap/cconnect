import asyncio
import uuid

import pytest

from core import db, paths
from services import shared


@pytest.fixture(scope="module", autouse=True)
def database():
    db.init_db()


@pytest.fixture
def root():
    name = f"transfers-{uuid.uuid4().hex[:8]}"
    folder = paths.SHARED_DIR / name
    folder.mkdir(parents=True)
    return name


def write(root: str, relative: str, text: str = "x") -> None:
    target = paths.SHARED_DIR / root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def read(root: str, relative: str) -> str:
    return (paths.SHARED_DIR / root / relative).read_text(encoding="utf-8")


def names(root: str, relative: str = "") -> list[str]:
    return sorted(child.name for child in (paths.SHARED_DIR / root / relative).iterdir())


async def chunks(*parts: bytes):
    for part in parts:
        yield part


def copy(*args):
    return asyncio.run(shared.copy_entries(*args))


def move(*args):
    return asyncio.run(shared.move_entries(*args))


def clashes(*args):
    return asyncio.run(shared.transfer_clashes(*args))


def test_copy_into_a_free_folder(root):
    write(root, "a.txt", "one")
    (paths.SHARED_DIR / root / "dest").mkdir()
    assert copy([f"{root}/a.txt"], f"{root}/dest") == 1
    assert read(root, "dest/a.txt") == "one"
    assert read(root, "a.txt") == "one"


def test_keep_numbers_the_new_one(root):
    write(root, "a.txt", "new")
    write(root, "dest/a.txt", "old")
    write(root, "dest/a (1).txt", "older")
    assert copy([f"{root}/a.txt"], f"{root}/dest", "keep") == 1
    assert read(root, "dest/a.txt") == "old"
    assert read(root, "dest/a (2).txt") == "new"


def test_replace_overwrites(root):
    write(root, "a.txt", "new")
    write(root, "dest/a.txt", "old")
    assert move([f"{root}/a.txt"], f"{root}/dest", "replace") == 1
    assert read(root, "dest/a.txt") == "new"
    assert "a.txt" not in names(root)


def test_skip_leaves_both(root):
    write(root, "a.txt", "new")
    write(root, "dest/a.txt", "old")
    assert move([f"{root}/a.txt"], f"{root}/dest", "skip") == 0
    assert read(root, "dest/a.txt") == "old"
    assert read(root, "a.txt") == "new"


def test_folders_merge_and_clash_by_file(root):
    write(root, "src/photos/one.jpg", "1")
    write(root, "src/photos/two.jpg", "2")
    write(root, "dest/photos/one.jpg", "old")
    assert clashes([f"{root}/src/photos"], f"{root}/dest") == ["photos/one.jpg"]
    assert move([f"{root}/src/photos"], f"{root}/dest", "keep") == 1
    assert names(root, "dest/photos") == ["one (1).jpg", "one.jpg", "two.jpg"]
    assert read(root, "dest/photos/one.jpg") == "old"
    assert names(root, "src") == []


def test_no_clash_inside_the_same_folder(root):
    write(root, "a.txt")
    assert clashes([f"{root}/a.txt"], root) == []


def test_folder_into_itself_is_refused(root):
    write(root, "box/inner/a.txt")
    with pytest.raises(ValueError):
        move([f"{root}/box"], f"{root}/box/inner")


def test_upload_policies(root):
    write(root, "up/a.txt", "old")
    kept = asyncio.run(shared.save_upload(f"{root}/up/a.txt", chunks(b"new")))
    assert kept == f"{root}/up/a (1).txt"
    skipped = asyncio.run(shared.save_upload(f"{root}/up/a.txt", chunks(b"other"), "skip"))
    assert skipped == f"{root}/up/a.txt"
    replaced = asyncio.run(shared.save_upload(f"{root}/up/a.txt", chunks(b"last"), "replace"))
    assert replaced == f"{root}/up/a.txt"
    assert read(root, "up/a.txt") == "last"
    assert read(root, "up/a (1).txt") == "new"
