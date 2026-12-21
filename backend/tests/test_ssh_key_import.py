import pytest

from core import db
from services import ssh_keys
from services.ssh import NOT_KEY, PASSPHRASE, SshError, asyncssh


@pytest.fixture(autouse=True, scope="module")
def _schema():
    db.init_db()


@pytest.fixture
def made():
    ids: list[str] = []
    yield ids
    for key_id in ids:
        ssh_keys.remove(key_id)


def _key(comment: str = "laptop") -> asyncssh.SSHKey:
    return asyncssh.generate_private_key("ssh-ed25519", comment=comment)


def test_a_pasted_key_is_saved_under_its_comment_and_stays_usable(made):
    key = _key()
    saved = ssh_keys.import_key("", key.export_private_key().decode())
    made.append(saved["id"])
    assert saved["name"] == "laptop"
    assert saved["public_key"] == key.export_public_key().decode().strip()
    assert ssh_keys.private(saved["id"]).export_public_key() == key.export_public_key()


def test_a_key_file_on_the_server_takes_the_file_name(made, tmp_path):
    file = tmp_path / "id_ed25519_multistore"
    file.write_bytes(_key().export_private_key())
    saved = ssh_keys.import_key("", path=str(file))
    made.append(saved["id"])
    assert saved["name"] == "id_ed25519_multistore"


def test_importing_the_same_key_again_answers_the_saved_one(made):
    text = _key().export_private_key().decode()
    first = ssh_keys.import_key("first", text)
    made.append(first["id"])
    again = ssh_keys.import_key("second", text)
    assert again["id"] == first["id"]
    assert [item["id"] for item in ssh_keys.listed()].count(first["id"]) == 1


def test_an_encrypted_key_needs_its_passphrase(made):
    key = _key()
    text = key.export_private_key(passphrase="right").decode()
    for given in ("", "wrong"):
        with pytest.raises(SshError) as failed:
            ssh_keys.import_key("", text, passphrase=given)
        assert failed.value.reason == PASSPHRASE
    saved = ssh_keys.import_key("", text, passphrase="right")
    made.append(saved["id"])
    assert ssh_keys.private(saved["id"]).export_public_key() == key.export_public_key()


@pytest.mark.parametrize("text", ["not a key", _key().export_public_key().decode()])
def test_anything_but_a_private_key_is_refused(text):
    with pytest.raises(SshError) as failed:
        ssh_keys.import_key("", text)
    assert failed.value.reason == NOT_KEY
