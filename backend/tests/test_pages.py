from services import pages


def test_a_page_of_no_folder_is_never_served_on_this_origin():
    assert pages.resolver_for(False, None, False) is None
    assert pages.resolver_for(False, "no-such-project", False) is None


def test_the_script_goes_before_the_page_runs():
    framed = pages.framed(b"<!doctype html><html><head><title>x</title></head></html>")
    assert framed.index(pages.FRAME_SCRIPT) == len(b"<!doctype html><html><head>")
