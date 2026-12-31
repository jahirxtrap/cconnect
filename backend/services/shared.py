"""File serving from the shared drop folder (PC <-> phone), with subfolders."""

import asyncio
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Generator, Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from core import paths
from services import archives, file_tree, files, shared_links, temp

DEVICES_FOLDER = "devices"
DEVICES_ROLE = "devices"
HOSTS_FOLDER = "hosts"
HOSTS_ROLE = "hosts"
GENERATIONS_FOLDER = "generations"
GENERATIONS_ROLE = "generations"
DATABASES_FOLDER = "databases"
DATABASES_ROLE = "databases"
UPLOADS_FOLDER = "uploads"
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


def new_name(name: str) -> str:
    return shared_links.plain_name(local_name(name) if sys.platform == "win32" else name)


def _new_path(relpath: str) -> str:
    return "/".join(part if part in file_tree.NO_NAMES else new_name(part) for part in relpath.split("/"))


def dated_file(folder: Path, base: str, extension: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{base}-{datetime.now().strftime(_STAMP)}.{extension}"


def relative(target: Path) -> str:
    return shared_links.visible_name(target.resolve().relative_to(_base().resolve()).as_posix())


def project_dir(project_key: str) -> Path:
    """Where a project's shared files live; the root itself when there is no project."""
    base = _base()
    if not project_key:
        return base
    target = base / project_key
    target.mkdir(parents=True, exist_ok=True)
    temp.keeper.ensure(target / temp.FOLDER)
    return target


def find(folder: Path, name: str) -> Path | None:
    """Whatever already answers to a name, in whichever of its two forms is on disk."""
    shown = shared_links.visible_name(name)
    return next((form for form in (folder / shown, folder / shared_links.link_name(shown)) if form.exists()), None)


def _resolve(relpath: str) -> Path:
    path = files.resolve(_base(), relpath)
    return find(path.parent, path.name) or path


def _role_of(path: Path) -> str | None:
    """What a folder is for, when CConnect itself fills it: in the root or in a project's folder."""
    return _ROLES.get(path.name) if _base() in (path.parent, path.parent.parent) and path.is_dir() else None


def _entry_for(path: Path) -> dict:
    if not shared_links.is_link(path.name):
        return {**files.entry(path, path.stat(), path.is_dir()), "role": _role_of(path)}
    content = content_path(path)
    stat = (content or path).stat()
    return {
        **files.entry(content or path, stat, False, shared_links.visible_name(path.name)),
        "size": stat.st_size if content else 0,
        "arrived": path.stat().st_mtime,
        "link": str(shared_links.target_of(path) or ""),
        "missing": content is None,
    }


def content_path(path: Path) -> Path | None:
    """What a path holds: the file a reference points at, or nothing when it is broken."""
    if not shared_links.is_link(path.name):
        return path
    target = shared_links.target_of(path)
    return target if target and target.is_file() and not shared_links.is_link(target.name) else None


def _shown(path: Path) -> bool:
    return file_tree.listable(path.name) and (not shared_links.is_link(path.name) or find(path.parent, path.name) == path)


def list_entries(relpath: str = "") -> list[dict]:
    target = _resolve(relpath)
    if not target.is_dir():
        raise ValueError("not a directory")
    expiries = temp.track(target) if temp.is_folder(target) else {}
    return file_tree.ordered(
        [{**_entry_for(e), "expires_at": expiries.get(e.name)} for e in target.iterdir() if _shown(e)]
    )


def role_at(relpath: str) -> str | None:
    return _role_of(_resolve(relpath))


def located(relpath: str) -> Path:
    """Where a Shared path lives on this machine."""
    return _resolve(relpath)


def resolve_file(relpath: str) -> Path | None:
    """A file by the name it shows: a reference answers to its name with or without `.ccref`, and a broken one is missing."""
    path = _resolve(relpath)
    return content_path(path) if path.is_file() else None


def inside(path: Path) -> bool:
    return path.expanduser().resolve().is_relative_to(_base().resolve())


def visible_of(relpath: str) -> str:
    return shared_links.visible_name(_resolve(relpath).name)


def _held(relpath: str) -> Path:
    path = _resolve(relpath)
    return content_path(path) or path


def absolute_paths(relpaths: list[str]) -> list[str]:
    return [str(_held(rel)) for rel in relpaths]


def create_link(source: str, dest: str = "", name: str = "", replace: bool = False) -> str:
    """Point at a file from the shared folder instead of copying it in."""
    origin = Path(source).expanduser()
    if not origin.is_file():
        raise ValueError("no such file")
    named = name.strip() or origin.name
    if not file_tree.valid_name(named):
        raise ValueError("invalid name")
    if inside(origin):
        return relative(origin)
    dest_dir = _resolve(dest)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if not dest_dir.is_dir():
        raise ValueError("destination is not a folder")
    shown = new_name(named)
    if not replace:
        target = _dedup_target(dest_dir, shared_links.link_name(shown))
    else:
        taken = find(dest_dir, shown)
        if taken is not None and not taken.is_dir():
            taken.unlink()
        target = dest_dir / shared_links.link_name(shown)
    shared_links.write(target, origin.resolve())
    return relative(target)


def copy_in(source: Path, folder: Path, name: str) -> Path:
    if name in file_tree.NO_NAMES or (folder / name).parent != folder:
        raise ValueError("invalid name")
    taken, target = find(folder, name), folder / name
    if taken is not None and taken.samefile(source):
        return taken
    content = (content_path(source) if inside(source) else None) or source
    if taken == target:
        shutil.copy2(content, target)
        return target
    staged = folder / file_tree.arriving_name(name)
    try:
        shutil.copy2(content, staged)
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    if taken is not None:
        taken.unlink()
    return target


def materialize(relpath: str) -> str | None:
    """Turn a reference into a real copy, under the name it was showing."""
    path = _resolve(relpath)
    if not path.is_file() or not shared_links.is_link(path.name):
        return None
    origin = content_path(path)
    if origin is None:
        raise ValueError("the file it points at is gone")
    return relative(copy_in(origin, path.parent, shared_links.visible_name(path.name)))


async def save_upload(relpath: str, chunks, policy: str = file_tree.KEEP) -> str:
    path = _resolve(_new_path(relpath))
    if path == _base().resolve() or path.is_dir():
        raise ValueError("invalid destination")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if policy == file_tree.REPLACE:
            path.unlink()
        elif policy == file_tree.SKIP:
            return relative(path)
    with arriving(path.parent, path.name) as (landed, handle):
        async for chunk in chunks:
            handle.write(chunk)
    return relative(landed)


def attach(source: Path, project_key: str) -> str:
    if inside(source):
        return relative(source)
    folder = project_dir(project_key) / UPLOADS_FOLDER
    folder.mkdir(exist_ok=True)
    with source.open("rb") as origin, arriving(folder, source.name) as (landed, handle):
        shutil.copyfileobj(origin, handle)
    return relative(landed)


def create_folder(relpath: str) -> None:
    path = _resolve(_new_path(relpath))
    if path == _base().resolve():
        raise ValueError("invalid folder name")
    if path.exists():
        raise ValueError("already exists")
    path.mkdir(parents=True)


def rename_entry(relpath: str, name: str) -> bool:
    if not file_tree.valid_name(name):
        raise ValueError("invalid name")
    shown = new_name(name)
    path = _resolve(relpath)
    if path == _base().resolve():
        raise ValueError("cannot rename the shared root")
    if not path.exists():
        return False
    taken = find(path.parent, shown)
    if taken is not None and taken != path:
        raise ValueError("already exists")
    renamed = path.with_name(shared_links.link_name(shown) if shared_links.is_link(path.name) else shown)
    path.rename(renamed)
    temp.moved(path, renamed)
    return True


def _candidates(dest_dir: Path, name: str) -> Iterator[Path]:
    return (dest_dir / candidate for candidate in file_tree.numbered(name))


def _dedup_target(dest_dir: Path, name: str) -> Path:
    free = next(c for c in _candidates(dest_dir, shared_links.visible_name(name)) if find(dest_dir, c.name) is None)
    return free.with_name(shared_links.link_name(free.name)) if shared_links.is_link(name) else free


@contextmanager
def arriving(dest_dir: Path, name: str) -> Generator[tuple[Path, BinaryIO]]:
    """A free name in a folder and the hidden file that takes it once everything has arrived."""
    path = _reserve_target(dest_dir, shared_links.plain_name(name))
    tmp = path.with_name(file_tree.arriving_name(path.name))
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
        if find(dest_dir, target.name) is not None:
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

    async def taken(self, folder: Path, name: str) -> Path | None:
        return find(folder, name)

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
        while (form := find(path.parent, path.name)) is not None:
            form.unlink()
    else:
        return False
    if temp.item_of(path) == path:
        temp.forget(path)
    return True


def capabilities() -> dict:
    return {"compress_formats": archives.made_formats(), "password_formats": list(archives.LOCKABLE)}


def compress_entries(relpaths: list[str], fmt: str = "zip", name: str | None = None, password: str | None = None) -> str | None:
    if fmt not in archives.made_formats():
        raise ValueError("unsupported format")
    sources = [p for p in (_resolve(rel) for rel in relpaths) if p.exists() and p != _base().resolve()]
    if not sources:
        return None
    base_name = (name or "").strip()
    if "/" in base_name or "\\" in base_name or base_name.startswith("."):
        raise ValueError("invalid name")
    parent = sources[0].parent
    if not base_name:
        base_name = Path(shared_links.visible_name(sources[0].name)).stem if len(sources) == 1 else parent.name or "shared"
    target = _dedup_target(parent, base_name + archives.MADE[fmt])
    with tempfile.TemporaryDirectory(dir=parent, prefix=".archive-", ignore_cleanup_errors=True) as staging:
        packed = [
            (_as_shown(src, Path(staging)) if src.is_dir() else content, shared_links.visible_name(src.name))
            for src in sources
            if (content := content_path(src)) is not None
        ]
        if not packed:
            return None
        archives.pack(target, packed, fmt, password)
    return relative(target)


def _as_shown(folder: Path, staging: Path) -> Path:
    if not any(shared_links.is_link(name) for _, _, names in os.walk(folder) for name in names):
        return folder

    def place(source: str, target: str) -> None:
        found = Path(source)
        if _shown(found) and (content := content_path(found)) is not None:
            archives.staged(content, Path(target).with_name(shared_links.visible_name(found.name)))

    return Path(shutil.copytree(folder, Path(tempfile.mkdtemp(dir=staging), folder.name), copy_function=place))


def archive_at(relpath: str) -> Path:
    return _held(relpath)


def extract_entry(
    relpath: str,
    dest: str | None = None,
    into_folder: bool = True,
    members: list[str] | None = None,
    base: str = "",
    password: str | None = None,
) -> str | None:
    entry, src = _resolve(relpath), resolve_file(relpath)
    if src is None or archives.kind_of(src) is None:
        return None
    dest_dir = _resolve(dest) if dest else entry.parent
    if not dest_dir.is_dir():
        raise ValueError("destination is not a folder")
    inside = base.strip("/")
    chosen = [name.strip("/") for name in members or [] if name.strip("/")] or None
    with tempfile.TemporaryDirectory(dir=dest_dir, prefix=".extract-", ignore_cleanup_errors=True) as staging:
        unpacked = Path(staging)
        archives.unpack(src, unpacked, chosen, password)
        out = _dedup_target(dest_dir, archives.stem_of(shared_links.visible_name(entry.name)) or "extracted") if into_folder else dest_dir
        out.mkdir(parents=True, exist_ok=True)
        _place_unpacked(unpacked / inside, out)
    return relative(out)


def _place_unpacked(source: Path, out: Path) -> None:
    """Moves what an archive held next to what is already there, never through a link it brought."""
    for folder, folders, names in os.walk(source):
        here = out / Path(folder).relative_to(source)
        here.mkdir(parents=True, exist_ok=True)
        folders[:] = [name for name in folders if not paths.is_link(Path(folder, name))]
        for name in names:
            found = Path(folder, name)
            if paths.is_link(found):
                continue
            target = here / shared_links.plain_name(name)
            shutil.move(found, _dedup_target(here, target.name) if target.exists() else target)


def _children(folder: Path, hidden: bool) -> list[tuple[Path, bool]]:
    try:
        with os.scandir(folder) as entries:
            return sorted(
                (Path(entry.path), entry.is_dir(follow_symlinks=False))
                for entry in entries
                if file_tree.listable(entry.name) and (hidden or not file_tree.hidden(entry.name))
            )
    except OSError:
        return []


def _descendants(base: Path, hidden: bool) -> Iterator[Path]:
    levels = [iter(_children(base, hidden))]
    while levels:
        found = next(levels[-1], None)
        if found is None:
            levels.pop()
            continue
        child, folder = found
        yield child
        if folder:
            levels.append(iter(_children(child, hidden)))


def search_entries(relpath: str, query: str, hidden: bool, limit: int = 200) -> list[dict]:
    base = _resolve(relpath)
    needle = query.strip().lower()
    if not base.is_dir() or not needle:
        return []
    results = []
    for child in _descendants(base, hidden):
        if needle not in shared_links.visible_name(child.name).lower() or not _shown(child):
            continue
        results.append({**_entry_for(child), "name": shared_links.visible_name(child.relative_to(base).as_posix())})
        if len(results) >= limit:
            break
    return results
