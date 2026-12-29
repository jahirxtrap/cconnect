import gzip
import io
import os
import sys
import tarfile
import uuid
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core import db, paths
from routers.shared import router
from services import archives, files, shared

PASSWORDS = {"zip": "open [1] sesame ", "7z": "sésame ñ [1] "}
PASSWORD = PASSWORDS["zip"]


@pytest.fixture(scope="module", autouse=True)
def database():
    db.init_db()


@pytest.fixture
def folder():
    made = paths.SHARED_DIR / f"archives-{uuid.uuid4().hex[:8]}"
    (made / "in" / "deep").mkdir(parents=True)
    (made / "in" / "a [1] é.txt").write_bytes(b"one")
    (made / "in" / "deep" / "b.bin").write_bytes(os.urandom(300_000))
    return made


def tree(folder) -> dict:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def relative(path) -> str:
    return path.relative_to(paths.SHARED_DIR).as_posix()


@pytest.mark.parametrize("made", ["zip", "7z", "tar.gz", "tar.xz", "tar.zst"])
def test_what_is_packed_is_listed_read_and_unpacked_the_same(folder, made):
    packed = paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], made)
    assert [row["name"] for row in archives.entries(packed)] == ["in"]
    rows = {row["name"]: row for row in archives.entries(packed, "in")}
    assert (rows["deep"]["is_dir"], rows["deep"]["items"], rows["a [1] é.txt"]["size"]) == (True, 1, 3)
    chunks, name, size = archives.member_stream(packed, "in/a [1] é.txt")
    assert (b"".join(chunks), name, size) == (b"one", "a [1] é.txt", 3)
    out = paths.SHARED_DIR / shared.extract_entry(relative(packed))
    assert tree(out / "in") == tree(folder / "in")
    one = paths.SHARED_DIR / shared.extract_entry(relative(packed), members=["in/a [1] é.txt"], base="in")
    assert tree(one) == {"a [1] é.txt": b"one"}


@pytest.mark.parametrize("made", archives.LOCKABLE)
def test_a_locked_archive_opens_only_with_its_password(folder, made):
    given = PASSWORDS[made]
    packed = paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], made, "locked", given)
    before = sorted(os.listdir(folder))
    for work in (lambda: archives.member_stream(packed, "in/a [1] é.txt"), lambda: shared.extract_entry(relative(packed))):
        with pytest.raises(archives.Locked):
            work()
    with pytest.raises(archives.Locked):
        archives.unlock(packed, "other")
    assert sorted(os.listdir(folder)) == before
    password = archives.password_for(packed, archives.unlock(packed, given))
    assert password == given
    assert len(archives.entries(packed, "in", password)) == 2
    out = paths.SHARED_DIR / shared.extract_entry(relative(packed), password=password)
    assert tree(out / "in") == tree(folder / "in")


def test_a_locked_zip_shows_its_names_and_a_7z_that_hides_them_does_not(folder):
    zipped, sealed = (
        paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], made, "locked", PASSWORDS[made]) for made in archives.LOCKABLE
    )
    rows = {row["name"]: row.get("locked") for row in archives.entries(zipped, "in")}
    assert rows == {"a [1] é.txt": True, "deep": None}
    with pytest.raises(archives.Locked):
        archives.entries(sealed)


def test_what_is_not_locked_in_a_mixed_zip_opens_without_its_password(folder):
    packed = paths.SHARED_DIR / shared.compress_entries([relative(folder / "in" / "deep")], "zip", "mixed", PASSWORD)
    with zipfile.ZipFile(packed, "a") as archive:
        archive.writestr("open.txt", b"free")
    chunks, _name, _size = archives.member_stream(packed, "open.txt")
    assert b"".join(chunks) == b"free"
    out = paths.SHARED_DIR / shared.extract_entry(relative(packed), members=["open.txt"])
    assert tree(out) == {"open.txt": b"free"}
    with pytest.raises(archives.Locked):
        shared.extract_entry(relative(packed), members=["open.txt", "deep"])


def test_a_zip_refuses_a_password_it_cannot_keep_and_leaves_nothing(folder):
    with pytest.raises(ValueError):
        shared.compress_entries([relative(folder / "in")], "zip", "locked", PASSWORDS["7z"])
    assert os.listdir(folder) == ["in"]


def test_a_key_stands_for_one_file_and_not_for_what_replaces_it(folder):
    packed = paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], "zip", "locked", PASSWORD)
    key = archives.unlock(packed, PASSWORD)
    other = packed.with_name("other.zip")
    other.write_bytes(packed.read_bytes())
    assert archives.password_for(other, key) is None
    packed.write_bytes(packed.read_bytes() + b"x")
    assert archives.password_for(packed, key) is None and archives.password_for(packed, "") is None


def test_a_single_compressed_file_is_an_archive_of_one(folder):
    packed = folder / "notes.txt.gz"
    packed.write_bytes(gzip.compress(b"text"))
    [row] = archives.entries(packed)
    chunks, _name, _size = archives.member_stream(packed, row["name"])
    assert b"".join(chunks) == b"text"


def test_an_archive_never_writes_outside_its_folder_nor_brings_links(folder):
    escaping = folder / "bad.tar"
    with tarfile.open(escaping, "w") as archive:
        for name, kind in (("../out.txt", None), ("in/link", "../../..")):
            info = tarfile.TarInfo(name)
            if kind:
                info.type, info.linkname = tarfile.SYMTYPE, kind
                archive.addfile(info)
            else:
                info.size = 1
                archive.addfile(info, io.BytesIO(b"x"))
    with pytest.raises((ValueError, tarfile.TarError)):
        shared.extract_entry(relative(escaping))
    slipping = folder / "slip.zip"
    with zipfile.ZipFile(slipping, "w") as archive:
        archive.writestr("../../out.txt", b"x")
        archive.writestr("ok.txt", b"y")
    shared.extract_entry(relative(slipping))
    assert not (folder / "out.txt").exists() and not (paths.SHARED_DIR / "out.txt").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")
def test_a_link_inside_a_zip_is_left_out(folder):
    os.symlink("/etc", folder / "in" / "way")
    packed = folder / "links.zip"
    with zipfile.ZipFile(packed, "w") as archive:
        info = zipfile.ZipInfo("way")
        info.external_attr = 0o120777 << 16
        info.create_system = 3
        archive.writestr(info, "/etc")
        archive.writestr("ok.txt", b"y")
    out = paths.SHARED_DIR / shared.extract_entry(relative(packed))
    assert sorted(os.listdir(out)) == ["ok.txt"]


def test_the_routes_ask_for_the_password_and_take_the_key(folder):
    packed = relative(paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], "7z", "locked", PASSWORD))
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get("/shared-archive", params={"path": packed}).status_code == 423
    assert client.post("/shared-archive-unlock", json={"path": packed, "password": "no"}).status_code == 423
    key = client.post("/shared-archive-unlock", json={"path": packed, "password": PASSWORD}).json()["data"]["key"]
    asked = {"path": packed, "key": key}
    checked = [client.get("/shared-archive-unlock", params={"path": packed, "key": given}).status_code for given in ("", "other", key)]
    assert checked == [423, 423, 200]
    assert [row["name"] for row in client.get("/shared-archive", params=asked).json()["data"]] == ["in"]
    assert client.get("/shared-archive-file", params={**asked, "inner": "in/a [1] é.txt"}).content == b"one"
    assert client.post("/shared/extract", json={"path": packed}).status_code == 423
    assert client.post("/shared/extract", json=asked).status_code == 200


@pytest.mark.parametrize("name, kind", [("a.TAR.GZ", "tar"), ("a.cb7", "packed"), ("a.jar", "packed"), ("a.txt", None), ("a.gz", "packed")])
def test_the_kind_comes_from_the_longest_ending(tmp_path, name, kind):
    (tmp_path / name).write_bytes(b"text")
    assert archives.kind_of(tmp_path / name) == kind
    assert archives.stem_of(name) == "a"


@pytest.mark.parametrize("made", ["zip", "7z", "tar.gz"])
def test_an_archive_without_its_ending_is_told_by_its_contents(folder, made):
    packed = paths.SHARED_DIR / shared.compress_entries([relative(folder / "in")], made)
    bare = packed.rename(packed.with_name(f"bare {made.replace('.', ' ')}"))
    assert files.kind_of(bare) == "archive"
    assert [entry["name"] for entry in archives.entries(bare)] == ["in"]
    out = paths.SHARED_DIR / shared.extract_entry(relative(bare))
    assert out != bare and tree(out / "in") == tree(folder / "in")
