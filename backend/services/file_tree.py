"""Where moved, copied and uploaded entries land: one rule for every place that holds files."""

from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import Protocol

KEEP = "keep"
REPLACE = "replace"
SKIP = "skip"

NO_NAMES = ("", ".", "..")
_ARRIVING = ".part"


def numbered(name: str) -> Iterator[str]:
    parsed = PurePosixPath(name)
    yield name
    index = 1
    while True:
        yield f"{parsed.stem} ({index}){parsed.suffix}"
        index += 1


def hidden(name: str) -> bool:
    return name.startswith(".")


def arriving_name(name: str) -> str:
    return f".{name}{_ARRIVING}"


def listable(name: str) -> bool:
    return name not in NO_NAMES and not (hidden(name) and name.endswith(_ARRIVING))


def valid_name(name: str) -> bool:
    return name not in NO_NAMES and "/" not in name and "\\" not in name


def ordered(entries: list[dict]) -> list[dict]:
    return sorted(entries, key=lambda entry: (not entry["is_dir"], -entry["modified"]))


class Tree[Node](Protocol):
    def name(self, node: Node) -> str: ...

    def parent(self, node: Node) -> Node: ...

    def label(self, node: Node) -> str: ...

    def child(self, folder: Node, name: str) -> Node: ...

    async def is_dir(self, node: Node) -> bool: ...

    async def children(self, folder: Node) -> list[Node]: ...

    async def taken(self, folder: Node, name: str) -> Node | None: ...

    async def free(self, folder: Node, name: str) -> Node: ...

    async def remove(self, node: Node) -> None: ...

    async def move(self, source: Node, target: Node) -> None: ...

    async def copy(self, source: Node, target: Node) -> None: ...

    async def prune(self, folder: Node) -> None: ...


async def clashes[Node](tree: Tree[Node], source: Node, folder: Node, prefix: str = "") -> list[str]:
    """Files that already exist at the destination; folders merge instead of clashing."""
    label = f"{prefix}{tree.label(source)}"
    taken = await tree.taken(folder, tree.name(source))
    if taken is None:
        return []
    if not (await tree.is_dir(source) and await tree.is_dir(taken)):
        return [label]
    found: list[str] = []
    for child in await tree.children(source):
        found.extend(await clashes(tree, child, taken, f"{label}/"))
    return found


async def place[Node](tree: Tree[Node], source: Node, folder: Node, policy: str, move: bool) -> bool:
    target = tree.child(folder, tree.name(source))
    if await tree.is_dir(source) and await tree.is_dir(target):
        for child in await tree.children(source):
            await place(tree, child, target, policy, move)
        if move:
            await tree.prune(source)
        return True
    taken = await tree.taken(folder, tree.name(source))
    if taken is not None:
        if policy == SKIP:
            return False
        if policy == REPLACE:
            await tree.remove(taken)
        else:
            target = await tree.free(folder, tree.name(source))
    await (tree.move(source, target) if move else tree.copy(source, target))
    return True


async def transfer_clashes[Node](tree: Tree[Node], sources: list[Node], folder: Node) -> list[str]:
    found: list[str] = []
    for source in sources:
        if tree.parent(source) != folder:
            found.extend(await clashes(tree, source, folder))
    return found


async def transfer[Node](tree: Tree[Node], sources: list[Node], folder: Node, policy: str, move: bool) -> int:
    done = 0
    for source in sources:
        if move and tree.parent(source) == folder:
            continue
        if await place(tree, source, folder, policy, move):
            done += 1
    return done
