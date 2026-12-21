import random

from services.claude_runtime import SettledText

GALLERY = 'Here it is:\n\n```cconnect\n{ "type": "gallery", "items": [{ "url": "cconnect://shared/a.png", "alt": "A" }] }\n```\n\nDone.'
DRAWING = "Sketch:\n```cconnect\n<svg viewBox=\"0 0 10 10\"><rect width=\"4\" height=\"4\"/></svg>\n```\nAfter that:\n```py\nx = [1, 2]\n```\nend"
SAMPLES = [
    GALLERY,
    DRAWING,
    "See [the docs](https://example.com/a_(b)) and ![logo](cconnect://shared/logo.png)!",
    "Use `a[0]` and array[1] here, then [x] marks a box.\n- [ ] task\n",
    "1. Step\n   ```bash\n   echo hi\n   ```\n2. Next",
    "````md\n```js\nlet a = 1;\n```\n````\nafter",
    "```inline``` stays text\nand ``two`` too\n",
    "Wow!\n\n```\nplain\n```",
    "Trailing [open bracket that never closes\nnext line",
]


def _feed(text: str, sizes: list[int]) -> list[str]:
    settled, out, at = SettledText(), [], 0
    for size in sizes:
        out.append(settled.feed(text[at:at + size]))
        at += size
    return [*out, settled.rest()]


def _chunks(draw: random.Random, length: int) -> list[int]:
    sizes, total = [], 0
    while total < length:
        size = draw.randint(1, 6)
        sizes.append(size)
        total += size
    return sizes


def _whole(text: str) -> str:
    return SettledText().feed(text)


def test_every_character_arrives_once():
    draw = random.Random(3)
    for text in SAMPLES:
        for _ in range(50):
            assert "".join(_feed(text, _chunks(draw, len(text)))) == text


def test_what_is_sent_never_depends_on_the_chunks():
    draw = random.Random(5)
    for text in SAMPLES:
        for _ in range(200):
            settled, sent, fed = SettledText(), "", 0
            for size in _chunks(draw, len(text)):
                end = min(fed + size, len(text))
                sent += settled.feed(text[fed:end])
                fed = end
                assert sent == _whole(text[:fed])
            assert sent + settled.rest() == text


def test_an_open_block_waits_for_its_fence():
    head = GALLERY.index("```cconnect")
    assert _whole(GALLERY[:head + 2]) == GALLERY[:head]
    assert _whole(GALLERY[:head + 30]) == GALLERY[:head]
    close = GALLERY.index("\n```\n", head) + 1
    assert _whole(GALLERY[:close + 2]) == GALLERY[:head]
    assert _whole(GALLERY[:close + 4]) == GALLERY[:close + 4]


def test_a_drawing_streams_and_its_end_is_read_whole():
    opened = DRAWING.index("<rect")
    assert _whole(DRAWING[:opened]) == DRAWING[:opened]
    code = DRAWING.index("```py")
    assert _whole(DRAWING[:code + 8]) == DRAWING[:code]


def test_links_wait_only_while_they_can_still_be_links():
    assert _whole("See [the do") == "See "
    assert _whole("See [the docs]") == "See "
    assert _whole("See [the docs](https://exa") == "See "
    assert _whole("See [the docs](https://example.com) now") == "See [the docs](https://example.com) now"
    assert _whole("array[0] is") == "array[0] is"
    assert _whole("Look ![a") == "Look "
    assert _whole("Look !") == "Look "
    assert _whole("Wow! Great") == "Wow! Great"


def test_backticks_that_open_no_fence_hold_nothing():
    assert _whole("```inline``` stays text\nmore") == "```inline``` stays text\nmore"
    assert _whole("`code` first") == "`code` first"
    assert _whole("Text\n``") == "Text\n"


def test_fences_close_only_with_as_many_backticks():
    text = "````md\n```js\nlet a = 1;\n```\n"
    assert _whole(text) == ""
    assert _whole(text + "````\nafter") == text + "````\nafter"


def test_indented_fences_wait_too():
    text = "1. Step\n   ```bash\n   echo hi\n"
    assert _whole(text) == "1. Step\n"


def test_rest_starts_a_new_block():
    settled = SettledText()
    assert settled.feed("intro ```") == "intro ```"
    assert settled.rest() == ""
    assert settled.feed("```py\nx") == ""
    assert settled.rest() == "```py\nx"
