import asyncio
import json

import pytest

import mcps
from core import db, paths
from mcps import shared_files


@pytest.fixture(autouse=True, scope="module")
def _schema():
    db.init_db()


def _share(tools: list):
    return next(tool for tool in tools if tool.name == shared_files.TOOL)


def _built(monkeypatch, hidden: set[str], **limits) -> list:
    built: list = []
    original = mcps.create_sdk_mcp_server

    def create(**kwargs):
        built.extend(kwargs["tools"])
        return original(**kwargs)

    monkeypatch.setattr(mcps, "create_sdk_mcp_server", create)
    monkeypatch.setattr(mcps, "disabled_tools", lambda: hidden)
    mcps.build_cconnect_server(mcps._probe([]), **limits)
    return built


def test_share_files_offers_temp_while_the_temp_tool_is_on(monkeypatch):
    tools = _built(monkeypatch, set())
    share = _share(tools)
    assert "temp" in {tool.name for tool in tools}
    assert "temp" in share.input_schema["properties"]
    assert "temp folder" in share.description


def test_share_files_leaves_temp_out_when_the_temp_tool_is_off(monkeypatch):
    for tools in (_built(monkeypatch, {"temp"}), _built(monkeypatch, set(), only=[shared_files.TOOL])):
        share = _share(tools)
        assert "temp" not in {tool.name for tool in tools}
        assert set(share.input_schema["properties"]) == {"paths", "name", "link"}
        assert "temp" not in share.description


@pytest.mark.parametrize("link", [False, True])
@pytest.mark.parametrize("name", ["../out.txt", "a/b.txt", "a\\b.txt", "/out.txt", ".."])
def test_share_files_refuses_a_name_that_holds_a_folder(monkeypatch, tmp_path, name, link):
    folder = tmp_path / "shared"
    folder.mkdir()
    monkeypatch.setattr(shared_files.shared, "project_dir", lambda key: folder)
    (tmp_path / "far.txt").write_text("x")
    share = _share(shared_files.make_tools({}))
    said = asyncio.run(share.handler({"paths": [str(tmp_path / "far.txt")], "name": name, "link": link}))
    assert said["is_error"]
    assert not list(folder.iterdir())
    assert sorted(item.name for item in tmp_path.iterdir()) == ["far.txt", "shared"]


@pytest.mark.parametrize("capabilities", [["media.files"], []])
def test_share_files_answers_what_the_chat_draws(monkeypatch, tmp_path, capabilities):
    monkeypatch.setattr(shared_files.shared, "project_dir", lambda key: tmp_path / "shared")
    (tmp_path / "shared").mkdir()
    (tmp_path / "sales report.pdf").write_text("x")
    share = _share(shared_files.make_tools({"capabilities": capabilities}))
    said = asyncio.run(share.handler({"paths": [str(tmp_path / "sales report.pdf")]}))["content"][0]["text"]
    url = "cconnect://shared/sales%20report.pdf"
    if capabilities:
        block = json.loads(said.split("```cconnect\n")[1].split("\n```")[0])
        assert block == {"type": "files", "items": [{"url": url}]}
    else:
        assert f"[sales report.pdf]({url})" in said and "```" not in said


def test_share_files_names_a_reference_as_it_shows(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "SHARED_DIR", tmp_path / "shared")
    (tmp_path / "shared").mkdir()
    (tmp_path / "clip.mp4").write_text("whole")
    share = _share(shared_files.make_tools({}))
    for linked, kept in ((True, "clip.mp4.ccref"), (False, "clip.mp4"), (True, "clip.mp4.ccref")):
        said = asyncio.run(share.handler({"paths": [str(tmp_path / "clip.mp4")], "link": linked}))["content"][0]["text"]
        assert "[clip.mp4](cconnect://shared/clip.mp4)" in said
        assert [child.name for child in (tmp_path / "shared").iterdir()] == [kept]
        assert shared_files.shared.resolve_file("clip.mp4").read_text() == "whole"


def test_share_files_alone_keeps_every_option():
    share = _share(shared_files.make_tools({}))
    assert "temp" in share.input_schema["properties"]
