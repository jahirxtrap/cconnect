import sys
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from core import packages, python_switch
from services import repo

OLD, NEW = "old", "new"


class Uv:
    def __init__(self, failing=lambda command: False):
        self.commands = []
        self._failing = failing

    def __call__(self, command, timeout, cwd=None, env=None):
        words = command[4:] if command[1:4] == ["tool", "run", "uv@latest"] else command[1:]
        self.commands.append(command)
        if self._failing(command):
            return CompletedProcess(command, 1, "", "no luck")
        if words[0] == "venv":
            _fill(Path(words[-1]), NEW)
        return CompletedProcess(command, 0, "cconnect==9.0\nextra==1.0\n" if "freeze" in words else "", "")


def _fill(environment: Path, mark: str) -> None:
    for name in ("Lib/site-packages/module.py", "Scripts/python.exe", "pyvenv.cfg"):
        file = environment / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(mark, encoding="utf-8")


def _marks(environment: Path) -> dict[str, str]:
    return {file.relative_to(environment).as_posix(): file.read_text(encoding="utf-8") for file in environment.rglob("*") if file.is_file()}


@pytest.fixture
def environment(monkeypatch, tmp_path):
    folder = tmp_path / "cconnect"
    _fill(folder, OLD)
    (folder / packages.UV_RECEIPT).write_text(OLD, encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(folder))
    monkeypatch.setattr(packages, "uv_tool", lambda: "uv")
    return folder


def _use(monkeypatch, uv: Uv) -> Uv:
    monkeypatch.setattr(packages, "run", uv)
    return uv


def test_a_switch_replaces_the_environment_and_keeps_its_receipt(environment, monkeypatch):
    _use(monkeypatch, Uv())
    assert python_switch.switch(">=9", "cconnect==9.0", ["extra"]) == []
    marks = _marks(environment)
    assert marks.pop(packages.UV_RECEIPT) == OLD
    assert set(marks.values()) == {NEW}


def test_a_driver_without_a_build_is_left_out(environment, monkeypatch):
    _use(monkeypatch, Uv(lambda command: command[-1] == "stuck"))
    assert python_switch.switch(">=9", "cconnect==9.0", ["extra", "stuck"]) == ["stuck"]


def test_an_older_uv_borrows_the_latest_one(environment, monkeypatch):
    uv = _use(monkeypatch, Uv(lambda command: command[1] == "venv"))
    python_switch.switch(">=9", "cconnect==9.0", [])
    assert all(command[:4] == ["uv", "tool", "run", "uv@latest"] for command in uv.commands[1:])


@pytest.mark.parametrize("failing", [
    lambda command: "venv" in command,
    lambda command: command[-1] == "cconnect==9.0",
    lambda command: "--allow-existing" in command,
    lambda command: "--offline" in command,
])
def test_a_failed_switch_leaves_everything_as_it_was(environment, monkeypatch, failing):
    before = _marks(environment)
    _use(monkeypatch, Uv(failing))
    with pytest.raises(python_switch.SwitchError):
        python_switch.switch(">=9", "cconnect==9.0", [])
    assert _marks(environment) == before


def test_a_file_nobody_can_move_undoes_the_switch(environment, monkeypatch):
    before = _marks(environment)
    rename = Path.rename

    def held(self, target):
        if self.name == "pyvenv.cfg" and Path(target).parent.name == "old":
            raise PermissionError(self)
        return rename(self, target)

    _use(monkeypatch, Uv())
    monkeypatch.setattr(Path, "rename", held)
    with pytest.raises(python_switch.SwitchError):
        python_switch.switch(">=9", "cconnect==9.0", [])
    assert _marks(environment) == before


def test_a_folder_in_use_is_emptied_instead_of_moved(environment, monkeypatch):
    rename = Path.rename

    def held(self, target):
        if self.name in ("Lib", "site-packages"):
            raise PermissionError(self)
        return rename(self, target)

    _use(monkeypatch, Uv())
    monkeypatch.setattr(Path, "rename", held)
    python_switch.switch(">=9", "cconnect==9.0", [])
    assert _marks(environment)["Lib/site-packages/module.py"] == NEW


@pytest.mark.parametrize(("latest", "needed"), [
    (repo.Release("99.0", ">=99"), True),
    (repo.Release("99.0", ">=3.11"), False),
    (repo.Release("99.0", ""), False),
    (repo.Release("0.1", ">=99"), False),
])
def test_only_a_newer_release_asks_for_its_python(monkeypatch, latest, needed):
    monkeypatch.setattr(repo, "_latest_release", lambda: latest)
    assert repo.needs_other_python() == (latest if needed else None)


def test_an_install_without_uv_says_which_python_it_needs(monkeypatch):
    monkeypatch.setattr(repo, "_latest_release", lambda: repo.Release("99.0", ">=99"))
    monkeypatch.setattr(packages, "uv_tool", lambda: "")
    for answer in (repo.upgrade_in_place(), repo._upgrade_by_supervisor()):
        assert not answer["ok"] and not answer["changed"] and "needs Python >=99" in answer["message"]
