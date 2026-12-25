import asyncio
from typing import Awaitable, Callable, Optional

from core.pinned_tools import ToolsError
from mcps.definition import Definition, reply
from services import cli_settings, databases, file_tree, public_tunnels, sessions, shared, ssh_copy, ssh_hosts, ssh_keys, vpns
from services.connections import hub
from services.ssh import DEFAULT_PORT, INVALID, MISSING, NOT_ALLOWED, NOT_KEY, PASSPHRASE, SshError

CAPABILITY = "connections"
GROUP = "connections"
GROUP_SUMMARY = "Reach the SSH hosts and VPNs of the app's Connections panel: run commands, copy files, open tunnels, add hosts."
PREFIXES = ("connection_", "ssh_")
LIST = "connection_list"
RUN = "ssh_run"
COPY = "ssh_copy"
MANAGE = "connection_manage"

ADD_HOST = "add_host"
EDIT_HOST = "edit_host"
REMOVE_HOST = "remove_host"
CREATE_KEY = "create_key"
ADD_VPN = "add_vpn"
CONNECT_VPN = "connect_vpn"
DISCONNECT_VPN = "disconnect_vpn"
OPEN_TUNNEL = "open_tunnel"
OPEN_PUBLIC_TUNNEL = "open_public_tunnel"
CLOSE_TUNNEL = "close_tunnel"
INSTALL_TOOLS = "install_tools"
ACTIONS = [
    ADD_HOST, EDIT_HOST, REMOVE_HOST, CREATE_KEY, ADD_VPN, CONNECT_VPN, DISCONNECT_VPN,
    OPEN_TUNNEL, OPEN_PUBLIC_TUNNEL, CLOSE_TUNNEL, INSTALL_TOOLS,
]
TOOLS = {tool.name: tool for tool in (vpns.TOOL, public_tunnels.TOOL)}

DEFAULT_TIMEOUT = 60
MAX_TIMEOUT = 600
LISTED_PATHS = 20
FAILURES = (SshError, vpns.VpnError, public_tunnels.TunnelError, ToolsError)

HOST = {"type": "string", "description": f"The host's id or name, from {LIST}."}

CONNECTION_LIST = Definition(
    LIST,
    "The SSH hosts, SSH keys, VPNs and open tunnels of the user's Connections panel, saved on the server: each host"
    " with its id, address, how it signs in, the VPN it goes through and whether the user lets you use it; each VPN"
    " with whether it is connected and the SOCKS5 proxy that reaches its network; each key with its public half."
    f" Call it first, to know which host to pass to {RUN}, {COPY} or {MANAGE}.",
)

SSH_RUN = Definition(
    RUN,
    "Run a command on one of the saved SSH hosts and wait for it: its exit status and the end of what it printed."
    " The server signs in with the host's own password or key, through its VPN when it has one, so it works where"
    " your shell has no credentials. Use it for remote work; a terminal the user watches is opened from the panel."
    f" To bring files or take them there, use {COPY}."
    " On a host that runs CConnect, `cconnect list chats`, `list projects` and `list accounts` tell what it has, and"
    ' `cconnect send "<chat>" "<message>" --from "<this chat>"` writes to one of its Claude chats and prints the answer;'
    " `cconnect send --help` tells how to start a new one and pick its project, account and model.",
    {
        "type": "object",
        "properties": {
            "host": HOST,
            "command": {"type": "string", "description": "The command line, run by the host's login shell."},
            "timeout": {"type": "integer", "description": f"Seconds to wait, {DEFAULT_TIMEOUT} by default and at most {MAX_TIMEOUT}."},
        },
        "required": ["host", "command"],
    },
)

SSH_COPY = Definition(
    COPY,
    "Copy files and whole folders between the server and one of the saved SSH hosts, whatever they hold and however"
    f" big they are: {ssh_copy.UPLOAD} takes them from the server to the host, {ssh_copy.DOWNLOAD} brings them from the"
    " host to the server. It signs in as ssh_run does, so it works where your shell has no credentials. A folder goes"
    " with everything inside, hidden files too, and joins the one of its name when there is one; links to folders are"
    " left out and named. When a file is already there nothing is copied and the answer names it, unless if_exists says"
    " what to do. It answers where each thing landed. To give the user a file of a host, bring it to the shared folder.",
    {
        "type": "object",
        "properties": {
            "host": HOST,
            "direction": {"type": "string", "enum": ssh_copy.DIRECTIONS},
            "paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Files and folders to copy, as the side that has them writes them: absolute, or ~/…; a relative"
                " one starts at the project on the server and at the user's home on the host.",
            },
            "folder": {"type": "string", "description": "The folder of the other side they go inside, written the same way and made when missing."},
            "name": {"type": "string", "description": "Name it takes there. Only with a single path."},
            "if_exists": {
                "type": "string",
                "enum": ssh_copy.POLICIES,
                "description": f"For the files already there: {file_tree.REPLACE} them, {file_tree.KEEP} both, the new one"
                f" with a number, or {file_tree.SKIP} them.",
            },
        },
        "required": ["host", "direction", "paths", "folder"],
    },
)

CONNECTION_MANAGE = Definition(
    MANAGE,
    "Change the user's Connections panel. add_host saves an SSH host on the server and edit_host changes one;"
    " remove_host deletes one; create_key makes an SSH key, or imports the private key in a file on the server, and"
    " answers its public half, to add to the host's ~/.ssh/authorized_keys; add_vpn saves a WireGuard VPN from its configuration; connect_vpn starts one and answers"
    " its SOCKS5 proxy, which reaches that network without changing the server's own (curl --proxy socks5h://…);"
    " disconnect_vpn stops it; open_tunnel opens a port on the server's loopback that reaches a port seen from a host;"
    " open_public_tunnel opens a web port of the server to the internet and answers its https address, which anyone who"
    " has it can visit, so only when the user asks for that; close_tunnel closes either one; install_tools downloads"
    " wireproxy, which the VPNs need, or cloudflared, which the public tunnels need.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ACTIONS},
            "host": {**HOST, "description": f"edit_host, remove_host and open_tunnel: the host's id or name, from {LIST}."},
            "name": {"type": "string", "description": "add_host and edit_host: the host's name; create_key and add_vpn: the new one's name."},
            "address": {"type": "string", "description": "add_host and edit_host: the address the server connects to."},
            "port": {"type": "integer", "description": f"add_host and edit_host: the SSH port, {DEFAULT_PORT} by default."},
            "user": {"type": "string", "description": "add_host and edit_host: the user it signs in as."},
            "password": {"type": "string", "description": "add_host and edit_host: the password it signs in with."},
            "key": {"type": "string", "description": f"add_host and edit_host: the id of the key it signs in with, from {LIST}."},
            "vpn": {"type": "string", "description": "add_host and edit_host: the VPN it goes through; connect_vpn and disconnect_vpn: the VPN's id or name."},
            "config": {"type": "string", "description": "add_vpn: the WireGuard configuration, an [Interface] and a [Peer]."},
            "path": {
                "type": "string",
                "description": "create_key: a private key file on the server to import instead of making one, such as"
                " ~/.ssh/id_ed25519. A key with a passphrase is imported by the user from the Connections panel.",
            },
            "target_host": {"type": "string", "description": "open_tunnel: the machine to reach as the host sees it, localhost by default."},
            "target_port": {"type": "integer", "description": "open_tunnel: the port to reach; open_public_tunnel: the server's port to open."},
            "local_port": {"type": "integer", "description": "open_tunnel: the port to open on the server, any free one when left out."},
            "tunnel": {"type": "string", "description": f"close_tunnel: the tunnel's id, from {LIST}."},
            "tool": {"type": "string", "enum": list(TOOLS), "description": "install_tools: the one to download."},
        },
        "required": ["action"],
    },
)


def needs_key(name: str, args: dict) -> bool:
    return name.startswith(PREFIXES)


def _failure(exc: Exception) -> str:
    if exc.reason == NOT_ALLOWED:
        return f"The user has not let Claude use {exc.detail}; they can allow it from its menu in the Connections panel."
    lacking = {vpns.TOOL_MISSING: vpns.WIREPROXY, public_tunnels.TOOL_MISSING: public_tunnels.CLOUDFLARED}.get(exc.reason)
    if lacking:
        return f"The server lacks {lacking}; {MANAGE} with {INSTALL_TOOLS} downloads it."
    if exc.reason == public_tunnels.OWN_PORT:
        return f"CConnect itself uses port {exc.detail}, which a public tunnel never opens."
    if exc.reason == public_tunnels.NOT_LISTENING:
        return f"Nothing listens on port {exc.detail} of the server; start what serves it first."
    if exc.reason == public_tunnels.LIMITED:
        return "Cloudflare gives this network no more addresses for now; try again in some minutes."
    if exc.reason == PASSPHRASE:
        return "That key has a passphrase; the user imports it from the Connections panel, where they type it."
    if exc.reason == NOT_KEY:
        return "That file holds no SSH private key."
    if exc.reason == ssh_copy.OUTSIDE:
        return f"The user lets Claude write only inside the working folders: {exc.detail}."
    return f"Failed ({exc.reason}){f': {exc.detail}' if exc.detail else ''}"


async def _answer(work: Callable[[], Awaitable[str | dict]]) -> dict:
    try:
        done = await work()
    except FAILURES as exc:
        return reply(_failure(exc), error=True)
    return done if isinstance(done, dict) else reply(done)


def _found(items: list[dict], given: str, kind: str) -> dict:
    wanted = given.strip().lower()
    match = next((item for item in items if item["id"].lower() == wanted), None) or next((item for item in items if item["name"].lower() == wanted), None)
    if match is None:
        raise SshError(MISSING, f"no {kind} named {given}")
    return match


def _host(given: str) -> dict:
    return _found(ssh_hosts.listed(), given, "SSH host")


def _vpn(given: str) -> dict:
    return _found(vpns.listed(), given, "VPN")


def _host_line(item: dict, vpn_names: dict[str, str], key_names: dict[str, str]) -> str:
    port = "" if item["port"] == DEFAULT_PORT else f":{item['port']}"
    sign_in = f"key {key_names.get(item['key_id'], item['key_id'])}" if item["key_id"] else "password"
    through = f", through VPN {vpn_names.get(item['vpn_id'], item['vpn_id'])}" if item["vpn_id"] else ""
    system = f", system {item['os']}" if item["os"] else ""
    allowed = "" if item["claude"] else ", the user has not let Claude use it"
    return f"- {item['name']} (id {item['id']}): {item['user']}@{item['host']}{port}, {sign_in}{system}{through}{allowed}"


def _vpn_line(item: dict) -> str:
    port = vpns.proxy_port(item["id"])
    state = f"connected, SOCKS5 proxy socks5h://127.0.0.1:{port}" if port else "not connected"
    allowed = "" if item["claude"] else ", the user has not let Claude use it"
    return f"- {item['name']} (id {item['id']}): {state}{allowed}"


def _public_line(item: dict) -> str:
    address = item["url"] or f"no address yet ({item['detail'] or 'connecting'})"
    return f"- {item['id']}: {address}, opens port {item['port']} of the server to the internet"


def _list_text() -> str:
    hosts, keys, saved = ssh_hosts.listed(), ssh_keys.listed(), vpns.listed()
    key_names = {item["id"]: item["name"] for item in keys}
    vpn_names = {item["id"]: item["name"] for item in saved}
    host_names = {item["id"]: item["name"] for item in hosts}
    lines = ["SSH hosts:", *([_host_line(item, vpn_names, key_names) for item in hosts] or ["- none saved"])]
    lines += ["SSH keys:", *([f"- {item['name']} (id {item['id']}): {item['public_key']}" for item in keys] or ["- none"])]
    lines += ["VPNs:", *([_vpn_line(item) for item in saved] or ["- none saved"])]
    tunnels = [
        *(_public_line(item) for item in public_tunnels.listed()),
        *(f"- {item['id']}: 127.0.0.1:{item['local']} reaches {item['host']}:{item['port']} through {host_names.get(item['host_id'], item['host_id'])}"
          for item in ssh_hosts.forwards()),
        *(f"- 127.0.0.1:{item['local']} reaches {item['host']}:{item['port']} through {item['via']}, for the database connection {item['name']}"
          for item in databases.tunnels()),
    ]
    lines += ["Open tunnels:", *(tunnels or ["- none"])]
    return "\n".join(lines)


def _run_text(result: dict) -> str:
    status = "timed out" if result["timed_out"] else f"exit status {result['exit_status']}"
    parts = [status]
    if result["stdout"]:
        parts.append(f"stdout:\n{result['stdout']}")
    if result["stderr"]:
        parts.append(f"stderr:\n{result['stderr']}")
    return "\n".join(parts)


def _paths(title: str, found: list[str]) -> list[str]:
    if not found:
        return []
    more = len(found) - LISTED_PATHS
    return [title, *(f"- {path}" for path in found[:LISTED_PATHS]), *([f"- and {more} more"] if more > 0 else [])]


def _copied(report: ssh_copy.Report, dest: str) -> dict:
    blocked = [
        *_paths("Nothing was copied: these are already there, and if_exists says what to do with them.", report.clashes),
        *_paths("Nothing was copied: each of these is a folder on one side and a file on the other, which is never replaced.", report.mismatched),
    ]
    if blocked:
        return reply("\n".join(blocked), error=True)
    lines = [
        *_paths(f"Copied {report.files} {'file' if report.files == 1 else 'files'}, {report.size:,} bytes, to {dest}:", report.landed),
        *_paths("Already there and left as they were:", report.skipped),
        *_paths("Left out, for being links to folders, broken links or not files:", report.passed),
        *_paths("Could not be copied:", report.failed),
    ]
    return reply("\n".join(lines) or f"Nothing was copied to {dest}.", error=bool(report.failed))


def _write_limits(cwd: str) -> Optional[list[str]]:
    """The folders Claude may write in, None when the user does not hold it to them."""
    if not cli_settings.get("block_outside_writes"):
        return None
    return [*([cwd] if cwd else []), str(shared.project_dir(sessions.project_key_for(cwd) if cwd else ""))]


def _allowed(item: dict) -> dict:
    if not item["claude"]:
        raise SshError(NOT_ALLOWED, item["name"])
    return item


def _guarded(fields: dict, reaches_new: bool) -> dict:
    """Refuses a host that would reach, or sign in like, one the user has not let Claude use."""
    if not reaches_new:
        return fields
    for other in ssh_hosts.listed():
        if other["claude"] or other["id"] == fields["id"]:
            continue
        same_key = bool(fields["key_id"]) and other["key_id"] == fields["key_id"]
        same_target = (other["host"].lower(), other["port"], other["user"]) == (fields["host"].lower(), int(fields["port"]), fields["user"])
        if same_key or same_target:
            raise SshError(NOT_ALLOWED, other["name"])
    return fields


def _host_fields(args: dict, current: Optional[dict]) -> dict:
    base = current or {}
    moved = current is not None and any(
        args.get(field) not in (None, "", base.get(saved)) for field, saved in (("address", "host"), ("port", "port"), ("user", "user"))
    )
    if moved and not args.get("password") and not args.get("key"):
        raise SshError(INVALID, "a new address, port or user needs its password or key")
    return _guarded(_fields(args, base), current is None or moved or bool(args.get("key")))


def _fields(args: dict, base: dict) -> dict:
    return {
        "id": base.get("id"),
        "name": args.get("name") or base.get("name") or "",
        "host": args.get("address") or base.get("host") or "",
        "port": args.get("port") or base.get("port") or DEFAULT_PORT,
        "user": args.get("user") or base.get("user") or "",
        "password": args.get("password"),
        "key_id": args.get("key") if "key" in args else base.get("key_id"),
        "vpn_id": _allowed(_vpn(args["vpn"]))["id"] if args.get("vpn") else base.get("vpn_id"),
        "claude": base.get("claude", True),
    }


def make_tools(context: dict) -> list:
    if CAPABILITY not in (context.get("capabilities") or ()):
        return []
    session_info = context.get("session_info")

    async def run_command(args: dict) -> str:
        host = await asyncio.to_thread(_host, str(args.get("host") or ""))
        timeout = min(max(int(args.get("timeout") or DEFAULT_TIMEOUT), 1), MAX_TIMEOUT)
        return _run_text(await ssh_hosts.run(host["id"], str(args.get("command") or ""), timeout))

    async def copy_files(args: dict) -> dict:
        direction, policy, name = (str(args.get(field) or "") for field in ("direction", "if_exists", "name"))
        given = [str(item) for item in args.get("paths") or []]
        if direction not in ssh_copy.DIRECTIONS:
            return reply(f"direction is one of {', '.join(ssh_copy.DIRECTIONS)}.", error=True)
        if policy and policy not in ssh_copy.POLICIES:
            return reply(f"if_exists is one of {', '.join(ssh_copy.POLICIES)}.", error=True)
        if not given:
            return reply("Pass at least one path.", error=True)
        if name and len(given) > 1:
            return reply("A name can only be given with a single path.", error=True)
        host = await asyncio.to_thread(_host, str(args.get("host") or ""))
        cwd = ((session_info() or {}).get("cwd") if session_info else None) or ""
        limits = await asyncio.to_thread(_write_limits, cwd)
        report = await ssh_copy.copy(host["id"], direction, given, str(args.get("folder") or ""), name, policy or None, cwd, limits)
        return _copied(report, host["name"] if direction == ssh_copy.UPLOAD else "the server")

    async def vpn_change(action: str, given: str) -> str:
        found = await asyncio.to_thread(_vpn, given)
        if action == DISCONNECT_VPN:
            await asyncio.to_thread(vpns.disconnect, found["id"])
            hub.changed()
            return f"Disconnected {found['name']}."
        if not found["claude"]:
            raise SshError(NOT_ALLOWED, found["name"])
        port = await asyncio.to_thread(vpns.connect, found["id"])
        hub.changed()
        return f"Connected {found['name']}; its network is reached through the SOCKS5 proxy socks5h://127.0.0.1:{port}."

    async def manage(args: dict) -> str:
        action = str(args.get("action") or "")
        if action == ADD_HOST:
            saved = await asyncio.to_thread(ssh_hosts.save, _host_fields(args, None))
            return f"Saved {saved['name']} (id {saved['id']}); the user sees it in the Connections panel."
        if action == EDIT_HOST:
            current = _allowed(await asyncio.to_thread(_host, str(args.get("host") or "")))
            saved = await asyncio.to_thread(ssh_hosts.save, _host_fields(args, current))
            return f"Saved {saved['name']}."
        if action == REMOVE_HOST:
            found = _allowed(await asyncio.to_thread(_host, str(args.get("host") or "")))
            await asyncio.to_thread(ssh_hosts.remove, found["id"])
            return f"Removed {found['name']}."
        if action == CREATE_KEY:
            name, path = str(args.get("name") or ""), str(args.get("path") or "")
            made = await asyncio.to_thread(lambda: ssh_keys.import_key(name, path=path) if path.strip() else ssh_keys.create(name))
            hub.changed()
            done = "Imported" if path.strip() else "Created"
            return f"{done} the key {made['name']} (id {made['id']}). Its public half, for the host's ~/.ssh/authorized_keys:\n{made['public_key']}"
        if action == ADD_VPN:
            made = await asyncio.to_thread(vpns.add, str(args.get("name") or ""), str(args.get("config") or ""), True)
            hub.changed()
            return f"Saved the VPN {made['name']} (id {made['id']}); connect_vpn starts it."
        if action in (CONNECT_VPN, DISCONNECT_VPN):
            return await vpn_change(action, str(args.get("vpn") or ""))
        if action == OPEN_TUNNEL:
            found = await asyncio.to_thread(_host, str(args.get("host") or ""))
            made = await ssh_hosts.forward(found["id"], str(args.get("target_host") or ""), int(args.get("target_port") or 0), int(args.get("local_port") or 0), ssh_hosts.CLAUDE)
            return f"Opened tunnel {made['id']}: 127.0.0.1:{made['local']} on the server reaches {made['host']}:{made['port']} from {found['name']}."
        if action == OPEN_PUBLIC_TUNNEL:
            made = await public_tunnels.open_tunnel(int(args.get("target_port") or 0), ssh_hosts.CLAUDE)
            ready = await public_tunnels.ready_tunnel(made["id"])
            if ready is None:
                return "The tunnel was closed before it had an address."
            return f"Opened a public tunnel:\n{_public_line(ready)}"
        if action == CLOSE_TUNNEL:
            tunnel = str(args.get("tunnel") or "")
            closed = await public_tunnels.close_tunnel(tunnel) or await asyncio.to_thread(ssh_hosts.close_forward, tunnel)
            return "Closed the tunnel." if closed else f"No tunnel with that id; {LIST} shows the open ones."
        if action == INSTALL_TOOLS:
            tool = TOOLS.get(str(args.get("tool") or ""))
            if tool is None:
                return f"tool is one of {', '.join(TOOLS)}."
            await hub.install(tool)
            return f"Installed {tool.name} on the server."
        return f"action is one of {', '.join(ACTIONS)}."

    @CONNECTION_LIST
    async def connection_list(args):
        return await _answer(lambda: asyncio.to_thread(_list_text))

    @SSH_RUN
    async def ssh_run(args):
        return await _answer(lambda: run_command(args))

    @SSH_COPY
    async def ssh_copy_files(args):
        return await _answer(lambda: copy_files(args))

    @CONNECTION_MANAGE
    async def connection_manage(args):
        return await _answer(lambda: manage(args))

    return [connection_list, ssh_run, ssh_copy_files, connection_manage]
