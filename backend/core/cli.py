"""The cconnect command: serves the backend, exposes it, and looks after the install."""

import argparse
import atexit
import ctypes
import getpass
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager, suppress
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psutil
import qrcode
from dotenv import dotenv_values, set_key, unset_key

from core import cli_manager, detached, log_files, paths, process_tree, release, sdk, self_update
from core.access import KEY_HEADER
from core.config import EXPOSE_VAR, PORT, RESTART_EXIT_CODE, SUPERVISOR_VAR
from services import agent_registry, repo, system_monitor

_ENV_PATH = paths.ENV_FILE
_TOKEN_VAR = "PUBLIC_ACCESS_TOKEN"
_SECURITY_KEY_VAR = "SECURITY_KEY"
_HOSTNAME_VAR = "PUBLIC_HOSTNAME"
_LIFELINE_VAR = "CCONNECT_LIFELINE"
_RESUMED_VAR = "CCONNECT_RESUMED"
_PROVIDERS = ("tailscale", "tailnet", "caddy")
_PRIVATE_PROVIDERS = ("tailnet",)
_STOP_TIMEOUT = 10
_ANSWER_TIMEOUT = 10
_THREAD_TERMINATE = 0x0001
_POLL_SECONDS = 0.5
_WINDOWS_APP = "tailscale-ipn.exe"
_MAC_APP = "Tailscale"
_TAILSCALE_WAIT = 30
_SIGNED_OUT = ("NeedsLogin", "NoState")
_STARTING = ("", "NoState")
_APP = "core.app:app"
_COMMANDS = ("run", "expose", "stop", "restart", "status", "clients", "logs", "doctor", "update", "key")
_TOP_FLAGS = ("-h", "--help", "-v", "--version")


def _abort(msg: str) -> None:
    sys.stderr.write(msg.rstrip() + "\n")
    sys.exit(1)


def _persist_in_env(var: str, value: str) -> None:
    set_key(_ENV_PATH, var, value, quote_mode="never", follow_symlinks=True)
    if not paths.INSTALLED and var in dotenv_values(paths.CHECKOUT_ENV_FILE):
        unset_key(paths.CHECKOUT_ENV_FILE, var)


def _ensure_public_token() -> bool:
    """Make sure a Bearer token exists for public exposure. Returns True if just generated."""
    os.environ["CCONNECT_AUTH_ACTIVE"] = "1"
    if os.environ.get(_TOKEN_VAR):
        return False

    token = secrets.token_urlsafe(32)
    _persist_in_env(_TOKEN_VAR, token)
    os.environ[_TOKEN_VAR] = token
    return True


def _ensure_security_key(rotate: bool = False) -> bool:
    """Make sure the key that unlocks the machine's own surface exists. True if just generated."""
    if os.environ.get(_SECURITY_KEY_VAR) and not rotate:
        return False
    key = secrets.token_urlsafe(32)
    _persist_in_env(_SECURITY_KEY_VAR, key)
    os.environ[_SECURITY_KEY_VAR] = key
    return True


def _print_rows(rows: list[tuple[str, str]]) -> None:
    width = max(len(label) for label, _ in rows)
    print("\n" + "\n".join(f"  {label.ljust(width)} : {value}" for label, value in rows) + "\n")


def _security_key_row(generated: bool) -> tuple[str, str]:
    return ("Security key", f"{os.environ[_SECURITY_KEY_VAR]}{' [Auto]' if generated else ''}")


def _print_security_key(generated: bool) -> None:
    _print_rows([_security_key_row(generated)])


def _tailscale_status() -> dict:
    """What `tailscale status` reports, or {} when the CLI is missing or the daemon is down."""
    try:
        result = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}


def _app_running(name: str) -> bool:
    return any(process.info["name"] == name for process in psutil.process_iter(["name"]))


def _open_app(tailscale: str) -> None:
    if sys.platform == "win32":
        app = Path(tailscale).with_name(_WINDOWS_APP)
        if app.is_file() and not _app_running(_WINDOWS_APP):
            subprocess.Popen(
                [*self_update.SHELL, f"Start-Process -FilePath {self_update.quoted(str(app))}"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    elif sys.platform == "darwin" and not _app_running(_MAC_APP):
        subprocess.run(["open", "-a", _MAC_APP], capture_output=True)


def _wait_running() -> None:
    with suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            ["tailscale", "wait", "--timeout", f"{_TAILSCALE_WAIT}s"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=_TAILSCALE_WAIT + _STOP_TIMEOUT,
        )


@contextmanager
def _held_client():
    """Holds a Tailscale IPN bus watch open for the duration."""
    watch = subprocess.Popen(
        ["tailscale", "debug", "watch-ipn"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    try:
        watch.stderr.readline()
        yield
    finally:
        watch.terminate()
        with suppress(subprocess.TimeoutExpired):
            watch.wait(_STOP_TIMEOUT)


@contextmanager
def _tailscale_session():
    """Yields Tailscale's status once it is up, with a client attached throughout."""
    tailscale = shutil.which("tailscale")
    if tailscale is None:
        _abort("Tailscale is not installed. Get it from https://tailscale.com/download and try again.")
    if sys.platform == "darwin":
        _open_app(tailscale)
    with _held_client():
        yield _require_tailscale()
        if sys.platform == "win32":
            _open_app(tailscale)


def _require_tailscale() -> dict:
    status = _tailscale_status()
    if (status.get("BackendState") or "") in _STARTING:
        _wait_running()
        status = _tailscale_status()
    state = status.get("BackendState") or ""
    if not state:
        _abort("Tailscale is installed but not running. Start the Tailscale app or service and try again.")
    if state in _SIGNED_OUT:
        _abort("Tailscale is not signed in. Run 'tailscale up', then try again.")
    if state == "Stopped":
        subprocess.run(
            ["tailscale", "up"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
        )
        status = _tailscale_status()
    return status


def _funnel_hint(output: str) -> str:
    if "funnel" in output.lower() and "https://login.tailscale.com/f/funnel" in output:
        return "Funnel is not enabled for this tailnet. Enable it from the link below and try again.\n"
    return ""


def _start_tailscale_funnel(port: int) -> str:
    """Start Tailscale Funnel in the background and return the public URL."""
    with _tailscale_session() as status:
        try:
            subprocess.run(["tailscale", "funnel", "reset"], capture_output=True, timeout=10)
            result = subprocess.run(
                ["tailscale", "funnel", "--bg", str(port)],
                capture_output=True, text=True, check=True, timeout=20, encoding="utf-8", errors="replace",
            )
        except subprocess.CalledProcessError as exc:
            output = (exc.stderr or "") + (exc.stdout or "")
            _abort(f"{_funnel_hint(output)}tailscale funnel failed:\n{output}")
        except subprocess.SubprocessError as exc:
            _abort(f"tailscale funnel did not answer: {exc}")

    output = (result.stdout or "") + (result.stderr or "")
    match = re.search(r"https://[^\s]+\.ts\.net/?", output)
    if match:
        return match.group(0).rstrip("/")
    host = ((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if host:
        return f"https://{host}"
    _abort(f"could not work out the public URL from tailscale:\n{output}")


def _start_tailscale_serve(port: int) -> str:
    with _tailscale_session() as status:
        host = ((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
        if not host:
            _abort("tailscale did not report a name for this machine.")
        try:
            subprocess.run(["tailscale", "serve", "reset"], capture_output=True, timeout=10)
            result = subprocess.run(
                ["tailscale", "serve", "--bg", str(port)],
                capture_output=True, text=True, check=True, timeout=20, encoding="utf-8", errors="replace",
            )
        except subprocess.CalledProcessError as exc:
            _abort(f"tailscale serve failed:\n{(exc.stderr or '') + (exc.stdout or '')}")
        except subprocess.SubprocessError as exc:
            _abort(f"tailscale serve did not answer: {exc}")
    output = (result.stdout or "") + (result.stderr or "")
    match = re.search(r"https://[^\s]+\.ts\.net/?", output)
    return match.group(0).rstrip("/") if match else f"https://{host}"


def _stop_tailscale_serve() -> None:
    try:
        subprocess.run(["tailscale", "serve", "reset"], capture_output=True, timeout=10)
    except Exception:
        pass


def _stop_tailscale_funnel() -> None:
    """Best-effort shutdown of the background funnel on exit."""
    try:
        subprocess.run(
            ["tailscale", "funnel", "reset"],
            capture_output=True, timeout=10,
        )
    except Exception:
        pass


_EXPOSURE_STOPS = {"tailscale": _stop_tailscale_funnel, "tailnet": _stop_tailscale_serve}


def _drop_on_exit(provider: str | None) -> None:
    if provider in _EXPOSURE_STOPS:
        atexit.register(_EXPOSURE_STOPS[provider])


def _local_ipv4() -> list[str]:
    found = []
    for entries in psutil.net_if_addrs().values():
        for entry in entries:
            if entry.family != socket.AF_INET:
                continue
            with suppress(ValueError):
                found.append(str(ipaddress.ip_address(entry.address)))
    return found


def _public_ipv4() -> str | None:
    """The first globally routable IPv4 among this machine's interfaces."""
    return next((ip for ip in _local_ipv4() if ipaddress.ip_address(ip).is_global), None)


def _dns_label(value: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")[:24]


def _default_public_host() -> str:
    """The sslip.io hostname built from the user name and the public address."""
    address = _public_ipv4()
    if not address:
        _abort(
            "--expose caddy could not derive a hostname: this machine has no globally routable "
            "IPv4, so the sslip.io default would resolve to an address nobody can reach.\n"
            f"Pass --public-host <name> or set {_HOSTNAME_VAR} in .env."
        )
    user = _dns_label(getpass.getuser())
    if not user:
        _abort("--expose caddy could not build a DNS label from the user name. Pass --public-host.")
    return f"{user}-{address.replace('.', '-')}.sslip.io"


def _warn_if_unserved(host: str, port: int) -> None:
    """Warns when the hostname points elsewhere or nothing answers on 443."""
    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(host, None, socket.AF_INET)}
    except OSError:
        print(f"  ! {host} does not resolve yet — the QR will fail until its DNS record exists")
        return
    if not resolved & set(_local_ipv4()):
        print(f"  ! {host} resolves to {', '.join(sorted(resolved))}, none of them this machine")
    with socket.socket() as probe:
        probe.settimeout(1.5)
        if probe.connect_ex(("127.0.0.1", 443)) != 0:
            print(f"  ! nothing is listening on :443 — start the proxy that forwards to :{port}")


def _caddy_url(public_host: str, port: int) -> str:
    host = (public_host or os.environ.get(_HOSTNAME_VAR, "")).strip().rstrip("/")
    if "://" in host:
        host = urlparse(host).netloc
    host = host or _default_public_host()
    _warn_if_unserved(host, port)
    return f"https://{host}"


def _print_qr(payload: str) -> None:
    sys.stdout.flush()
    qr = qrcode.QRCode(border=1)
    qr.add_data(payload)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    sys.stdout.buffer.write(buf.getvalue().encode("utf-8"))
    sys.stdout.buffer.flush()


def _expose(
    provider: str,
    port: int,
    public_host: str = "",
    keep_running: bool = False,
    key_generated: bool = False,
) -> None:
    private = provider in _PRIVATE_PROVIDERS
    generated = False if private else _ensure_public_token()
    if provider == "tailscale":
        public_url = _start_tailscale_funnel(port)
    elif provider == "tailnet":
        public_url = _start_tailscale_serve(port)
    elif provider == "caddy":
        public_url = _caddy_url(public_host, port)
    else:
        _abort(f"unknown --expose provider: {provider}")
        return
    if not keep_running:
        _drop_on_exit(provider)
    os.environ["PUBLIC_URL"] = public_url
    os.environ[EXPOSE_VAR] = provider
    token = "" if private else os.environ[_TOKEN_VAR]
    parsed = urlparse(public_url)
    pub_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    _print_rows([
        ("URL" if private else "Public URL", public_url),
        ("Provider", provider),
        ("Port", str(pub_port)),
        *([] if private else [("Token", f"{token}{' [Auto]' if generated else ''}")]),
        _security_key_row(key_generated),
    ])
    payload = {"url": public_url} if private else {"url": public_url, "token": token}
    _print_qr(json.dumps(payload, separators=(",", ":")))


def _spawn_detached() -> int:
    handle = log_files.append_only(paths.DETACHED_LOG_FILE)
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": handle,
        "stderr": handle,
        "cwd": str(paths.BACKEND_DIR),
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen([sys.executable, "-m", detached.CLI_MODULE], **kwargs)
    paths.DETACHED_PID_FILE.write_text(str(process.pid), encoding="utf-8")
    return process.pid


def _terminate_tree(pid: int) -> None:
    process_tree.terminate(pid, _STOP_TIMEOUT)


def _close_exposure() -> None:
    stop = _EXPOSURE_STOPS.get(detached.provider())
    if stop:
        stop()
    paths.DETACHED_PROVIDER_FILE.unlink(missing_ok=True)


def _serving(port: int) -> bool:
    with suppress(psutil.Error, KeyError, ValueError):
        sockets = psutil.Process(int(detached.runtime()["PID"])).net_connections(kind="tcp")
        return any(sock.status == psutil.CONN_LISTEN and sock.laddr.port == port for sock in sockets)
    return False


def _await_start(pid: int, port: int) -> None:
    while not _serving(port):
        if not psutil.pid_exists(pid):
            paths.DETACHED_PID_FILE.unlink(missing_ok=True)
            _close_exposure()
            _abort(f"the detached backend stopped while starting. See {paths.DETACHED_LOG_FILE}")
        time.sleep(_POLL_SECONDS)


def _supervisor(live: dict[str, str]) -> psutil.Process | None:
    with suppress(KeyError, ValueError):
        return detached.recorded_process(int(live["SUPERVISOR"]))
    return None


def _hand_over() -> None:
    live = detached.runtime()
    if not live:
        return
    supervisor = _supervisor(live)
    if supervisor is None:
        _abort(
            f"a backend is already running (pid {live['PID']}) and cannot be moved to the background. Stop it first."
        )
    print(f"\n  Moving the backend (pid {live['PID']}) to the background.")
    paths.STOP_FLAG.touch()
    with suppress(psutil.NoSuchProcess):
        supervisor.wait()


def _refuse_second() -> None:
    live = detached.runtime()
    if not live:
        return
    how = (
        f"It runs in the background: stop it with {_invocation()} stop."
        if detached.running_pid() is not None
        else "Stop it in its terminal, or move it to the background with --detach."
    )
    _abort(f"a backend is already running (pid {live['PID']} on port {live.get('PORT', '?')}). {how}")


def _stop_detached() -> None:
    pid = detached.running_pid()
    if pid is None:
        print("No detached backend is running.")
    else:
        _terminate_tree(pid)
        if psutil.pid_exists(pid):
            _abort(f"could not stop pid {pid}.")
        print(f"Stopped detached backend (pid {pid}).")
    paths.DETACHED_PID_FILE.unlink(missing_ok=True)
    _close_exposure()


def _invocation() -> str:
    return "cconnect" if paths.INSTALLED else f"{Path(sys.executable).name} run.py"


def _flag_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CConnect backend launcher.")
    parser.add_argument("--expose", choices=list(_PROVIDERS), default="",
                        help="Serve the backend through the given provider: tailnet keeps it "
                             "inside your tailnet, tailscale and caddy publish it.")
    parser.add_argument("--public-host", default="",
                        help="Hostname the reverse proxy serves (--expose caddy). Falls back to "
                             f"{_HOSTNAME_VAR}, then to <user>-<ip>.sslip.io.")
    parser.add_argument("--detach", action="store_true",
                        help="Run in the background and return; the server outlives the terminal.")
    parser.add_argument("--port", type=int, default=None, help=f"Port to serve on instead of {PORT}.")
    parser.add_argument("--stop", action="store_true",
                        help="Stop a backend previously started with --detach.")
    parser.add_argument("--security-key", action="store_true",
                        help="Print the key that unlocks the terminal and ignored files, generating it the first time.")
    parser.add_argument("--rotate", action="store_true",
                        help="With --security-key, replace the existing key instead of printing it.")
    parser.set_defaults(command="", source="", force=False, json=False, follow=False, plan=False)
    return parser


def _command_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cconnect", description="CConnect backend.")
    parser.add_argument("-v", "--version", action="version", version=f"cconnect {release.VERSION}")
    parser.set_defaults(
        expose="", public_host="", detach=False, port=None,
        security_key=False, rotate=False, source="", force=False, json=False, follow=False, plan=False,
    )
    commands = parser.add_subparsers(dest="command")

    run = commands.add_parser("run", help="Serve on this machine and its network. The default.")
    run.add_argument("--detach", action="store_true",
                     help="Run in the background; the server outlives the terminal.")
    run.add_argument("--port", type=int, default=None, help=f"Port to serve on instead of {PORT}.")

    expose = commands.add_parser("expose", help="Serve over the internet, token-gated.")
    expose.add_argument("provider", choices=list(_PROVIDERS))
    expose.add_argument("--public-host", default="",
                        help=f"Hostname the reverse proxy serves (caddy). Falls back to {_HOSTNAME_VAR}, "
                             "then to <user>-<ip>.sslip.io.")
    expose.add_argument("--detach", action="store_true",
                        help="Run in the background; the server outlives the terminal.")
    expose.add_argument("--port", type=int, default=None, help=f"Port to serve on instead of {PORT}.")

    commands.add_parser("stop", help="Stop a backend started with --detach.")

    commands.add_parser("restart", help="Restart the backend that is running.")

    status = commands.add_parser("status", help="Version, where the data lives and what is running.")
    status.add_argument("--json", action="store_true", help="Print it as JSON, for other programs.")

    commands.add_parser("clients", help="The apps connected to the running backend.")

    logs = commands.add_parser("logs", help="Print the server log.")
    logs.add_argument("-f", "--follow", action="store_true", help="Keep printing new entries as they arrive.")

    commands.add_parser("doctor", help="Check what the backend needs on this machine.")

    update = commands.add_parser("update", help="Upgrade this install to the latest release.")
    update.add_argument("--plan", action="store_true",
                        help="Print the upgrade command as JSON instead of running it, for the desktop app.")

    key = commands.add_parser("key", help="Print the key that unlocks the terminal and ignored files.")
    key.add_argument("--rotate", action="store_true",
                     help="Replace the existing key instead of printing it.")
    return parser


def _parse(argv: list[str]) -> argparse.Namespace:
    legacy = bool(argv) and argv[0].startswith("-") and argv[0] not in _TOP_FLAGS
    if legacy:
        args = _flag_parser().parse_args(argv)
        args.command = "key" if args.security_key else "stop" if args.stop else "run"
        return args
    args = _command_parser().parse_args(argv)
    args.expose = getattr(args, "provider", "") or args.expose
    args.command = args.command or "run"
    return args


def _print_status(as_json: bool) -> None:
    live = detached.runtime()
    launcher = detached.running_pid()
    if as_json:
        print(json.dumps({
            "version": release.VERSION,
            "data": str(paths.DATA_DIR),
            "env": str(paths.ENV_FILE),
            "port": int(live.get("PORT") or PORT),
            "pid": int(live.get("PID") or 0) or None,
            "running": bool(live),
            "detached": launcher,
        }))
        return
    rows = [
        ("Version", release.VERSION),
        ("Data", str(paths.DATA_DIR)),
        ("Server", f"pid {live['PID']} on port {live.get('PORT', '?')}" if live else "not running"),
    ]
    if launcher is not None:
        rows.append(("Detached", f"pid {launcher}"))
    _print_rows(rows)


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
        _abort("No backend is running.")
    token = os.environ.get(_TOKEN_VAR)
    key = os.environ.get(_SECURITY_KEY_VAR)
    try:
        answer = httpx.get(
            f"http://127.0.0.1:{live['PORT']}/api/clients",
            headers={**({"Authorization": f"Bearer {token}"} if token else {}), **({KEY_HEADER: key} if key else {})},
            timeout=_ANSWER_TIMEOUT,
        )
        answer.raise_for_status()
    except httpx.HTTPStatusError as exc:
        _abort(f"the backend answered {exc.response.status_code} {exc.response.reason_phrase}.")
    except httpx.HTTPError as exc:
        _abort(f"the backend did not answer: {str(exc) or type(exc).__name__}")
    connected = answer.json()["data"]
    if not connected:
        print("No app is connected.")
        return
    _print_rows([_client_row(client) for client in connected])


def _print_entries(page: dict) -> int:
    for entry in page["items"]:
        stamp = datetime.fromtimestamp(entry["ts"]).strftime("%H:%M:%S")
        print(f"{stamp}  {entry['level']:<8} {entry['message']}", flush=True)
    return page["offset"]


def _print_logs(follow: bool) -> None:
    offset = _print_entries(system_monitor.logs())
    with suppress(KeyboardInterrupt):
        while follow:
            time.sleep(_POLL_SECONDS)
            offset = _print_entries(system_monitor.logs(offset))


def _restart() -> None:
    live = detached.runtime()
    if not live:
        _abort("No backend is running.")
    paths.RESTART_FLAG.touch()
    print(f"Restarting the backend (pid {live['PID']}).")


def _watch_lifeline() -> threading.Thread | None:
    stream = sys.stdin.buffer if sys.stdin else None
    if stream is None:
        return None

    def wait() -> None:
        with suppress(OSError, ValueError):
            while stream.read(4096):
                pass
        paths.STOP_FLAG.touch()

    watcher = threading.Thread(target=wait, name="lifeline", daemon=True)
    watcher.start()
    return watcher


def _end_lifeline(watcher: threading.Thread | None) -> None:
    """Cancels the watcher's pending pipe read and waits for it to end."""
    if watcher is None or not watcher.is_alive() or sys.platform != "win32":
        return
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenThread(_THREAD_TERMINATE, False, watcher.native_id)
    if handle:
        kernel32.CancelSynchronousIo(handle)
        kernel32.CloseHandle(handle)
    watcher.join(_STOP_TIMEOUT)


def _port_taken(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _port_state(port: int) -> str:
    live = detached.runtime()
    if live and int(live.get("PORT") or 0) == port:
        return f"{port}, this backend (pid {live['PID']})"
    return f"{port}, taken by another program" if _port_taken(port) else f"{port}, free"


def _doctor(port: int) -> None:
    system = cli_manager.system_cli()
    tools = agent_registry.node_tools()
    tailscale = (_tailscale_status().get("BackendState") or "installed, not running") if shutil.which("tailscale") else None
    _print_rows([
        ("Version", release.VERSION),
        ("Data", str(paths.DATA_DIR)),
        ("Claude CLI", f"{system} ({cli_manager.cli_version(system) or 'version unknown'})" if system else "not on PATH"),
        ("Bundled CLI", cli_manager.bundled_version() or "missing"),
        ("Agent SDK", sdk.installed_version() or "missing"),
        ("Node.js", " and ".join(tools) if tools else "node or npm missing, agents from npm cannot install"),
        ("Tailscale", tailscale or "not installed"),
        ("Port", _port_state(port)),
        ("Security key", "set" if os.environ.get(_SECURITY_KEY_VAR) else f"not set, run {_invocation()} key"),
    ])


def _stop_running(live: dict[str, str]) -> None:
    if detached.running_pid() is not None:
        _stop_detached()
        return
    supervisor = _supervisor(live)
    if supervisor is None:
        return
    print(f"Stopping the backend (pid {live['PID']}).")
    paths.STOP_FLAG.touch()
    with suppress(psutil.NoSuchProcess):
        supervisor.wait()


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


def _start_over(lifeline: threading.Thread | None) -> None:
    os.environ[_RESUMED_VAR] = "1"
    if lifeline is not None:
        os.environ[_LIFELINE_VAR] = "1"
    sys.stdout.flush()
    sys.stderr.flush()
    os.chdir(paths.BACKEND_DIR)
    os.execv(sys.executable, [sys.executable, "-m", detached.CLI_MODULE, *sys.argv[1:]])


def _update_through(live: dict[str, str], supervisor: psutil.Process) -> None:
    self_update.request(supervisor.pid)
    paths.RESTART_FLAG.touch()
    print(f"The backend (pid {live['PID']}) stops, updates and starts again where it runs.")
    while self_update.upgrading():
        time.sleep(_POLL_SECONDS)


def _refuse_during_update() -> None:
    if self_update.upgrading():
        _abort("CConnect is being updated by the running backend, which starts again when it finishes.")


def _update(plan: bool) -> None:
    if not paths.INSTALLED:
        _abort("this is a git checkout, not an installed release: update it with git pull.")
    command = repo.upgrade_command()
    if plan:
        print(json.dumps({"command": command}))
        return
    _refuse_during_update()
    print(f"Current version: {release.VERSION}")
    print("Checking for updates to latest version...")
    latest, problem = repo.released()
    if latest is None:
        _abort(f"could not check for updates. {problem}")
    if not latest:
        print(f"CConnect is up to date ({release.VERSION})")
        return
    print(f"Updating to {latest}...")
    found = detached.runtime()
    live = found if detached.same_install(found) else {}
    supervisor = _supervisor(live) if live else None
    if supervisor is not None:
        _update_through(live, supervisor)
        if repo.on_disk() != latest:
            _abort(f"the update failed. Log: {paths.UPDATE_LOG_FILE}")
        print(f"CConnect updated to {latest}")
        return
    result = repo.upgrade_in_place()
    if not result["ok"]:
        if result["message"]:
            print(result["message"])
        _abort("the update failed.")
    print(f"CConnect updated to {latest}")
    if live:
        print("The backend that is running keeps the old version until it restarts.")


def main():
    args = _parse(sys.argv[1:])
    port = args.port or PORT
    os.environ["PORT"] = str(port)

    if args.command == "key":
        _print_security_key(_ensure_security_key(args.rotate))
        if args.rotate:
            print("  Every device has to enter it again, and a running backend needs a restart.\n")
        return

    if args.command == "status":
        _print_status(args.json)
        return

    if args.command == "clients":
        _print_clients()
        return

    if args.command == "logs":
        _print_logs(args.follow)
        return

    if args.command == "doctor":
        _doctor(port)
        return

    if args.command == "restart":
        _restart()
        return

    if args.command == "update":
        _update(args.plan)
        return

    if args.command == "stop":
        _stop_detached()
        return

    _refuse_during_update()
    if args.detach:
        running = detached.running_pid()
        if running is not None:
            _abort(f"a detached backend is already running (pid {running}). Use --stop first.")
        _hand_over()
        if _port_taken(port):
            _abort(f"port {port} is taken by another program.")
        system_monitor.reset_log_file()
        key_generated = _ensure_security_key()
        if args.expose:
            _expose(args.expose, port, args.public_host, keep_running=True, key_generated=key_generated)
            paths.DETACHED_PROVIDER_FILE.write_text(args.expose, encoding="utf-8")
        else:
            _print_security_key(key_generated)
        pid = _spawn_detached()
        _await_start(pid, port)
        print(
            f"  Detached   : pid {pid}"
            f"\n  Log        : {paths.DETACHED_LOG_FILE}"
            f"\n  Stop with  : {_invocation()} stop\n"
        )
        return

    if os.environ.pop(_RESUMED_VAR, None):
        _drop_on_exit(args.expose)
    else:
        _refuse_second()
        system_monitor.reset_log_file()
        key_generated = _ensure_security_key()
        if args.expose:
            _expose(args.expose, port, args.public_host, key_generated=key_generated)
        else:
            _print_security_key(key_generated)

    reload = not paths.INSTALLED and sys.platform != "win32"

    cmd = [sys.executable, "-m", "uvicorn", _APP, "--host", "0.0.0.0", "--port", str(port)]
    if reload:
        cmd += ["--reload", "--reload-exclude", str(paths.DATA_DIR), "--reload-exclude", sys.prefix]
    else:
        cmd += ["--workers", "1"]

    paths.RESTART_FLAG.unlink(missing_ok=True)
    paths.STOP_FLAG.unlink(missing_ok=True)
    paths.UPGRADE_FLAG.unlink(missing_ok=True)
    os.environ[SUPERVISOR_VAR] = str(os.getpid())
    lifeline = _watch_lifeline() if os.environ.pop(_LIFELINE_VAR, None) else None
    process_tree.adopt_orphans()
    while True:
        process = subprocess.Popen(cmd, cwd=paths.BACKEND_DIR, stdin=subprocess.DEVNULL)
        asked = False
        stopped = False
        try:
            while True:
                try:
                    process.wait(timeout=_POLL_SECONDS)
                    break
                except subprocess.TimeoutExpired:
                    process_tree.reap_adopted(process.pid)
                    detached.cap_log()
                    asked = paths.RESTART_FLAG.exists()
                    stopped = paths.STOP_FLAG.exists()
                    if asked or stopped:
                        _terminate_tree(process.pid)
                        process.wait()
                        break
        except KeyboardInterrupt:
            _terminate_tree(process.pid)
            break
        process_tree.terminate_descendants()
        if stopped or paths.STOP_FLAG.exists():
            paths.STOP_FLAG.unlink(missing_ok=True)
            break
        if paths.UPGRADE_FLAG.exists() and _upgrade_here() and sys.platform != "win32":
            _start_over(lifeline)
        if asked or paths.RESTART_FLAG.exists():
            paths.RESTART_FLAG.unlink(missing_ok=True)
            continue
        if process.returncode != RESTART_EXIT_CODE:
            break
    process_tree.terminate_descendants()
    _end_lifeline(lifeline)


if __name__ == "__main__":
    main()
