"""Handing a file to the user: puts it in the folder this backend serves and links it."""

import asyncio
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from core.config import SHARED_SCHEME
from mcps import OFFERED
from mcps.definition import Definition, reply
from mcps.temp import TOOL as TEMP_TOOL
from services import sessions, shared, shared_links, temp
from services.blocks import FILES, OPENER

TOOL = "share_files"
CARDS = "media.files"
SHARED_LINK = re.compile(rf"\[([^\]\n]+)\]\(({re.escape(SHARED_SCHEME)}[^)\s]*)\)")


def _terminal(args: dict, result: str, project_key: str) -> Optional[str]:
    found = SHARED_LINK.findall(result) or [(item["name"], item["url"]) for item in listing(args, project_key)]
    return ", ".join(f"[{name}]({url})" for name, url in found) or None


def _files(args: dict, _result: str, project_key: str) -> list[dict]:
    return listing(args, project_key)


_SHARING = (
    "Give the user a file to download. Write the file wherever you are working, pass its "
    "path and this copies it into the folder this backend serves, then answers with the block or "
    "the links that hand it over in this chat. Use it whenever the user asks you to share, send, "
    "export or pass them something. Always put what it answers in your reply, as it is, without the "
    "files the reply already shows: a terminal, a phone or another agent may not show this call, inside "
    "any other code block a link cannot be tapped, and a folder you write yourself only resolves on this "
    "machine. "
    "One call takes every file you are handing over, however many there are: splitting "
    "them across calls only litters the chat with repeated blocks. "
    "Set link for a big file or one that lives in the project: it is referenced where it "
    "is instead of copied, and the user sees it marked as a reference."
)
_TEMP_USE = (
    " Set temp for something only worth keeping a while, such as a mockup or a capture: it goes to the "
    "project's temp folder, which deletes it when its time comes."
)
_PROPERTIES = {
    "paths": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Files to hand over, by absolute path.",
    },
    "name": {
        "type": "string",
        "description": "Name it takes in the folder. Only with a single file.",
    },
    "link": {
        "type": "boolean",
        "description": "Reference the files where they are instead of copying them.",
    },
}
_TEMP_PROPERTY = {
    "temp": {
        "type": "boolean",
        "description": "Put them in the project's temp folder, deleted when their time comes.",
    },
}


def _schema(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": ["paths"]}


SHARE_FILES = Definition(
    TOOL,
    _SHARING + _TEMP_USE,
    _schema({**_PROPERTIES, **_TEMP_PROPERTY}),
    eager=True,
    terminal=_terminal,
    files=_files,
    files_only=True,
    standalone=True,
)


def _link(project_key: str, filename: str) -> str:
    segment = f"/{quote(project_key)}" if project_key else ""
    return f"{SHARED_SCHEME}{segment}/{quote(filename)}"


def written(relative: str, project_key: str) -> dict:
    """A file the server wrote in the project's shared folder, as one entry of the shared files block."""
    return {"name": Path(relative).name, "url": _link(project_key, relative)}


def _subfolder(args: dict) -> str:
    return f"{temp.FOLDER}/" if args.get("temp") is True else ""


def listing(args: dict, project_key: str) -> list[dict]:
    """The files a call hands over, read from its arguments alone."""
    wanted = [str(item) for item in (args.get("paths") or []) if str(item).strip()]
    rename = (args.get("name") or "").strip() if len(wanted) == 1 else ""
    entries = []
    for item in wanted:
        linked = args.get("link") is True and not shared.inside(Path(item))
        shown = rename or Path(item).name
        if linked:
            shown = shared_links.visible_name(shown)
        stored = shared_links.link_name(shown) if linked else shown
        entries.append({"name": shown, "url": _link(project_key, f"{_subfolder(args)}{stored}")})
    return entries


def _handover(delivered: list[dict], drawn: bool) -> str:
    if drawn:
        block = json.dumps({"type": FILES, "items": [{"url": item["url"]} for item in delivered]}, ensure_ascii=False)
        what = (
            "this block in your reply. A file you show there another way already opens and saves from it, "
            "so leave it out"
        )
        given = f"{OPENER}\n{block}\n```"
    else:
        what = "these links in your reply"
        given = "\n".join(f"[{item['name']}]({item['url']})" for item in delivered)
    return f"Shared. The user may not see this call, so put {what}:\n{given}"


def needs_key(name: str, args: dict) -> bool:
    return name == TOOL and args.get("link") is True


def make_tools(context: dict) -> list:
    session_info = context.get("session_info")
    emit = context.get("emit")
    drawn = CARDS in (context.get("capabilities") or ())
    offered = context.get(OFFERED)
    with_temp = offered is None or offered(TEMP_TOOL)
    definition = SHARE_FILES if with_temp else replace(SHARE_FILES, description=_SHARING, schema=_schema(_PROPERTIES))

    @definition
    async def share_files(args):
        wanted = [str(item) for item in (args.get("paths") or []) if str(item).strip()]
        if not wanted:
            return reply("Pass the path of at least one file.", error=True)
        rename = (args.get("name") or "").strip()
        if rename and len(wanted) > 1:
            return reply("A name can only be given when sharing a single file.", error=True)

        cwd = (session_info() or {}).get("cwd") if session_info else None
        project_key = sessions.project_key_for(cwd) if cwd else ""
        subfolder = _subfolder(args)
        folder = shared.project_dir(project_key) / subfolder
        linked = args.get("link") is True
        delivered = listing(args, project_key)
        placed = []
        for item, handed in zip(wanted, delivered):
            source = Path(item).expanduser()
            if not source.is_absolute() and cwd:
                source = Path(cwd, source)
            if not source.is_file():
                return reply(f"{source} is not a file that exists.", error=True)
            if linked and not shared.inside(source):
                shared.create_link(str(source), f"{project_key}/{subfolder}".strip("/"), handed["name"], replace=True)
                placed.append(folder / shared_links.link_name(handed["name"]))
                continue
            target = folder / handed["name"]
            if target.resolve() != source.resolve():
                shutil.copy2(source, target)
            placed.append(target)

        if emit is not None:
            await emit({"type": "shared", "files": delivered})
        lasting = ""
        if subfolder:
            for target in placed:
                await asyncio.to_thread(temp.enter, target)
            expiries = [await asyncio.to_thread(temp.expiry_of, target) for target in placed]
            soonest = min(filter(None, expiries), default=None)
            if soonest is not None:
                changed = f" unless the {TEMP_TOOL} tool changes it" if with_temp else ""
                lasting = f"\nIn the {temp.FOLDER} folder, deleted at {temp.stamp(soonest)}{changed}."
        return reply(f"{_handover(delivered, drawn)}{lasting}")

    return [share_files]
