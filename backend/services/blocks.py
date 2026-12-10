import json
import re

OPENER = "```cconnect"
FENCE_RE = re.compile(r"^([ \t]*)```cconnect[ \t]*\n(.*?)\n?[ \t]*```[ \t]*$", re.DOTALL | re.MULTILINE)
CLOSER_RE = re.compile(r"\n[ \t]*```[ \t]*(?=\n)")

MEDIA_CAPABILITY = "media.blocks"


def _link(item: dict, url_key: str = "url", label_key: str = "title") -> str:
    url = item.get(url_key)
    label = item.get(label_key) or (url or "").split("?")[0].split("#")[0].rsplit("/", 1)[-1]
    return f"[{label}]({url})"


def _degrade(payload: dict, images: bool) -> str | None:
    kind = payload.get("type")
    items = [it for it in (payload.get("items") or []) if isinstance(it, dict) and it.get("url")]
    if kind == "gallery" and images:
        return "\n".join(f"![{it.get('alt') or ''}]({it['url']})" for it in items) or None
    if kind == "gallery":
        return "\n".join(f"- {_link(it, label_key='alt')}" for it in items) or None
    if kind == "playlist":
        return "\n".join(f"- {_link(it)}" for it in items) or None
    if kind in ("pdf", "html"):
        return _link(payload) if payload.get("url") else None
    return None


def degrade_text(text: str, images: bool = True) -> str:
    """The text with each cconnect block as plain Markdown links; images only where they are drawn."""
    if not text or OPENER not in text:
        return text

    def replace(match: re.Match) -> str:
        indent, body = match.group(1), match.group(2)
        try:
            payload = json.loads(body)
        except ValueError:
            return match.group(0)
        if not isinstance(payload, dict):
            return match.group(0)
        plain = _degrade(payload, images)
        if plain is None:
            return match.group(0)
        return "\n".join(f"{indent}{line}" for line in plain.splitlines())

    return FENCE_RE.sub(replace, text)


def _opening_tail(text: str) -> int:
    return next((size for size in range(min(len(OPENER) - 1, len(text)), 0, -1) if text.endswith(OPENER[:size])), 0)


class BlockStream:
    """Streamed text passed on as it comes, holding back an open cconnect block until it closes."""

    def __init__(self, images: bool = True):
        self.images = images
        self.pending = ""

    def feed(self, text: str) -> str:
        self.pending += text
        ready = []
        while True:
            start = self.pending.find(OPENER)
            if start < 0:
                cut = len(self.pending) - _opening_tail(self.pending)
                ready.append(self.pending[:cut])
                self.pending = self.pending[cut:]
                break
            line = self.pending.rfind("\n", 0, start) + 1
            closer = CLOSER_RE.search(self.pending, start + len(OPENER))
            if closer is None:
                ready.append(self.pending[:line])
                self.pending = self.pending[line:]
                break
            ready.append(self.pending[:line] + degrade_text(self.pending[line:closer.end()], self.images))
            self.pending = self.pending[closer.end():]
        return "".join(ready)

    def flush(self) -> str:
        rest, self.pending = self.pending, ""
        return degrade_text(rest, self.images)


def degrade_items(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        text = item.get("text")
        if isinstance(text, str) and "```cconnect" in text:
            item = {**item, "text": degrade_text(text)}
        out.append(item)
    return out
