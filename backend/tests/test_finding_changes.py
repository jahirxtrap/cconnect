import difflib
import json
import subprocess

import pytest

from services import finding_changes, sessions

LINES = [f"line {number}" for number in range(1, 61)]


def _patch(old: list[str], new: list[str]) -> list[dict]:
    hunks = []
    for group in difflib.SequenceMatcher(None, old, new).get_grouped_opcodes(3):
        lines = []
        for tag, old_from, old_to, new_from, new_to in group:
            lines += [f" {text}" for text in old[old_from:old_to]] if tag == "equal" else [
                *(f"-{text}" for text in old[old_from:old_to]), *(f"+{text}" for text in new[new_from:new_to]),
            ]
        first, last = group[0], group[-1]
        hunks.append({"oldStart": first[1] + 1, "oldLines": last[2] - first[1], "newStart": first[3] + 1, "newLines": last[4] - first[3], "lines": lines})
    return hunks


class Chat:
    def __init__(self, folder, transcript):
        self.folder, self.transcript = folder, transcript
        self.file = folder / "app.py"
        self.file.write_text("\n".join(LINES), encoding="utf-8")
        self.rows: list[dict] = []
        self.asks("Go")

    def asks(self, text: str) -> None:
        self.rows.append({"type": "user", "cwd": str(self.folder), "origin": {"kind": "human"}, "message": {"content": text}})

    def edits(self, old: str, new: str) -> None:
        before = self.file.read_text(encoding="utf-8")
        after = before.replace(old, new, 1)
        self.file.write_text(after, encoding="utf-8")
        self.rows.append({"type": "user", "toolUseResult": {
            "filePath": str(self.file), "originalFile": before, "structuredPatch": _patch(before.splitlines(), after.splitlines()),
        }})

    def reports(self, *lines) -> None:
        findings = [{"file": "app.py", "line": line, "summary": "Wrong"} for line in lines]
        self.rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "toolu_report", "name": "ReportFindings", "input": {"findings": findings}}]}})

    def change(self, index: int = 0, call: str = "toolu_report"):
        self.transcript.write_text("".join(json.dumps(row, separators=(",", ":")) + "\n" for row in self.rows), encoding="utf-8")
        return finding_changes.change_of("project", "chat", call, index)


@pytest.fixture
def chat(tmp_path, monkeypatch):
    transcript = tmp_path / "chat.jsonl"
    monkeypatch.setattr(sessions, "_session_file", lambda *_: transcript)
    folder = tmp_path / "work"
    folder.mkdir()
    return Chat(folder, transcript)


def test_each_finding_shows_its_own_change_and_no_other(chat):
    chat.edits("line 10\n", "ten\nten and a half\n")
    chat.edits("line 40\n", "forty\n")
    chat.reports(10, 41)
    first, second = chat.change(0), chat.change(1)
    assert (first["added"], first["removed"]) == ([10, 11], {"10": ["line 10"]})
    assert (second["added"], second["removed"]) == ([41], {"41": ["line 40"]})
    assert first["first"] == 1 and "forty" not in first["text"]
    assert second["text"].split("\n")[41 - second["first"]] == "forty"


def test_the_edits_of_one_turn_on_the_same_place_read_as_one(chat):
    chat.edits("line 20\n", "first try\n")
    chat.edits("first try\n", "second try\n")
    chat.reports(20)
    assert chat.change()["removed"] == {"20": ["line 20"]}
    assert "second try" in chat.change()["text"] and "first try" not in chat.change()["text"]


def test_what_later_turns_changed_elsewhere_is_left_out(chat):
    chat.edits("line 30\n", "thirty\n")
    chat.asks("Something else")
    chat.edits("line 5\n", "five\nsix\nseven\n")
    chat.edits("line 50\n", "fifty\n")
    chat.asks("And the review?")
    chat.reports(32)
    change = chat.change()
    assert (change["added"], change["removed"]) == ([30], {"30": ["line 30"]})
    assert "seven" not in change["text"]


def test_a_new_file_is_all_its_change(chat):
    chat.rows.append({"type": "user", "toolUseResult": {"type": "create", "filePath": str(chat.file), "content": "a\nb", "originalFile": None, "structuredPatch": []}})
    chat.reports(2)
    assert (chat.change()["text"], chat.change()["added"]) == ("a\nb", [1, 2])


def test_a_change_the_chat_did_not_make_comes_from_what_is_not_committed(chat):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=chat.folder, check=True, capture_output=True)

    git("init")
    git("add", "app.py")
    git("commit", "-m", "start")
    chat.reports(15, 45)
    assert chat.change() is None
    chat.file.write_text("\n".join(LINES).replace("line 15\n", "fifteen\n").replace("line 45\n", "x\n"), encoding="utf-8")
    assert (chat.change(1)["added"], chat.change(1)["removed"]) == ([45], {"45": ["line 45"]})


def test_nothing_is_told_of_a_call_or_a_file_that_is_not_there(chat):
    chat.edits("line 10\n", "ten\n")
    chat.reports(10)
    assert chat.change(call="toolu_other") is None
    assert chat.change(index=3) is None
    chat.file.unlink()
    assert chat.change() is None


def test_a_transcript_is_read_back_whole_whatever_the_size_of_its_blocks(tmp_path, monkeypatch):
    path = tmp_path / "long.jsonl"
    rows = [b"a" * size for size in (1, 40, 3, 0, 25)]
    path.write_bytes(b"\n".join(rows))
    monkeypatch.setattr(finding_changes, "_BLOCK", 7)
    assert list(finding_changes._lines_back(path)) == rows[::-1]
