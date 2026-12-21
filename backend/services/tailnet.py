"""The machines of the server's tailnet, from the Tailscale CLI, and which of them run CConnect."""

import asyncio
import json
import shutil
import subprocess
from typing import Optional

import httpx2

from core.config import DEFAULT_PORT
from core.packages import NO_WINDOW

TAILSCALE = "tailscale"
_STATUS_SECONDS = 20
_PROBE_SECONDS = 2.5
_HEALTH = "/api/health"


def _status() -> Optional[dict]:
    executable = shutil.which(TAILSCALE)
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [executable, "status", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_STATUS_SECONDS, creationflags=NO_WINDOW,
        )
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def _machine(node: dict, own: bool) -> Optional[dict]:
    dns = str(node.get("DNSName") or "").rstrip(".")
    ipv4 = next((address for address in node.get("TailscaleIPs") or [] if "." in address), None)
    if not dns or ipv4 is None:
        return None
    return {
        "name": str(node.get("HostName") or dns.split(".")[0]),
        "dns": dns,
        "address": ipv4,
        "os": str(node.get("OS") or "").lower() or None,
        "online": own or node.get("Online") is True,
        "own": own,
        "cconnect": None,
    }


async def _cconnect(client: httpx2.AsyncClient, machine: dict) -> Optional[dict]:
    """The CConnect a machine serves, through tailscale serve or on the default port, if any."""
    for url in (f"https://{machine['dns']}", f"http://{machine['address']}:{DEFAULT_PORT}"):
        try:
            answer = await client.get(f"{url}{_HEALTH}")
            version = answer.json().get("data", {}).get("version")
        except (httpx2.HTTPError, ValueError, AttributeError):
            continue
        if isinstance(version, str):
            return {"url": url, "version": version}
    return None


async def machines() -> Optional[list[dict]]:
    """The tailnet's machines, this server first, or None when Tailscale is not installed or running."""
    status = await asyncio.to_thread(_status)
    if status is None:
        return None
    found = [item for item in [_machine(status.get("Self") or {}, True), *(_machine(node, False) for node in (status.get("Peer") or {}).values())] if item]
    async with httpx2.AsyncClient(timeout=_PROBE_SECONDS, follow_redirects=False) as client:
        probed = await asyncio.gather(*(_cconnect(client, item) if item["online"] and not item["own"] else asyncio.sleep(0) for item in found))
    for item, served in zip(found, probed):
        item["cconnect"] = served
    return sorted(found, key=lambda item: (not item["own"], not item["online"], item["name"].lower()))
