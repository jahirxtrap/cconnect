"""The cconnect commands that load the whole backend, each run in a process of its own."""

import argparse
import json
import os
import shutil
import sys
import time
from datetime import date, datetime

import httpx2
import psutil

from core import cli_manager, detached, paths, release, sdk, self_update, supervisor_door
from core.access import KEY_HEADER
from core.cli import (
    POLL_SECONDS,
    SECURITY_KEY_VAR,
    TOKEN_VAR,
    UPGRADED,
    abort,
    invocation,
    port_taken,
    print_rows,
    refuse_during_update,
    supervisor_of,
    tailscale_status,
)
from services import agent_registry, repo

_ANSWER_TIMEOUT = 10


def _connected_at(since: int) -> str:
    moment = datetime.fromtimestamp(since)
    return moment.strftime("%H:%M" if moment.date() == date.today() else "%Y-%m-%d %H:%M")


def _client_row(client: dict) -> tuple[str, str]:
    name = client["name"] or "Unknown device"
    details = [client["version"], client["address"], f"since {_connected_at(client['since'])}"]
    return name, ", ".join(filter(None, details))


def _print_clients() -> None:
    live = detached.runtime()
    if not live:
        abort("No backend is running.")
    token = os.environ.get(TOKEN_VAR)
    key = os.environ.get(SECURITY_KEY_VAR)
    try:
        answer = httpx2.get(
            f"http://127.0.0.1:{live['PORT']}/api/clients",
            headers={**({"Authorization": f"Bearer {token}"} if token else {}), **({KEY_HEADER: key} if key else {})},
            timeout=_ANSWER_TIMEOUT,
        )
        answer.raise_for_status()
    except httpx2.HTTPStatusError as exc:
        abort(f"the backend answered {exc.response.status_code} {exc.response.reason_phrase}.")
    except httpx2.HTTPError as exc:
        abort(f"the backend did not answer: {str(exc) or type(exc).__name__}")
    connected = answer.json()["data"]
    if not connected:
        print("No app is connected.")
        return
    print_rows([_client_row(client) for client in connected])


def _port_state(port: int) -> str:
    live = detached.runtime()
    if live and int(live.get("PORT") or 0) == port:
        return f"{port}, this backend (pid {live['PID']})"
    return f"{port}, taken by another program" if port_taken(port) else f"{port}, free"


def _doctor(port: int) -> None:
    system = cli_manager.system_cli()
    tools = agent_registry.node_tools()
    tailscale = (tailscale_status().get("BackendState") or "installed, not running") if shutil.which("tailscale") else None
    print_rows([
        ("Version", release.VERSION),
        ("Data", str(paths.DATA_DIR)),
        ("Claude CLI", f"{system} ({cli_manager.cli_version(system) or 'version unknown'})" if system else "not on PATH"),
        ("Bundled CLI", cli_manager.bundled_version() or "missing"),
        ("Agent SDK", sdk.installed_version() or "missing"),
        ("Node.js", " and ".join(tools) if tools else "node or npm missing, agents from npm cannot install"),
        ("Tailscale", tailscale or "not installed"),
        ("Port", _port_state(port)),
        ("Security key", "set" if os.environ.get(SECURITY_KEY_VAR) else f"not set, run {invocation()} key"),
    ])


def _upgrade_here() -> bool:
    if not paths.INSTALLED:
        paths.UPGRADE_FLAG.unlink(missing_ok=True)
        print("\n  This backend runs from a git checkout, which updates with git pull, not cconnect update.", flush=True)
        return False
    print("\n  Updating CConnect...", flush=True)
    result = repo.upgrade_in_place()
    paths.UPDATE_LOG_FILE.write_text(result["message"], encoding="utf-8")
    paths.UPGRADE_FLAG.unlink(missing_ok=True)
    if not result["ok"]:
        print(f"  The update failed. Log: {paths.UPDATE_LOG_FILE}", flush=True)
    elif result["changed"]:
        print(f"  Updated to {result['version']}. Starting the backend again.\n", flush=True)
    else:
        print(f"  CConnect is up to date ({result['version']}).\n", flush=True)
    return result["changed"]


def _update_through(live: dict[str, str], supervisor: psutil.Process) -> None:
    self_update.request(supervisor.pid)
    supervisor_door.knock(paths.RESTART_FLAG)
    print(f"The backend (pid {live['PID']}) stops, updates and starts again where it runs.")
    while self_update.upgrading():
        time.sleep(POLL_SECONDS)


def _update(plan: bool) -> None:
    if not paths.INSTALLED:
        abort("this is a git checkout, not an installed release: update it with git pull.")
    command = repo.upgrade_command()
    if plan:
        print(json.dumps({"command": command}))
        return
    refuse_during_update()
    print(f"Current version: {release.VERSION}")
    print("Checking for updates to latest version...")
    latest, problem = repo.released()
    if latest is None:
        abort(f"could not check for updates. {problem}")
    if not latest:
        print(f"CConnect is up to date ({release.VERSION})")
        return
    print(f"Updating to {latest}...")
    found = detached.runtime()
    live = found if detached.same_install(found) else {}
    supervisor = supervisor_of(live) if live else None
    if supervisor is not None:
        _update_through(live, supervisor)
        if repo.on_disk() != latest:
            abort(f"the update failed. Log: {paths.UPDATE_LOG_FILE}")
        print(f"CConnect updated to {latest}")
        return
    result = repo.upgrade_in_place()
    if not result["ok"]:
        if result["message"]:
            print(result["message"])
        abort("the update failed.")
    print(f"CConnect updated to {latest}")
    if live:
        print("The backend that is running keeps the old version until it restarts.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cconnect")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor").add_argument("--port", type=int, required=True)
    commands.add_parser("clients")
    commands.add_parser("update").add_argument("--plan", action="store_true")
    commands.add_parser("upgrade-here")
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "doctor":
        _doctor(args.port)
    elif args.command == "clients":
        _print_clients()
    elif args.command == "update":
        _update(args.plan)
    elif _upgrade_here():
        sys.exit(UPGRADED)


if __name__ == "__main__":
    main()
