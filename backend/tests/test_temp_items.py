import asyncio
import os
import time
from datetime import timedelta

import pytest

from core import db, paths
from core.models import TempItem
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


def test_a_folder_inside_an_item_goes_with_it(shared, monkeypatch):
    db.init_db()
    item = shared / "project" / "temp" / "mockup"
    (item / "assets").mkdir(parents=True)
    told = []
    monkeypatch.setattr(temp, "_followers", [lambda: told.append(True)])
    first = temp.holder_of(item / "assets")
    assert first["path"] == "project/temp/mockup" and first["expires_at"] > temp.now().timestamp()
    due = temp.now().replace(microsecond=0) + timedelta(days=3)
    temp.set_expiry(item, due)
    held = {"path": "project/temp/mockup", "expires_at": due.timestamp()}
    assert temp.holder_of(item) == temp.holder_of(item / "assets") == held
    assert temp.holder_of(item.parent) is None
    assert told == [True]
    temp.forget(item)


@pytest.fixture
def overdue(shared):
    db.init_db()
    folder = shared / "project" / "temp"
    for name in ("first", "second", "third"):
        (folder / name).write_text("old")
    temp.track(folder)
    with db.Session() as session:
        session.query(TempItem).update({"expires_at": temp.now() - timedelta(minutes=1), "chosen": True})
        session.commit()
    yield folder
    with db.Session() as session:
        session.query(TempItem).delete()
        session.commit()


async def test_sweeps_wait_for_each_other(overdue, monkeypatch):
    sweep, running, most = temp.expire, [], []

    def slow():
        running.append(True)
        most.append(len(running))
        time.sleep(0.05)
        sweep()
        running.pop()

    monkeypatch.setattr(temp, "expire", slow)
    keeper = temp._Keeper()
    monkeypatch.setattr(temp, "keeper", keeper)
    await keeper.start()
    await asyncio.sleep(0.2)
    keeper.stop()
    assert max(most) == 1
    assert not list(overdue.iterdir())


def test_an_item_that_leaves_during_a_sweep_does_not_stop_it(overdue, monkeypatch):
    delete = temp._delete

    def taken(path):
        if path.name != "second":
            return delete(path)
        temp.forget(path)
        raise PermissionError

    monkeypatch.setattr(temp, "_delete", taken)
    temp.expire()
    assert [path.name for path in overdue.iterdir()] == ["second"]
    assert temp.expiry_of(overdue / "first") is temp.expiry_of(overdue / "second") is None


def test_an_item_that_cannot_go_is_tried_later(overdue, monkeypatch):
    def refused(path):
        raise PermissionError

    monkeypatch.setattr(temp, "_delete", refused)
    temp.expire()
    assert all(temp.expiry_of(path) > temp.now() for path in overdue.iterdir())


def test_a_time_already_gone_is_refused(shared):
    item = shared / "project" / "temp" / "capture.png"
    item.write_bytes(b"png")
    with pytest.raises(ValueError):
        temp.set_expiry(item, temp.now() - timedelta(minutes=1))
