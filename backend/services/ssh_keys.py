"""SSH keys created on the server for its SSH hosts; their private half never leaves it."""

from typing import Optional

from core.db import Session
from core.models import SshHost, SshKey
from core.slugs import slug, unique
from services import ssh
from services.ssh import INVALID, MISSING, SshError, asyncssh

DEFAULT_NAME = "id_ed25519"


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


def create(name: str) -> dict:
    clean = name.strip() or DEFAULT_NAME
    algorithm, public_key, private_key = ssh.generate_key(clean)
    with Session() as session:
        row = SshKey(
            id=unique(slug(clean) or DEFAULT_NAME, {item for (item,) in session.query(SshKey.id)}),
            name=clean,
            algorithm=algorithm,
            public_key=public_key,
            private_key=private_key,
        )
        session.add(row)
        session.commit()
        return _entry(row, {})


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
