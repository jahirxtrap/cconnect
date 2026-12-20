import os

import pytest

from services import files


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "root"
    (folder / "inner").mkdir(parents=True)
    return folder


def test_relative_paths_stay_inside(root):
    assert files.resolve(root, "inner/notes.md") == (root / "inner" / "notes.md").resolve()
    assert files.resolve(root, "inner/../other.md") == (root / "other.md").resolve()
    assert files.resolve(root, "") == root.resolve()


@pytest.mark.parametrize("relpath", ["..", "../outside.md", "inner/../../outside.md", "../root-sibling/file.md"])
def test_climbing_out_is_refused(root, relpath):
    with pytest.raises(ValueError):
        files.resolve(root, relpath)


def test_an_absolute_path_is_refused(root, tmp_path):
    with pytest.raises(ValueError):
        files.resolve(root, str(tmp_path / "outside.md"))


def test_a_link_pointing_out_is_refused(root, tmp_path):
    (tmp_path / "secret").mkdir()
    try:
        os.symlink(tmp_path / "secret", root / "door", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the tests create links")
    with pytest.raises(ValueError):
        files.resolve(root, "door/key.txt")
