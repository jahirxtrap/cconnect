"""Each project's temp shared folder, whose items are deleted when their UTC time comes."""

import asyncio
import os
import shutil
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from loguru import logger
from watchfiles import Change, watch

from core import paths
from core.db import Session
from core.models import TempItem
from services import settings_store

FOLDER = "temp"
ROLE = FOLDER
_DEBOUNCE_MS = 400
_RETRY = timedelta(minutes=5)

_followers: list[Callable[[], None]] = []


def _base() -> Path:
    return paths.SHARED_DIR.resolve()


def now() -> datetime:
    return datetime.now(UTC)


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def lifetime() -> timedelta:
    return timedelta(days=settings_store.get("temp_days"))


def _place(path: Path) -> Path:
    """An absolute path that does not follow its last part, so a link stands for itself."""
    return Path(os.path.normpath(path.parent.resolve() / path.name))


def is_folder(path: Path) -> bool:
    """Whether a folder is a project's real temp folder, directly inside its shared folder."""
    placed = _place(path)
    return placed.name == FOLDER and placed.parent.parent == _base() and placed.is_dir() and not placed.is_symlink()


def item_of(path: Path) -> Path | None:
    """The item a path belongs to, when it lies inside a project's temp folder."""
    try:
        parts = _place(path).relative_to(_base()).parts
    except ValueError:
        return None
    if len(parts) < 3 or parts[1] != FOLDER:
        return None
    item = _base().joinpath(*parts[:3])
    return item if is_folder(item.parent) else None


def _key(item: Path) -> str:
    return _place(item).relative_to(_base()).as_posix()


def _folders() -> list[Path]:
    base = _base()
    return [folder for folder in base.glob(f"*/{FOLDER}") if is_folder(folder)] if base.is_dir() else []


def _rows_in(session, folder: Path) -> list[TempItem]:
    prefix = f"{_key(folder)}/"
    rows = session.query(TempItem).filter(TempItem.path.startswith(prefix, autoescape=True)).all()
    return [row for row in rows if "/" not in row.path[len(prefix):]]


def track(folder: Path) -> dict[str, float]:
    """Records what a temp folder holds; when each item goes, in epoch seconds, by name."""
    if not is_folder(folder):
        return {}
    names = {entry.name for entry in folder.iterdir()}
    with Session() as session:
        rows = {row.path.rsplit("/", 1)[1]: row for row in _rows_in(session, folder)}
        for name, row in rows.items():
            if name not in names:
                session.delete(row)
        due = now() + lifetime()
        for name in names - rows.keys():
            rows[name] = TempItem(path=_key(folder / name), expires_at=due, chosen=False)
            session.add(rows[name])
        session.commit()
        expiries = {name: rows[name].expires_at.timestamp() for name in names}
    schedule()
    return expiries


def enter(item: Path, changed: bool = False) -> None:
    """An item that appeared gets the default time; one left to it moves on when its contents change."""
    if not os.path.lexists(item):
        forget(item)
        return
    key = _key(item)
    with Session() as session:
        row = session.get(TempItem, key)
        due = now() + lifetime()
        renewed = row is None or (changed and not row.chosen and row.expires_at < due)
        if row is None:
            session.add(TempItem(path=key, expires_at=due, chosen=False))
        elif renewed:
            row.expires_at = due
        session.commit()
    schedule()
    if renewed:
        _tell()


def forget(item: Path) -> None:
    key = _key(item)
    with Session() as session:
        session.query(TempItem).filter(
            (TempItem.path == key) | TempItem.path.startswith(f"{key}/", autoescape=True)
        ).delete(synchronize_session=False)
        session.commit()
    schedule()


def moved(source: Path, target: Path) -> None:
    """Keeps an item's time when it is renamed inside a temp folder; one taken out keeps no time."""
    old, new = item_of(source), item_of(target)
    if old is None or old != _place(source):
        if new is not None and new == _place(target):
            enter(new)
        return
    if new is None or new != _place(target):
        forget(old)
        return
    with Session() as session:
        row = session.get(TempItem, _key(old))
        if row is not None:
            session.add(TempItem(path=_key(new), expires_at=row.expires_at, chosen=row.chosen))
            session.delete(row)
            session.commit()
    schedule()


def expiry_of(item: Path) -> datetime | None:
    with Session() as session:
        row = session.get(TempItem, _key(item))
    return row.expires_at if row is not None else None


def holder_of(folder: Path) -> dict | None:
    """The item a folder lies in, by its Shared path, and when it goes with everything inside."""
    item = item_of(folder)
    if item is None:
        return None
    known = expiry_of(item)
    due = known.timestamp() if known is not None else track(item.parent).get(item.name)
    return {"path": _key(item), "expires_at": due} if due is not None else None


def follow(told: Callable[[], None]) -> None:
    """Calls `told` whenever an item's time changes, which no file change announces."""
    _followers.append(told)


def _tell() -> None:
    for told in _followers:
        told()


def set_expiry(item: Path, when: datetime) -> bool:
    """Sets when an item goes; refuses anything but a temp folder's item and a past time."""
    placed = _place(item)
    if item_of(placed) != placed or not os.path.lexists(placed):
        raise ValueError("not an item of a temp folder")
    if when <= now():
        raise ValueError("the time has already passed")
    key = _key(placed)
    with Session() as session:
        row = session.get(TempItem, key)
        if row is None:
            session.add(TempItem(path=key, expires_at=when, chosen=True))
        else:
            row.expires_at, row.chosen = when, True
        session.commit()
    schedule()
    _tell()
    return True


def _newest(path: Path) -> datetime:
    stamps = [path.lstat().st_mtime]
    if path.is_dir() and not path.is_symlink():
        stamps.extend(child.lstat().st_mtime for child in path.rglob("*"))
    return datetime.fromtimestamp(max(stamps), UTC)


def _delete(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def expire() -> None:
    """Deletes what is due, unless something inside an item left to the default changed within its time."""
    moment = now()
    with Session() as session:
        due = session.query(TempItem).filter(TempItem.expires_at <= moment).all()
    gone, later = [], {}
    for row in due:
        path = _base() / row.path
        try:
            if item_of(path) == path:
                if path.exists() and not row.chosen and (renewed := _newest(path) + lifetime()) > moment:
                    later[row.path] = renewed
                    continue
                _delete(path)
            gone.append(row.path)
        except OSError:
            later[row.path] = moment + _RETRY
    with Session() as session:
        items = session.query(TempItem)
        items.filter(TempItem.path.in_(gone)).delete(synchronize_session=False)
        for path, when in later.items():
            items.filter(TempItem.path == path).update({"expires_at": when}, synchronize_session=False)
        session.commit()
    if due:
        _tell()


def _next() -> datetime | None:
    with Session() as session:
        row = session.query(TempItem).order_by(TempItem.expires_at).first()
    return row.expires_at if row is not None else None


class _Keeper:
    """One alarm for the next item due and a watch on every temp folder, never polling."""

    def __init__(self):
        self._loop: asyncio.AbstractEventLoop | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._sweeping = asyncio.Lock()
        self._lock = threading.Lock()
        self._stop: threading.Event | None = None
        self._watched: tuple[str, ...] = ()

    async def start(self):
        self._loop = asyncio.get_running_loop()
        folders = await asyncio.to_thread(_folders)
        for folder in folders:
            await asyncio.to_thread(track, folder)
        await self._sweep()
        self._watch(folders)

    def stop(self):
        with self._lock:
            stop, self._stop = self._stop, None
        if stop is not None:
            stop.set()
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def ensure(self, folder: Path):
        folder.mkdir(exist_ok=True)
        if str(folder.resolve()) not in self._watched:
            self._watch(_folders())

    def schedule(self):
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._arm)

    def _arm(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        due = _next()
        if due is not None and self._loop is not None:
            self._timer = self._loop.call_later(max(0.0, (due - now()).total_seconds()), self._fire)

    def _fire(self):
        self._timer = None
        if self._loop is not None:
            self._loop.create_task(self._sweep())

    async def _sweep(self):
        async with self._sweeping:
            try:
                await asyncio.to_thread(expire)
            except Exception as exc:
                logger.warning(f"temp: sweep failed: {type(exc).__name__}: {exc}")
        self._arm()

    def _watch(self, folders: list[Path]):
        targets = tuple(sorted(str(folder.resolve()) for folder in folders))
        with self._lock:
            if targets == self._watched and self._stop is not None:
                return
            previous, self._stop = self._stop, threading.Event()
            self._watched = targets
            stop = self._stop
        if previous is not None:
            previous.set()
        if targets:
            threading.Thread(target=self._run, args=(targets, stop), name="temp-watch", daemon=True).start()

    def _run(self, targets: tuple[str, ...], stop: threading.Event):
        try:
            for changes in watch(
                *targets,
                watch_filter=None,
                debounce=_DEBOUNCE_MS,
                stop_event=stop,
                raise_interrupt=False,
                recursive=False,
                force_polling=False,
                ignore_permission_denied=True,
            ):
                touched: dict[Path, bool] = {}
                for change, path in changes:
                    item = item_of(Path(path))
                    if item is not None:
                        touched[item] = touched.get(item, False) or change == Change.modified
                for item, changed in touched.items():
                    enter(item, changed)
        except Exception as exc:
            logger.info(f"temp: the folders cannot be watched ({exc}); items are tracked when listed and at start")


keeper = _Keeper()


def schedule() -> None:
    keeper.schedule()
