"""The supervisor's door: other processes leave a restart or stop flag and wake it at once."""

import secrets
import threading
from collections.abc import Callable
from contextlib import suppress
from multiprocessing.connection import Client, Listener
from pathlib import Path

from core import paths
from services import files

_FLAGS = {flag.name.encode(): flag for flag in (paths.RESTART_FLAG, paths.STOP_FLAG)}
_KEY_BYTES = 32
_LONGEST_ORDER = max(len(name) for name in _FLAGS)
_TAKEN = b"1"
_REFUSED = b"0"


def open_door(act: Callable[[Path], None]) -> Callable[[], None]:
    """Hands ``act`` each flag another process asks for; the result closes the door."""
    key = secrets.token_bytes(_KEY_BYTES)
    try:
        door = Listener(authkey=key)
    except OSError:
        return lambda: None
    try:
        paths.SUPERVISOR_DOOR_FILE.parent.mkdir(parents=True, exist_ok=True)
        paths.SUPERVISOR_DOOR_FILE.unlink(missing_ok=True)
        files.write_private(paths.SUPERVISOR_DOOR_FILE, f"{door.address}\n{key.hex()}\n")
    except OSError:
        door.close()
        return lambda: None

    def answer() -> None:
        while True:
            try:
                caller = door.accept()
            except OSError:
                return
            except Exception:
                continue
            with suppress(Exception), caller:
                flag = _FLAGS.get(caller.recv_bytes(_LONGEST_ORDER))
                if flag is not None:
                    act(flag)
                caller.send_bytes(_REFUSED if flag is None else _TAKEN)

    threading.Thread(target=answer, name="supervisor-door", daemon=True).start()

    def close() -> None:
        paths.SUPERVISOR_DOOR_FILE.unlink(missing_ok=True)
        with suppress(OSError):
            door.close()

    return close


def knock(flag: Path) -> None:
    """Leaves ``flag`` for the supervisor and wakes it, if it is listening."""
    flag.touch()
    with suppress(Exception):
        address, key = paths.SUPERVISOR_DOOR_FILE.read_text(encoding="utf-8").split()
        with Client(address, authkey=bytes.fromhex(key)) as door:
            door.send_bytes(flag.name.encode())
            door.recv_bytes(len(_TAKEN))
