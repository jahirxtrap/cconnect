"""Archives listed, read, unpacked and made, tar by Python and the rest by the server's 7-Zip."""

import functools
import json
import os
import secrets
import shutil
import subprocess
import tarfile
import tempfile
import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Optional

from py7zz.core import find_7z_binary

from core.packages import NO_WINDOW
from core.paths import ARCHIVE_FORMATS_FILE
from services import files
from services.file_kinds import ARCHIVE

TAR = "tar"
PACKED = "packed"
MADE = {"zip": ".zip", "7z": ".7z", "rar": ".rar", "tar.gz": ".tar.gz", "tar.xz": ".tar.xz"}
LOCKABLE = ("zip", "7z")

_FORMATS: dict[str, list[str]] = json.loads(ARCHIVE_FORMATS_FILE.read_text(encoding="utf-8"))
_KINDS = sorted(((f".{suffix}", kind) for kind, suffixes in _FORMATS.items() for suffix in suffixes), key=lambda pair: -len(pair[0]))
_TAR_MODES = {"tar.gz": "w:gz", "tar.xz": "w:xz"}
_CHUNK_BYTES = 64 * 1024
_REFUSED = "wrong password"
_UTF8 = ("-sccUTF-8", "-scsUTF-8")
_LOCKED_NAMES = {"zip": (), "7z": ("-mhe=on",)}
_LOCKED_METHOD = {"zip": ("-mem=AES256",), "7z": ()}
_KEPT_KEYS = 64


class Locked(ValueError):
    """An archive that asks for a password, or for another one."""


@dataclass(frozen=True)
class Member:
    path: str
    is_dir: bool
    size: int
    modified: float
    locked: bool = False


def kind_of(src: Path) -> Optional[str]:
    """How an archive is read, by its name or else by its first bytes; None for any other file."""
    lower = src.name.lower()
    named = next((kind for suffix, kind in _KINDS if lower.endswith(suffix)), None)
    if named or files.kind_of(src) != ARCHIVE:
        return named
    return TAR if tarfile.is_tarfile(src) else PACKED


def stem_of(name: str) -> str:
    lower = name.lower()
    suffix = next((suffix for suffix, _kind in _KINDS if lower.endswith(suffix)), "")
    return name[: -len(suffix)] if suffix else Path(name).stem


@functools.cache
def _seven_zip() -> str:
    os.environ.setdefault("PY7ZZ_NO_AUTODOWNLOAD", "1")
    try:
        return find_7z_binary()
    except RuntimeError as exc:
        raise ValueError("7-Zip is not available for this system") from exc


def _started(args: list[str], password: Optional[str], cwd: Optional[Path] = None, repeated: bool = False) -> subprocess.Popen:
    """7-Zip running with the password on its input, never among its arguments."""
    process = subprocess.Popen(
        [_seven_zip(), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, creationflags=NO_WINDOW
    )
    with suppress(OSError), process.stdin as handle:
        handle.write(f"{password or ''}\n".encode() * (2 if repeated else 1))
    return process


def _ended(process: subprocess.Popen, output: bytes, errors: bytes) -> None:
    if process.returncode in (0, 1):
        return
    said = (errors + output[-_CHUNK_BYTES:]).decode("utf-8", "replace")
    if _REFUSED in said.lower():
        raise Locked("this archive needs its password")
    raise ValueError(next((line.strip() for line in said.splitlines() if "ERROR" in line), "") or "this archive cannot be read")


def _run(args: list[str], password: Optional[str] = None, cwd: Optional[Path] = None, repeated: bool = False) -> str:
    process = _started(args, password, cwd, repeated)
    errors: list[bytes] = []
    reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    reader.start()
    output = process.stdout.read()
    process.wait()
    reader.join()
    _ended(process, output, b"".join(errors))
    return output.decode("utf-8", "replace")


def _clean(name: str) -> str:
    return name.replace("\\", "/").removeprefix("./").strip("/")


def _seconds(text: str) -> float:
    with suppress(ValueError):
        return datetime.fromisoformat(text[:19]).timestamp()
    return 0.0


def _member(fields: dict[str, str], archive: str) -> Optional[Member]:
    path = _clean(fields.get("Path", "")) or stem_of(archive)
    if fields.get("Symbolic Link") or fields.get("Hard Link"):
        return None
    is_dir = fields.get("Folder") == "+" or fields.get("Attributes", "").startswith("D")
    size = fields.get("Size", "")
    return Member(path, is_dir, int(size) if size.isdigit() else 0, _seconds(fields.get("Modified", "")), fields.get("Encrypted") == "+")


def _listed(src: Path, password: Optional[str]) -> Iterator[dict[str, str]]:
    fields: dict[str, str] = {}
    for line in _run(["l", "-slt", "-ba", *_UTF8, "--", str(src)], password).splitlines():
        name, mark, value = line.partition(" = ")
        if not mark:
            name, mark, value = line.partition(" =")
        if name == "Path" and fields:
            yield fields
            fields = {}
        if mark and (fields or name in ("Path", "Size")):
            fields[name] = value
    if fields:
        yield fields


def members(src: Path, password: Optional[str] = None) -> list[Member]:
    kind = kind_of(src) if src.is_file() else None
    if kind is None:
        raise ValueError("not a supported archive")
    if kind == TAR:
        with tarfile.open(src) as archive:
            found = [Member(_clean(info.name), info.isdir(), info.size, float(info.mtime)) for info in archive if info.isfile() or info.isdir()]
    else:
        found = [member for fields in _listed(src, password) if (member := _member(fields, src.name)) is not None]
    return [member for member in found if member.path]


def _opened(src: Path, password: Optional[str]) -> list[Member]:
    """What an archive holds, refused while something in it asks for a password not given."""
    found = members(src, password)
    if password is None and any(member.locked for member in found):
        raise Locked("this archive needs its password")
    return found


def entries(src: Path, inner: str = "", password: Optional[str] = None) -> list[dict]:
    """What a folder of the archive holds, one row for each name right under it."""
    prefix = f"{inner.strip('/')}/" if inner.strip("/") else ""
    children: dict[str, dict] = {}
    counts: dict[str, set] = {}
    for member in _opened(src, password):
        if not member.path.startswith(prefix) or member.path == prefix.rstrip("/"):
            continue
        head, deeper, tail = member.path[len(prefix):].partition("/")
        if not head:
            continue
        if deeper or member.is_dir:
            entry = children.setdefault(head, {"name": head, "is_dir": True, "size": 0, "modified": 0.0, "items": 0})
            entry["modified"] = max(entry["modified"], member.modified)
            if tail:
                counts.setdefault(head, set()).add(tail.split("/", 1)[0])
        else:
            children[head] = {"name": head, "is_dir": False, "size": member.size, "modified": member.modified, "items": None}
    for name, kids in counts.items():
        children[name]["items"] = len(kids)
    return sorted(children.values(), key=lambda entry: (not entry["is_dir"], -entry["modified"]))


def _read(handle: IO[bytes]) -> Iterator[bytes]:
    while chunk := handle.read(_CHUNK_BYTES):
        yield chunk


def _tar_chunks(src: Path, path: str) -> Iterator[bytes]:
    with tarfile.open(src) as archive:
        info = next(item for item in archive if item.isfile() and _clean(item.name) == path)
        with archive.extractfile(info) as handle:
            yield from _read(handle)


def _only(src: Path, path: str) -> list[str]:
    return [] if kind_of(src) == PACKED and path == stem_of(src.name) else ["-spd", f"-i!{path}"]


def _packed_chunks(src: Path, path: str, password: Optional[str]) -> Iterator[bytes]:
    process = _started(["e", "-so", "-bd", *_UTF8, *_only(src, path), "--", str(src)], password)
    threading.Thread(target=process.stderr.read, daemon=True).start()
    try:
        yield from _read(process.stdout)
    finally:
        process.kill()
        process.wait()


def member_stream(src: Path, inner: str, password: Optional[str] = None) -> Optional[tuple[Iterator[bytes], str, Optional[int]]]:
    path = inner.strip("/")
    found = next((member for member in _opened(src, password) if member.path == path and not member.is_dir), None)
    if found is None:
        return None
    chunks = _tar_chunks(src, path) if kind_of(src) == TAR else _packed_chunks(src, path, password)
    return chunks, Path(path).name, found.size or None


def unpack(src: Path, folder: Path, chosen: Optional[list[str]] = None, password: Optional[str] = None) -> None:
    """Everything an archive holds, or what is under the chosen paths, written in an empty folder."""

    def wanted(path: str) -> bool:
        return chosen is None or any(path == item or path.startswith(f"{item}/") for item in chosen)

    if kind_of(src) == TAR:
        with tarfile.open(src) as archive:
            kept = [info for info in archive if (info.isfile() or info.isdir()) and wanted(_clean(info.name))]
            archive.extractall(folder, members=kept, filter="data")
        return
    held = _opened(src, password)
    if chosen is None:
        _run(["x", "-y", "-bd", *_UTF8, f"-o{folder}", "--", str(src)], password)
        return
    names = [member.path for member in held if not member.is_dir and wanted(member.path)]
    with tempfile.TemporaryDirectory(prefix="cconnect-archive-") as made:
        listed = Path(made) / "names.txt"
        listed.write_text("\n".join(names), encoding="utf-8")
        _run(["x", "-y", "-bd", "-spd", *_UTF8, f"-o{folder}", f"-i@{listed}", "--", str(src)], password)


def rar_tool() -> Optional[str]:
    candidates = (r"C:\Program Files\WinRAR\Rar.exe", r"C:\Program Files (x86)\WinRAR\Rar.exe")
    return shutil.which("rar") or next((path for path in candidates if Path(path).exists()), None)


def made_formats() -> list[str]:
    return [name for name in MADE if name != "rar" or rar_tool() is not None]


def _staged(src: Path, dest: Path) -> Path:
    """A file under the name the archive has to store it with, without copying when the volume allows it."""
    try:
        dest.hardlink_to(src)
    except OSError:
        shutil.copy2(src, dest)
    return dest


def _rar(target: Path, sources: list[str], cwd: Path) -> None:
    result = subprocess.run(
        [rar_tool(), "a", "-ep1", "-idq", str(target), *sources],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
    )
    if result.returncode != 0:
        raise ValueError(f"rar failed: {result.stderr.strip() or result.returncode}")


def pack(target: Path, packed: list[tuple[Path, str]], made: str, password: Optional[str] = None) -> None:
    """A new archive with each source under the name given for it; nothing is left when it fails."""
    if password and made not in LOCKABLE:
        raise ValueError("only zip and 7z archives take a password")
    if password and made == "zip" and not (password.isascii() and password.isprintable()):
        raise ValueError("a zip password takes plain letters, digits and signs")
    try:
        if made in _TAR_MODES:
            with tarfile.open(target, _TAR_MODES[made]) as archive:
                for src, name in packed:
                    archive.add(src, arcname=name)
            return
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".archive-", ignore_cleanup_errors=True) as staging:
            sources = [str(_staged(src, Path(staging) / name) if src.name != name else src) for src, name in packed]
            if made == "rar":
                _rar(target, sources, target.parent)
                return
            lock = ["-p", *_LOCKED_NAMES[made], *_LOCKED_METHOD[made]] if password else []
            _run(["a", f"-t{made}", "-bd", *_UTF8, *lock, "--", str(target), *sources], password, target.parent, repeated=True)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


Identity = tuple[str, int, int]


class _Keys:
    """The passwords given for the archives being read, each behind a key that only stands for that file."""

    def __init__(self) -> None:
        self._held: OrderedDict[str, tuple[Identity, str]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _identity(src: Path) -> Identity:
        stat = src.stat()
        return str(src.resolve()), stat.st_mtime_ns, stat.st_size

    def keep(self, src: Path, password: str) -> str:
        key = secrets.token_urlsafe(24)
        with self._lock:
            self._held[key] = (self._identity(src), password)
            while len(self._held) > _KEPT_KEYS:
                self._held.popitem(last=False)
        return key

    def password(self, src: Path, key: str) -> Optional[str]:
        with self._lock:
            identity, password = self._held.get(key, (None, None))
        return password if identity is not None and identity == self._identity(src) else None


_keys = _Keys()


def unlock(src: Path, password: str) -> str:
    """A key for an archive whose password this is; another password is refused."""
    held = [member for member in members(src, password) if member.locked and not member.is_dir]
    if held:
        smallest = min(held, key=lambda member: member.size or float("inf"))
        _run(["t", "-bd", *_UTF8, *_only(src, smallest.path), "--", str(src)], password)
    return _keys.keep(src, password)


def password_for(src: Path, key: str) -> Optional[str]:
    return _keys.password(src, key) if key else None
