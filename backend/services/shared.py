"""File serving from the shared drop folder (PC <-> phone), with subfolders."""

import asyncio
import functools
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Optional

import py7zr
import rarfile
from py7zr.io import BytesIOFactory
from py7zz.core import find_7z_binary

from core import paths
from services import file_tree, files, shared_links, temp

COMPRESS_FORMATS = {"zip": ".zip", "7z": ".7z", "rar": ".rar", "tar.gz": ".tar.gz", "tar.xz": ".tar.xz"}
_ARCHIVE_SUFFIXES = (".zip", ".7z", ".rar", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
_CHUNK_BYTES = 64 * 1024
DEVICES_FOLDER = "devices"
DEVICES_ROLE = "devices"
HOSTS_FOLDER = "hosts"
HOSTS_ROLE = "hosts"
GENERATIONS_FOLDER = "generations"
GENERATIONS_ROLE = "generations"
DATABASES_FOLDER = "databases"
DATABASES_ROLE = "databases"
PROJECT_KEY_PATTERN = r"^[A-Za-z0-9-]*$"
_UNSAFE = re.compile(r"[^\w.-]+")
_FOREIGN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_STAMP = "%Y%m%d-%H%M%S"
_ROLES = {
    DEVICES_FOLDER: DEVICES_ROLE,
    HOSTS_FOLDER: HOSTS_ROLE,
    GENERATIONS_FOLDER: GENERATIONS_ROLE,
    DATABASES_FOLDER: DATABASES_ROLE,
    temp.FOLDER: temp.ROLE,
}


def _base() -> Path:
    paths.SHARED_DIR.mkdir(parents=True, exist_ok=True)
    return paths.SHARED_DIR


def file_safe(name: str) -> str:
    return _UNSAFE.sub("_", name).strip("._-")


def local_name(name: str) -> str:
    """A file name from another machine as one that any system takes and that names no folder."""
    return _FOREIGN.sub("_", name).rstrip(" .") or "_"


def dated_file(folder: Path, base: str, extension: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{base}-{datetime.now().strftime(_STAMP)}.{extension}"


def relative(target: Path) -> str:
    return target.relative_to(_base()).as_posix()


def project_dir(project_key: str) -> Path:
    """Where a project's shared files live; the root itself when there is no project."""
    base = _base()
    if not project_key:
        return base
    target = base / project_key
    target.mkdir(parents=True, exist_ok=True)
    temp.keeper.ensure(target / temp.FOLDER)
    return target


def _resolve(relpath: str) -> Path:
    return files.resolve(_base(), relpath)


def _role_of(path: Path) -> Optional[str]:
    """What a folder is for, when CConnect itself fills it: in the root or in a project's folder."""
    return _ROLES.get(path.name) if _base() in (path.parent, path.parent.parent) and path.is_dir() else None


def _entry_for(path: Path) -> dict:
    if not shared_links.is_link(path.name):
        return {**files.entry(path, path.stat(), path.is_dir()), "file": path.name, "role": _role_of(path)}
    target = shared_links.target_of(path)
    name = shared_links.visible_name(path.name)
    reachable = target.is_file() if target else False
    stat = target.stat() if reachable else path.stat()
    return {
        **files.entry(path, stat, False, name),
        "size": stat.st_size if reachable else 0,
        "file": path.name,
        "link": str(target) if target else "",
        "missing": not reachable,
    }


def content_path(path: Path) -> Path:
    """What a path holds: the file a reference points at, or the reference itself when it is broken."""
    if not shared_links.is_link(path.name):
        return path
    target = shared_links.target_of(path)
    return target if target and target.is_file() else path


def list_entries(relpath: str = "") -> list[dict]:
    target = _resolve(relpath)
    if not target.is_dir():
        raise ValueError("not a directory")
    expiries = temp.track(target) if temp.is_folder(target) else {}
    return file_tree.ordered(
        [{**_entry_for(e), "expires_at": expiries.get(e.name)} for e in target.iterdir() if not file_tree.hidden(e.name)]
    )


def role_at(relpath: str) -> Optional[str]:
    return _role_of(_resolve(relpath))


def located(relpath: str) -> Path:
    """Where a Shared path lives on this machine."""
    return _resolve(relpath)


def resolve_file(relpath: str) -> Optional[Path]:
    """A file by the name it shows: a reference answers to its name with or without `.ccref`, and a broken one is missing."""
    path = _resolve(relpath)
    if not path.is_file() and not shared_links.is_link(path.name):
        path = path.with_name(shared_links.link_name(path.name))
    if not path.is_file():
        return None
    content = content_path(path)
    return None if shared_links.is_link(content.name) else content


def inside(path: Path) -> bool:
    return path.expanduser().resolve().is_relative_to(_base().resolve())


def visible_of(relpath: str) -> str:
    return shared_links.visible_name(_resolve(relpath).name)


def absolute_paths(relpaths: list[str]) -> list[str]:
    return [str(content_path(_resolve(rel))) for rel in relpaths]


def create_link(source: str, dest: str = "", name: str = "", replace: bool = False) -> str:
    """Point at a file from the shared folder instead of copying it in."""
    origin = Path(source).expanduser()
    if not origin.is_file():
        raise ValueError("no such file")
    if inside(origin):
        return origin.resolve().relative_to(_base().resolve()).as_posix()
    dest_dir = _resolve(dest)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if not dest_dir.is_dir():
        raise ValueError("destination is not a folder")
    shown = shared_links.visible_name(name.strip() or origin.name)
    if not replace:
        target = _dedup_target(dest_dir, shared_links.link_name(shown))
    else:
        taken = _occupied(dest_dir, shown)
        if taken is not None and not taken.is_dir():
            taken.unlink()
        target = dest_dir / shared_links.link_name(shown)
    shared_links.write(target, origin.resolve())
    return target.relative_to(_base().resolve()).as_posix()


def materialize(relpath: str) -> Optional[str]:
    """Turn a reference into a real copy, under the name it was showing."""
    path = _resolve(relpath)
    if not path.is_file() or not shared_links.is_link(path.name):
        return None
    origin = shared_links.target_of(path)
    if origin is None or not origin.is_file():
        raise ValueError("the file it points at is gone")
    target = _dedup_target(path.parent, shared_links.visible_name(path.name))
    shutil.copy2(origin, target)
    path.unlink(missing_ok=True)
    return target.relative_to(_base().resolve()).as_posix()


async def save_upload(relpath: str, chunks, policy: str = file_tree.KEEP) -> str:
    path = _resolve(relpath)
    if path == _base().resolve() or path.is_dir():
        raise ValueError("invalid destination")
    path.parent.mkdir(parents=True, exist_ok=True)
    taken = _occupied(path.parent, path.name)
    if policy == file_tree.REPLACE and taken is not None:
        taken.unlink()
    elif policy == file_tree.SKIP and taken is not None:
        return taken.relative_to(_base().resolve()).as_posix()
    with arriving(path.parent, path.name) as (landed, handle):
        async for chunk in chunks:
            handle.write(chunk)
    return landed.relative_to(_base().resolve()).as_posix()


def create_folder(relpath: str) -> None:
    path = _resolve(relpath)
    if path == _base().resolve():
        raise ValueError("invalid folder name")
    if _occupied(path.parent, path.name) is not None:
        raise ValueError("already exists")
    path.mkdir(parents=True)


def rename_entry(relpath: str, new_name: str) -> bool:
    if not file_tree.valid_name(new_name):
        raise ValueError("invalid name")
    shown = shared_links.plain_name(new_name)
    path = _resolve(relpath)
    if path == _base().resolve():
        raise ValueError("cannot rename the shared root")
    if not path.exists():
        return False
    taken = _occupied(path.parent, shown)
    if taken is not None and taken != path:
        raise ValueError("already exists")
    renamed = path.with_name(shared_links.link_name(shown) if shared_links.is_link(path.name) else shown)
    path.rename(renamed)
    temp.moved(path, renamed)
    return True


def _candidates(dest_dir: Path, name: str) -> Iterator[Path]:
    return (dest_dir / candidate for candidate in file_tree.numbered(name))


def _occupied(dest_dir: Path, name: str) -> Optional[Path]:
    """Whatever already answers to a name, in whichever of its two forms is on disk."""
    shown = shared_links.visible_name(name)
    for candidate in (dest_dir / shown, dest_dir / shared_links.link_name(shown)):
        if candidate.exists():
            return candidate
    return None


def _dedup_target(dest_dir: Path, name: str) -> Path:
    free = next(c for c in _candidates(dest_dir, shared_links.visible_name(name)) if _occupied(dest_dir, c.name) is None)
    return free.with_name(shared_links.link_name(free.name)) if shared_links.is_link(name) else free


@contextmanager
def arriving(dest_dir: Path, name: str) -> Iterator[tuple[Path, BinaryIO]]:
    """A free name in a folder and the hidden file that takes it once everything has arrived."""
    path = _reserve_target(dest_dir, shared_links.plain_name(name))
    tmp = path.parent / f".{path.name}.part"
    try:
        with tmp.open("wb") as handle:
            yield path, handle
        tmp.replace(path)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        tmp.unlink(missing_ok=True)


def _reserve_target(dest_dir: Path, name: str) -> Path:
    for target in _candidates(dest_dir, name):
        if _occupied(dest_dir, target.name) is not None:
            continue
        try:
            target.touch(exist_ok=False)
            return target
        except FileExistsError:
            continue
    raise ValueError("no destination available")


def _resolve_transfer(relpaths: list[str], dest: str) -> tuple[list[Path], Path]:
    dest_dir = _resolve(dest)
    if not dest_dir.is_dir():
        raise ValueError("destination is not a folder")
    sources = []
    for rel in relpaths:
        src = _resolve(rel)
        if src == _base().resolve():
            raise ValueError("cannot transfer the shared root")
        if not src.exists():
            continue
        if src.is_dir() and (dest_dir == src or src in dest_dir.parents):
            raise ValueError("cannot transfer a folder into itself")
        sources.append(src)
    return sources, dest_dir


class _Disk:
    def name(self, node: Path) -> str:
        return node.name

    def parent(self, node: Path) -> Path:
        return node.parent

    def label(self, node: Path) -> str:
        return shared_links.visible_name(node.name)

    def child(self, folder: Path, name: str) -> Path:
        return folder / name

    async def is_dir(self, node: Path) -> bool:
        return node.is_dir()

    async def children(self, folder: Path) -> list[Path]:
        return list(folder.iterdir())

    async def taken(self, folder: Path, name: str) -> Optional[Path]:
        return _occupied(folder, name)

    async def free(self, folder: Path, name: str) -> Path:
        return _dedup_target(folder, name)

    async def remove(self, node: Path) -> None:
        await asyncio.to_thread(shutil.rmtree if node.is_dir() else Path.unlink, node)

    async def move(self, source: Path, target: Path) -> None:
        await asyncio.to_thread(shutil.move, str(source), str(target))

    async def copy(self, source: Path, target: Path) -> None:
        await asyncio.to_thread(shutil.copytree if source.is_dir() else shutil.copy2, source, target)

    async def prune(self, folder: Path) -> None:
        with suppress(OSError):
            folder.rmdir()


_DISK = _Disk()


async def transfer_clashes(relpaths: list[str], dest: str) -> list[str]:
    return await file_tree.transfer_clashes(_DISK, *_resolve_transfer(relpaths, dest))


async def move_entries(relpaths: list[str], dest: str, policy: str = file_tree.KEEP) -> int:
    return await file_tree.transfer(_DISK, *_resolve_transfer(relpaths, dest), policy, move=True)


async def copy_entries(relpaths: list[str], dest: str, policy: str = file_tree.KEEP) -> int:
    return await file_tree.transfer(_DISK, *_resolve_transfer(relpaths, dest), policy, move=False)


def delete_entry(relpath: str) -> bool:
    path = _resolve(relpath)
    if path == _base().resolve():
        raise ValueError("cannot delete the shared root")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.is_file():
        path.unlink()
    else:
        return False
    if temp.item_of(path) == path:
        temp.forget(path)
    return True


def archive_kind(name: str) -> Optional[str]:
    low = name.lower()
    if low.endswith(".zip"):
        return "zip"
    if low.endswith(".7z"):
        return "7z"
    if low.endswith(".rar"):
        return "rar"
    if low.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
        return "tar"
    return None


def _archive_stem(name: str) -> str:
    low = name.lower()
    for suffix in sorted(_ARCHIVE_SUFFIXES, key=len, reverse=True):
        if low.endswith(suffix):
            return name[: -len(suffix)]
    return Path(name).stem


def _rar_tool() -> Optional[str]:
    tool = shutil.which("rar")
    if tool:
        return tool
    candidates = (r"C:\Program Files\WinRAR\Rar.exe", r"C:\Program Files (x86)\WinRAR\Rar.exe")
    return next((c for c in candidates if Path(c).exists()), None)


def capabilities() -> dict:
    formats = ["zip", "7z"]
    if _rar_tool() is not None:
        formats.append("rar")
    formats += ["tar.gz", "tar.xz"]
    return {"compress_formats": formats}


@functools.cache
def _rar_reader() -> None:
    os.environ.setdefault("PY7ZZ_NO_AUTODOWNLOAD", "1")
    with suppress(RuntimeError):
        rarfile.SEVENZIP2_TOOL = find_7z_binary()
    with suppress(rarfile.RarCannotExec):
        rarfile.tool_setup(force=True)


def _staged(src: Path, dest: Path) -> Path:
    """A file under the name the archive has to store it with, without copying when the volume allows it."""
    try:
        dest.hardlink_to(src)
    except OSError:
        shutil.copy2(src, dest)
    return dest


def compress_entries(relpaths: list[str], fmt: str = "zip", name: Optional[str] = None) -> Optional[str]:
    if fmt not in COMPRESS_FORMATS:
        raise ValueError("unsupported format")
    if fmt == "rar" and _rar_tool() is None:
        raise ValueError("rar compression requires the rar CLI (RARLAB)")
    sources = [p for p in (_resolve(rel) for rel in relpaths) if p.exists() and p != _base().resolve()]
    if not sources:
        return None
    base_name = (name or "").strip()
    if "/" in base_name or "\\" in base_name or base_name.startswith("."):
        raise ValueError("invalid name")
    parent = sources[0].parent
    packed = [(content_path(src), shared_links.visible_name(src.name)) for src in sources]
    if not base_name:
        base_name = Path(packed[0][1]).stem if len(sources) == 1 else parent.name or "shared"
    target = _dedup_target(parent, base_name + COMPRESS_FORMATS[fmt])
    if fmt == "zip":
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for src, arcname in packed:
                if src.is_dir():
                    for child in sorted(src.rglob("*")):
                        if child.is_file():
                            archive.write(child, Path(arcname) / child.relative_to(src))
                else:
                    archive.write(src, arcname)
    elif fmt == "7z":
        with py7zr.SevenZipFile(target, "w") as archive:
            for src, arcname in packed:
                if src.is_dir():
                    archive.writeall(src, arcname)
                else:
                    archive.write(src, arcname)
    elif fmt == "rar":
        with tempfile.TemporaryDirectory(dir=str(parent), prefix=".rar-", ignore_cleanup_errors=True) as staging:
            listed = [
                _staged(src, Path(staging) / arcname) if src.name != arcname else src
                for src, arcname in packed
            ]
            result = subprocess.run(
                [_rar_tool(), "a", "-ep1", "-idq", str(target), *[str(item) for item in listed]],
                cwd=str(parent), capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        if result.returncode != 0:
            target.unlink(missing_ok=True)
            raise ValueError(f"rar failed: {result.stderr.strip() or result.returncode}")
    else:
        with tarfile.open(target, "w:gz" if fmt == "tar.gz" else "w:xz") as archive:
            for src, arcname in packed:
                archive.add(src, arcname=arcname)
    return str(target.relative_to(_base().resolve())).replace("\\", "/")


def _member_path(name: str) -> str:
    return name.replace("\\", "/").strip("/")


def _tar_path(name: str) -> str:
    return name.lstrip("./").strip("/")


def _open_zip(src: Path, kind: str):
    if kind == "zip":
        return zipfile.ZipFile(src)
    _rar_reader()
    return rarfile.RarFile(src)


def _archive_members(src: Path, kind: str) -> list[tuple[str, bool, int, float]]:
    members: list[tuple[str, bool, int, float]] = []
    if kind == "zip" or kind == "rar":
        with _open_zip(src, kind) as archive:
            for info in archive.infolist():
                mtime = time.mktime(info.date_time + (0, 0, -1)) if info.date_time else 0.0
                members.append((_member_path(info.filename), info.is_dir(), info.file_size or 0, mtime))
    elif kind == "tar":
        with tarfile.open(src) as archive:
            for info in archive.getmembers():
                if info.isfile() or info.isdir():
                    members.append((_tar_path(info.name), info.isdir(), info.size, float(info.mtime)))
    elif kind == "7z":
        with py7zr.SevenZipFile(src) as archive:
            for info in archive.list():
                mtime = info.creationtime.timestamp() if info.creationtime else 0.0
                members.append((_member_path(info.filename), info.is_directory, info.uncompressed or 0, mtime))
    return [m for m in members if m[0]]


def archive_entries(relpath: str, inner: str = "") -> list[dict]:
    return archive_entries_at(content_path(_resolve(relpath)), inner)


def archive_entries_at(src: Path, inner: str = "") -> list[dict]:
    kind = archive_kind(src.name) if src.is_file() else None
    if kind is None:
        raise ValueError("not a supported archive")
    prefix = inner.strip("/")
    prefix = f"{prefix}/" if prefix else ""
    children: dict[str, dict] = {}
    counts: dict[str, set] = {}
    for path, is_dir, size, mtime in _archive_members(src, kind):
        if not path.startswith(prefix) or path == prefix.rstrip("/"):
            continue
        head, sep, tail = path[len(prefix):].partition("/")
        if not head:
            continue
        if sep or is_dir:
            entry = children.setdefault(head, {"name": head, "is_dir": True, "size": 0, "modified": 0.0, "items": 0})
            entry["modified"] = max(entry["modified"], mtime)
            if sep and tail:
                counts.setdefault(head, set()).add(tail.split("/", 1)[0])
        else:
            children[head] = {"name": head, "is_dir": False, "size": size, "modified": mtime, "items": None}
    for name, kids in counts.items():
        children[name]["items"] = len(kids)
    entries = sorted(children.values(), key=lambda f: (not f["is_dir"], -f["modified"]))
    return entries


def archive_member_stream(relpath: str, inner: str):
    return archive_member_stream_at(content_path(_resolve(relpath)), inner)


def archive_member_stream_at(src: Path, inner: str):
    kind = archive_kind(src.name) if src.is_file() else None
    if kind is None:
        return None
    target = inner.strip("/")
    match = next((m for m in _archive_members(src, kind) if m[0] == target and not m[1]), None)
    if match is None:
        return None

    def chunks():
        if kind == "zip" or kind == "rar":
            with _open_zip(src, kind) as archive:
                inner_name = next(i.filename for i in archive.infolist() if _member_path(i.filename) == target)
                with archive.open(inner_name) as fh:
                    while chunk := fh.read(_CHUNK_BYTES):
                        yield chunk
        elif kind == "tar":
            with tarfile.open(src) as archive:
                info = next(i for i in archive.getmembers() if _tar_path(i.name) == target)
                fh = archive.extractfile(info)
                while chunk := fh.read(_CHUNK_BYTES):
                    yield chunk
        else:
            with py7zr.SevenZipFile(src) as archive:
                inner_name = next(i.filename for i in archive.list() if _member_path(i.filename) == target)
                unpacked = BytesIOFactory(max(match[2], 1))
                archive.extract(targets=[inner_name], factory=unpacked)
                buffer = unpacked.products[inner_name]
                buffer.seek(0)
                while chunk := buffer.read(_CHUNK_BYTES):
                    yield chunk

    return chunks(), Path(target).name, match[2] or None


def extract_entry(
    relpath: str,
    dest: Optional[str] = None,
    into_folder: bool = True,
    members: Optional[list[str]] = None,
    base: str = "",
) -> Optional[str]:
    entry = _resolve(relpath)
    src = content_path(entry)
    kind = archive_kind(src.name) if src.is_file() else None
    if kind is None:
        return None
    dest_dir = _resolve(dest) if dest else entry.parent
    if not dest_dir.is_dir():
        raise ValueError("destination is not a folder")
    out = dest_dir
    if into_folder:
        out = _dedup_target(dest_dir, _archive_stem(shared_links.visible_name(entry.name)) or "extracted")
        out.mkdir(parents=True)
    out_res = out.resolve()
    base_prefix = base.strip("/")
    base_prefix = f"{base_prefix}/" if base_prefix else ""
    selected = [m.strip("/") for m in members if m.strip("/")] if members else None

    def wanted(path: str) -> bool:
        return selected is None or any(path == s or path.startswith(f"{s}/") for s in selected)

    def out_path(path: str, is_dir: bool) -> Optional[Path]:
        rel = path[len(base_prefix):] if base_prefix and path.startswith(base_prefix) else path
        target = out / rel
        if not target.resolve().is_relative_to(out_res):
            return None
        if is_dir:
            return target
        target = target.with_name(shared_links.plain_name(target.name))
        return _dedup_target(target.parent, target.name) if target.exists() else target

    def place(path: str, is_dir: bool, opener) -> None:
        target = out_path(path, is_dir)
        if target is None:
            return
        if is_dir:
            target.mkdir(parents=True, exist_ok=True)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        with opener() as fh, target.open("wb") as o:
            shutil.copyfileobj(fh, o)

    if kind == "zip" or kind == "rar":
        with _open_zip(src, kind) as archive:
            for info in archive.infolist():
                path = _member_path(info.filename)
                if path and wanted(path):
                    place(path, info.is_dir(), lambda i=info: archive.open(i))
    elif kind == "tar":
        with tarfile.open(src) as archive:
            for info in archive.getmembers():
                path = _tar_path(info.name)
                if path and wanted(path) and (info.isfile() or info.isdir()):
                    place(path, info.isdir(), lambda i=info: archive.extractfile(i))
    else:
        with py7zr.SevenZipFile(src) as archive:
            names = [i.filename for i in archive.list()]
            targets = [n for n in names if wanted(_member_path(n))] if selected else None
            with tempfile.TemporaryDirectory(dir=str(dest_dir)) as tmp:
                if targets is None:
                    archive.extractall(path=tmp)
                else:
                    archive.extract(path=tmp, targets=targets)
                for child in sorted(Path(tmp).rglob("*")):
                    rel = child.relative_to(tmp).as_posix()
                    target = out_path(rel, child.is_dir())
                    if target is None:
                        continue
                    if child.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(child), str(target))
    return str(out.relative_to(_base().resolve())).replace("\\", "/") or "/"


def _children(folder: Path) -> list[tuple[Path, bool]]:
    try:
        with os.scandir(folder) as entries:
            return sorted((Path(entry.path), entry.is_dir(follow_symlinks=False)) for entry in entries)
    except OSError:
        return []


def _descendants(base: Path) -> Iterator[Path]:
    levels = [iter(_children(base))]
    while levels:
        found = next(levels[-1], None)
        if found is None:
            levels.pop()
            continue
        child, folder = found
        yield child
        if folder:
            levels.append(iter(_children(child)))


def search_entries(relpath: str, query: str, limit: int = 200) -> list[dict]:
    base = _resolve(relpath)
    needle = query.strip().lower()
    if not base.is_dir() or not needle:
        return []
    results = []
    for child in _descendants(base):
        if needle not in shared_links.visible_name(child.name).lower():
            continue
        relative = str(child.relative_to(base)).replace("\\", "/")
        results.append({**_entry_for(child), "name": shared_links.visible_name(relative), "file": relative})
        if len(results) >= limit:
            break
    return results
