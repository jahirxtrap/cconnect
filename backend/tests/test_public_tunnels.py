import asyncio
import json
import sys
from pathlib import Path

import pytest

from services import public_tunnels
from services.public_tunnels import TunnelError

ADDRESS = "https://some-plain-words-here.trycloudflare.com"
BANNER = {"level": "info", "message": f"|  {ADDRESS}  |"}
CONNECTED = {"level": "info", "message": "Registered tunnel connection", "connIndex": 0}
BROKEN = {"level": "error", "error": "no recent network activity", "message": "Serve tunnel error"}
RETRYING = {"level": "info", "message": "Retrying connection in up to 2s"}
STAY = "import time; time.sleep(60)"


def script(*steps) -> str:
    lines = ["import sys"]
    for step in steps:
        lines.append(step if isinstance(step, str) else f"print({json.dumps(json.dumps(step))}, file=sys.stderr, flush=True)")
    return "\n".join(lines)


@pytest.fixture
async def port():
    async def answer(reader, writer):
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()


@pytest.fixture
async def runs(monkeypatch):
    """Runs each given script in turn instead of cloudflared, the last one again and again."""
    pending: list[str] = []
    started: list[str] = []

    def command(executable: Path, origin: str, port: int) -> list[str]:
        started.append(origin)
        return [sys.executable, "-c", pending.pop(0) if len(pending) > 1 else pending[0]]

    monkeypatch.setattr(public_tunnels, "_tunnels", {})
    monkeypatch.setattr(public_tunnels, "_command", command)
    monkeypatch.setattr(public_tunnels, "own_ports", set)
    async def name_server(name: str) -> str:
        return "ns.example"

    monkeypatch.setattr(public_tunnels, "_name_server", name_server)
    monkeypatch.setattr(public_tunnels, "_named", lambda name, server: True)
    monkeypatch.setattr(public_tunnels, "_FIRST_PAUSE", 0.01)
    monkeypatch.setattr(public_tunnels.TOOL, "path", lambda: Path(sys.executable))
    yield pending, started
    await public_tunnels.close_all()


async def until(condition) -> None:
    async with asyncio.timeout(15):
        while not condition():
            await asyncio.sleep(0.02)


@pytest.mark.parametrize("address", [ADDRESS, "https://some-plain-words-here.z1.trycloudflare.com"])
async def test_open_tunnel_answers_its_address(port, runs, address):
    pending, started = runs
    pending.append(script({"level": "info", "message": f"|  {address}      |"}, CONNECTED, STAY))
    made = await public_tunnels.open_tunnel(port, "user")
    ready = await public_tunnels.ready_tunnel(made["id"])
    assert ready["url"] == address
    assert started == [f"http://localhost:{port}"]


async def test_no_address_in_time_is_a_failure(port, runs, monkeypatch):
    pending, _ = runs
    monkeypatch.setattr(public_tunnels, "_ADDRESS_SECONDS", 1)
    pending.append(script({"level": "info", "message": "Requesting new quick Tunnel"}, STAY))
    with pytest.raises(TunnelError) as failed:
        await public_tunnels.open_tunnel(port, "user")
    assert failed.value.reason == public_tunnels.START_FAILED
    assert public_tunnels.listed() == []


async def test_a_harmless_error_is_not_shown_while_it_connects(port, runs):
    pending, _ = runs
    harmless = {"level": "error", "message": "Configuration file was empty"}
    pending.append(script(harmless, BANNER, STAY))
    made = await public_tunnels.open_tunnel(port, "user")
    assert (made["url"], made["detail"]) == (None, "")


async def test_the_same_port_keeps_one_tunnel(port, runs):
    pending, started = runs
    pending.append(script(BANNER, CONNECTED, STAY))
    first, second = await asyncio.gather(public_tunnels.open_tunnel(port, "user"), public_tunnels.open_tunnel(port, "claude"))
    assert first["id"] == second["id"]
    assert len(started) == 1


async def test_the_address_waits_for_its_name(port, runs, monkeypatch):
    pending, _ = runs
    known: list[bool] = []
    monkeypatch.setattr(public_tunnels, "_NAME_STEP", 0.01)
    monkeypatch.setattr(public_tunnels, "_named", lambda name, server: bool(known))
    pending.append(script(BANNER, CONNECTED, STAY))
    await public_tunnels.open_tunnel(port, "user")
    await asyncio.sleep(0.3)
    assert public_tunnels.listed()[0]["url"] is None
    known.append(True)
    await until(lambda: public_tunnels.listed()[0]["url"] == ADDRESS)


async def test_a_lost_connection_hides_the_address_until_it_is_back(port, runs, tmp_path):
    pending, _ = runs
    back = tmp_path / "back"
    wait = f"import os, time\nwhile not os.path.exists({str(back)!r}): time.sleep(0.02)"
    pending.append(script(BANNER, CONNECTED, "import time; time.sleep(0.5)", BROKEN, RETRYING, wait, CONNECTED, STAY))
    made = await public_tunnels.open_tunnel(port, "user")
    assert (await public_tunnels.ready_tunnel(made["id"]))["url"] == ADDRESS
    await until(lambda: public_tunnels.listed()[0]["url"] is None)
    assert public_tunnels.listed()[0]["detail"] == "no recent network activity"
    back.touch()
    await until(lambda: public_tunnels.listed()[0]["url"] == ADDRESS)


async def test_a_dead_process_is_started_again(port, runs):
    pending, started = runs
    pending.extend([script(BANNER, CONNECTED), script(BANNER, CONNECTED, STAY)])
    made = await public_tunnels.open_tunnel(port, "user")
    await until(lambda: len(started) == 2 and public_tunnels.listed()[0]["url"] == ADDRESS)
    assert public_tunnels.listed()[0]["id"] == made["id"]


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("quick tunnel provisioning failed with status 429", public_tunnels.LIMITED),
        ("failed to request quick Tunnel: dial tcp: no such host", public_tunnels.START_FAILED),
    ],
)
async def test_a_first_start_that_fails_leaves_no_tunnel(port, runs, said, reason):
    pending, _ = runs
    pending.append(script(f"print({said!r}, file=sys.stderr)"))
    with pytest.raises(TunnelError) as failed:
        await public_tunnels.open_tunnel(port, "user")
    assert (failed.value.reason, failed.value.detail) == (reason, said)
    assert public_tunnels.listed() == []


async def test_a_visitor_s_request_never_changes_the_address(port, runs):
    pending, _ = runs
    failed = {"level": "error", "error": "Unable to reach the origin service", "dest": "https://other-words.trycloudflare.com/x"}
    pending.append(script(BANNER, CONNECTED, failed, STAY))
    made = await public_tunnels.open_tunnel(port, "user")
    ready = await public_tunnels.ready_tunnel(made["id"])
    assert (ready["url"], ready["detail"]) == (ADDRESS, "")


async def test_closing_ends_the_process_and_the_tunnel(port, runs):
    pending, _ = runs
    pending.append(script(BANNER, CONNECTED, STAY))
    made = await public_tunnels.open_tunnel(port, "user")
    assert await public_tunnels.close_tunnel(made["id"])
    assert public_tunnels.listed() == []
    assert not await public_tunnels.close_tunnel(made["id"])


async def test_refuses_every_port_cconnect_uses(port, monkeypatch):
    listening = public_tunnels.own_ports()
    assert {port, public_tunnels.PORT, public_tunnels.BROWSER_DEBUG_PORT, public_tunnels.adb.PORT} <= listening
    monkeypatch.setattr(public_tunnels.TOOL, "path", lambda: Path(sys.executable))
    for own in listening:
        with pytest.raises(TunnelError) as refused:
            await public_tunnels.open_tunnel(own, "user")
        assert refused.value.reason == public_tunnels.OWN_PORT


async def test_refuses_a_port_nobody_serves(port, runs, monkeypatch):
    async def silent(port: int, **options) -> bool:
        return False

    monkeypatch.setattr(public_tunnels, "_connects", silent)
    with pytest.raises(TunnelError) as unused:
        await public_tunnels.open_tunnel(port, "user")
    assert unused.value.reason == public_tunnels.NOT_LISTENING


def test_the_user_s_own_cloudflared_settings_stay_out(monkeypatch):
    monkeypatch.setenv("TUNNEL_TOKEN", "x")
    assert "TUNNEL_TOKEN" not in public_tunnels._environment()
