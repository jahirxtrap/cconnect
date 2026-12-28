import sys
import tomllib

import pytest

from core import packages, paths
from services import licenses


@pytest.fixture
def shelf(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(tmp_path)
    whole = tmp_path / "whole-1.2.dist-info"
    whole.mkdir()
    (whole / "METADATA").write_text("Metadata-Version: 2.1\nName: whole\nVersion: 1.2\n", encoding="utf-8")
    (tmp_path / "broken-1.0.dist-info").mkdir()


@pytest.mark.parametrize(("name", "version"), [("whole", "1.2"), ("broken", None), ("missing", None)])
def test_a_half_installed_package_counts_as_missing(shelf, name, version):
    assert packages.installed_version(name) == version
    assert (licenses._found(name) is None) == (version is None)


@pytest.mark.parametrize("script", ["install.sh", "install.ps1"])
def test_the_installers_ask_for_the_python_the_server_needs(script):
    project = tomllib.loads((paths.BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert f'"{project["requires-python"]}"' in (paths.BACKEND_DIR.parent / script).read_text(encoding="utf-8")


def test_an_install_belongs_to_uv_when_it_keeps_its_receipt(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(packages.shutil, "which", lambda name: name)
    assert packages.uv_tool() == ""
    (tmp_path / packages.UV_RECEIPT).touch()
    assert packages.uv_tool() == "uv"
