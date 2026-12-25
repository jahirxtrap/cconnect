"""Messages between chats: the ones the cconnect command sends, and who may always write to whom."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Header, HTTPException

from core.access import key_matches
from core.responses import api_response, lines_response
from services import chat_delivery, chat_peers, peer_links
from services.chat_list import hub

router = APIRouter(tags=["Peers"])


class MessageBody(chat_delivery.Order):
    wait: bool = True
    steps: bool = False


def _refused(exc: chat_delivery.NotDelivered):
    return api_response(data={"choices": exc.choices}, message=exc.message, status=exc.status)


@router.get("/peers")
async def reachable_chats(project: str = ""):
    try:
        key = chat_delivery.project_named(project)["project_key"] if project else None
    except chat_delivery.NotDelivered as exc:
        return _refused(exc)
    found = await asyncio.to_thread(chat_peers.peers, None, key)
    return api_response(data={
        "chats": [
            {"id": peer.session_id, "name": peer.label, "folder": peer.folder, "running": peer.running, "used_at": peer.used_at}
            for peer in found
        ],
        "projects": [
            {"name": item.get("custom_name") or item.get("name"), "folder": item.get("path"), "chats": item.get("session_count")}
            for item in hub.projects()
        ],
    })


async def _lines(first: dict, steps: AsyncIterator[dict]) -> AsyncIterator[str]:
    async with aclosing(steps):
        yield f"{json.dumps(first)}\n"
        async for step in steps:
            yield f"{json.dumps(step)}\n"


@router.post("/peers/messages")
async def send_message(body: MessageBody, x_security_key: str = Header("")):
    unlocked = key_matches(x_security_key)
    if body.files and not unlocked:
        return api_response(message="Attaching files needs the security key.", status=403)
    steps = chat_delivery.deliveries(body, unlocked, body.wait)
    try:
        if not body.steps:
            return api_response(data=await chat_delivery.last(steps))
        return lines_response(_lines(await anext(steps), steps))
    except chat_delivery.NotDelivered as exc:
        return _refused(exc)


@router.get("/peers/grants")
async def list_grants():
    pairs = await asyncio.to_thread(peer_links.granted)
    return api_response(data=[
        {"sender": {"id": sender, "name": hub.label_of(sender)}, "receiver": {"id": receiver, "name": hub.label_of(receiver)}}
        for sender, receiver in pairs
    ])


@router.delete("/peers/grants/{sender}/{receiver}")
async def withdraw_grant(sender: str, receiver: str):
    if not await asyncio.to_thread(peer_links.withdraw, sender, receiver):
        raise HTTPException(status_code=404, detail="not granted")
    return api_response(message="withdrawn")
