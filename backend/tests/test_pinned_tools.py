import hashlib
import io
import json
import tarfile
import zipfile

import pytest

from core import paths, pinned_tools
from core.pinned_tools import PinnedTool, ToolsError

PROGRAM = b"the program itself"


def tarred(name: str) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        entry = tarfile.TarInfo(name)
        entry.size = len(PROGRAM)
        archive.addfile(entry, io.BytesIO(PROGRAM))
    return data.getvalue()


def zipped(name: str) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(name, PROGRAM)
    return data.getvalue()


def tool(tmp_path, monkeypatch, url: str, sent: bytes, promised: bytes, machine: str = "AMD64") -> PinnedTool:
    build = {"url": url, "sha256": hashlib.sha256(promised).hexdigest(), "size": len(promised), "executable": "tool"}
    catalog = tmp_path / "tools.json"
    catalog.write_text(json.dumps({"tool": {"version": "1", "folder": "tool", "archives": {"test": {"x86_64": build}}}}), encoding="utf-8")
    monkeypatch.setattr(pinned_tools.sys, "platform", "test")
    monkeypatch.setattr(pinned_tools.platform, "machine", lambda: machine)
    monkeypatch.setattr(pinned_tools.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(sent))
    return PinnedTool("tool", catalog, tmp_path / "own")


@pytest.mark.parametrize(("url", "data"), [("https://x/tool.tgz", tarred("tool")), ("https://x/tool.zip", zipped("tool")), ("https://x/tool", PROGRAM)])
def test_installs_the_program_an_archive_holds(tmp_path, monkeypatch, url, data):
    made = tool(tmp_path, monkeypatch, url, data, data)
    assert made.status() == {"name": "tool", "supported": True, "installed": False, "download": len(data)}
    made.install()
    assert made.path().read_bytes() == PROGRAM
    assert [item.name for item in made.path().parent.iterdir()] == ["tool"]


def test_a_download_that_is_not_the_pinned_one_leaves_nothing(tmp_path, monkeypatch):
    made = tool(tmp_path, monkeypatch, "https://x/tool", b"something else", PROGRAM)
    with pytest.raises(ToolsError):
        made.install()
    assert made.path() is None


def test_the_path_is_searched_only_where_there_is_no_build(tmp_path, monkeypatch):
    found = tmp_path / "bin" / "tool"
    monkeypatch.setattr(pinned_tools.shutil, "which", lambda name: str(found))
    assert tool(tmp_path, monkeypatch, "https://x/tool", PROGRAM, PROGRAM).path() is None
    unbuilt = tool(tmp_path, monkeypatch, "https://x/tool", PROGRAM, PROGRAM, machine="riscv64")
    assert unbuilt.path() == found
    assert unbuilt.status() == {"name": "tool", "supported": True, "installed": True, "download": 0}
    monkeypatch.setattr(pinned_tools.shutil, "which", lambda name: None)
    assert not unbuilt.supported


@pytest.mark.parametrize("catalog", [paths.CONNECTION_TOOLS_FILE, paths.DEVICE_TOOLS_FILE])
def test_every_build_is_pinned_whole(catalog):
    entries = json.loads(catalog.read_text(encoding="utf-8")).values()
    systems = [system for entry in entries if "archives" in entry for system in entry["archives"].values()]
    builds = [build for system in systems for build in ([system] if "url" in system else system.values())]
    assert builds
    for build in builds:
        assert set(build) == {"url", "sha256", "size", "executable"}
        assert build["url"].startswith("https://") and len(build["sha256"]) == 64 and build["size"] > 0
