import pytest

from services import ssh_hosts

PINNED = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPinned"
HOST = {
    "id": "host",
    "name": "Workstation",
    "host": "192.0.2.10",
    "port": 22,
    "user": "me",
    "password": "secret",
    "host_key": None,
    "key_id": None,
    "vpn_id": None,
    "claude": True,
    "os": None,
}


class _Connection:
    def __init__(self):
        self.closed = False

    def is_closed(self) -> bool:
        return self.closed


@pytest.fixture
def isolated(monkeypatch):
    remembered: dict[str, str] = {}
    monkeypatch.setattr(ssh_hosts, "_pool", {})
    monkeypatch.setattr(ssh_hosts, "_locks", {})
    monkeypatch.setattr(ssh_hosts, "_probe_closed", set())
    monkeypatch.setattr(ssh_hosts, "_snapshot", lambda host_id: dict(HOST))
    monkeypatch.setattr(ssh_hosts, "_remember", lambda host_id, field, value: remembered.__setitem__(field, value))
    monkeypatch.setattr(ssh_hosts.ssh_keys, "private", lambda key_id: None)
    return remembered


def _connecting(monkeypatch, opened: list):
    keys_checked = []

    async def connect(target, key, proxy, trusted):
        keys_checked.append(target.get("host_key"))
        if target.get("host_key") is None:
            trusted(PINNED)
        connection = _Connection()
        opened.append(connection)
        return connection

    monkeypatch.setattr(ssh_hosts.ssh, "connect", connect)
    return keys_checked


async def test_a_probe_that_closes_the_connection_reconnects_against_the_pinned_key(isolated, monkeypatch):
    opened: list[_Connection] = []
    keys_checked = _connecting(monkeypatch, opened)

    async def closing_probe(connection):
        connection.closed = True
        return None

    monkeypatch.setattr(ssh_hosts.ssh, "probe_os", closing_probe)
    connection = await ssh_hosts.connection("host", False)
    assert keys_checked == [None, PINNED]
    assert connection is opened[1] and not connection.is_closed()
    assert isolated == {"host_key": PINNED}


async def test_a_host_whose_probe_closed_is_not_probed_again(isolated, monkeypatch):
    opened: list[_Connection] = []
    _connecting(monkeypatch, opened)
    probes = []

    async def closing_probe(connection):
        probes.append(connection)
        connection.closed = True
        return None

    monkeypatch.setattr(ssh_hosts.ssh, "probe_os", closing_probe)
    await ssh_hosts.connection("host", False)
    opened[-1].closed = True
    await ssh_hosts.connection("host", False)
    assert len(probes) == 1
    assert len(opened) == 3


async def test_a_probe_that_answers_keeps_the_connection(isolated, monkeypatch):
    opened: list[_Connection] = []
    _connecting(monkeypatch, opened)

    async def answering_probe(connection):
        return "ubuntu"

    monkeypatch.setattr(ssh_hosts.ssh, "probe_os", answering_probe)
    connection = await ssh_hosts.connection("host", False)
    assert len(opened) == 1 and connection is opened[0]
    assert isolated["os"] == "ubuntu"
    assert await ssh_hosts.connection("host", False) is connection
