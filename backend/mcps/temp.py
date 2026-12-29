"""When the items of the chat's temp shared folder are deleted: listing and changing it."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mcps.definition import Definition, reply
from services import sessions, shared, shared_links, temp

TOOL = "temp"

TEMP = Definition(
    TOOL,
    "When each file or folder in the project's temp folder is deleted, in UTC. That folder, {folder}, is for "
    "what is only worth keeping a while, such as mockups, captures, test renders and scratch files: write them "
    "there with your usual tools, and keep outside it what the user wants to keep. The user's time zone is "
    "unknown, so tell them how long something has left, or give its time in UTC, saying so.\n\n"
    "Without a name it lists every item with its time. With a name it sets that item's time, either at a "
    "moment (at) or a number of minutes from now (in_minutes).",
    {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "An item directly inside the temp folder, by its name.",
            },
            "at": {
                "type": "string",
                "description": "When it is deleted, in ISO 8601 with its offset or Z, such as 2026-12-24T18:00:00Z.",
            },
            "in_minutes": {
                "type": "integer",
                "minimum": 1,
                "description": "Minutes from now until it is deleted.",
            },
        },
    },
    guide=True,
)


def _when(args: dict) -> datetime:
    at, minutes = (args.get("at") or "").strip(), args.get("in_minutes")
    if bool(at) == (minutes is not None):
        raise ValueError("Pass either at or in_minutes.")
    if minutes is not None:
        return temp.now() + timedelta(minutes=int(minutes))
    moment = datetime.fromisoformat(at)
    if moment.tzinfo is None:
        raise ValueError("Give at with its offset or Z, so the time means the same everywhere.")
    return moment


def make_tools(context: dict) -> list:
    session_info = context.get("session_info")

    def folder_now() -> Path:
        cwd = (session_info() or {}).get("cwd") if session_info else None
        return shared.project_dir(sessions.project_key_for(cwd) if cwd else "") / temp.FOLDER

    offered = replace(TEMP, description=TEMP.description.format(folder=folder_now()))

    @offered
    async def temp_items(args):
        folder = folder_now()
        name = (args.get("name") or "").strip()
        if not name:
            items = await asyncio.to_thread(temp.track, folder)
            listed = "\n".join(
                f"{shared_links.visible_name(item)}: {temp.stamp(datetime.fromtimestamp(expiry, UTC))}"
                for item, expiry in sorted(items.items(), key=lambda pair: pair[1])
            )
            return reply(f"{folder}, now {temp.stamp(temp.now())}:\n{listed or '(empty)'}")
        if Path(name).name != name:
            return reply("Name an item directly inside the temp folder.", error=True)
        try:
            moment = _when(args)
            await asyncio.to_thread(temp.set_expiry, shared.find(folder, name) or folder / name, moment)
        except ValueError as exc:
            return reply(str(exc), error=True)
        return reply(f"{name} is deleted at {temp.stamp(moment)}.")

    return [temp_items]
