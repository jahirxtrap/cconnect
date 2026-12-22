import asyncio
import socket
import subprocess
import sys

import pytest

from core.packages import NO_WINDOW
from services import processes, server_ports
from services.claude_runtime import CHANNEL_ENV
from services.public_tunnels import NOT_LISTENING, TunnelError

SERVE = "import socket, sys, time; s = socket.socket(); s.bind((sys.argv[1], 0)); s.listen(); print(s.getsockname()[1], flush=True); time.sleep(60)"


@pytest.fixture(autouse=True)
def given(monkeypatch) -> range:
    """The ports the system hands out, listed here since the programs of these tests take theirs from it."""
    shown = server_ports._GIVEN_BY_THE_SYSTEM
    monkeypatch.setattr(server_ports, "_GIVEN_BY_THE_SYSTEM", range(0))
    return shown


@pytest.fixture
def serve(monkeypatch):
    """Runs a program that listens on an address for a chat, and answers its port."""
    started = []

    async def owners() -> dict:
        return {"chats": {"channel-1": {"kind": "chat", "session_id": "chat-1"}}, "sides": {}, "pids": {}, "hosts": {}}

    def listening(address: str, channel: str = "ended") -> int:
        environ = {name: value for name, value in server_ports.os.environ.items() if name not in ("TERM", CHANNEL_ENV)}
        process = subprocess.Popen(
            [sys.executable, "-c", SERVE, address], stdout=subprocess.PIPE, text=True, creationflags=NO_WINDOW,
            env={**environ, **({CHANNEL_ENV: channel} if channel else {})},
        )
        started.append(process)
        return int(process.stdout.readline())

    monkeypatch.setattr(processes, "owners", owners)
    yield listening
    for process in started:
        process.kill()
        process.wait()


async def _rows() -> dict[int, dict]:
    return {row["port"]: row for row in await server_ports.listed()}


async def test_lists_who_listens_where_and_the_chat_that_started_it(serve):
    local, network = serve("127.0.0.1", "channel-1"), serve("0.0.0.0")
    rows = await _rows()
    assert (rows[local]["network"], rows[local]["chat"]) == (False, "chat-1")
    assert (rows[network]["network"], rows[network]["chat"]) == (True, None)


async def test_what_the_server_runs_for_itself_stays_out(serve):
    assert serve("127.0.0.1", "") not in await _rows()


async def test_a_port_the_system_gave_stays_out(serve, given, monkeypatch):
    port = serve("127.0.0.1")
    assert port in given and port in await _rows()
    monkeypatch.setattr(server_ports, "_GIVEN_BY_THE_SYSTEM", given)
    assert port not in await _rows()


async def test_the_ports_of_the_server_itself_stay_out(serve):
    with socket.create_server(("127.0.0.1", 0)) as own:
        assert own.getsockname()[1] not in await _rows()


async def test_stops_the_program_of_a_port(serve):
    port = serve("127.0.0.1")
    await server_ports.stop(port)
    assert port not in await _rows()
    with pytest.raises(TunnelError) as gone:
        await server_ports.stop(port)
    assert gone.value.reason == NOT_LISTENING


@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
async def test_reaches_a_port_over_the_loopback_it_listens_on(address, monkeypatch):
    if address == "::1" and not socket.has_dualstack_ipv6():
        pytest.skip("no IPv6 here")
    monkeypatch.setattr(server_ports, "_reached", {})

    async def answer(reader, writer):
        writer.write(b"here")
        writer.close()

    server = await asyncio.start_server(answer, address, 0)
    port = server.sockets[0].getsockname()[1]
    reader, writer = await server_ports.reach(port)
    assert await reader.read() == b"here"
    writer.close()
    server.close()
    assert server_ports._reached == {port: address}
