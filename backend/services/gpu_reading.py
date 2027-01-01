from collections.abc import Callable, Iterable
from typing import NamedTuple, TypedDict

_FULL = 100.0


class Card(TypedDict):
    name: str
    percent: float
    mem_used: int
    mem_total: int
    mem_percent: float
    temp: float | None


class Share(TypedDict):
    gpu: float | None
    vram: int | None


class Reading(NamedTuple):
    card: Card | None = None
    share_of: Callable[[int], Share] | None = None


UNUSED: Share = {"gpu": None, "vram": None}


def card(name: str, percent: float, used: int, total: int, temp: float | None = None) -> Card:
    return {
        "name": name,
        "percent": min(round(percent, 1), _FULL),
        "mem_used": used,
        "mem_total": total,
        "mem_percent": round(used / total * 100, 1) if total else 0.0,
        "temp": temp,
    }


def share(busy: float, held: int, own_memory: bool) -> Share:
    gpu = min(round(busy, 1), _FULL)
    return {"gpu": gpu, "vram": held if own_memory else None} if gpu or held else UNUSED


def together(shares: Iterable[Share]) -> Share:
    used = [item for item in shares if item["gpu"] is not None]
    if not used:
        return UNUSED
    held = [item["vram"] for item in used if item["vram"] is not None]
    return {"gpu": min(sum(item["gpu"] for item in used), _FULL), "vram": sum(held) if held else None}
