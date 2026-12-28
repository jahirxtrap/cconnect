import json
import re
from datetime import datetime

ORIGIN = "origin"

_TAG = "cross-session-message"
_CLOSING = f"\n</{_TAG}>"
_HAS_IT = " has the message."
_ANSWERED = " answered:\n"
_SAFE_NAME = str.maketrans({'"': "'", "<": "(", ">": ")", "\n": " ", "@": None})

FRAME = re.compile(rf"<{_TAG}\b([^>]*)>(.*?)</{_TAG}>", re.DOTALL)
ATTRIBUTE = re.compile(r'(?<![\w-])([\w-]+)="([^"]*)"')


def framed(text: str, name: str, address: str | None = None, message_id: str | None = None) -> str:
    given = {"from": address or None, "msg-id": message_id, "from-name": name}
    attributes = "".join(f' {key}="{value.translate(_SAFE_NAME)}"' for key, value in given.items() if value is not None)
    body = text.replace(f"</{_TAG}", f"< /{_TAG}")
    return f"<{_TAG}{attributes}>\n{body}{_CLOSING}"


def received(name: str | None, text: str | None, message_id: str | None, address: str | None) -> dict:
    return {"type": "session_message", "name": name or "", "text": (text or "").strip(), ORIGIN: {"id": message_id, "address": address}}


def event(frame: re.Match) -> dict:
    attributes = dict(ATTRIBUTE.findall(frame.group(1)))
    return received(attributes.get("from-name"), frame.group(2), attributes.get("msg-id"), attributes.get("from"))


def delivered(chat: str) -> str:
    return f"{chat}{_HAS_IT}"


def answered(chat: str, answer: str) -> str:
    return f"{chat}{_ANSWERED}{answer}"


def _accepted(told: str) -> bool:
    try:
        report, _ = json.JSONDecoder().raw_decode(told.lstrip())
    except ValueError:
        return False
    return isinstance(report, dict) and report.get("success") is True


def brought_back(told: str) -> str:
    _, found, answer = told.partition(_ANSWERED)
    if found:
        return answer.strip()
    return "" if _HAS_IT in told or _accepted(told) else told


def read(text: str) -> dict | None:
    frame = FRAME.match(text.strip())
    return event(frame) if frame else None


def shown(text: str) -> str:
    message = read(text)
    return message["text"] if message else text


def typed(text: str) -> str:
    return "" if read(text) else text


def extended(text: str, lines: str) -> str:
    body = text.removesuffix(_CLOSING)
    return f"{body}\n{lines}{_CLOSING}" if body != text else f"{text}\n{lines}".strip()


def _used(at: float) -> str:
    return datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M")


def choice_line(item: dict) -> str:
    facts = [
        item.get("folder"),
        "running" if item.get("running") else "",
        f"last used {_used(item['used_at'])}" if item.get("used_at") else "",
        f'started with "{item["first"]}"' if item.get("first") else "",
        f'last asked "{item["last"]}"' if item.get("last") else "",
        f"id {item['id']}" if item.get("id") else "",
    ]
    return f"- {item.get('name') or 'Untitled'}: {', '.join(fact for fact in facts if fact)}".rstrip(": ")
