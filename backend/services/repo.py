"""How this backend updates itself: from the git checkout it runs from, or from PyPI."""

import platform
import shutil
import subprocess
import sys
from typing import NamedTuple, Optional

import httpx2
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version
from sqlalchemy.exc import OperationalError

from core import packages, paths, python_switch, release, self_update
from services import database_engines, databases, git

_TIMEOUT = 120
_UPGRADE_TIMEOUT = 1800
_RELEASE_TIMEOUT = 10
_RELEASE_URL = "https://pypi.org/pypi/cconnect/json"

DISTRIBUTION = "cconnect"
_VERSION_SCRIPT = f"from importlib.metadata import version; print(version({DISTRIBUTION!r}))"


class Release(NamedTuple):
    version: str
    python: str

    @property
    def newer(self) -> bool:
        return Version(self.version) > Version(release.VERSION)

    @property
    def runs_here(self) -> bool:
        return SpecifierSet(self.python).contains(platform.python_version(), prereleases=True)


def _latest_release() -> Release:
    answer = httpx2.get(_RELEASE_URL, timeout=_RELEASE_TIMEOUT)
    answer.raise_for_status()
    info = answer.json()["info"]
    return Release(str(info["version"]), info["requires_python"] or "")


def needs_other_python() -> Optional[Release]:
    try:
        latest = _latest_release()
        return latest if latest.newer and not latest.runs_here else None
    except (httpx2.HTTPError, ValueError, KeyError):
        return None


def released() -> tuple[Optional[str], str]:
    """The newer version on PyPI, empty when there is none, or None and why PyPI gave none."""
    try:
        found = _latest_release()
        latest, newer = found.version, found.newer
    except httpx2.TimeoutException:
        return None, f"PyPI did not answer within {_RELEASE_TIMEOUT} seconds"
    except httpx2.HTTPStatusError as exc:
        return None, f"PyPI answered {exc.response.status_code} {exc.response.reason_phrase}"
    except httpx2.HTTPError as exc:
        return None, f"PyPI could not be reached: {str(exc) or type(exc).__name__}"
    except (ValueError, KeyError, InvalidVersion) as exc:
        return None, f"PyPI's answer could not be read: {str(exc) or type(exc).__name__}"
    return (latest if newer else ""), ""


def _kept_packages() -> list[str]:
    try:
        entries = databases.load()
    except OperationalError:
        entries = []
    return database_engines.kept_packages(entries)


def upgrade_command() -> list[str]:
    return packages.upgrade_command(DISTRIBUTION, _kept_packages())


def on_disk() -> str:
    """The version installed in the environment right now."""
    try:
        return packages.run([sys.executable, "-I", "-c", _VERSION_SCRIPT], _TIMEOUT).stdout.strip() or release.VERSION
    except (OSError, subprocess.SubprocessError):
        return release.VERSION


def _repair(version: str) -> str:
    broken = [path.stem.rsplit("-", 1)[0] for path in packages.broken_distributions()]
    try:
        result = packages.run(packages.repair_command(DISTRIBUTION, version, broken), _UPGRADE_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    if result.returncode == 0:
        for path in packages.broken_distributions():
            shutil.rmtree(path, ignore_errors=True)
    return (result.stdout + result.stderr).strip()


def _python_notice(latest: Release) -> str:
    return f"CConnect {latest.version} needs Python {latest.python} and this install runs on {platform.python_version()}."


def _switch_python(latest: Release) -> dict:
    notice = _python_notice(latest)
    try:
        left_out = python_switch.switch(latest.python, f"{DISTRIBUTION}=={latest.version}", _kept_packages())
    except (python_switch.SwitchError, subprocess.SubprocessError) as exc:
        return {**_package_status(), "ok": False, "message": f"{notice}\n{exc}", "changed": False, "version": release.VERSION}
    dropped = f"Database drivers that could not be installed again: {', '.join(left_out)}" if left_out else ""
    return {**_package_status(), "ok": True, "message": f"{notice}\n{dropped}".strip(), "changed": True, "version": latest.version}


def upgrade_in_place() -> dict:
    """Upgrades the install under its running python and puts back the database drivers uv prunes."""
    needed = needs_other_python()
    if needed:
        return _switch_python(needed) if packages.uv_tool() else _refused(needed)
    kept = _kept_packages()
    before = on_disk()
    try:
        result = packages.run(packages.in_place_upgrade_command(DISTRIBUTION), _UPGRADE_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return {**_package_status(), "ok": False, "message": str(exc), "changed": False, "version": before}
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        output = f"{output}\n{_repair(on_disk())}".strip()
    try:
        database_engines.install_packages(kept)
    except database_engines.EngineError as exc:
        output = f"{output}\n{exc}".strip()
    after = on_disk()
    return {
        **_package_status(),
        "ok": (result.returncode == 0 or after != before) and set(kept) <= set(_kept_packages()),
        "message": output,
        "changed": after != before,
        "version": after,
    }


def _refused(latest: Release) -> dict:
    message = f"{_python_notice(latest)} Install CConnect again with that Python."
    return {**_package_status(), "ok": False, "message": message, "changed": False, "version": release.VERSION}


def _upgrade_by_supervisor() -> dict:
    needed = None if packages.uv_tool() else needs_other_python()
    if needed:
        return _refused(needed)
    self_update.request()
    return {**_package_status(), "ok": True, "message": "", "changed": False, "handover": True}


def _package_status() -> dict:
    return {
        "source": "package",
        "tracked": False,
        "revision": "",
        "behind": 0,
        "ahead": 0,
        "dirty": False,
        "latest": "",
    }


def _git(*args: str, writes: bool = False) -> subprocess.CompletedProcess:
    return git.run(paths.BACKEND_DIR, *args, timeout=_TIMEOUT, writes=writes)


def revision() -> str:
    try:
        result = _git("rev-parse", "--short", "HEAD")
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _count(spec: str) -> int:
    """Commits in the range, from the local refs alone: no network involved."""
    try:
        result = _git("rev-list", "--count", spec)
    except (OSError, subprocess.SubprocessError):
        return 0
    return int(result.stdout.strip() or 0) if result.returncode == 0 else 0


def dirty() -> bool:
    try:
        result = _git("status", "--porcelain")
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def status() -> dict:
    if paths.INSTALLED:
        return _package_status()
    current = revision()
    return {
        "source": "checkout",
        "tracked": bool(current),
        "revision": current,
        "behind": _count("HEAD..@{u}") if current else 0,
        "ahead": _count("@{u}..HEAD") if current else 0,
        "dirty": dirty() if current else False,
        "latest": "",
    }


def check() -> dict:
    if paths.INSTALLED:
        latest, problem = released()
        return {**_package_status(), "latest": latest or "", "ok": latest is not None, "message": problem}
    if not revision():
        return status()
    try:
        result = _git("fetch", "--quiet", writes=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return {**status(), "ok": False, "message": str(exc)}
    return {
        **status(),
        "ok": result.returncode == 0,
        "message": (result.stdout + result.stderr).strip(),
    }


def pull() -> dict:
    if paths.INSTALLED:
        return _upgrade_by_supervisor()
    before = revision()
    if not before:
        return {**status(), "ok": False, "message": "", "changed": False}
    try:
        result = _git("pull", "--rebase", writes=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return {**status(), "ok": False, "message": str(exc), "changed": False}
    return {
        **status(),
        "ok": result.returncode == 0,
        "message": (result.stdout + result.stderr).strip(),
        "changed": revision() != before,
    }
