import hashlib
import io
import json
import os
import platform
import shutil
import stat
import sys
import urllib.error
import urllib.request
import zipfile
from contextlib import suppress
from pathlib import Path
from typing import Optional

from core import paths

MISSING = "tools"
DOWNLOAD_FAILED = "install"

ADB = "adb"
SCRCPY = "scrcpy"
GO_IOS = "go-ios"
WEBDRIVERAGENT = "WebDriverAgent"

_SDK_VARIABLES = ("ANDROID_HOME", "ANDROID_SDK_ROOT")
_PLATFORM_TOOLS = "platform-tools"
_EMULATOR = "emulator"
_SOURCE_PROPERTIES = "source.properties"
_REVISION_KEY = "Pkg.Revision"
_WINDOWS = sys.platform == "win32"
_MACOS = sys.platform == "darwin"
_SUFFIX = ".exe" if _WINDOWS else ""
_DOWNLOAD_TIMEOUT = 300
_EXECUTABLE_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
_MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}


class ToolsError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


CATALOG = json.loads(paths.DEVICE_TOOLS_FILE.read_text(encoding="utf-8"))
_ADB_ARCHIVE: Optional[dict] = CATALOG[ADB]["archives"].get(sys.platform)
_SERVER_FILE = paths.ANDROID_TOOLS_DIR / f"scrcpy-server-v{CATALOG[SCRCPY]['version']}"
_GO_IOS_ARCHIVE: Optional[dict] = CATALOG[GO_IOS]["archives"].get(sys.platform)
_GO_IOS_EXECUTABLE: Optional[str] = (_GO_IOS_ARCHIVE or {}).get("executables", {}).get(_MACHINES.get(platform.machine().lower(), ""))
_GO_IOS_FOLDER = paths.IOS_TOOLS_DIR / f"{CATALOG[GO_IOS]['folder']}-{CATALOG[GO_IOS]['version']}"
_WEBDRIVERAGENT_FILE = paths.IOS_TOOLS_DIR / f"WebDriverAgentRunner-Runner-{CATALOG[WEBDRIVERAGENT]['version']}.zip"


def _sdk_homes() -> list[Path]:
    homes = [Path(os.environ[name]) for name in _SDK_VARIABLES if os.environ.get(name)]
    if _WINDOWS:
        homes.append(Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Android" / "Sdk")
    elif _MACOS:
        homes.append(Path.home() / "Library" / "Android" / "sdk")
    else:
        homes.append(Path.home() / "Android" / "Sdk")
    homes.append(paths.ANDROID_TOOLS_DIR)
    return homes


def sdk_homes() -> list[Path]:
    return [home for home in _sdk_homes() if home.is_dir()]


def sdk_root() -> Optional[Path]:
    return next(iter(sdk_homes()), None)


def sdk_home() -> Path:
    """The SDK new packages go into: the user's own, else CConnect's folder."""
    found = sdk_root()
    if found is not None:
        return found
    paths.ANDROID_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    return paths.ANDROID_TOOLS_DIR


def _downloaded_adb() -> Optional[Path]:
    if _ADB_ARCHIVE is None:
        return None
    return paths.ANDROID_TOOLS_DIR / CATALOG[ADB]["folder"] / _ADB_ARCHIVE["executable"]


def adb_path() -> Optional[str]:
    found = shutil.which(ADB)
    if found:
        return found
    for home in _sdk_homes():
        candidate = home / _PLATFORM_TOOLS / f"{ADB}{_SUFFIX}"
        if candidate.is_file():
            return str(candidate)
    own = _downloaded_adb()
    return str(own) if own is not None and own.is_file() else None


def scrcpy_server() -> Optional[Path]:
    return _SERVER_FILE if _SERVER_FILE.is_file() else None


def scrcpy_version() -> str:
    return CATALOG[SCRCPY]["version"]


def _emulator_in(home: Path) -> Path:
    return home / _EMULATOR / f"{_EMULATOR}{_SUFFIX}"


def emulator_path() -> Optional[str]:
    return next((str(_emulator_in(home)) for home in sdk_homes() if _emulator_in(home).is_file()), None)


def parse_properties(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip()
    return values


def properties(path: Path) -> dict[str, str]:
    with suppress(OSError):
        return parse_properties(path.read_text(encoding="utf-8", errors="replace"))
    return {}


def emulator_revision() -> Optional[tuple[int, ...]]:
    executable = emulator_path()
    if executable is None:
        return None
    revision = properties(Path(executable).parent / _SOURCE_PROPERTIES).get(_REVISION_KEY, "")
    return tuple(int(part) for part in revision.split(".") if part.isdigit()) or None


def go_ios_path() -> Optional[str]:
    candidate = _GO_IOS_FOLDER / _GO_IOS_EXECUTABLE if _GO_IOS_EXECUTABLE else None
    return str(candidate) if candidate and candidate.is_file() else None


def webdriveragent_package() -> Optional[Path]:
    return _WEBDRIVERAGENT_FILE if _WEBDRIVERAGENT_FILE.is_file() else None


def _ios_tools() -> list[tuple[str, object]]:
    return [(GO_IOS, go_ios_path()), (WEBDRIVERAGENT, webdriveragent_package())] if _GO_IOS_EXECUTABLE else []


def missing() -> list[str]:
    return [name for name, present in [(ADB, adb_path()), (SCRCPY, scrcpy_server()), *_ios_tools()] if not present]


def ios_missing() -> list[str]:
    return [name for name, present in _ios_tools() if not present]


def download_size() -> int:
    wanted = missing()
    total = CATALOG[SCRCPY]["size"] if SCRCPY in wanted else 0
    if ADB in wanted and _ADB_ARCHIVE is not None:
        total += _ADB_ARCHIVE["size"]
    if GO_IOS in wanted and _GO_IOS_ARCHIVE is not None:
        total += _GO_IOS_ARCHIVE["size"]
    if WEBDRIVERAGENT in wanted:
        total += CATALOG[WEBDRIVERAGENT]["size"]
    return total


def status() -> dict:
    return {
        "adb": adb_path() is not None,
        "scrcpy": scrcpy_server() is not None,
        "go_ios": go_ios_path() is not None,
        "webdriveragent": webdriveragent_package() is not None,
        "emulator": emulator_path() is not None,
        "missing": missing(),
        "download": download_size(),
    }


def _fetch(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=_DOWNLOAD_TIMEOUT) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ToolsError(DOWNLOAD_FAILED, f"{url} does not match its checksum")
    return data


def _install_adb() -> None:
    if _ADB_ARCHIVE is None:
        raise ToolsError(DOWNLOAD_FAILED, f"no adb build for {sys.platform}")
    data = _fetch(_ADB_ARCHIVE["url"], _ADB_ARCHIVE["sha256"])
    paths.ANDROID_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(paths.ANDROID_TOOLS_DIR)
    executable = _downloaded_adb()
    if executable is not None and not _WINDOWS:
        executable.chmod(executable.stat().st_mode | _EXECUTABLE_BITS)


def _install_scrcpy() -> None:
    data = _fetch(CATALOG[SCRCPY]["url"], CATALOG[SCRCPY]["sha256"])
    paths.ANDROID_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    _SERVER_FILE.write_bytes(data)


def _install_go_ios() -> None:
    data = _fetch(_GO_IOS_ARCHIVE["url"], _GO_IOS_ARCHIVE["sha256"])
    _GO_IOS_FOLDER.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extract(_GO_IOS_EXECUTABLE, _GO_IOS_FOLDER)
    executable = _GO_IOS_FOLDER / _GO_IOS_EXECUTABLE
    if not _WINDOWS:
        executable.chmod(executable.stat().st_mode | _EXECUTABLE_BITS)


def _install_webdriveragent() -> None:
    data = _fetch(CATALOG[WEBDRIVERAGENT]["url"], CATALOG[WEBDRIVERAGENT]["sha256"])
    paths.IOS_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    _WEBDRIVERAGENT_FILE.write_bytes(data)


def install() -> None:
    try:
        if adb_path() is None:
            _install_adb()
        if scrcpy_server() is None:
            _install_scrcpy()
        if _GO_IOS_EXECUTABLE and go_ios_path() is None:
            _install_go_ios()
        if _GO_IOS_EXECUTABLE and webdriveragent_package() is None:
            _install_webdriveragent()
    except (urllib.error.URLError, OSError, zipfile.BadZipFile) as exc:
        raise ToolsError(DOWNLOAD_FAILED, str(exc)) from exc
