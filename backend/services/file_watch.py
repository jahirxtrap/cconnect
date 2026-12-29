import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from watchfiles import Change, watch

_DEBOUNCE_MS = 400


def changes_in(
    *targets: Path | str,
    stop: threading.Event,
    only: Callable[[Change, str], bool] | None = None,
    recursive: bool = True,
    debounce: int = _DEBOUNCE_MS,
) -> Iterator[set[tuple[Change, str]]]:
    return watch(
        *targets,
        watch_filter=only,
        debounce=debounce,
        stop_event=stop,
        raise_interrupt=False,
        recursive=recursive,
        force_polling=False,
        ignore_permission_denied=True,
    )
