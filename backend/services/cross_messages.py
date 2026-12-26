import re
from datetime import datetime
from typing import Optional

_TAG = "cross-session-message"
_CLOSING = f"\n</{_TAG}>"
_SAFE_NAME = str.maketrans({'"': "'", "<": "(", ">": ")", "\n": " ", "@": None})

FRAME = re.compile(rf"<{_TAG}\b([^>]*)>(.*?)</{_TAG}>", re.DOTALL)
ATTRIBUTE = re.compile(r'(?<![\w-])([\w-]+)="([^"]*)"')


def framed(text: str, name: str, address: Optional[str] = None) -> str:
    reply_to = f' from="{address.translate(_SAFE_NAME)}"' if address else ""
    body = text.replace(f"</{_TAG}", f"< /{_TAG}")
    return f'<{_TAG}{reply_to} from-name="{name.translate(_SAFE_NAME)}">\n{body}{_CLOSING}'


def event(frame: re.Match) -> dict:
    attributes = dict(ATTRIBUTE.findall(frame.group(1)))
    return {"type": "session_message", "name": attributes.get("from-name") or "", "text": frame.group(2).strip()}


def read(text: str) -> Optional[dict]:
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
