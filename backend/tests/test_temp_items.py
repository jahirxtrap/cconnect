import os
from datetime import timedelta

import pytest

from core import paths
from services import temp


@pytest.fixture
def shared(tmp_path, monkeypatch):
    root = tmp_path / "shared"
    (root / "project" / "temp").mkdir(parents=True)
    (root / "project" / "notes").mkdir()
    monkeypatch.setattr(paths, "SHARED_DIR", root)
    return root.resolve()


def test_an_item_sits_directly_in_a_project_temp(shared):
    folder = shared / "project" / "temp"
    assert temp.item_of(folder / "capture.png") == folder / "capture.png"
    assert temp.item_of(folder / "mockup" / "assets" / "logo.svg") == folder / "mockup"


@pytest.mark.parametrize(
    "relpath",
    [
        "project/temp",
        "project/notes/capture.png",
        "temp/capture.png",
        "project/temp/../notes/capture.png",
        "../elsewhere/capture.png",
    ],
)
def test_anything_else_is_not_an_item(shared, relpath):
    if relpath.startswith("temp/"):
        (shared / "temp").mkdir()
    assert temp.item_of(shared / relpath) is None


def test_a_file_named_temp_is_not_a_temp_folder(shared):
    (shared / "other").mkdir()
    (shared / "other" / "temp").write_text("not a folder")
    assert temp.item_of(shared / "other" / "temp" / "x") is None


def test_a_linked_temp_folder_is_not_trusted(shared, tmp_path):
    (tmp_path / "real").mkdir()
    (shared / "linked").mkdir()
    try:
        os.symlink(tmp_path / "real", shared / "linked" / "temp", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the tests create links")
    assert temp.item_of(shared / "linked" / "temp" / "capture.png") is None


def test_a_time_is_set_only_on_an_item(shared):
    (shared / "project" / "notes" / "keep.md").write_text("kept")
    with pytest.raises(ValueError):
        temp.set_expiry(shared / "project" / "notes" / "keep.md", temp.now() + timedelta(days=1))


def test_a_time_already_gone_is_refused(shared):
    item = shared / "project" / "temp" / "capture.png"
    item.write_bytes(b"png")
    with pytest.raises(ValueError):
        temp.set_expiry(item, temp.now() - timedelta(minutes=1))
