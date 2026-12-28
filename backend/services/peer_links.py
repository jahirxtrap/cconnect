"""Which chats may always write to which, where each message went and whose address one is."""

import re
from typing import Any

import psutil
from sqlalchemy import or_

from core import json_codec, paths
from core.db import Session
from core.models import PeerGrant, PeerMessage, PeerWriter
from services.cross_messages import ORIGIN

_CHANNEL_RE = re.compile(r"uds:", re.IGNORECASE)
_ADDRESS_RE = re.compile(r"[a-z][a-z0-9+.-]*:|[/\\]", re.IGNORECASE)


def running() -> dict[str, dict]:
    """The card each Claude session running on this machine keeps, by its transcript id."""
    cards: dict[str, dict] = {}
    for file in (paths.CLAUDE_HOME / "sessions").glob("*.json"):
        try:
            card = json_codec.decode(file.read_bytes())
        except (OSError, ValueError):
            continue
        if card.get("sessionId") and psutil.pid_exists(int(card.get("pid") or 0)):
            cards[card["sessionId"]] = card
    return cards


def is_address(to: Any) -> bool:
    """Whether a message goes to an address, as Claude Code gives its sender's, not to a name."""
    return isinstance(to, str) and _ADDRESS_RE.match(to) is not None


def owner_of(address: str, cards: dict[str, dict] | None = None) -> str | None:
    """The chat behind an address, while it runs."""
    scheme = _CHANNEL_RE.match(address)
    channel = address[scheme.end():] if scheme else address
    known = running() if cards is None else cards
    return next((session_id for session_id, card in known.items() if card.get("messagingSocketPath") == channel), None)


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


def sign(message_id: str, sender: str) -> None:
    with Session() as session:
        session.merge(PeerWriter(message_id=message_id, sender=sender))
        session.commit()


def credit(rows: list[dict]) -> None:
    received = [(row, row.pop(ORIGIN)) for row in rows if ORIGIN in row]
    if not received:
        return
    with Session() as session:
        signed = session.query(PeerWriter).filter(PeerWriter.message_id.in_([origin["id"] for _, origin in received if origin["id"]]))
        writers = {row.message_id: row.sender for row in signed}
    cards: dict[str, dict] | None = None
    for row, origin in received:
        writer = writers.get(origin["id"])
        if writer is None and origin["address"]:
            cards = running() if cards is None else cards
            writer = owner_of(origin["address"], cards)
        if writer:
            row["chat"] = writer


def forget(session_id: str) -> None:
    with Session() as session:
        for table in (PeerGrant, PeerMessage):
            session.query(table).filter(or_(table.sender == session_id, table.receiver == session_id)).delete()
        session.query(PeerWriter).filter(PeerWriter.sender == session_id).delete()
        session.commit()
