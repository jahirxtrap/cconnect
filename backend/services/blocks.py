import json
import re
from urllib.parse import quote, unquote, urlencode

OPENER = "```cconnect"
SUGGESTIONS = "suggestions"
FILES = "files"
SUGGEST_SCHEME = "cconnect://suggest/"
SEND = "send"
DRAFT = "draft"
UNFINISHED = "…"
MAX_SUGGESTIONS = 3
HARD_BREAK = "  \n"
LINK_LABEL = str.maketrans("[]\n", "() ")
LINK_ADDRESS = str.maketrans({" ": "%20", "\n": None, "(": "%28", ")": "%29", "<": "%3C", ">": "%3E"})
INVISIBLE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u00ad\u034f\u061c\u180e\u200b\u200e\u200f\u2028-\u202e"
    "\u2060-\u206f\ufeff\ufff9-\ufffb\U000e0000-\U000e0fff]"
)
INSTALL = "install"
MCP_KIND = "mcp"
INSTALL_SCHEME = "cconnect://install/"
INSTALL_LABELS = ("name", "id", "source", "url")
FENCE_RE = re.compile(r"^([ \t]*)```cconnect[ \t]*\n(.*?)\n?[ \t]*```[ \t]*$", re.DOTALL | re.MULTILINE)
CLOSER_RE = re.compile(r"\n[ \t]*```[ \t]*(?=\n)")

MEDIA_CAPABILITY = "media.blocks"


def _markdown_link(label: object, url: object) -> str:
    shown = INVISIBLE.sub("", str(label)).translate(LINK_LABEL)
    return f"[{shown}]({INVISIBLE.sub('', str(url)).translate(LINK_ADDRESS)})"


def _link(item: dict, label_key: str = "title") -> str:
    url = str(item["url"])
    return _markdown_link(item.get(label_key) or unquote(url.partition("?")[0].partition("#")[0].rpartition("/")[2]), url)


def _install_link(item: dict) -> str:
    kind = str(item.get("kind") or "")
    fields = {key: value for key, value in item.items() if key != "kind"}
    if kind == MCP_KIND:
        query = [("name", str(fields.pop("name", "")))]
        query.append(("config", json.dumps(fields, separators=(",", ":"))))
    else:
        query = [(key, str(value)) for key, value in fields.items() if isinstance(value, str)]
    label = next((str(item[key]) for key in INSTALL_LABELS if item.get(key)), kind)
    return _markdown_link(label, f"{INSTALL_SCHEME}{quote(kind)}?{urlencode(query)}")


def _suggestion_link(item: object) -> str | None:
    entry = {"text": item} if isinstance(item, str) else item
    text = entry.get("text") if isinstance(entry, dict) else None
    text = INVISIBLE.sub("", text).strip() if isinstance(text, str) else ""
    if not text:
        return None
    mode = DRAFT if entry.get("mode") == DRAFT else SEND
    label = text.removesuffix(UNFINISHED) + UNFINISHED if mode == DRAFT else text
    return _markdown_link(label, f"{SUGGEST_SCHEME}{mode}?{urlencode({'text': text}, quote_via=quote)}")


def _degrade(payload: dict, terminal: bool) -> str | None:
    kind = payload.get("type")
    if kind == SUGGESTIONS:
        offered = [link for item in (payload.get("items") or []) if (link := _suggestion_link(item))] if terminal else []
        return f"\n{HARD_BREAK.join(offered[:MAX_SUGGESTIONS])}\n" if offered else ""
    if kind == INSTALL:
        offered = [item for item in (payload.get("items") or []) if isinstance(item, dict) and item.get("kind")]
        return "\n".join(f"- {_install_link(item)}" for item in offered) or None
    items = [it for it in (payload.get("items") or []) if isinstance(it, dict) and it.get("url")]
    if kind == "gallery" and not terminal:
        return "\n".join(f"!{_markdown_link(it.get('alt') or '', it['url'])}" for it in items) or None
    if kind == "gallery":
        return "\n".join(f"- {_link(it, label_key='alt')}" for it in items) or None
    if kind in ("playlist", FILES):
        return "\n".join(f"- {_link(it)}" for it in items) or None
    if kind in ("pdf", "html", "document"):
        return _link(payload) if payload.get("url") else None
    return None


def degrade_text(text: str, terminal: bool = False) -> str:
    """The text with each cconnect block as Markdown, images or a terminal's suggestions included."""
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
        plain = _degrade(payload, terminal)
        if plain is None:
            return match.group(0)
        return "\n".join(f"{indent}{line}" for line in plain.split("\n"))

    return FENCE_RE.sub(replace, text)


def _opening_tail(text: str) -> int:
    return next((size for size in range(min(len(OPENER) - 1, len(text)), 0, -1) if text.endswith(OPENER[:size])), 0)


class BlockStream:
    """Streamed text passed on as it comes, holding back an open cconnect block until it closes."""

    def __init__(self, terminal: bool = False):
        self.terminal = terminal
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
            ready.append(self.pending[:line] + degrade_text(self.pending[line:closer.end()], self.terminal))
            self.pending = self.pending[closer.end():]
        return "".join(ready)

    def flush(self) -> str:
        rest, self.pending = self.pending, ""
        return degrade_text(rest, self.terminal)


def degrade_items(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        text = item.get("text")
        if isinstance(text, str) and "```cconnect" in text:
            item = {**item, "text": degrade_text(text)}
        out.append(item)
    return out
