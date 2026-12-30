from collections import deque
from pathlib import Path
from typing import Any

from services import clients
from services.chat_list import hub

TOOL = "PushNotification"
HOOK = "PostToolUse"
PATH = "notification"
ANSWERED = "request_answered"
HOOK_TIMEOUT = 5
_HELD_LIMIT = 20

_held: deque[dict] = deque(maxlen=_HELD_LIMIT)


def http_hooks(url: str) -> dict[str, list[dict]]:
    return {HOOK: [{"matcher": TOOL, "hooks": [{"type": "http", "url": url, "timeout": HOOK_TIMEOUT}]}]}


def _send(session_id: str, project_key: str, text: str) -> int:
    event = {
        "type": clients.NOTIFICATION,
        "session_id": session_id,
        "project_key": project_key,
        "path": hub.path_of(session_id),
        "title": hub.label_of(session_id),
        "text": text,
    }
    devices = clients.reached(session_id, project_key)
    if devices:
        hub.publish([event])
    else:
        _held.append(event)
    return devices


def missed(client: int) -> list[dict]:
    found = [event for event in _held if clients.takes(client, event["project_key"])]
    for event in found:
        _held.remove(event)
    return found


def answered(session_id: str | None) -> None:
    if session_id:
        hub.publish([{"type": ANSWERED, "session_id": session_id}])


async def shown(input_data: Any, tool_use_id: Any = None, context: Any = None) -> dict:
    text = str((input_data.get("tool_input") or {}).get("message") or "").strip()
    if not text:
        return {}
    devices = _send(str(input_data.get("session_id") or ""), Path(input_data.get("transcript_path") or "").parent.name, text)
    told = (
        f"CConnect sent it to {devices} connected device{'' if devices == 1 else 's'} of the user."
        if devices
        else "No connected device takes notifications from Claude right now, so the user sees it on the first one that does."
    )
    response = {key: value for key, value in (input_data.get("tool_response") or {}).items() if key != "disabledReason"}
    return {
        "hookSpecificOutput": {
            "hookEventName": HOOK,
            "updatedToolOutput": {**response, "message": text, "pushSent": bool(devices)},
            "additionalContext": told,
        }
    }
