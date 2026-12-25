import asyncio
import json

import claude_agent_sdk
import pytest

import mcps
from core import db
from mcps import shared_files


@pytest.fixture(autouse=True, scope="module")
def _schema():
    db.init_db()


def _share(tools: list):
    return next(tool for tool in tools if tool.name == shared_files.TOOL)


def _built(monkeypatch, hidden: set[str], **limits) -> list:
    built: list = []
    original = claude_agent_sdk.create_sdk_mcp_server

    def create(**kwargs):
        built.extend(kwargs["tools"])
        return original(**kwargs)

    monkeypatch.setattr(claude_agent_sdk, "create_sdk_mcp_server", create)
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


def test_share_files_alone_keeps_every_option():
    share = _share(shared_files.make_tools({}))
    assert "temp" in share.input_schema["properties"]
