"""The commands that install into this environment."""

import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Sequence
from importlib import metadata
from importlib.util import find_spec
from pathlib import Path

import psutil

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
UV_RECEIPT = "uv-receipt.toml"
TEMPORARY = ".switch-"

_UNFINISHED = ".unfinished"
_TIMEOUT = 1800
_WITHOUT_COMPILER = {"SKIP_CYTHON": "1"}


def uv_tool() -> str:
    return (Path(sys.prefix, UV_RECEIPT).is_file() and shutil.which("uv")) or ""


def _uv() -> str:
    return uv_tool() or ("" if find_spec("pip") else shutil.which("uv") or "")


def installed_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError, metadata.MetadataNotFound:
        return None


def install_command(*requirements: str) -> list[str]:
    uv = _uv()
    if uv:
        return [uv, "pip", "install", "--python", sys.executable, "-U", *requirements]
    return [sys.executable, "-m", "pip", "install", "-U", *requirements]


def uninstall_command(*distributions: str) -> list[str]:
    uv = _uv()
    if uv:
        return [uv, "pip", "uninstall", "--python", sys.executable, *distributions]
    return [sys.executable, "-m", "pip", "uninstall", "-y", *distributions]


def upgrade_command(distribution: str) -> list[str]:
    """Upgrades along the install's own record, so uv never rebuilds an environment that is running."""
    uv = uv_tool()
    return [uv, "tool", "upgrade", distribution] if uv else install_command(distribution)


def _mend_command(requirement: str, broken: Sequence[str]) -> list[str]:
    uv = _uv()
    if uv:
        reinstalled = [part for name in broken for part in ("--reinstall-package", name)]
        return [uv, "pip", "install", "--python", sys.executable, *reinstalled, requirement]
    return [sys.executable, "-m", "pip", "install", *(["--force-reinstall"] if broken else []), requirement]


def _site() -> Path:
    return Path(sysconfig.get_paths()["purelib"]).resolve()


def broken_distributions() -> list[Path]:
    return sorted(path for path in _site().glob("*.dist-info") if not (path / "METADATA").is_file())


def _unfinished() -> Path:
    return Path(sys.prefix, _UNFINISHED)


def cut_short() -> bool:
    return _unfinished().exists() or bool(broken_distributions())


def run(
    command: list[str], timeout: int = _TIMEOUT, cwd: Path | None = None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=(os.environ if env is None else env) | _WITHOUT_COMPILER,
        creationflags=NO_WINDOW,
    )


def change(command: list[str]) -> tuple[bool, str]:
    try:
        _unfinished().touch()
        result = run(command)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    if result.returncode == 0:
        _unfinished().unlink(missing_ok=True)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def temporary_folder() -> Path:
    return Path(tempfile.mkdtemp(prefix=TEMPORARY, dir=sys.prefix))


def drop_leftovers() -> None:
    for folder in Path(sys.prefix).glob(f"{TEMPORARY}*"):
        shutil.rmtree(folder, ignore_errors=True)


def _programs_in_use() -> list[Path]:
    site = _site()
    running = {Path(process.info["exe"]).resolve() for process in psutil.process_iter(["exe"]) if process.info["exe"]}
    return sorted(program for program in running if program.is_relative_to(site))


def _set_aside(programs: list[Path]) -> dict[Path, Path]:
    folder = temporary_folder()
    moved = {}
    for index, program in enumerate(programs):
        place = folder / str(index)
        place.mkdir()
        moved[program] = program.rename(place / program.name)
    return moved


def change_around_programs(command: list[str]) -> tuple[bool, str]:
    programs = _programs_in_use()
    moved = _set_aside(programs) if programs else {}
    done, output = change(command)
    if not done:
        for program, aside in moved.items():
            if program.parent.is_dir() and not program.exists():
                aside.rename(program)
    return done, output


def mend(requirement: str) -> tuple[bool, str]:
    broken = [path.stem.rsplit("-", 1)[0] for path in broken_distributions()]
    done, output = change_around_programs(_mend_command(requirement, broken))
    if done:
        for path in broken_distributions():
            shutil.rmtree(path, ignore_errors=True)
    return done, output
