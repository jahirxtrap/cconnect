import asyncio
import os
import sys

import pytest

from services import remote_storage, ssh_files, ssh_hosts
from services.ssh import INVALID, MISSING, SshError, asyncssh

LINKS = pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")


class _Open(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return False


def _served(root: str):
    class Tree(asyncssh.SFTPServer):
        def __init__(self, channel):
            super().__init__(channel, chroot=root)

        def realpath(self, path: bytes) -> bytes:
            return b"/home/me" if path == b"." else super().realpath(path)

    return Tree


@pytest.fixture
async def host(tmp_path, monkeypatch):
    """A host without a shell whose root is a folder of the test, and that folder."""
    (tmp_path / "home" / "me").mkdir(parents=True)
    server = await asyncssh.create_server(
        _Open, "127.0.0.1", 0, server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        sftp_factory=_served(str(tmp_path)), session_factory=None,
    )
    connection = await asyncssh.connect("127.0.0.1", server.get_port(), known_hosts=None, username="me", config=None)

    async def opened(host_id: str, for_claude: bool):
        return connection

    monkeypatch.setattr(ssh_hosts, "connection", opened)
    monkeypatch.setattr(ssh_hosts, "find", lambda host_id: {"os": "linux"})
    monkeypatch.setattr(ssh_files, "_sessions", {})
    yield tmp_path / "home" / "me"
    connection.close()
    server.close()


async def _chunks(*parts: bytes):
    for part in parts:
        yield part


async def _all(chunks) -> bytes:
    return b"".join([chunk async for chunk in chunks])


async def test_a_session_starts_at_home_and_lists_folders_first(host):
    (host / "site").mkdir()
    (host / "notes.txt").write_bytes(b"hello")
    (host / ".profile").write_bytes(b"x")
    assert await ssh_files.home("h") == "home/me"
    rows = await ssh_files.listing("h", "home/me")
    assert [(row["name"], row["is_dir"], row["size"]) for row in rows] == [("site", True, 0), ("notes.txt", False, 5)]
    assert [row["name"] for row in await ssh_files.listing("h", "")] == ["home"]


@LINKS
async def test_a_link_opens_what_it_points_at_and_a_broken_one_says_so(host):
    (host / "real").mkdir()
    os.symlink("real", host / "folder")
    os.symlink("nowhere", host / "broken")
    rows = {row["name"]: row for row in await ssh_files.listing("h", "home/me")}
    assert rows["folder"]["is_dir"] and rows["folder"]["link"] == "real"
    assert rows["broken"]["missing"] and not rows["broken"]["is_dir"]
    await ssh_files.delete("h", ["home/me/folder"])
    assert (host / "real").is_dir() and not (host / "folder").is_symlink()


async def test_a_file_is_read_whole_and_by_ranges(host):
    data = os.urandom(300_000)
    (host / "data.bin").write_bytes(data)
    source = await ssh_files.stored("h", "home/me/data.bin")
    assert (source.name, source.size) == ("data.bin", len(data))
    assert await _all(ssh_files.read("h", "home/me/data.bin")) == data
    assert await _all(ssh_files.read_range("h", "home/me/data.bin", 1000, 70_000)) == data[1000:71_000]

    def tail():
        with source.open("rb") as handle:
            handle.seek(-10, os.SEEK_END)
            return handle.read()

    assert await asyncio.to_thread(tail) == data[-10:]


@pytest.mark.parametrize(
    "name, kept",
    [("..\\..\\out.txt", ".._.._out.txt"), ("a:b?.txt", "a_b_.txt"), ("..", "_"), ("my photo (1).jpg", "my photo (1).jpg")],
)
async def test_a_name_of_the_host_never_leaves_the_folder_it_is_saved_in(name, kept, tmp_path, monkeypatch):
    monkeypatch.setattr(remote_storage.shared.paths, "SHARED_DIR", tmp_path)
    source = remote_storage.RemoteFile(name, 2, 0, None)
    told = [line async for line in remote_storage.save_to_shared(_chunks(b"hi"), source, "", "hosts")]
    assert (tmp_path / "hosts" / kept).read_bytes() == b"hi"
    assert f'"hosts/{kept}"' in told[-1]


async def test_a_file_that_grows_while_it_is_sent_keeps_the_length_it_had():
    assert await _all(remote_storage.exactly(_chunks(b"abc", b"def", b"ghi"), 4)) == b"abcd"


async def test_an_upload_follows_its_policy_and_leaves_nothing_when_it_breaks(host):
    (host / "a.txt").write_bytes(b"old")
    assert await ssh_files.save_upload("h", "home/me/a.txt", _chunks(b"n", b"ew"), "keep") == "home/me/a (1).txt"
    assert await ssh_files.save_upload("h", "home/me/a.txt", _chunks(b"other"), "skip") == "home/me/a.txt"
    assert (host / "a.txt").read_bytes() == b"old"
    await ssh_files.save_upload("h", "home/me/a.txt", _chunks(b"newer"), "replace")
    assert (host / "a.txt").read_bytes() == b"newer" and (host / "a (1).txt").read_bytes() == b"new"

    async def broken():
        yield b"half"
        raise ConnectionResetError

    with pytest.raises(SshError):
        await ssh_files.save_upload("h", "home/me/b.txt", broken(), "keep")
    assert not (host / "b.txt").exists()


async def test_folders_are_made_renamed_moved_and_copied(host):
    await ssh_files.create_folder("h", "home/me/one")
    with pytest.raises(SshError) as taken:
        await ssh_files.create_folder("h", "home/me/one")
    assert taken.value.reason == INVALID
    (host / "one" / "x.txt").write_bytes(b"1")
    (host / "two").mkdir()
    (host / "two" / "x.txt").write_bytes(b"2")
    await ssh_files.rename("h", "home/me/one", "first")
    assert await ssh_files.transfer_clashes("h", ["home/me/first/x.txt"], "home/me/two") == ["x.txt"]
    assert await ssh_files.transfer("h", ["home/me/first"], "home/me/two", "keep", False) == 1
    assert (host / "two" / "first" / "x.txt").read_bytes() == b"1" and (host / "first").is_dir()
    assert await ssh_files.transfer("h", ["home/me/first/x.txt"], "home/me/two", "keep", True) == 1
    assert (host / "two" / "x (1).txt").read_bytes() == b"1" and not (host / "first" / "x.txt").exists()
    with pytest.raises(SshError):
        await ssh_files.transfer("h", ["home/me/two"], "home/me/two/first", "keep", True)
    await ssh_files.delete("h", ["home/me/two"])
    assert not (host / "two").exists()


async def test_a_host_without_a_shell_is_searched_folder_by_folder(host):
    (host / "deep" / "er").mkdir(parents=True)
    (host / "deep" / "er" / "Report.PDF").write_bytes(b"1")
    (host / ".cache").mkdir()
    (host / ".cache" / "report.txt").write_bytes(b"1")
    found = await ssh_files.search("h", "home/me", "report")
    assert [row["file"] for row in found] == ["deep/er/Report.PDF"]


async def test_what_does_not_exist_is_missing(host):
    with pytest.raises(SshError) as gone:
        await ssh_files.listing("h", "home/me/none")
    assert gone.value.reason == MISSING


@pytest.mark.parametrize(
    "relative, path, shown",
    [("", "/", "/"), ("etc/nginx", "/etc/nginx", "/etc/nginx"), ("C:", "/C:/", "C:\\"), ("C:/Users/me", "/C:/Users/me", "C:\\Users\\me")],
)
def test_paths_start_at_the_root_or_at_a_drive(relative, path, shown):
    assert ssh_files.located(relative) == path
    assert ssh_files.absolute_paths([relative]) == [shown]


@pytest.mark.parametrize("relative", ["", "..", "etc/../..", "C:", "etc/.hidden"])
def test_a_root_or_a_way_out_is_never_changed(relative):
    with pytest.raises(SshError):
        ssh_files._named(relative)
