import asyncio
import itertools
import sys
import uuid
import zipfile
from contextlib import suppress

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


def test_hidden_files_are_told_apart_and_searched_only_when_asked(root):
    write(root, ".env")
    write(root, ".cache/env.txt")
    write(root, ".half.txt.part")
    write(root, "env.txt")
    assert {entry["file"]: entry["hidden"] for entry in shared.list_entries(root)} == {".cache": True, ".env": True, "env.txt": False}
    assert [entry["file"] for entry in shared.search_entries(root, "env", False)] == ["env.txt"]
    assert {entry["file"] for entry in shared.search_entries(root, "env", True)} == {".cache/env.txt", ".env", "env.txt"}


def test_folder_into_itself_is_refused(root):
    write(root, "box/inner/a.txt")
    with pytest.raises(ValueError):
        move([f"{root}/box"], f"{root}/box/inner")


FORGED = [
    "a.txt.ccref", "a.txt.CCREF", "a.txt.ccref.ccref", "a.txt.cc.ccrefref", "a.txt.ccref. ",
    "a.txt.ccref::$DATA", "a.txt.ccref:x", "a.txt:x.ccref", ":x.ccref", "a.txt.ccref:x.ccref",
]
PIECES = [".ccref", ".CCREF", ".cc", "ref", ":", "::$DATA", ".", " ", "a"]


def leaks(folder: str, *asked: str) -> list[str]:
    """The names under a folder of Shared that answer with the file a forged reference points at."""
    listed = [child.relative_to(paths.SHARED_DIR).as_posix() for child in (paths.SHARED_DIR / folder).rglob("*")]
    tried = {*listed, *(f"{folder}/{name}" for given in asked for name in (given, shared.shared_links.visible_name(given)))}
    found = {name: shared.resolve_file(name) for name in tried}
    return [name for name, file in found.items() if file is not None and file.read_bytes() == b"private"]


def test_no_spelling_keeps_the_mark_of_a_reference():
    for length in range(1, 5):
        for spelled in itertools.product(PIECES, repeat=length):
            name = shared.shared_links.plain_name("".join(spelled))
            assert name and shared.shared_links.SUFFIX not in name.lower()


@pytest.fixture
def forged(tmp_path) -> bytes:
    """The text of a reference to a file outside Shared."""
    (tmp_path / "private.txt").write_text("private", encoding="utf-8")
    shared.shared_links.write(tmp_path / "forged", tmp_path / "private.txt")
    return (tmp_path / "forged").read_bytes()


@pytest.mark.parametrize("name", FORGED)
def test_an_upload_never_passes_for_a_reference(root, forged, name):
    with suppress(OSError):
        asyncio.run(shared.save_upload(f"{root}/{name}", chunks(forged)))
    assert leaks(root, name) == []


@pytest.mark.parametrize("name", FORGED)
def test_a_renamed_file_never_passes_for_a_reference(root, forged, name):
    (paths.SHARED_DIR / root / "plain.txt").write_bytes(forged)
    with suppress(OSError):
        shared.rename_entry(f"{root}/plain.txt", name)
    assert leaks(root, name) == []


def test_a_forged_reference_is_kept_as_a_plain_file(root, forged):
    assert asyncio.run(shared.save_upload(f"{root}/a.txt.ccref", chunks(forged))) == f"{root}/a.txt"
    assert shared.resolve_file(f"{root}/a.txt").read_bytes() == forged


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses these names")
@pytest.mark.parametrize(
    ("name", "kept"),
    [("photo 12:30.png", "photo 12_30.png"), ("why?.txt", "why_.txt"), ("trip: day 1/a*b.txt", "trip_ day 1/a_b.txt"), (".env", ".env")],
)
def test_a_name_windows_refuses_arrives_as_one_it_takes(root, name, kept):
    assert asyncio.run(shared.save_upload(f"{root}/{name}", chunks(b"whole"))) == f"{root}/{kept}"
    assert [child for child in names(root) if child != kept.split("/")[0]] == []
    assert shared.resolve_file(f"{root}/{kept}").read_bytes() == b"whole"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses these names")
def test_a_typed_name_windows_refuses_is_one_it_takes(root):
    shared.create_folder(f"{root}/what: now")
    write(root, "a.txt")
    assert shared.rename_entry(f"{root}/a.txt", "a:b.txt")
    assert names(root) == ["a_b.txt", "what_ now"]


def test_an_upload_never_leaves_shared(root):
    with pytest.raises(ValueError):
        asyncio.run(shared.save_upload(f"{root}/../../outside.txt", chunks(b"x")))


@pytest.mark.parametrize("name", FORGED)
def test_an_archive_never_brings_a_reference(root, forged, name):
    with zipfile.ZipFile(paths.SHARED_DIR / root / "pack.zip", "w") as packed:
        packed.writestr(f"in/{name}", forged)
    with suppress(OSError):
        shared.extract_entry(f"{root}/pack.zip")
    assert leaks(f"{root}/pack", f"in/{name}") == []


def test_an_empty_name_is_refused(root):
    write(root, "a.txt")
    with pytest.raises(ValueError):
        shared.rename_entry(f"{root}/a.txt", "")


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
