import asyncio
import collections
import sys

import pytest

from services import agent_connections, mcp_lazy
from services.acp_peer import AcpError

ENTRY = {"type": "http", "url": "http://127.0.0.1/lazy"}


class Servers:
    def __init__(self, session_id):
        self.session_id = session_id
        self.closed = False

    def entries(self) -> dict:
        return {"mail": ENTRY}

    async def close(self) -> None:
        self.closed = True


class Peer:
    """An agent that answers every call and remembers what it was asked."""

    def __init__(self):
        self.asked: list[tuple[str, dict]] = []
        self.fails = False

    async def call(self, method: str, params: dict):
        self.asked.append((method, params))
        if self.fails:
            raise AcpError(-1, "no")
        return {"sessionId": "new"} if method == agent_connections.NEW else {}

    def close(self) -> None:
        pass


@pytest.fixture
def opened(monkeypatch) -> list[Servers]:
    made: list[Servers] = []

    async def open_for(options, session_id):
        made.append(Servers(session_id))
        return made[-1]

    monkeypatch.setattr(mcp_lazy, "open_for", open_for)
    return made


def _connection(name: str = agent_connections.CLAUDE_ADAPTER) -> agent_connections.AgentConnection:
    agent = {"id": "agent", "source": "custom", "program": sys.executable, "args": [], "env": {}, "user_env": {}}
    connection = agent_connections.AgentConnection(agent, "folder", collections.deque())
    connection.info = {"agentInfo": {"name": name}}
    connection._peer = Peer()
    return connection


def _served(connection) -> dict:
    return connection._peer.asked[-1][1]["_meta"]["claudeCode"]["options"]["mcpServers"]


async def test_a_claude_session_gets_its_servers_and_keeps_what_its_client_asked(opened):
    connection = _connection()
    settings = {"env": {"CODE_MODE": "1"}}
    given = {"sessionId": "old", "mcpServers": ["own"], "_meta": {"other": 1, "claudeCode": {"options": {"settings": settings}}}}
    await connection.call("session/load", given)
    sent = connection._peer.asked[-1][1]
    assert sent["mcpServers"] == ["own"] and sent["_meta"]["other"] == 1
    assert sent["_meta"]["claudeCode"]["options"] == {"settings": settings, "mcpServers": {"mail": ENTRY}}
    assert opened[0].session_id() == "old"


async def test_a_new_session_names_its_servers_once_it_has_an_id(opened):
    connection = _connection()
    await connection.call(agent_connections.NEW, {"cwd": "folder"})
    assert _served(connection) == {"mail": ENTRY}
    assert opened[0].session_id() == "new"


async def test_the_servers_last_as_long_as_the_session(opened):
    connection = _connection()
    await connection.call(agent_connections.NEW, {})
    await connection.call("session/resume", {"sessionId": "new"})
    assert len(opened) == 1 and not opened[0].closed
    connection.unbind("new")
    await asyncio.sleep(0)
    assert opened[0].closed
    await connection.call("session/load", {"sessionId": "new"})
    assert len(opened) == 2
    await connection.close()
    assert opened[1].closed


async def test_a_session_that_does_not_open_leaves_no_servers(opened):
    connection = _connection()
    connection._peer.fails = True
    with pytest.raises(AcpError):
        await connection.call("session/load", {"sessionId": "old"})
    assert opened[0].closed and not connection._lazy


async def test_other_agents_and_other_calls_are_left_as_they_are(opened):
    connection = _connection("another agent")
    await connection.call(agent_connections.NEW, {"cwd": "folder"})
    claude = _connection()
    await claude.call("session/prompt", {"sessionId": "old"})
    assert not opened
    assert connection._peer.asked == [(agent_connections.NEW, {"cwd": "folder"})]
    assert claude._peer.asked == [("session/prompt", {"sessionId": "old"})]
