"""Chats with an image model: their turns, their transcript and the pictures they leave in Shared."""

from __future__ import annotations

import asyncio
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Awaitable, Optional
from uuid import uuid4

from services import accounts, attachments, cli_info, provider_images, sessions, shared
from services.api_errors import IMAGE_FAILED, api_error

MARK = "cconnectImages"
CHOICE = "cconnect-image-chat"

_NOT_PLAIN = re.compile(r"[^a-z0-9]+")
_STEM_LENGTH = 40
_STOPPED = "[Request interrupted by user]"


def choice_of(project_key: str, session_id: str) -> Optional[dict]:
    """The account, the model and the options an image chat was left with, none for any other chat."""
    return sessions.last_entry(project_key, session_id, CHOICE)


def carry(project_key: str, session_id: str, forked: str) -> None:
    """Give the fork of an image chat the account, the model and the options of the original."""
    choice = choice_of(project_key, session_id)
    if choice is not None:
        sessions.append_entries(project_key, forked, [{**choice, "sessionId": forked}])


def shown(entry: dict) -> Optional[dict]:
    """The row a transcript's entry draws its pictures with."""
    made = entry.get(MARK)
    return {"type": "images", "id": entry.get("uuid"), **made} if isinstance(made, dict) else None


def _stem(prompt: str) -> str:
    """The first words of a description as a file name, in plain letters."""
    plain = unicodedata.normalize("NFKD", prompt).encode("ascii", "ignore").decode().lower()
    return _NOT_PLAIN.sub("-", plain).strip("-")[:_STEM_LENGTH].rstrip("-") or "image"


class _Transcript:
    """The chat's file, written with the CLI's own entries so every list and tool reads it."""

    def __init__(self, cwd: str, session_id: str):
        self.cwd = cwd
        self.session_id = session_id
        self.project_key = sessions.project_key_for(cwd)

    def write(self, *entries: dict) -> None:
        sessions.append_entries(self.project_key, self.session_id, list(entries))

    def row(self, role: str, content: Any, **extra: Any) -> dict:
        return {
            "parentUuid": sessions.last_uuid(self.project_key, self.session_id),
            "isSidechain": False,
            "type": role,
            "message": {"role": role, "content": content},
            "uuid": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "userType": "external",
            "entrypoint": "cli",
            "cwd": self.cwd,
            "sessionId": self.session_id,
            **extra,
        }

    def keep(self, prompt: str, images: list[tuple[bytes, str]]) -> list[str]:
        """Save the pictures in the project's shared folder and answer the path of each one there."""
        folder = shared.project_dir(self.project_key) / shared.GENERATED_FOLDER
        folder.mkdir(exist_ok=True)
        stem, kept = _stem(prompt), []
        for data, kind in images:
            path = folder / f"{stem}-{uuid4().hex[:6]}.{kind}"
            path.write_bytes(data)
            kept.append(shared.relative(path))
        return kept


class Work:
    """The request a running turn waits for, which Stop cancels."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None

    async def of(self, request: Awaitable[provider_images.Generated]) -> Optional[provider_images.Generated]:
        """What the request answers, none when Stop cancelled it."""
        self._task = asyncio.ensure_future(request)
        try:
            return await self._task
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                self._task.cancel()
                raise
            return None

    async def control(self, subtype: str, _payload: dict) -> bool:
        return subtype == "interrupt" and self._task is not None and self._task.cancel()


async def turn(state: Any, text: str, given: list[str], work: Work) -> AsyncIterator[dict]:
    """One prompt of an image chat: the frames that wait for the pictures, then the pictures."""
    account = accounts.resolve(state.account)
    model = cli_info.image_model(state.model, account)
    if model is None:
        yield api_error("This account has no image model with that name.", None)
        return
    fresh = state.session_id is None
    state.session_id = state.session_id or str(uuid4())
    chat = _Transcript(state.cwd, state.session_id)
    chosen = {"account": account, "model": model["id"], "size": state.image_size, "count": state.image_count}
    await asyncio.to_thread(lambda: chat.write(
        {"type": CHOICE, "sessionId": chat.session_id, **chosen},
        chat.row("user", attachments.compose_prompt(text, given)[0]),
    ))
    if fresh:
        yield {"type": "session_started", "session_id": chat.session_id}
    row = str(uuid4())
    frame = {"prompt": text, "model": model["label"], "size": state.image_size}
    yield {"type": "images", "id": row, **frame, "pending": min(max(state.image_count, 1), model["count"])}
    try:
        made = await work.of(provider_images.generate(
            accounts.provider_for(account), model, text, state.image_size, state.image_count, attachments.image_paths(given)
        ))
    except provider_images.Refused as exc:
        message = str(exc)
        await asyncio.to_thread(lambda: chat.write(
            chat.row("assistant", [{"type": "text", "text": message}], isApiErrorMessage=True, error=IMAGE_FAILED)
        ))
        yield api_error(message, IMAGE_FAILED)
        yield {"type": "result", "session_id": chat.session_id, "cost_usd": None, "is_error": True}
        return
    if made is None:
        await asyncio.to_thread(lambda: chat.write(chat.row("user", _STOPPED)))
        return
    files = await asyncio.to_thread(chat.keep, text, made.images)
    cost = made.cost if made.cost is not None else _expected(model, state.image_size, len(files))
    drawn = {**frame, "files": files, "cost": cost}
    await asyncio.to_thread(lambda: chat.write(
        {**chat.row("assistant", [{"type": "text", "text": f"[{len(files)} generated images]"}]), "uuid": row, MARK: drawn}
    ))
    yield {"type": "images", "id": row, **drawn}
    yield {"type": "result", "session_id": chat.session_id, "cost_usd": cost, "is_error": False}


def _expected(model: dict, size: str, count: int) -> Optional[float]:
    """What the provider's list says those pictures cost, when its answer does not say it."""
    price = model["prices"].get(size, model["price"])
    return price * count if price is not None else None
