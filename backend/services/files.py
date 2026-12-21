"""Path safety and the entry shape every file listing in the API answers with."""

import json
import os
from pathlib import Path
from typing import Any, BinaryIO, Protocol

PRIVATE_DIR = 0o700
PRIVATE_FILE = 0o600


class StoredStat(Protocol):
    st_size: int
    st_mtime: float
    st_mtime_ns: int


class StoredFile(Protocol):
    """A file to read wherever it is stored; a `Path` is one."""

    @property
    def name(self) -> str: ...

    def stat(self) -> StoredStat: ...

    def open(self, mode: str) -> BinaryIO: ...


def folder_key(path: str) -> str:
    """A folder spelled one way, so two spellings of it compare equal on this system."""
    return os.path.normcase(os.path.normpath(path))


def resolve(base: Path, relpath: str) -> Path:
    root = base.resolve()
    target = (root / relpath).resolve()
    if target != root and root not in target.parents:
        raise ValueError("path escapes the root")
    return target


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f".{path.name}.writing")
    try:
        staged.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(staged, path)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise


def write_private(path: Path, text: str) -> None:
    """Writes text only this user can read."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE), "w", encoding="utf-8") as handle:
        handle.write(text)


def count_children(path: Path) -> int:
    try:
        return sum(1 for child in path.iterdir() if not child.name.startswith("."))
    except OSError:
        return 0


def listed(name: str, is_dir: bool, size: int, modified: float, items: int = 0) -> dict:
    return {"name": name, "is_dir": is_dir, "size": 0 if is_dir else size, "modified": modified, "items": items}


def entry(path: Path, stat: os.stat_result, is_dir: bool, name: str = "") -> dict:
    return listed(name or path.name, is_dir, stat.st_size, stat.st_mtime, count_children(path) if is_dir else 0)
