"""The cconnect commands that load the whole backend, each run in a process of its own."""

import argparse
import json
import os
import shutil
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Optional
from urllib.parse import urlencode

import httpx2
import psutil

from core import cli_manager, detached, paths, release, sdk, self_update, supervisor_door
from core.access import KEY_HEADER
from core.cli import (
    POLL_SECONDS,
    SECURITY_KEY_VAR,
    TOKEN_VAR,
    TOOLS_MODULE,
    UPGRADED,
    abort,
    add_chat_commands,
    invocation,
    port_taken,
    print_rows,
    refuse_during_update,
    supervisor_of,
    tailscale_status,
)
from services import agent_registry, repo
from services.cross_messages import choice_line

_ANSWER_TIMEOUT = 10
_MESSAGES = "/peers/messages"


def _connected_at(since: int) -> str:
    moment = datetime.fromtimestamp(since)
    return moment.strftime("%H:%M" if moment.date() == date.today() else "%Y-%m-%d %H:%M")


def _client_row(client: dict) -> tuple[str, str]:
    name = client["name"] or "Unknown device"
    details = [client["version"], client["address"], f"since {_connected_at(client['since'])}"]
    return name, ", ".join(filter(None, details))


@contextmanager
def _backend(timeout: Optional[float]) -> Iterator[httpx2.Client]:
    live = detached.runtime()
    if not live:
        abort("No backend is running.")
    token = os.environ.get(TOKEN_VAR)
    key = os.environ.get(SECURITY_KEY_VAR)
    headers = {**({"Authorization": f"Bearer {token}"} if token else {}), **({KEY_HEADER: key} if key else {})}
    try:
        with httpx2.Client(base_url=f"http://127.0.0.1:{live['PORT']}/api", headers=headers, timeout=timeout) as client:
            yield client
    except httpx2.HTTPError as exc:
        abort(f"the backend did not answer: {str(exc) or type(exc).__name__}")


def _ask_backend(method: str, path: str, body: Optional[dict] = None, timeout: Optional[float] = _ANSWER_TIMEOUT) -> httpx2.Response:
    """The running backend's answer to a route, as the owner of this machine asks it."""
    with _backend(timeout) as client:
        return client.request(method, path, json=body)


def _refused(answer: httpx2.Response) -> None:
    """Stop with what the backend says it cannot do, and the names it offers instead."""
    try:
        told = answer.json()
    except ValueError:
        told = {}
    reason = told.get("message") or f"the backend answered {answer.status_code} {answer.reason_phrase}."
    abort("\n".join([reason, *map(choice_line, (told.get("data") or {}).get("choices") or [])]))


def _data_of(path: str, **params: str) -> Any:
    query = urlencode({name: value for name, value in params.items() if value})
    answer = _ask_backend("GET", f"{path}?{query}" if query else path)
    if answer.is_error:
        _refused(answer)
    return answer.json()["data"]


def _print_list(args: argparse.Namespace) -> None:
    if args.what == "accounts":
        items = [
            {"name": item["label"], "id": item["id"], "default": item["id"] == found["default"], "signed_in": item["logged_in"]}
            for found in [_data_of("/accounts")] for item in found["accounts"]
        ]
    else:
        items = _data_of("/peers", project=args.project)[args.what]
    if args.json:
        print(json.dumps(items, ensure_ascii=False))
    elif not items:
        print(f"No {args.what}.")
    elif args.what == "accounts":
        for item in items:
            notes = [f"id {item['id']}", "the default one" if item["default"] else "", "" if item["signed_in"] else "not signed in"]
            print(f"- {item['name']}: {', '.join(note for note in notes if note)}")
    else:
        print("\n".join(choice_line(item) for item in items))


def _send(args: argparse.Namespace) -> None:
    text = args.chat if args.new else args.text
    if text == "-" or not text and not sys.stdin.isatty():
        text = sys.stdin.read()
    if not text.strip():
        abort("There is no message to send.")
    answer = _ask_backend("POST", _MESSAGES, {
        "text": text,
        "files": [os.path.abspath(path) for path in args.file],
        "chat": None if args.new else args.chat,
        "project": args.project or None,
        "sender": args.sender or None,
        "account": args.account or None,
        "model": args.model or None,
        "effort": args.effort or None,
        "permission_mode": args.permission_mode or None,
        "wait": not args.no_wait,
    }, timeout=None)
    if answer.is_error and not args.json:
        _refused(answer)
    told = answer.json()
    data = told.get("data") or {}
    if args.json:
        print(json.dumps({"message": told.get("message"), **data}, ensure_ascii=False))
        sys.exit(1 if answer.is_error or data.get("status") == "failed" else 0)
    where = f"{data['name']} (id {data['chat']})"
    if data["status"] == "answered":
        print(data["answer"])
    elif data["status"] == "sent":
        print(f"{where} has the message.")
    elif data["status"] == "asking":
        print(f"{where} waits for someone to answer it in the app: {data['detail']}")
    else:
        abort(f"{where} failed: {data['detail']}")


def _deliver() -> None:
    with _backend(None) as client, client.stream("POST", _MESSAGES, json={**json.load(sys.stdin), "steps": True}) as answer:
        for line in answer.iter_lines():
            print(json.dumps(json.loads(line)), flush=True)
    if answer.is_error:
        sys.exit(1)


def _print_clients() -> None:
    connected = _data_of("/clients")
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
    if plan:
        switching = [sys.executable, "-P", "-m", TOOLS_MODULE, "update"]
        print(json.dumps({"command": switching if repo.needs_other_python() else repo.upgrade_command()}))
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
    add_chat_commands(commands)
    commands.add_parser("update").add_argument("--plan", action="store_true")
    commands.add_parser("upgrade-here")
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "doctor":
        _doctor(args.port)
    elif args.command == "clients":
        _print_clients()
    elif args.command == "list":
        _print_list(args)
    elif args.command == "send":
        _send(args)
    elif args.command == "deliver":
        _deliver()
    elif args.command == "update":
        _update(args.plan)
    elif _upgrade_here():
        sys.exit(UPGRADED)


if __name__ == "__main__":
    main()
