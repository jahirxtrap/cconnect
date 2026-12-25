from services.browser import _after, _pick, _Tab, _with_opener


def _tabs(*ids: str) -> dict[str, _Tab]:
    return {tab: _Tab(tab, f"target-{tab}", "session") for tab in ids}


def test_a_link_opens_beside_its_page_and_a_blank_tab_opens_last():
    tabs = _tabs("a", "b", "c")
    linked, blank = _Tab("d", "d", "s"), _Tab("e", "e", "s")
    tabs = _with_opener(tabs, linked, "a", blank=False)
    assert list(tabs) == ["a", "d", "b", "c"]
    tabs = _with_opener(tabs, blank, "a", blank=True)
    assert list(tabs) == ["a", "d", "b", "c", "e"]
    assert list(_with_opener(tabs, _Tab("f", "f", "s"), "gone", blank=False))[-1] == "f"


def test_closing_a_tab_goes_back_to_its_opener_or_to_the_one_beside_it():
    tabs = _with_opener(_tabs("a", "b", "c"), _Tab("d", "d", "s"), "a", blank=True)
    assert _after(tabs, tabs["d"]) == "a"
    assert _after(tabs, tabs["b"]) == "c"
    tabs["d"].opener = ""
    assert _after(tabs, tabs["d"]) == "c"
    assert _after(_tabs("a"), _Tab("a", "a", "s")) == ""


def test_closing_a_tab_goes_back_a_single_step_to_the_one_watched_before():
    tabs = _tabs("a", "b", "c", "d")
    _pick(tabs, "a", "c")
    assert _after(tabs, tabs["c"]) == "a"
    assert _after(tabs, tabs["a"]) == "b"
    _pick(tabs, "c", "b")
    assert _after(tabs, tabs["b"]) == "c"
    assert _after(tabs, tabs["c"]) == "d"
    gone = tabs.pop("c")
    assert _after(tabs, tabs["b"]) == "d"
    assert gone.left == ""
