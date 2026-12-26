import json
import os
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterator, Optional

from services import project_files, sessions, tool_views

_BLOCK = 4 * 1024 * 1024
_REACH = 512 * 1024 * 1024
_JOINED_LINES = 3
_SHOWN_AROUND = 10
_PATCH = b'"structuredPatch"'
_HUMAN = b'"kind":"human"'


@dataclass
class _Turn:
    line: Optional[int]
    edits: list[dict] = field(default_factory=list)


def _lines_back(path: Path) -> Iterator[bytes]:
    with path.open("rb") as handle:
        at = handle.seek(0, os.SEEK_END)
        floor, held = max(0, at - _REACH), b""
        while at > floor:
            size = min(_BLOCK, at - floor)
            at -= size
            handle.seek(at)
            held, *lines = (handle.read(size) + held).split(b"\n")
            yield from reversed(lines)
        yield held


def _parsed(raw: bytes) -> dict:
    try:
        entry = json.loads(raw)
    except ValueError:
        return {}
    return entry if isinstance(entry, dict) else {}


def _reported(entry: dict, call: str) -> Optional[dict]:
    content = (entry.get("message") or {}).get("content") if entry.get("type") == "assistant" else None
    return next((block.get("input") for block in content or [] if isinstance(block, dict) and block.get("id") == call), None)


def _same_path(one: str, other: str) -> bool:
    return os.path.normcase(os.path.normpath(one)) == os.path.normcase(os.path.normpath(other))


def _edit_of(entry: dict, file: str) -> Optional[dict]:
    result = entry.get("toolUseResult")
    if not isinstance(result, dict) or not isinstance(result.get("filePath"), str) or not _same_path(result["filePath"], file):
        return None
    return result if isinstance(result.get("structuredPatch"), list) else None


def _touches(edit: dict, line: Optional[int]) -> bool:
    return line is None or edit.get("type") == "create" or any(
        hunk["newStart"] <= line < hunk["newStart"] + hunk["newLines"] for hunk in edit["structuredPatch"]
    )


def _before_it(edit: dict, line: Optional[int]) -> Optional[int]:
    if line is None:
        return None
    return line - sum(hunk["newLines"] - hunk["oldLines"] for hunk in edit["structuredPatch"] if hunk["newStart"] + hunk["newLines"] <= line)


def _turn_that_changed(lines: Iterator[bytes], file: str, line: Optional[int]) -> list[dict]:
    named = json.dumps(Path(file).name, ensure_ascii=False)[1:-1].encode()
    turn, found = _Turn(line), False
    for raw in lines:
        if _HUMAN in raw and (_parsed(raw).get("origin") or {}).get("kind") == "human":
            if found:
                break
            turn = _Turn(line)
        elif _PATCH in raw and named in raw and (edit := _edit_of(_parsed(raw), file)):
            turn.edits.append(edit)
            found = found or _touches(edit, line)
            line = _before_it(edit, line)
    return [{**edit, "line": turn.line} for edit in turn.edits] if found else []


def _patched(edit: dict) -> Optional[list[str]]:
    if isinstance(edit.get("content"), str):
        return edit["content"].splitlines()
    if not isinstance(edit.get("originalFile"), str):
        return None
    lines = edit["originalFile"].splitlines()
    for hunk in reversed(edit["structuredPatch"]):
        at = max(hunk["oldStart"] - 1, 0)
        lines[at : at + hunk["oldLines"]] = [text[1:] for text in hunk["lines"] if text[:1] in ("+", " ")]
    return lines


def _change(before: list[str], after: list[str], line: Optional[int]) -> Optional[dict]:
    groups = SequenceMatcher(None, before, after).get_grouped_opcodes(_JOINED_LINES)
    group = next((ops for ops in groups if line is None or ops[0][3] < line <= max(ops[-1][4], ops[0][3] + 1)), None)
    if group is None:
        return None
    first = max(group[0][3] - _SHOWN_AROUND, 0)
    changed = [spans for tag, *spans in group if tag != "equal"]
    return {
        "first": first + 1,
        "text": "\n".join(after[first : group[-1][4] + _SHOWN_AROUND]),
        "added": [number + 1 for _, _, start, end in changed for number in range(start, end)],
        "removed": {str(at + 1): before[start:end] for start, end, at, _ in changed if start < end},
    }


def _made_in_the_chat(edits: list[dict]) -> Optional[dict]:
    if not edits:
        return None
    first, last = edits[-1], edits[0]
    before = "" if first.get("type") == "create" else first.get("originalFile")
    after = _patched(last)
    return _change(before.splitlines(), after, last["line"]) if isinstance(before, str) and after is not None else None


def change_of(project_key: str, session_id: str, call: str, index: int) -> Optional[dict]:
    transcript = sessions._session_file(project_key, session_id)
    cwd = sessions._read_cwd(transcript) if transcript.is_file() else None
    if cwd is None:
        return None
    root = Path(cwd)
    lines, asked = _lines_back(transcript), call.encode()
    raw = next((found for found in (_reported(_parsed(line), call) for line in lines if asked in line) if found is not None), None)
    findings = tool_views.of_call(tool_views.FINDINGS, raw, cwd)["findings"]
    finding = findings[index] if 0 <= index < len(findings) else None
    file = Path(finding["file"]) if finding and finding["file"] else None
    if file is None or not file.is_relative_to(root) or project_files.resolve_file(root, file.relative_to(root).as_posix()) is None:
        return None
    made = _made_in_the_chat(_turn_that_changed(lines, str(file), finding["line"]))
    if made is not None:
        return made
    committed = project_files.at_head(file)
    return None if committed is None else _change(committed.splitlines(), file.read_text(encoding="utf-8", errors="replace").splitlines(), finding["line"])
