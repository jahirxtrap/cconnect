import socket
from urllib.parse import urlsplit

import pytest

from services import remote_files

PAGE = urlsplit("https://files.example.com/report.pdf")


def _resolving(monkeypatch, *addresses: str) -> None:
    def found(host, port, type=0):
        return [(socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port)) for address in addresses]

    monkeypatch.setattr(remote_files.socket, "getaddrinfo", found)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.4.2",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.7",
        "0.0.0.0",
        "::1",
        "fe80::1%3",
        "fd12:3456::1",
        "::ffff:127.0.0.1",
    ],
)
async def test_addresses_that_are_not_public_are_refused(monkeypatch, address):
    _resolving(monkeypatch, address)
    with pytest.raises(remote_files.NotPublic):
        await remote_files._public_address(PAGE)


async def test_one_private_address_among_public_ones_is_refused(monkeypatch):
    _resolving(monkeypatch, "93.184.215.14", "10.0.0.1")
    with pytest.raises(remote_files.NotPublic):
        await remote_files._public_address(PAGE)


async def test_a_public_address_is_used(monkeypatch):
    _resolving(monkeypatch, "93.184.215.14")
    assert await remote_files._public_address(PAGE) == "93.184.215.14"


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com/file", "gopher://example.com/", "http:///no-host"])
async def test_only_web_addresses_with_a_host_are_fetched(url):
    with pytest.raises(remote_files.NotPublic):
        await remote_files._pinned(None, url, {})
