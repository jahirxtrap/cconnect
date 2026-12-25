import json
import uuid
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any, Optional

from services import ssh_copy, ssh_files, ssh_hosts
from services.chat_delivery import NotDelivered, Order
from services.ssh import SshError

_COMMAND = "cconnect deliver"
_NOT_FOUND = 127
_UNKNOWN_COMMAND = 2
_BAD_GATEWAY = 502
_REASONS = {
    _NOT_FOUND: "{host} has no cconnect command, which a server with CConnect installed has.",
    _UNKNOWN_COMMAND: "The CConnect of {host} is too old to take messages from here; cconnect update brings it up to date.",
}


async def _brought(host_id: str, files: list[str]) -> tuple[Optional[str], list[str]]:
    if not files:
        return None, []
    folder = f"~/.cconnect-{uuid.uuid4().hex}"
    report = await ssh_copy.copy(host_id, ssh_copy.UPLOAD, files, folder)
    if report.failed:
        await _cleared(host_id, folder)
        raise NotDelivered(_BAD_GATEWAY, f"Could not be copied: {', '.join(report.failed)}.")
    return folder, report.landed


async def _cleared(host_id: str, folder: Optional[str]) -> None:
    if folder is None:
        return
    with suppress(SshError):
        async with ssh_files.session(host_id, True) as sftp:
            await sftp.rmtree(folder.removeprefix("~/"))


async def _told(running: ssh_hosts.Command) -> AsyncIterator[dict[str, Any]]:
    pending = ""
    async for chunk in running.chunks(ssh_hosts.STDOUT):
        *lines, pending = (pending + chunk).split("\n")
        for line in lines:
            if line.startswith("{"):
                yield json.loads(line)


async def deliveries(host: dict, order: Order, wait: bool) -> AsyncIterator[dict[str, Any]]:
    folder, files = await _brought(host["id"], order.files)
    running = ssh_hosts.Command(host["id"], _COMMAND)
    given = {**order.model_dump(exclude_none=True), "files": files, "wait": wait}
    heard = False
    try:
        await running.start(json.dumps(given))
        async for told in _told(running):
            if "success" in told:
                raise NotDelivered(told["status"], told["message"], (told.get("data") or {}).get("choices"))
            heard = True
            await _cleared(host["id"], folder)
            folder = None
            yield told
        if not heard:
            problem = "".join([chunk async for chunk in running.chunks(ssh_hosts.STDERR)]).strip()
            await running.ended()
            reason = _REASONS.get(running.exit_status, "{host} did not take the message: {problem}")
            raise NotDelivered(_BAD_GATEWAY, reason.format(host=host["name"], problem=problem))
    finally:
        running.stop()
        await _cleared(host["id"], folder)
