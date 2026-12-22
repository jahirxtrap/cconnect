"""Programs the server downloads on demand, each build pinned by its URL, size and SHA-256."""

import hashlib
import io
import json
import os
import platform
import shutil
import stat
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from contextlib import suppress
from http.client import HTTPException
from pathlib import Path
from typing import Optional

DOWNLOAD_FAILED = "install"

_DOWNLOAD_TIMEOUT = 300
_EXECUTABLE_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
_MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64", "armv7l": "arm", "armv6l": "arm"}
_TAR = (".tar.gz", ".tgz")
_ZIP = ".zip"

BROKEN = (OSError, HTTPException, tarfile.TarError, zipfile.BadZipFile, KeyError)


class ToolsError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


def fetch(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=_DOWNLOAD_TIMEOUT) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ToolsError(DOWNLOAD_FAILED, f"{url} does not match its checksum")
    return data


def make_executable(path: Path) -> None:
    if sys.platform != "win32":
        path.chmod(path.stat().st_mode | _EXECUTABLE_BITS)


def _unpacked(data: bytes, url: str, name: str) -> bytes:
    if url.endswith(_TAR):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            return archive.extractfile(name).read()
    if url.endswith(_ZIP):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.read(name)
    return data


class PinnedTool:
    """One program of a catalog, or the one on the PATH where the catalog has no build for the machine."""

    def __init__(self, name: str, catalog: Path, parent: Path):
        entry = json.loads(catalog.read_text(encoding="utf-8"))[name]
        self.name = name
        self._build: Optional[dict] = entry["archives"].get(sys.platform, {}).get(_MACHINES.get(platform.machine().lower(), ""))
        self._folder = parent / f"{entry['folder']}-{entry['version']}"

    @property
    def supported(self) -> bool:
        return self._build is not None or self.path() is not None

    @property
    def size(self) -> int:
        return (self._build or {}).get("size", 0)

    def path(self) -> Optional[Path]:
        if self._build is None:
            found = shutil.which(self.name)
            return Path(found) if found else None
        own = self._folder / self._build["executable"]
        return own if own.is_file() else None

    def status(self) -> dict:
        return {"name": self.name, "supported": self.supported, "installed": self.path() is not None, "download": self.size}

    def install(self) -> None:
        if self.path() is not None:
            return
        if self._build is None:
            raise ToolsError(DOWNLOAD_FAILED, f"no {self.name} build for {sys.platform} {platform.machine()}")
        try:
            program = _unpacked(fetch(self._build["url"], self._build["sha256"]), self._build["url"], self._build["executable"])
            self._folder.mkdir(parents=True, exist_ok=True)
            handle, partial = tempfile.mkstemp(dir=self._folder)
            try:
                with os.fdopen(handle, "wb") as written:
                    written.write(program)
                make_executable(Path(partial))
                os.replace(partial, self._folder / self._build["executable"])
            finally:
                with suppress(FileNotFoundError):
                    os.remove(partial)
        except BROKEN as exc:
            raise ToolsError(DOWNLOAD_FAILED, str(exc)) from exc
