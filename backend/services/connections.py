"""The Connections panel's state, pushed to every viewer: tailnet, VPNs, SSH, tunnels and ports."""

import asyncio
from typing import Optional

from core.pinned_tools import PinnedTool
from services import databases, public_tunnels, server_ports, ssh_hosts, ssh_keys, tailnet, vpns

SSH = "ssh"
DATABASE = "database"
PUBLIC = "public"


class Hub:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._machines: Optional[list[dict]] = None
        self._system: list[dict] = []
        self._ports: list[dict] = []
        self._ports_read: Optional[asyncio.Task] = None
        self._scanned = False
        self._installing: set[str] = set()
        self._install_turn = asyncio.Lock()
        self._pending = False

    async def _scan(self) -> None:
        """Reads what the server cannot watch, the tailnet, the system's VPNs and the ports, once per opening."""
        await self.read_ports()
        self._machines = await tailnet.machines()
        self._system = await asyncio.to_thread(vpns.system)
        self._scanned = True
        self._publish()

    async def read_ports(self) -> None:
        found = await server_ports.listed()
        if found != self._ports:
            self._ports = found
            self._publish()

    def _reread_ports(self) -> None:
        if self._subscribers and (self._ports_read is None or self._ports_read.done()):
            self._ports_read = asyncio.get_running_loop().create_task(self.read_ports())

    def programs_changed(self) -> None:
        """Reads the ports again, from any thread, when a program may have come or gone while someone looks."""
        if self._loop is not None and self._subscribers:
            self._loop.call_soon_threadsafe(self._reread_ports)

    def _tool(self, tool: PinnedTool) -> dict:
        return {**tool.status(), "installing": tool.name in self._installing}

    def _tunnels(self) -> list[dict]:
        return [
            *({"kind": PUBLIC, **item} for item in public_tunnels.listed()),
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
            "tools": self._tool(vpns.TOOL),
            "tunnel_tools": self._tool(public_tunnels.TOOL),
            "hosts": ssh_hosts.listed(),
            "keys": ssh_keys.listed(),
            "tunnels": self._tunnels(),
            "ports": self._ports,
        }

    async def state(self) -> dict:
        self._loop = asyncio.get_running_loop()
        if not self._scanned:
            await self._scan()
        return self.snapshot()

    def subscribe(self) -> asyncio.Queue:
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        if self._subscribers:
            self._reread_ports()
        else:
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

    async def install(self, tool: PinnedTool) -> None:
        async with self._install_turn:
            self._installing.add(tool.name)
            self._publish()
            try:
                await asyncio.to_thread(tool.install)
            finally:
                self._installing.discard(tool.name)
                self._publish()


hub = Hub()
