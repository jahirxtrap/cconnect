"""Which chats may always write to which, and where each message between chats went."""

from sqlalchemy import or_

from core.db import Session
from core.models import PeerGrant, PeerMessage


def allowed(sender: str, receiver: str) -> bool:
    with Session() as session:
        return session.get(PeerGrant, (sender, receiver)) is not None


def allow(sender: str, receiver: str) -> None:
    with Session() as session:
        session.merge(PeerGrant(sender=sender, receiver=receiver))
        session.commit()


def withdraw(sender: str, receiver: str) -> bool:
    with Session() as session:
        found = session.query(PeerGrant).filter(PeerGrant.sender == sender, PeerGrant.receiver == receiver).delete()
        session.commit()
    return bool(found)


def granted() -> list[tuple[str, str]]:
    with Session() as session:
        return [(row.sender, row.receiver) for row in session.query(PeerGrant).order_by(PeerGrant.granted_at)]


def record(tool_use_id: str, sender: str, receiver: str) -> None:
    with Session() as session:
        session.merge(PeerMessage(tool_use_id=tool_use_id, sender=sender, receiver=receiver))
        session.commit()


def receiver_of(tool_use_id: str) -> str | None:
    with Session() as session:
        row = session.get(PeerMessage, tool_use_id)
    return row.receiver if row is not None else None


def forget(session_id: str) -> None:
    with Session() as session:
        for table in (PeerGrant, PeerMessage):
            session.query(table).filter(or_(table.sender == session_id, table.receiver == session_id)).delete()
        session.commit()
