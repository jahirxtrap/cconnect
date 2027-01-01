import os

import pytest

from services import mcp_lazy, processes
from services.gpu_reading import UNUSED

USAGE = [{"pid": 7, "cpu": 0.5, "memory": 1024, **UNUSED, "started": 0.0}]


def test_a_program_started_under_another_name_shows_that_name():
    assert processes._launched(["rg", "--ant-search-server"], "claude.exe") == ("rg", None)
    assert processes._launched(["/usr/local/bin/rg", "--files"], "claude") == ("rg", None)


def test_the_executable_name_stays_when_the_start_name_says_nothing():
    assert processes._launched(["C:\\Users\\me\\.local\\bin\\claude.exe", "--print"], "claude.exe") == ("claude", None)
    assert processes._launched(["-bash"], "bash") == ("bash", None)
    assert processes._launched(["postgres:", "checkpointer"], "postgres") == ("postgres", None)


def test_launched_scripts_keep_their_own_names():
    assert processes._launched(["python", "C:/plugins/devkit/0.6.0/launch.py"], "python.exe") == ("launch", None)
    assert processes._launched(["node", "/srv/app/node_modules/.bin/vite"], "node") == ("vite", None)
    assert processes._launched(["node", "C:\\app\\node_modules\\.bin\\\\..\\vite\\bin\\vite.js"], "node.exe") == ("vite", None)


class _Process:
    def __init__(self, name: str, parents: tuple = (), pid: int = 1, **environ: str):
        self.pid = pid
        self._name, self._parents, self._environ = name, parents, environ

    def name(self) -> str:
        return self._name

    def parents(self) -> list:
        return list(self._parents)

    def environ(self) -> dict:
        return self._environ


SERVER = _Process("python.exe", pid=os.getpid())
WINDOWS = (_Process("cmd.exe"), _Process("node.exe"), _Process("pwsh.exe"), _Process("explorer.exe"))
CHANNEL = processes.CHANNEL_ENV


@pytest.mark.parametrize(
    "process, kind",
    [
        (_Process("node.exe", WINDOWS), "terminal"),
        (_Process("node", TERM="xterm-256color"), "terminal"),
        (_Process("game.exe", (_Process("explorer.exe"),)), None),
        (_Process("firefox"), None),
        (_Process("webview.exe", (_Process("cconnect.exe"), *WINDOWS)), None),
        (_Process("adb.exe", (SERVER, *WINDOWS), TERM="xterm"), None),
        (_Process("node", (SERVER,), **{CHANNEL: "live"}), "chat"),
        (_Process("node", **{CHANNEL: "closed"}), "terminal"),
        (_Process("uvicorn", (_Process("bash", pid=7), SERVER)), "terminal"),
        (_Process("gemini", pid=8), "agent"),
        (_Process("qemu", (_Process("emulator", pid=9), SERVER)), None),
        (_Process("python", (SERVER,), **{CHANNEL: "live", mcp_lazy.SPAWN_MARKER: "x"}), None),
    ],
)
def test_a_program_is_known_by_what_started_it(process, kind):
    owners = {
        "chats": {"live": {"kind": "chat"}}, "sides": {}, "hosts": {},
        "pids": {7: {"kind": "terminal"}, 8: {"kind": "agent"}, 9: {"kind": "emulator"}},
    }
    assert (processes.launcher(process, owners) or {}).get("kind") == kind


def test_a_server_part_takes_the_server_name_and_role():
    part = processes._part(None, USAGE, "devkit")
    assert (part["name"], part["detail"], part["role"]) == ("devkit", None, processes.MCP)


async def test_a_started_server_carries_its_name():
    spec = mcp_lazy.Spec("plugin:devkit:devkit", "devkit", "python", ("launch.py",), {}, {}, "label-test", "devkit")
    params, marker = mcp_lazy._Upstream(spec, {"PATH": "x"}, ".")._params()
    assert params.env[mcp_lazy.SPAWN_NAME] == "devkit"
    assert params.env[mcp_lazy.SPAWN_MARKER] == marker
