"""SSH keys made or imported on the server for its SSH hosts; their private half never leaves it."""

from pathlib import Path
from typing import Optional

from core.db import Session
from core.models import SshHost, SshKey
from core.slugs import slug, unique
from services import project_files, ssh
from services.ssh import INVALID, MISSING, SshError, asyncssh

DEFAULT_NAME = "id_ed25519"
MAX_KEY_BYTES = 64 * 1024


def _users() -> dict[str, list[str]]:
    with Session() as session:
        rows = session.query(SshHost.key_id, SshHost.name).filter(SshHost.key_id.isnot(None)).order_by(SshHost.name).all()
    users: dict[str, list[str]] = {}
    for key_id, name in rows:
        users.setdefault(key_id, []).append(name)
    return users


def _entry(row: SshKey, users: dict[str, list[str]]) -> dict:
    return {"id": row.id, "name": row.name, "algorithm": row.algorithm, "public_key": row.public_key, "hosts": users.get(row.id, [])}


def listed() -> list[dict]:
    users = _users()
    with Session() as session:
        return [_entry(row, users) for row in session.query(SshKey).order_by(SshKey.name).all()]


def _saved(name: str, algorithm: str, public_key: str, private_key: str) -> dict:
    with Session() as session:
        row = SshKey(
            id=unique(slug(name) or DEFAULT_NAME, {item for (item,) in session.query(SshKey.id)}),
            name=name,
            algorithm=algorithm,
            public_key=public_key,
            private_key=private_key,
        )
        session.add(row)
        session.commit()
        return _entry(row, {})


def create(name: str) -> dict:
    clean = name.strip() or DEFAULT_NAME
    return _saved(clean, *ssh.generate_key(clean))


def _key_text(path: str) -> str:
    try:
        file = project_files.server_file(path)
    except ValueError as exc:
        raise SshError(INVALID, path) from exc
    try:
        if file is None or not file.is_file() or file.stat().st_size > MAX_KEY_BYTES:
            raise SshError(INVALID, path)
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SshError(MISSING, path) from exc


def _blob(public_key: str) -> str:
    return " ".join(public_key.split()[:2])


def import_key(name: str, private_key: str = "", path: str = "", passphrase: str = "") -> dict:
    """Save an existing private key, pasted or in a file on the server; one already saved answers as it is."""
    algorithm, public_key, unlocked, comment = ssh.imported_key(private_key if private_key.strip() else _key_text(path), passphrase)
    users = _users()
    with Session() as session:
        same = next((row for row in session.query(SshKey).all() if _blob(row.public_key) == _blob(public_key)), None)
        if same is not None:
            return _entry(same, users)
    clean = name.strip() or (Path(path).name if path.strip() else "") or comment or DEFAULT_NAME
    return _saved(clean, algorithm, public_key, unlocked)


def remove(key_id: str) -> None:
    with Session() as session:
        row = session.get(SshKey, key_id)
        if row is None:
            raise SshError(MISSING, key_id)
        session.delete(row)
        session.query(SshHost).filter(SshHost.key_id == key_id).update({SshHost.key_id: None})
        session.commit()


def exists(key_id: str) -> bool:
    with Session() as session:
        return session.get(SshKey, key_id) is not None


def private(key_id: Optional[str]) -> Optional[asyncssh.SSHKey]:
    if not key_id:
        return None
    with Session() as session:
        row = session.get(SshKey, key_id)
        if row is None:
            raise SshError(INVALID, key_id)
        return ssh.loaded_key(row.private_key)
