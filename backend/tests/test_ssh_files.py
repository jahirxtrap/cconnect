import asyncio
import os
import sys

import pytest

from mcps import connections
from services import remote_storage, ssh_copy, ssh_files, ssh_hosts
from services.ssh import CONNECT_FAILED, INVALID, MISSING, NOT_ALLOWED, SshError, asyncssh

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
    assert await ssh_files.home("h") == "home/me"
    rows = await ssh_files.listing("h", "home/me")
    assert [(row["name"], row["is_dir"], row["size"]) for row in rows] == [("site", True, 0), ("notes.txt", False, 5)]
    assert [row["name"] for row in await ssh_files.listing("h", "")] == ["home"]


async def test_hidden_files_are_told_apart_and_can_be_named(host):
    (host / ".profile").write_bytes(b"x")
    (host / ".half.txt.part").write_bytes(b"x")
    (host / "notes.txt").write_bytes(b"x")
    assert {row["name"]: row["hidden"] for row in await ssh_files.listing("h", "home/me")} == {".profile": True, "notes.txt": False}
    await ssh_files.rename("h", "home/me/.profile", ".profile.old")
    assert (host / ".profile.old").read_bytes() == b"x"


@LINKS
async def test_a_link_opens_what_it_points_at_and_a_broken_one_says_so(host):
    (host / "real").mkdir()
    os.symlink("real", host / "folder")
    os.symlink("nowhere", host / "broken")
    rows = {row["name"]: row for row in await ssh_files.listing("h", "home/me")}
    assert rows["folder"]["is_dir"] and rows["folder"]["link"].endswith("real")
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


@pytest.mark.parametrize(("hidden", "found"), [(False, {"deep/er/Report.PDF"}), (True, {"deep/er/Report.PDF", ".cache/report.txt"})])
async def test_a_host_without_a_shell_is_searched_folder_by_folder(host, hidden, found):
    (host / "deep" / "er").mkdir(parents=True)
    (host / "deep" / "er" / "Report.PDF").write_bytes(b"1")
    (host / ".cache").mkdir()
    (host / ".cache" / "report.txt").write_bytes(b"1")
    assert {row["file"] for row in await ssh_files.search("h", "home/me", "report", hidden)} == found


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


@pytest.mark.parametrize("relative", ["", "..", "etc/../..", "C:"])
def test_a_root_or_a_way_out_is_never_changed(relative):
    with pytest.raises(SshError):
        ssh_files._named(relative)


@pytest.fixture
def project(tmp_path_factory):
    folder = tmp_path_factory.mktemp("project")
    (folder / "site" / "deep" / "er").mkdir(parents=True)
    (folder / "site" / "empty").mkdir()
    (folder / "site" / ".env").write_bytes(b"hidden")
    (folder / "site" / "deep" / "er" / "data.bin").write_bytes(os.urandom(5_000_000))
    for index in range(40):
        (folder / "site" / f"page {index}.html").write_bytes(b"%d" % index)
    return folder


def _tree(folder) -> dict:
    return {path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None for path in folder.rglob("*")}


async def test_a_folder_goes_to_the_host_and_comes_back_whole(host, project):
    sent = await ssh_copy.copy("h", "upload", ["site"], "~/www/live", cwd=str(project))
    assert (sent.files, sent.landed, sent.failed) == (42, ["/home/me/www/live/site"], [])
    assert _tree(host / "www" / "live" / "site") == _tree(project / "site")
    brought = await ssh_copy.copy("h", "download", ["www/live/site"], "back/again", name="copy", cwd=str(project))
    assert (brought.files, brought.landed) == (42, [str(project / "back" / "again" / "copy")])
    assert _tree(project / "back" / "again" / "copy") == _tree(project / "site")


@pytest.mark.parametrize("direction", ssh_copy.DIRECTIONS)
async def test_what_is_already_there_is_only_touched_when_told(host, project, direction):
    here, there = (project, host) if direction == "upload" else (host, project)
    folder = "~" if direction == "upload" else "."
    for side, text in ((here, b"new"), (there, b"old")):
        (side / "docs").mkdir()
        (side / "docs" / "a.txt").write_bytes(text)
    (here / "docs" / "b.txt").write_bytes(b"only here")

    async def copied(policy=None):
        return await ssh_copy.copy("h", direction, ["docs"], folder, policy=policy, cwd=str(project))

    asked = await copied()
    assert [path.replace("\\", "/").endswith("docs/a.txt") for path in asked.clashes] == [True]
    assert asked.files == 0 and _tree(there / "docs") == {"a.txt": b"old"}
    skipped = await copied("skip")
    assert (skipped.files, len(skipped.skipped)) == (1, 1) and _tree(there / "docs") == {"a.txt": b"old", "b.txt": b"only here"}
    await copied("replace")
    assert _tree(there / "docs") == {"a.txt": b"new", "b.txt": b"only here"}
    await copied("keep")
    assert set(_tree(there / "docs")) == {"a.txt", "a (1).txt", "b.txt", "b (1).txt"}


async def test_a_folder_is_never_replaced_by_a_file(host, project):
    (host / "notes").mkdir()
    (host / "notes" / "kept.txt").write_bytes(b"1")
    (project / "notes").write_bytes(b"2")
    report = await ssh_copy.copy("h", "upload", ["notes"], "~", policy="replace", cwd=str(project))
    assert (report.files, report.mismatched) == (0, ["/home/me/notes"]) and (host / "notes" / "kept.txt").exists()


async def test_a_download_that_breaks_keeps_the_file_it_was_replacing(host, project, monkeypatch):
    (host / "big.bin").write_bytes(b"new")
    (project / "big.bin").write_bytes(b"old")

    async def broken(*_):
        yield b"half"
        raise asyncssh.SFTPConnectionLost("gone")

    monkeypatch.setattr(ssh_files, "reading", broken)
    with pytest.raises(SshError) as lost:
        await ssh_copy.copy("h", "download", ["big.bin"], str(project), policy="replace")
    assert lost.value.reason == CONNECT_FAILED
    assert (project / "big.bin").read_bytes() == b"old" and not list(project.glob(".*"))


async def test_one_file_that_fails_is_told_and_the_rest_are_copied(host, project, monkeypatch):
    for name in ("good.txt", "bad.txt"):
        (host / name).write_bytes(b"1")
    reading = ssh_files.reading

    async def refused(sftp, path):
        if path.endswith("bad.txt"):
            raise asyncssh.SFTPPermissionDenied("Permission denied")
        async for chunk in reading(sftp, path):
            yield chunk

    monkeypatch.setattr(ssh_files, "reading", refused)
    report = await ssh_copy.copy("h", "download", ["bad.txt", "good.txt"], str(project))
    assert (report.files, report.landed) == (1, [str(project / "good.txt")])
    assert report.failed == ["/home/me/bad.txt: Permission denied"] and not (project / "bad.txt").exists()


async def test_a_file_only_readable_on_the_host_can_still_be_deleted_here(host, project):
    (host / "fixed.txt").write_bytes(b"1")
    os.chmod(host / "fixed.txt", 0o444)
    await ssh_copy.copy("h", "download", ["fixed.txt"], str(project))
    (project / "fixed.txt").unlink()
    os.chmod(host / "fixed.txt", 0o644)


async def test_a_copy_says_what_it_cannot_take(host, project):
    for paths, folder, reason in (
        (["none.txt"], str(project), MISSING), (["/"], str(project), INVALID), ([""], str(project), INVALID),
        (["/home/me"], "relative", INVALID), (["/home/me"], str(project / "site" / ".env"), INVALID),
    ):
        with pytest.raises(SshError) as refused:
            await ssh_copy.copy("h", "download", paths, folder)
        assert refused.value.reason == reason


async def test_a_download_stays_inside_the_folders_it_is_held_to(host, project):
    (host / "a.txt").write_bytes(b"1")
    limits = [str(project)]
    with pytest.raises(SshError) as outside:
        await ssh_copy.copy("h", "download", ["a.txt"], str(project / ".." / "other"), limits=limits)
    assert outside.value.reason == ssh_copy.OUTSIDE and not (project.parent / "other").exists()
    assert (await ssh_copy.copy("h", "download", ["a.txt"], str(project / "in"), limits=limits)).files == 1


async def test_a_download_leaves_alone_a_file_named_like_a_half_written_one(host, project):
    (host / "a.txt").write_bytes(b"1")
    (project / ".a.txt.part").write_bytes(b"mine")
    await ssh_copy.copy("h", "download", ["a.txt"], str(project))
    assert (project / ".a.txt.part").read_bytes() == b"mine" and (project / "a.txt").read_bytes() == b"1"


@LINKS
async def test_a_download_never_writes_through_a_link_that_leaves_its_folders(host, project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "kept.txt").write_bytes(b"kept")
    for name in ("a.txt", "b.txt"):
        (host / name).write_bytes(b"1")
    os.symlink(outside / "kept.txt", project / ".a.txt.part")
    os.symlink(outside / "kept.txt", project / "b.txt")
    report = await ssh_copy.copy("h", "download", ["a.txt", "b.txt"], str(project), policy="replace", limits=[str(project)])
    assert (outside / "kept.txt").read_bytes() == b"kept"
    assert (report.files, len(report.failed)) == (1, 1) and (project / "a.txt").read_bytes() == b"1"


async def test_a_copy_needs_a_host_the_person_lets_claude_use(host, project, monkeypatch):
    async def opened(host_id: str, for_claude: bool):
        raise SshError(NOT_ALLOWED if for_claude else CONNECT_FAILED)

    monkeypatch.setattr(ssh_hosts, "connection", opened)
    with pytest.raises(SshError) as refused:
        await ssh_copy.copy("h", "upload", ["site"], "~", cwd=str(project))
    assert refused.value.reason == NOT_ALLOWED


@LINKS
async def test_links_to_files_are_followed_and_links_to_folders_are_named(host, project):
    os.symlink("page 1.html", project / "site" / "index.html")
    os.symlink("..", project / "site" / "loop")
    os.symlink("nowhere", project / "site" / "broken")
    os.chmod(project / "site" / "page 2.html", 0o750)
    report = await ssh_copy.copy("h", "upload", ["site"], "~", cwd=str(project))
    assert sorted(report.passed) == [str(project / "site" / "broken"), str(project / "site" / "loop")]
    assert (host / "site" / "index.html").read_bytes() == b"1" and not (host / "site" / "index.html").is_symlink()
    assert (host / "site" / "page 2.html").stat().st_mode & 0o777 == 0o750


@pytest.mark.parametrize(
    "name, windows, kept",
    [("../../out", False, ".._.._out"), ("..", False, "_"), ("a:b", False, "a:b"), ("a:b", True, "a_b"), ("..\\x", True, ".._x")],
)
def test_a_name_from_the_other_side_names_no_other_folder(name, windows, kept):
    assert ssh_copy._named(name, windows) == kept


@pytest.mark.parametrize(
    "system, home, given, path",
    [
        ("linux", "/home/me", "~", "/home/me"), ("linux", "/home/me", "a/../b c", "/home/me/b c"), ("linux", "/home/me", "/etc//x/", "/etc/x"),
        ("windows", "/C:/Users/me", "D:\\work\\a", "/D:/work/a"), ("windows", "/C:/Users/me", "~\\a", "/C:/Users/me/a"), ("windows", "/C:/Users/me", "C:\\", "/C:/"),
    ],
)
def test_a_path_is_read_as_its_host_writes_it(system, home, given, path):
    assert ssh_copy._Remote(None, system, home).absolute(given) == path


def test_names_that_only_differ_in_case_are_both_kept_where_case_does_not_count():
    remote = ssh_copy._Remote(None, "macos", "/Users/me")
    job = ssh_copy._Copy(remote, remote, "replace", ssh_copy.Report())
    entries = [ssh_copy.Entry(f"/from/{name}", name, "file") for name in ("Read.me", "read.me")]
    job._placed(entries, "/to", [ssh_copy.Entry("/to/READ.ME", "READ.ME", "file")])
    assert [(step.target, step.new) for step in job._files] == [("/to/READ.ME", False), ("/to/read (1).me", True)]


async def test_the_tool_answers_where_things_landed_and_what_is_in_the_way(host, project, monkeypatch):
    monkeypatch.setattr(ssh_hosts, "listed", lambda: [{"id": "h", "name": "web", "claude": True}])
    tools = connections.make_tools({"capabilities": [connections.CAPABILITY], "session_info": lambda: {"cwd": str(project)}})
    tool = next(tool for tool in tools if tool.name == connections.COPY)
    call = {"host": "web", "direction": "upload", "paths": ["site/.env"], "folder": "~"}
    done = await tool.handler(call)
    assert done["content"][0]["text"] == "Copied 1 file, 6 bytes, to web:\n- /home/me/.env" and "is_error" not in done
    again = await tool.handler(call)
    assert again["is_error"] and "/home/me/.env" in again["content"][0]["text"]
    assert (await tool.handler({**call, "paths": ["a", "b"], "name": "c"}))["is_error"]
    assert connections.needs_key(tool.name, call)
