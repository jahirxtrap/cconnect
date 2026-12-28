import pytest

from services import ssh
from services.ssh import OLD_RSA, asyncssh

RSA = asyncssh.generate_private_key(OLD_RSA, key_size=3072)
MODERN = asyncssh.generate_private_key("ssh-ed25519")


class _Host(asyncssh.SSHServer):
    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return password == "secret"

    def public_key_auth_supported(self) -> bool:
        return True

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return key.export_public_key() in (RSA.convert_to_public().export_public_key(), MODERN.convert_to_public().export_public_key())


@pytest.fixture(params=[False, True], ids=["modern", "old"])
async def port(request):
    old = {"server_host_key_algs": [OLD_RSA], "signature_algs": [OLD_RSA]} if request.param else {}
    server = await asyncssh.create_server(_Host, "127.0.0.1", 0, server_host_keys=[RSA] if request.param else [MODERN, RSA], **old)
    yield server.get_port()
    server.close()
    await server.wait_closed()


@pytest.mark.parametrize("key, password", [(None, "secret"), (RSA, None)], ids=["password", "rsa"])
async def test_a_host_that_only_knows_sha1_is_reached_like_a_modern_one(port, key, password):
    trusted: list[str] = []
    target = {"host": "127.0.0.1", "port": port, "user": "me", "password": password}
    for _ in range(2):
        connection = await ssh.connect({**target, "host_key": trusted[0] if trusted else None}, key, None, trusted.append)
        connection.close()
    assert len(trusted) == 1


async def test_a_refused_sign_in_says_so(port):
    with pytest.raises(ssh.SshError) as refused:
        await ssh.connect({"host": "127.0.0.1", "port": port, "user": "me", "password": "wrong"}, None, None, print)
    assert refused.value.reason == ssh.AUTH_FAILED
