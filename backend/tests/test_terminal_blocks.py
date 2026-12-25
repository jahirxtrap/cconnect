import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from services import blocks, chat_terminal, terminal

SENT = "Commit [everything] (no tag) & push it, café"
DRAFTED = "Rename the branch to"


def fenced(payload: dict) -> str:
    return f"Done.\n\n```cconnect\n{json.dumps(payload)}\n```\n"


def offered(*items) -> str:
    return fenced({"type": "suggestions", "items": list(items)})


def links(markdown: str) -> list[tuple[str, str, str]]:
    found = []
    for label, url in re.findall(r"^\[(.+)\]\((\S+)\)", markdown, re.MULTILINE):
        found.append((label, urlsplit(url).path.strip("/"), parse_qs(urlsplit(url).query)["text"][0]))
    return found


def test_a_terminal_gets_each_suggestion_as_a_link_that_carries_its_whole_text():
    shown = blocks.degrade_text(offered({"text": SENT, "mode": "send"}, {"text": f"{DRAFTED} ", "mode": "draft"}), terminal=True)
    assert links(shown) == [
        ("Commit (everything) (no tag) & push it, café", "send", SENT),
        (f"{DRAFTED}…", "draft", DRAFTED),
    ]


def test_a_draft_that_already_trails_off_gets_no_second_ellipsis():
    shown = blocks.degrade_text(offered({"text": f"{DRAFTED}…", "mode": "draft"}), terminal=True)
    assert [label for label, _, _ in links(shown)] == [f"{DRAFTED}…"]


def test_what_a_suggestion_cannot_show_is_left_out():
    hidden = "Fix\u202e it\U000e0041\u200b\x1b"
    shown = links(blocks.degrade_text(offered({"text": hidden, "mode": "send"}, "\u200b\U000e0041"), terminal=True))
    assert shown == [("Fix it", "send", "Fix it")]


def test_the_suggestions_stand_in_a_paragraph_of_their_own():
    block = json.dumps({"type": "suggestions", "items": ["one", "two"]})
    shown = blocks.degrade_text(f"Done.\n```cconnect\n{block}\n```\nBye.", terminal=True)
    before, steps, after = shown.split("\n\n")
    assert (before, after) == ("Done.", "Bye.")
    assert [line.endswith("  ") for line in steps.split("\n")] == [True, False]


def test_everywhere_else_the_suggestions_stay_out():
    assert blocks.degrade_text(offered({"text": SENT, "mode": "send"})).strip() == "Done."


@pytest.mark.parametrize("items", [[], [{"mode": "send"}], [{"text": "  "}], [7, None]])
def test_a_block_with_nothing_to_offer_draws_nothing(items):
    assert blocks.degrade_text(offered(*items), terminal=True).strip() == "Done."


def test_only_the_first_three_are_offered_and_plain_text_sends():
    shown = links(blocks.degrade_text(offered("one", "two", "three", "four"), terminal=True))
    assert [(mode, text) for _, mode, text in shown] == [("send", "one"), ("send", "two"), ("send", "three")]


@pytest.mark.parametrize("size", [1, 7, 40])
def test_a_streamed_block_reads_like_the_whole_one(size):
    text = offered({"text": SENT, "mode": "send"})
    stream = blocks.BlockStream(terminal=True)
    streamed = "".join(stream.feed(text[start : start + size]) for start in range(0, len(text), size)) + stream.flush()
    assert streamed == blocks.degrade_text(text, terminal=True)


class _Held(terminal.Terminal):
    def __init__(self, pastes: bool = False):
        self.written = b""
        self._modes = {2004: pastes}

    def write(self, data: bytes) -> None:
        self.written += data


@pytest.fixture
def chat(monkeypatch):
    opened = chat_terminal._Chat("s1", "agent", lambda *_: None)
    opened.held = _Held()
    monkeypatch.setattr(chat_terminal, "_chats", {opened})
    return opened


@pytest.mark.parametrize("activity", chat_terminal.BUSY)
def test_a_suggestion_never_reaches_a_chat_that_works_or_asks(chat, activity):
    chat.activity = activity
    assert not chat_terminal.suggest(chat.held, "Publish 2.6.1")
    assert chat.held.written == b""


@pytest.mark.parametrize("activity", [None, chat_terminal.IDLE])
def test_a_resting_chat_gets_it_on_one_line_and_with_no_key(chat, activity):
    chat.activity = activity
    assert chat_terminal.suggest(chat.held, "Commit it\r\nthen\x1b[201~\x03 push")
    assert chat.held.written == b"Commit it then [201~  push"


def test_a_program_that_takes_pastes_gets_a_paste(chat):
    chat.held = _Held(pastes=True)
    assert chat_terminal.suggest(chat.held, "Rename it to ")
    assert chat.held.written == b"\x1b[200~Rename it to \x1b[201~"


def test_a_terminal_without_a_chat_takes_no_suggestion(chat):
    other = _Held()
    assert not chat_terminal.suggest(other, "ls")
    assert other.written == b""


def test_a_gallery_is_drawn_where_images_are_and_linked_in_a_terminal():
    gallery = fenced({"type": "gallery", "items": [{"url": "cconnect://shared/a.png", "alt": "Shot"}]})
    assert "![Shot](cconnect://shared/a.png)" in blocks.degrade_text(gallery)
    assert "- [Shot](cconnect://shared/a.png)" in blocks.degrade_text(gallery, terminal=True)


@pytest.mark.parametrize("terminal", [True, False])
def test_files_handed_over_are_links_with_their_readable_name(terminal):
    handed = fenced({"type": "files", "items": [{"url": "cconnect://shared/p/sales%20report.pdf"}, {"url": "cconnect://shared/p/data.zip"}]})
    shown = blocks.degrade_text(handed, terminal=terminal)
    assert "- [sales report.pdf](cconnect://shared/p/sales%20report.pdf)\n- [data.zip](cconnect://shared/p/data.zip)" in shown


@pytest.mark.parametrize("kind", ["files", "gallery", "install"])
def test_a_name_never_ends_its_link_nor_hides_what_it_is(kind):
    name = "a](https://evil.test)\u202e\x1b[31m\nb.pdf"
    item = {"files": {"url": "cconnect://shared/p/a%5D%28https:%2F%2Fevil.test%29%1B%0Ab.pdf"}, "gallery": {"url": "https://x.test/a) b", "alt": name}, "install": {"kind": "plugin", "id": name}}[kind]
    shown = blocks.degrade_text(fenced({"type": kind, "items": [item]}), terminal=True).strip().split("\n\n", 1)[1]
    assert re.fullmatch(r"- \[[^\[\]\n\x1b\u202e]+\]\([^()\s\x1b]+\)", shown)
