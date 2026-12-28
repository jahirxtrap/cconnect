import shutil
import sys
import tempfile
from pathlib import Path

from core import packages

_TIMEOUT = 1800
_FOLDER = ".switch-"


class SwitchError(Exception):
    pass


def _environment() -> Path:
    return Path(sys.prefix)


def _python_in(environment: Path) -> str:
    return str(environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python"))


def drop_leftovers() -> None:
    for folder in _environment().glob(f"{_FOLDER}*"):
        shutil.rmtree(folder, ignore_errors=True)


def _checked(command: list[str]) -> str:
    result = packages.run(command, _TIMEOUT)
    if result.returncode != 0:
        raise SwitchError((result.stdout + result.stderr).strip())
    return result.stdout


def _contents(environment: Path) -> list[Path]:
    return [item for item in environment.iterdir() if item.name != packages.UV_RECEIPT and not item.name.startswith(_FOLDER)]


def _move(items: list[Path], target: Path) -> None:
    target.mkdir(exist_ok=True)
    for item in items:
        there = target / item.name
        if not there.is_dir():
            try:
                item.rename(there)
                continue
            except PermissionError:
                if not item.is_dir():
                    raise
        _move(list(item.iterdir()), there)


def _clear(environment: Path) -> None:
    for item in _contents(environment):
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink()


def _uv_with(python: str, environment: Path) -> list[str]:
    own = [packages.uv_tool()]
    if packages.run([*own, "venv", "--python", python, str(environment)], _TIMEOUT).returncode == 0:
        return own
    newest = [*own, "tool", "run", "uv@latest"]
    _checked([*newest, "venv", "--python", python, str(environment)])
    return newest


def _swap(uv: list[str], ready: Path, previous: Path) -> None:
    environment = _environment()
    installed = _checked([*uv, "pip", "freeze", "--python", _python_in(ready)]).splitlines()
    try:
        _move(_contents(environment), previous)
    except OSError:
        _move(list(previous.iterdir()), environment)
        raise
    try:
        _checked([*uv, "venv", "--allow-existing", "--python", _python_in(ready), str(environment)])
        _checked([*uv, "pip", "install", "--offline", "--no-deps", "--python", _python_in(environment), *installed])
    except SwitchError:
        _clear(environment)
        _move(list(previous.iterdir()), environment)
        raise


def switch(python: str, requirement: str, extras: list[str]) -> list[str]:
    drop_leftovers()
    folder = Path(tempfile.mkdtemp(prefix=_FOLDER, dir=_environment()))
    ready = folder / "new"
    try:
        uv = _uv_with(python, ready)
        install = [*uv, "pip", "install", "--python", _python_in(ready), requirement]
        _checked(install)
        left_out = [extra for extra in extras if packages.run([*install, extra], _TIMEOUT).returncode != 0]
        _swap(uv, ready, folder / "old")
    except OSError as exc:
        raise SwitchError(str(exc)) from exc
    finally:
        shutil.rmtree(ready, ignore_errors=True)
    drop_leftovers()
    return left_out
