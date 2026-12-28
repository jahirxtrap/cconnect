"""The commands that install into this environment."""

import platform
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
UV_RECEIPT = "uv-receipt.toml"


def uv_tool() -> str:
    return (Path(sys.prefix, UV_RECEIPT).is_file() and shutil.which("uv")) or ""


def installed_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError, metadata.MetadataNotFound:
        return None


def install_command(*requirements: str) -> list[str]:
    uv = uv_tool()
    if uv:
        return [uv, "pip", "install", "--python", sys.executable, "-U", *requirements]
    return [sys.executable, "-m", "pip", "install", "-U", *requirements]


def uninstall_command(*distributions: str) -> list[str]:
    uv = uv_tool()
    if uv:
        return [uv, "pip", "uninstall", "--python", sys.executable, *distributions]
    return [sys.executable, "-m", "pip", "uninstall", "-y", *distributions]


def upgrade_command(distribution: str, kept: Sequence[str] = ()) -> list[str]:
    uv = uv_tool()
    if uv:
        running = ".".join(platform.python_version_tuple()[:2])
        wanted = [*("--with", item) for item in kept]
        return [uv, "tool", "install", "--upgrade", "--force", "--python", running, distribution, *wanted]
    return _pip_upgrade(distribution)


def in_place_upgrade_command(distribution: str) -> list[str]:
    """Upgrades along the install's own record, so uv never rebuilds an environment that is running."""
    uv = uv_tool()
    return [uv, "tool", "upgrade", distribution] if uv else _pip_upgrade(distribution)


def broken_distributions() -> list[Path]:
    site = Path(sysconfig.get_paths()["purelib"])
    return sorted(path for path in site.glob("*.dist-info") if not (path / "METADATA").is_file())


def repair_command(distribution: str, version: str, broken: Sequence[str] = ()) -> list[str]:
    requirement = f"{distribution}=={version}"
    uv = uv_tool()
    if uv:
        reinstalled = [*("--reinstall-package", name) for name in broken]
        return [uv, "pip", "install", "--python", sys.executable, *reinstalled, requirement]
    return [sys.executable, "-m", "pip", "install", *(["--force-reinstall"] if broken else []), requirement]


def _pip_upgrade(distribution: str) -> list[str]:
    return [sys.executable, "-m", "pip", "install", "--upgrade", distribution]


def run(command: list[str], timeout: int, cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
        creationflags=NO_WINDOW,
    )
