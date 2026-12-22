import pytest

from core import db
from services import ssh_hosts
from services.ssh import HOST_KEY_CHANGED, SshError, asyncssh

HOST = {"id": "keys", "name": "Workstation", "host": "127.0.0.1", "user": "me", "password": "secret"}


class _Open(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return False


@pytest.fixture
async def host(monkeypatch):
    """A saved host whose key the test changes, given its port and what starts it again with a new one."""
    db.init_db()
    monkeypatch.setattr(ssh_hosts, "_announce", lambda: None)
    running = []

    async def renew(port: int = 0) -> asyncssh.SSHKey:
        await stopped()
        key = asyncssh.generate_private_key("ssh-ed25519")
        running.append(await asyncssh.create_server(_Open, "127.0.0.1", port, server_host_keys=[key]))
        return key

    async def stopped() -> None:
        ssh_hosts._forget_connection(HOST["id"])
        while running:
            server = running.pop()
            server.close()
            await server.wait_closed()

    await renew()
    port = running[0].get_port()
    ssh_hosts.save({**HOST, "port": port})
    await ssh_hosts.connection(HOST["id"], False)
    yield port, renew
    await stopped()
    ssh_hosts.remove(HOST["id"])


async def _refused() -> str:
    with pytest.raises(SshError) as refused:
        await ssh_hosts.connection(HOST["id"], False)
    assert refused.value.reason == HOST_KEY_CHANGED
    return refused.value.detail


@pytest.mark.parametrize("by_fingerprint", [True, False])
async def test_accepting_a_new_key_pins_the_one_that_was_shown(host, by_fingerprint):
    port, renew = host
    key = await renew(port)
    shown = await _refused()
    assert shown == key.get_fingerprint()
    ssh_hosts.save({**HOST, "port": port, "trust": shown if by_fingerprint else True})
    assert not (await ssh_hosts.connection(HOST["id"], False)).is_closed()


async def test_a_key_that_was_not_the_one_shown_is_asked_about_again(host):
    port, renew = host
    await renew(port)
    shown = await _refused()
    ssh_hosts.save({**HOST, "port": port, "trust": shown})
    other = await renew(port)
    assert await _refused() == other.get_fingerprint()


async def test_accepting_what_nobody_showed_changes_nothing(host):
    port, renew = host
    key = await renew(port)
    ssh_hosts.save({**HOST, "port": port, "trust": True})
    assert await _refused() == key.get_fingerprint()
    ssh_hosts.save({**HOST, "port": port, "trust": "SHA256:another"})
    assert await _refused() == key.get_fingerprint()
