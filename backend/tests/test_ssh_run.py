import asyncio
from types import SimpleNamespace

import pytest

from mcps import connections
from mcps.definition import Definition
from services import sessions, ssh_hosts
from services.ssh import CONNECT_FAILED, SshError


class _Command:
    def __init__(self, host_id: str, command: str, limit: int):
        self.host_id, self.exit_status, self.printed = host_id, None, {"stdout": "", "stderr": ""}
        self.stopped = False
        _Command.all.append(self)

    async def start(self) -> None:
        if self.host_id == "down":
            raise SshError(CONNECT_FAILED, "no route")
        self.printed["stdout"] = f"from {self.host_id}"

    async def finish(self) -> None:
        try:
            await _Command.free.wait()
            self.exit_status = 0
        finally:
            self.stopped = self.exit_status is None


@pytest.fixture
def hosts(monkeypatch):
    listed = [{"id": name, "name": name.title()} for name in ("home", "away", "down")]
    _Command.all, _Command.free = [], asyncio.Event()
    monkeypatch.setattr(ssh_hosts, "Command", _Command)
    monkeypatch.setattr(ssh_hosts, "listed", lambda: listed)

    async def call_id(self, args):
        return "call"

    monkeypatch.setattr(Definition, "call_id", call_id)
    return SimpleNamespace(tasks=[])


async def _run(keep=None, **args) -> dict:
    context = {"capabilities": ["connections"], "background": keep}
    tools = {tool.name: tool for tool in connections.make_tools(context)}
    return await tools["ssh_run"].handler({"command": "make", **args})


def _keeping(hosts):
    async def background(call, label, work, summary):
        hosts.tasks.append((label, asyncio.create_task(work(None, None)), summary))
        return True

    return background


async def test_several_hosts_answer_each_with_its_own(hosts):
    _Command.free.set()
    text = (await _run(host=["home", "down", "Away", "home"]))["content"][0]["text"]
    assert text.split("\n\n") == [
        "## Home\nexit status 0\nstdout:\nfrom home", "## Down\nFailed (connect): no route", "## Away\nexit status 0\nstdout:\nfrom away",
    ]
    alone = await _run(host="down")
    assert alone["is_error"] and "no route" in alone["content"][0]["text"]


async def test_a_command_goes_on_in_the_background_and_tells_how_it_ended(hosts):
    said = await _run(_keeping(hosts), host="home", background=True)
    assert connections.RUN_NOTICE in said["content"][0]["text"]
    label, task, summary = hosts.tasks[0]
    _Command.free.set()
    assert await task == "exit status 0\nstdout:\nfrom home"
    assert summary(sessions.TASK_COMPLETED) == f"{label} ended, exit status 0" == "Home: make ended, exit status 0"


async def test_a_wait_as_long_as_the_cli_allows_is_left_to_the_cli(hosts, monkeypatch):
    monkeypatch.setattr(connections, "TOOL_WAIT_SECONDS", 1)
    waiting = asyncio.create_task(_run(_keeping(hosts), host="home", timeout=1))
    await asyncio.sleep(1.1)
    assert not waiting.done() and hosts.tasks == []
    _Command.free.set()
    assert "exit status 0" in (await waiting)["content"][0]["text"]


async def test_what_outlasts_the_timeout_goes_on_or_is_stopped(hosts, monkeypatch):
    monkeypatch.setattr(connections, "MAX_TIMEOUT", 0.01)
    said = (await _run(_keeping(hosts), host="home"))["content"][0]["text"]
    assert "goes on in the background" in said and "from home" in said
    await asyncio.sleep(0.01)
    assert not hosts.tasks[0][1].done() and not _Command.all[0].stopped
    hosts.tasks[0][1].cancel()
    said = (await _run(host="home"))["content"][0]["text"]
    await asyncio.sleep(0.01)
    assert said.startswith("Stopped after")
    assert [command.stopped for command in _Command.all] == [True, True]
