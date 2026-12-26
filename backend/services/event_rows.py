"""Chat events folded into the rows a conversation's history is read back from."""

STAMPS = ("seq", "channel", "replay", "parent")
VERBATIM = ("file_change", "shared", "compact", "notice", "api_error", "interrupted", "stop")
FILTERED = ("tool_use", "thinking", "file_change")
FAILURE_FIELDS = ("is_error", "blocked_by", "stopped")
HISTORY_PAGE = 100


def _bare(event: dict) -> dict:
    return {key: value for key, value in event.items() if key not in STAMPS}


def _append_text(rows: list[dict], kind: str, role: str, text: str) -> None:
    last = rows[-1] if rows else None
    if last is not None and last["type"] == kind and last.get("role", "") == role and "text" in last and not last.get("label"):
        last["text"] += text
    else:
        rows.append({"type": kind, "role": role, "text": text} if role else {"type": kind, "text": text})


def rows_of(events: list[dict]) -> list[dict]:
    rows: list[dict] = []
    tools: dict[str, dict] = {}
    asked: dict[str, dict] = {}
    for event in events:
        kind = event.get("type")
        if kind == "user_text":
            _append_text(rows, "text", "user", event.get("text") or "")
        elif kind == "assistant_text":
            _append_text(rows, "text", "assistant", event.get("text") or "")
        elif kind == "thinking" and event.get("label"):
            rows.append({"type": "thinking", "label": True})
        elif kind == "thinking":
            _append_text(rows, "thinking", "", event.get("text") or "")
        elif kind == "tool_use":
            row = {"type": "tool_use", "name": event.get("name"), "mcp": bool(event.get("mcp")), "text": event.get("input") or "", "id": event.get("id")}
            tools[str(event.get("id"))] = row
            rows.append(row)
        elif kind == "tool_result":
            row = tools.get(str(event.get("tool_use_id")))
            if row is not None:
                if event.get("content"):
                    row["result"] = event["content"]
                row.update({key: event[key] for key in FAILURE_FIELDS if event.get(key)})
        elif kind == "interaction_request" and event.get("kind") == "permission":
            row = {"type": "interaction", "kind": "permission", "tool_name": event.get("tool_name"), "input": event.get("input") or "", "resolved": None}
            asked[str(event.get("id"))] = row
            rows.append(row)
        elif kind == "interaction_resolved":
            row = asked.get(str(event.get("id")))
            if row is not None:
                row["resolved"] = event.get("option_id")
        elif kind in VERBATIM:
            row = _bare(event)
            if kind == "file_change":
                tools[str(event.get("id"))] = row
            rows.append(row)
    for row in rows:
        if row["type"] in ("text", "thinking") and "text" in row:
            row["text"] = row["text"].strip()
    return [
        row for row in rows
        if (row["type"] not in ("text", "thinking") or row.get("label") or row["text"])
        and (row["type"] != "interaction" or row["resolved"])
    ]


def page_start(messages: list[dict], end: int, limit: int) -> int:
    """Where a page of ``limit`` rows ending at ``end`` starts, never inside a block it would split."""
    start = max(0, end - limit)
    heads: dict[str, int] = {}
    for index, row in enumerate(messages[:start]):
        if row.get("id"):
            heads.setdefault(row["id"], index)
    checked = end
    while checked > start:
        checked, start = start, min((start, *(heads.get(row["parent"], start) for row in messages[start:checked] if row.get("parent"))))
    return start


def page(messages: list[dict], before_index: int | None, limit: int) -> tuple[list[dict], int]:
    end = len(messages) if before_index is None else max(0, min(before_index, len(messages)))
    start = page_start(messages, end, limit)
    return [dict(item, index=index) for index, item in enumerate(messages[start:end], start=start)], start


def notice_hidden(row: dict, vis: dict) -> bool:
    return row.get("type") == "notice" and vis.get("notices") == "off" and row.get("level") != "error" and not row.get("mod_row")


def visible_rows(rows: list[dict], vis: dict, parent: str | None = None) -> list[dict]:
    """The rows as a client with these visibility settings reads them."""
    out: list[dict] = []
    for row in rows:
        kind = row.get("type")
        mode = vis.get(kind, "full") if kind in FILTERED else "full"
        if mode == "off" or notice_hidden(row, vis):
            continue
        if mode == "label":
            row = {"type": "thinking", "label": True} if kind == "thinking" else {
                **{key: value for key, value in row.items() if key not in ("result", "diff_lines")},
                **({"label": True} if kind == "file_change" else {}),
            }
        out.append({**row, "parent": parent} if parent else row)
    return out
