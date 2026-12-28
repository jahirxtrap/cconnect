import asyncio
import hashlib
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.config import CLAUDE_PROJECTS_DIR
from services import sessions

PROMPT_HOOK = "UserPromptSubmit"
NOTICE = (
    "Your instructions for this chat were updated. Each section below replaces the one with its heading in your system"
    " prompt, or is new."
)
GONE = "This section no longer applies."
HOOK_LIMIT = 9_500
HOOK_TIMEOUT = 5
PATH = "instructions"
PARTS = (SHORT, LONG) = (0, 1)


def _stamp(section: str) -> str:
    return f"[{hashlib.sha256(section.encode()).hexdigest()[:12]}]"


def _latest(heading: str, told: list[str]) -> str:
    named = re.compile(rf"^{re.escape(heading)}$", re.MULTILINE)
    return next((said for said in reversed(told) if named.search(said)), "")


def changed(guides: dict[str, str], told: list[str]) -> dict[str, str]:
    sections = {}
    for heading, text in guides.items():
        known = _latest(heading, told)
        section = text or (f"{heading}\n\n{GONE}" if known else "")
        if told and section and section not in known and _stamp(section) not in known:
            sections[heading] = section
    return sections


def _split(sections: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    room, long = HOOK_LIMIT - len(NOTICE), set()
    for heading, section in sorted(sections.items(), key=lambda item: len(item[1])):
        room -= len(section) + 2
        if room < 0:
            long.add(heading)
    return (
        {heading: section for heading, section in sections.items() if heading not in long},
        {heading: section for heading, section in sections.items() if heading in long},
    )


def notices(transcript: str, guides: dict[str, str]) -> tuple[str, str]:
    short, long = _split(changed(guides, sessions.instructions_told(Path(transcript), NOTICE)))
    index = [f"{heading}\n{_stamp(section)}" for heading, section in long.items()]
    return (
        "\n\n".join([NOTICE, *short.values()]) if short else "",
        "\n\n".join([NOTICE, *index, *long.values()]) if long else "",
    )


def _is_transcript(path: Any) -> bool:
    place = Path(os.path.normpath(str(path or "")))
    return place.suffix == ".jsonl" and place.is_relative_to(CLAUDE_PROJECTS_DIR)


def answer(transcript: Any, guides: dict[str, str], part: int) -> dict:
    if not _is_transcript(transcript) or (part == LONG and sum(map(len, guides.values())) < HOOK_LIMIT - len(NOTICE)):
        return {}
    text = notices(str(transcript), guides)[part]
    return {"hookSpecificOutput": {"hookEventName": PROMPT_HOOK, "additionalContext": text}} if text else {}


def http_hooks(url: str) -> dict[str, list[dict]]:
    return {PROMPT_HOOK: [{"hooks": [{"type": "http", "url": f"{url}/{part}", "timeout": HOOK_TIMEOUT}]} for part in PARTS]}


def hooks(guides: Callable[[], dict[str, str]]) -> list[Callable]:
    def telling(part: int) -> Callable:
        async def tell(input_data: Any, tool_use_id: Any, context: Any) -> dict:
            return await asyncio.to_thread(lambda: answer(input_data.get("transcript_path"), guides(), part))

        return tell

    return [telling(part) for part in PARTS]
