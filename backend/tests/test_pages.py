from services import pages


def test_a_page_of_no_folder_has_only_itself():
    resolve = pages.resolver_for(False, None, False)
    page_id = pages.open_page("phone.html", "<!doctype html><p>hello", "", resolve)
    found = pages.page(page_id)
    assert (found.entry, found.html) == ("phone.html", "<!doctype html><p>hello")
    assert pages.file_of(found, "other.html") is None
    assert pages.file_of(found, "../config/.env") is None
    pages.close_page(page_id)
    assert pages.page(page_id) is None


def test_a_page_of_an_unknown_project_is_refused():
    assert pages.resolver_for(False, "no-such-project", False) is None


def test_the_script_goes_before_the_page_runs():
    framed = pages.framed(b"<!doctype html><html><head><title>x</title></head></html>")
    assert framed.index(pages.FRAME_SCRIPT) == len(b"<!doctype html><html><head>")
