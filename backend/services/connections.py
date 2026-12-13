"""The Connections panel's state, pushed to every viewer: tailnet, VPNs, SSH hosts and keys, tunnels."""

import asyncio
from typing import Optional

from services import databases, ssh_hosts, ssh_keys, tailnet, vpns

SSH = "ssh"
DATABASE = "database"


class Hub:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._machines: Optional[list[dict]] = None
        self._system: list[dict] = []
        self._scanned = False
        self._installing = False
        self._pending = False

    async def _scan(self) -> None:
        """Reads what the server cannot watch, the tailnet and the system's VPNs, once per opening."""
        self._machines = await tailnet.machines()
        self._system = await asyncio.to_thread(vpns.system)
        self._scanned = True
        self._publish()

    def _tunnels(self) -> list[dict]:
        return [
            *({"kind": SSH, **item} for item in ssh_hosts.forwards()),
            *({"kind": DATABASE, "id": item["connection"], **item} for item in databases.tunnels()),
        ]

    def snapshot(self) -> dict:
        return {
            "type": "state",
            "scanned": self._scanned,
            "tailnet": self._machines,
            "vpns": vpns.listed(),
            "system_vpns": self._system,
            "tools": {**vpns.tools(), "installing": self._installing},
            "hosts": ssh_hosts.listed(),
            "keys": ssh_keys.listed(),
            "tunnels": self._tunnels(),
        }

    async def state(self) -> dict:
        self._loop = asyncio.get_running_loop()
        if not self._scanned:
            await self._scan()
        return self.snapshot()

    def subscribe(self) -> asyncio.Queue:
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        if not self._subscribers:
            self._scanned = False
            self._loop.create_task(self._scan())
        self._subscribers.add(queue)
        queue.put_nowait(self.snapshot())
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def _publish(self) -> None:
        self._pending = False
        if not self._subscribers:
            return
        snapshot = self.snapshot()
        for queue in self._subscribers:
            queue.put_nowait(snapshot)

    def changed(self) -> None:
        """Pushes the state again, from any thread, once however many changes come together."""
        if self._loop is None or self._pending:
            return
        self._pending = True
        self._loop.call_soon_threadsafe(self._publish)

    async def install_tools(self) -> None:
        self._installing = True
        self._publish()
        try:
            await asyncio.to_thread(vpns.install_tools)
        finally:
            self._installing = False
            self._publish()


hub = Hub()
