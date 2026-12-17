"""Chats with a model that makes media: their turns, their transcript and the files they leave."""

from __future__ import annotations

import asyncio
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Awaitable, Optional
from uuid import uuid4

from services import accounts, attachments, cli_info, provider_media, sessions, shared
from services.api_errors import GENERATION_FAILED, api_error

MARK = "cconnectMedia"
CHOICE = "cconnect-media-chat"
FOLDERS = {provider_media.IMAGE: "images", provider_media.VIDEO: "videos", provider_media.AUDIO: "audio"}

_NOT_PLAIN = re.compile(r"[^a-z0-9]+")
_STEM_LENGTH = 40
_STOPPED = "[Request interrupted by user]"


def choice_of(project_key: str, session_id: str) -> Optional[dict]:
    """The account, model, kind and options a media chat was left with, none for any other chat."""
    return sessions.last_entry(project_key, session_id, CHOICE)


def carry(project_key: str, session_id: str, forked: str) -> None:
    """Give the fork of a media chat the choice of the original."""
    choice = choice_of(project_key, session_id)
    if choice is not None:
        sessions.append_entries(project_key, forked, [{**choice, "sessionId": forked}])


def shown(entry: dict) -> Optional[dict]:
    """The row a transcript's entry draws its files with."""
    made = entry.get(MARK)
    return {"type": "media", "id": entry.get("uuid"), **made} if isinstance(made, dict) else None


def _stem(prompt: str) -> str:
    """The first words of a description as a file name, in plain letters."""
    plain = unicodedata.normalize("NFKD", prompt).encode("ascii", "ignore").decode().lower()
    return _NOT_PLAIN.sub("-", plain).strip("-")[:_STEM_LENGTH].rstrip("-") or "generated"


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

    def keep(self, kind: str, prompt: str, files: list[tuple[bytes, str]]) -> list[str]:
        """Save the files in the project's generations folder and answer the path of each one there."""
        folder = shared.project_dir(self.project_key) / shared.GENERATIONS_FOLDER / FOLDERS[kind]
        folder.mkdir(parents=True, exist_ok=True)
        stem, kept = _stem(prompt), []
        for data, extension in files:
            path = folder / f"{stem}-{uuid4().hex[:6]}.{extension}"
            path.write_bytes(data)
            kept.append(shared.relative(path))
        return kept


class Work:
    """The request a running turn waits for, which Stop cancels."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None

    async def of(self, request: Awaitable[provider_media.Generated]) -> Optional[provider_media.Generated]:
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


def _pending(kind: str, model: dict, options: dict[str, str]) -> int:
    """How many files the frame waits for: the pictures asked for, one video or one sound."""
    counts = next((option["values"] for option in model["options"] if option["name"] == provider_media.COUNT), [])
    return int(options[provider_media.COUNT]) if kind == provider_media.IMAGE and options.get(provider_media.COUNT) in counts else 1


async def turn(state: Any, text: str, given: list[str], work: Work) -> AsyncIterator[dict]:
    """One prompt of a media chat: the frame that waits for the files, then the files."""
    account = accounts.resolve(state.account)
    kind = state.media
    model = cli_info.media_model(kind, state.model, account)
    if model is None:
        yield api_error("This account has no model of that kind with that name.", None)
        return
    options = provider_media.chosen(model, state.media_options)
    fresh = state.session_id is None
    state.session_id = state.session_id or str(uuid4())
    chat = _Transcript(state.cwd, state.session_id)
    chosen = {"account": account, "model": model["id"], "kind": kind, "options": options}
    await asyncio.to_thread(lambda: chat.write(
        {"type": CHOICE, "sessionId": chat.session_id, **chosen},
        chat.row("user", attachments.compose_prompt(text, given)[0]),
    ))
    if fresh:
        yield {"type": "session_started", "session_id": chat.session_id}
    row = str(uuid4())
    frame = {"kind": kind, "prompt": text, "model": model["label"], "options": options}
    yield {"type": "media", "id": row, **frame, "pending": _pending(kind, model, options)}
    try:
        made = await work.of(provider_media.generate(
            accounts.provider_for(account), kind, model, text, options, attachments.image_paths(given)
        ))
    except provider_media.Refused as exc:
        message = str(exc)
        await asyncio.to_thread(lambda: chat.write(
            chat.row("assistant", [{"type": "text", "text": message}], isApiErrorMessage=True, error=GENERATION_FAILED)
        ))
        yield api_error(message, GENERATION_FAILED)
        yield {"type": "result", "session_id": chat.session_id, "cost_usd": None, "is_error": True}
        return
    if made is None:
        await asyncio.to_thread(lambda: chat.write(chat.row("user", _STOPPED)))
        return
    files = await asyncio.to_thread(chat.keep, kind, text, made.files)
    cost = made.cost if made.cost is not None else _expected(model, options, len(files))
    done = {**frame, "files": files, "cost": cost}
    await asyncio.to_thread(lambda: chat.write(
        {**chat.row("assistant", [{"type": "text", "text": f"[{len(files)} generated files]"}]), "uuid": row, MARK: done}
    ))
    yield {"type": "media", "id": row, **done}
    yield {"type": "result", "session_id": chat.session_id, "cost_usd": cost, "is_error": False}


def _expected(model: dict, options: dict[str, str], count: int) -> Optional[float]:
    """What the provider's list says those files cost, when its answer does not say it."""
    price = model["prices"].get(options.get(provider_media.SIZE, ""), model["price"])
    return price * count if price is not None else None
