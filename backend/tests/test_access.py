from core import access

CAPABILITIES = [*access.KEYED_CAPABILITIES, "media.blocks", "browser"]


def _gated(monkeypatch, key):
    monkeypatch.setattr(access, "PUBLIC_ACCESS_TOKEN", "token")
    monkeypatch.setattr(access, "SECURITY_KEY", key)


def test_an_open_server_lets_everything_through(monkeypatch):
    monkeypatch.setattr(access, "PUBLIC_ACCESS_TOKEN", None)
    assert access.key_matches("")
    assert access.authorize(CAPABILITIES, None) == CAPABILITIES


def test_a_gated_server_wants_the_exact_key(monkeypatch):
    _gated(monkeypatch, "s3cret-key")
    assert access.key_matches("s3cret-key")
    assert not access.key_matches("s3cret")
    assert not access.key_matches("S3CRET-KEY")
    assert not access.key_matches("")


def test_without_the_key_the_keyed_capabilities_drop(monkeypatch):
    _gated(monkeypatch, "s3cret-key")
    assert access.authorize(CAPABILITIES, "wrong") == ["media.blocks", "browser"]
    assert access.authorize(CAPABILITIES, None) == ["media.blocks", "browser"]
    assert access.authorize(CAPABILITIES, "s3cret-key") == CAPABILITIES


def test_a_gated_server_without_a_key_refuses_everyone(monkeypatch):
    _gated(monkeypatch, None)
    assert not access.key_matches("")
    assert not access.key_matches("anything")
