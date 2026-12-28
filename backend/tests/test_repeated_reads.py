from types import SimpleNamespace

from services import agent_registry, claude_assets, mcp_skills, sessions

SERVER = SimpleNamespace(name="docs", config={})
REMOTE = SimpleNamespace(kind="http", url="https://docs.example/mcp", headers={})


def test_only_shown_files_change_the_stamp(tmp_path):
    session = tmp_path / "session"
    for folder, name in (("subagents", "agent-1.jsonl"), ("workflows", "wf_1.json")):
        (session / folder).mkdir(parents=True)
        (session / folder / name).write_text("{}", encoding="utf-8")
    before = sessions._extras_stamp(session)
    (session / "tool-results").mkdir()
    (session / "tool-results" / "long.txt").write_text("x", encoding="utf-8")
    assert sessions._extras_stamp(session) == before
    (session / "subagents" / "workflows" / "wf_1").mkdir(parents=True)
    (session / "subagents" / "workflows" / "wf_1" / "agent-2.jsonl").write_text("{}", encoding="utf-8")
    assert sessions._extras_stamp(session)[1] == before[1] + 1


async def test_a_server_that_fails_is_asked_again_on_refresh_or_sign_in(monkeypatch):
    asked = []
    signed = {"token": ""}

    def refused(remote, held, token):
        asked.append(token)
        raise ConnectionError

    monkeypatch.setattr(mcp_skills, "_remote", {})
    monkeypatch.setattr(mcp_skills, "_connected", refused)
    monkeypatch.setattr(mcp_skills, "_sign_in", lambda remote, name: (False, signed["token"]))
    monkeypatch.setattr(claude_assets, "remote_mcp", lambda config: REMOTE)
    assert await mcp_skills._remote_skills(SERVER, False) is None
    assert await mcp_skills._remote_skills(SERVER, False) is None
    assert asked == [""]
    await mcp_skills._remote_skills(SERVER, True)
    signed["token"] = "new"
    await mcp_skills._remote_skills(SERVER, False)
    assert asked == ["", "", "new"]


def test_node_is_looked_for_again_once_it_is_gone(monkeypatch, tmp_path):
    tools = {name: tmp_path / name for name in ("node", "npm")}
    looked = []

    def which(name):
        looked.append(name)
        return str(tools[name]) if tools[name].is_file() else None

    monkeypatch.setattr(agent_registry, "_node_tools", None)
    monkeypatch.setattr(agent_registry.shutil, "which", which)
    assert agent_registry.node_tools() is None
    for tool in tools.values():
        tool.write_text("", encoding="utf-8")
    assert agent_registry.node_tools() == agent_registry.node_tools() == (str(tools["node"]), str(tools["npm"]))
    assert looked == ["node", "npm"] * 2
    tools["npm"].unlink()
    assert agent_registry.node_tools() is None
