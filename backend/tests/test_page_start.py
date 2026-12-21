import random

from services.event_rows import page, page_start


def _text(name: str) -> dict:
    return {"type": "text", "text": name}


def _agent(ident: str, parent: str | None = None) -> dict:
    return {"type": "agent", "id": ident, **({"parent": parent} if parent else {})}


def _child(ident: str, parent: str) -> dict:
    return {"type": "tool_use", "id": ident, "parent": parent}


def test_rows_without_blocks_take_the_last_limit():
    rows = [_text(str(index)) for index in range(10)]
    assert page_start(rows, 10, 4) == 6
    assert page_start(rows, 3, 4) == 0


def test_children_count_toward_the_limit():
    rows = [_text("a"), _agent("A"), _child("1", "A"), _child("2", "A"), *[_text(str(index)) for index in range(20)]]
    assert page_start(rows, len(rows), 20) == 4


def test_a_split_block_comes_whole():
    rows = [_text("a"), _agent("A"), _child("1", "A"), _child("2", "A"), _child("3", "A"), _text("b"), _text("c")]
    assert page_start(rows, len(rows), 4) == 1


def test_a_block_larger_than_the_page_comes_whole():
    rows = [_text("a"), _agent("A"), *[_child(str(index), "A") for index in range(300)], _text("b")]
    assert page_start(rows, len(rows), 100) == 1


def test_children_after_other_rows_bring_their_head():
    rows = [_text("a"), _agent("P"), _child("1", "P"), _text("b"), _child("2", "P"), _text("c")]
    assert page_start(rows, len(rows), 3) == 1


def test_nested_blocks_bring_the_outermost_head():
    rows = [_text("a"), _agent("A"), _agent("B", "A"), _child("1", "B"), _child("2", "B"), _text("b")]
    assert page_start(rows, len(rows), 2) == 1


def test_rows_whose_head_is_missing_leave_the_start():
    rows = [_text("a"), _text("b"), _child("1", "gone"), _child("2", "gone"), _text("c")]
    assert page_start(rows, len(rows), 3) == 2


def _pages(rows: list[dict], limit: int) -> list[list[dict]]:
    pages, before = [], None
    while True:
        items, start = page(rows, before, limit)
        pages.append(items)
        if start == 0:
            return pages[::-1]
        before = start


def test_pages_cover_every_row_once_and_never_split_a_block():
    draw = random.Random(11)
    for _ in range(200):
        rows, heads = [], []
        for index in range(draw.randint(0, 120)):
            roll = draw.random()
            if roll < 0.15:
                ident = f"h{index}"
                rows.append(_agent(ident, draw.choice(heads) if heads and roll < 0.03 else None))
                heads.append(ident)
            elif roll < 0.6 and heads:
                rows.append(_child(f"c{index}", draw.choice(heads[-3:])))
            else:
                rows.append(_text(str(index)))
        limit = draw.randint(1, 30)
        pages = _pages(rows, limit)
        assert [row["index"] for items in pages for row in items] == list(range(len(rows)))
        for items in pages:
            known = {row.get("id") for row in items}
            assert all(row["parent"] in known for row in items if row.get("parent"))
