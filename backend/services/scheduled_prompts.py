"""The prompts a CLI keeps scheduled for later, in the shape the apps show."""

import re
import time
from typing import Optional

_LOOP = re.compile(r"^/loop(\s+|$)")
_BUILT_IN = re.compile(r"^<<\S+>>$")

_last: dict[str, list[dict]] = {}


def _text(prompt: str) -> str:
    """What the person asked for, empty when the loop runs on the CLI's own instructions."""
    text = _LOOP.sub("", prompt.strip())
    return "" if _BUILT_IN.match(text) else text


def shown(crons: list[dict]) -> list[dict]:
    """The scheduled prompts of a Stop hook, the next one first."""
    found = [
        {
            "id": str(cron.get("id") or ""),
            "text": _text(str(cron.get("prompt") or "")),
            "at": int(cron["next_fire_at"]) if cron.get("next_fire_at") else None,
            "repeats": bool(cron.get("recurring") or cron.get("loop")),
            "paced": bool(cron.get("loop")),
        }
        for cron in crons
    ]
    return sorted(found, key=lambda item: (item["at"] is None, item["at"] or 0))


def remember(session_id: Optional[str], items: list[dict]) -> list[dict]:
    """Keep what a chat has scheduled for the next CLI that opens it."""
    if session_id and items:
        _last[session_id] = items
    elif session_id:
        _last.pop(session_id, None)
    return items


def past(items: list[dict], now: int) -> list[dict]:
    """What is left once the time of some has come and the CLI gave no new list."""
    due = [item for item in items if item["at"] is not None and item["at"] <= now]
    kept = [{**item, "at": None} for item in due if item["repeats"] and not item["paced"]]
    return [*(item for item in items if item not in due), *kept]


def resumed(session_id: Optional[str]) -> list[dict]:
    """The prompts a CLI that opens the chat again brings back: all but the loops that set their own pace."""
    known = _last.get(session_id or "", [])
    return [item for item in past(known, int(time.time() * 1000)) if not item["paced"]]
