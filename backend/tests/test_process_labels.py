from services import mcp_lazy, processes

USAGE = [{"pid": 7, "cpu": 0.5, "memory": 1024, "started": 0.0}]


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


def test_a_server_part_takes_the_server_name_and_role():
    part = processes._part(None, USAGE, "devkit")
    assert (part["name"], part["detail"], part["role"]) == ("devkit", None, processes.MCP)


async def test_a_started_server_carries_its_name():
    spec = mcp_lazy.Spec("plugin:devkit:devkit", "devkit", "python", ("launch.py",), {}, {}, "label-test", "devkit")
    params, marker = mcp_lazy._Upstream(spec, {"PATH": "x"}, ".")._params()
    assert params.env[mcp_lazy.SPAWN_NAME] == "devkit"
    assert params.env[mcp_lazy.SPAWN_MARKER] == marker
