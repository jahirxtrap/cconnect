"""Local MCP servers a chat's CLI reaches through the backend, each started the first time the chat uses it."""

import asyncio
import dataclasses
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anyio
import anyio.abc
import mcp.types as types
import psutil
from loguru import logger
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.client import Client
from mcp.client.oauth import OAuthError
from mcp.client.session import ClientRequestContext
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.shared.exceptions import MCPError
from mcp.shared.message import ServerMessageMetadata
from mcp_types import CLIENT_CAPABILITIES_META_KEY, CLIENT_INFO_META_KEY, PROTOCOL_VERSION_META_KEY
from mcp_types.version import HANDSHAKE_PROTOCOL_VERSIONS, MODERN_PROTOCOL_VERSIONS
from pydantic import TypeAdapter

from core import paths
from core.background import spawn
from core.config import PORT
from core.db import Session
from core.models import McpCatalog
from services import accounts, claude_assets, files, mcp_remote

PATH = "/api/mcp/lazy"
CONFIGS_DIR = paths.STATE_DIR / "mcp-configs"
SPAWN_MARKER = "CCONNECT_MCP_SPAWN"
SPAWN_NAME = "CCONNECT_MCP_NAME"
USER_SETTINGS = "user"

_SOURCES = frozenset({"user", "local", "plugin"})
_USER_CONFIG = "user_config."
_CONFIG_FLAG = "mcp-config"
_PLACEHOLDER = re.compile(r"\$\{([^}]*)\}")
_FALLBACK = ":-"
_CLI_DROPPED = ("CLAUDE_CODE_SDK_READS_SESSION_STATE", "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE")
_SDK_ENV = {"CLAUDE_CODE_ENTRYPOINT": "sdk-py"}
_ENTRY_KEYS = ("timeout",)
_LISTS = {"tools": "tools/list", "prompts": "prompts/list", "resources": "resources/list", "resourceTemplates": "resources/templates/list"}
_FORWARDED = {
    "tools/call": types.CallToolRequestParams,
    "prompts/get": types.GetPromptRequestParams,
    "resources/read": types.ReadResourceRequestParams,
    "resources/subscribe": types.SubscribeRequestParams,
    "resources/unsubscribe": types.UnsubscribeRequestParams,
    "completion/complete": types.CompleteRequestParams,
}
_LOG_LEVEL = "logging/setLevel"
_SKILLS_EXTENSION = "io.modelcontextprotocol/skills"
_SKILLS = "skills"
_SKILLS_LIST = "skills/list"
_SKILLS_GET = "skills/get"
_DISCOVER = "server/discover"
_MODERN = "modern"
_CALLER_META = (PROTOCOL_VERSION_META_KEY, CLIENT_INFO_META_KEY, CLIENT_CAPABILITIES_META_KEY)
_CHANGE_STREAMS = ("listChanged", "subscribe")
_PROBE_TIMEOUT = 10.0
_VERSION_HEADER = b"mcp-protocol-version"
_UNSUPPORTED_VERSION = json.dumps({
    "jsonrpc": "2.0",
    "id": None,
    "error": {"code": types.INVALID_REQUEST, "message": f"Unsupported protocol version; supported: {', '.join(HANDSHAKE_PROTOCOL_VERSIONS)}"},
}).encode()
_RAW = TypeAdapter(dict[str, Any])
_LAUNCHERS = frozenset({"uvx", "uv", "npx", "npm", "pnpm", "bunx", "cmd", "conhost", "sh", "bash"})
_LAUNCHER_SCRIPTS = ("npx-cli.js", "npm-cli.js", "pnpm.cjs")
_CONSOLE_HOST = "conhost"
_MAX_BODY = 64 * 1024 * 1024
_BUILDS = asyncio.Semaphore(2)


@dataclass(frozen=True, eq=False)
class Spec:
    name: str
    label: str
    command: str
    args: tuple[str, ...]
    env: dict[str, str]
    entry: dict[str, Any]
    key: str
    plugin: str | None = None
    remote: claude_assets.RemoteMcp | None = None


@dataclass
class Launch:
    command: str
    args: tuple[str, ...]
    env: dict[str, str] = field(default_factory=dict)


_catalogs: dict[str, dict[str, Any]] = {}
_borrowed: set[str] = set()
_direct: dict[str, Launch] = {}
_building: set[str] = set()
_served: dict[str, _Served] = {}
_links: set[_Link] = set()
_configs: set[Path] = set()


def _expand(text: str, known: dict[str, str]) -> str | None:
    missing: list[str] = []

    def value(match: re.Match) -> str:
        name, separator, fallback = match.group(1).partition(_FALLBACK)
        if name in known:
            return known[name]
        if separator:
            return fallback
        missing.append(name)
        return ""

    expanded = _PLACEHOLDER.sub(value, text)
    return None if missing else expanded


def _plugin_vars(plugin: dict | None) -> dict[str, str]:
    if not plugin:
        return {}
    return {"CLAUDE_PLUGIN_ROOT": str(plugin["install_path"]), "CLAUDE_PLUGIN_DATA": str(claude_assets.plugin_data_dir(plugin))}


def _option_vars(plugin: dict | None, env: dict[str, str]) -> dict[str, str]:
    if not plugin:
        return {}
    values = claude_assets.option_values(plugin, env.get(accounts.SECURE_STORAGE_VAR))
    return {f"{_USER_CONFIG}{key}": value for key, value in values.items()}


def _expanded(cfg: dict[str, Any], known: dict[str, str]) -> tuple[str, list[str], dict[str, str]] | None:
    command = _expand(cfg["command"], known)
    args = [_expand(str(arg), known) for arg in cfg.get("args") or []]
    own = {str(name): _expand(str(value), known) for name, value in (cfg.get("env") or {}).items()}
    if command is None or None in args or None in own.values():
        return None
    return command, args, own


def _offered(cwd: str) -> list[claude_assets.DeclaredMcp]:
    return [server for server in claude_assets.declared_mcp(cwd) if server.source in _SOURCES and server.enabled and not server.muted]


def _handed_config(server: claude_assets.DeclaredMcp, env: dict[str, str]) -> dict[str, Any] | None:
    """A server's config as the CLI takes it in an argument, with what only its plugin knows filled in."""
    if server.plugin is None:
        return server.config
    plugin = _plugin_vars(server.plugin)
    known = {**env, **plugin, **_option_vars(server.plugin, env)}
    text = _expand(json.dumps(server.config), {name: json.dumps(value)[1:-1] for name, value in known.items()})
    if text is None:
        return None
    cfg = json.loads(text)
    return {**cfg, "env": {**plugin, **(cfg.get("env") or {})}} if claude_assets.mcp_kind(cfg) == "stdio" else cfg


def _handed(cwd: str, env: dict[str, str]) -> dict[str, dict[str, Any]]:
    configs = {server.name: _handed_config(server, env) for server in _offered(cwd)}
    return {name: cfg for name, cfg in configs.items() if cfg is not None}


def _remote_spec(server: claude_assets.DeclaredMcp, remote: claude_assets.RemoteMcp) -> Spec:
    key = hashlib.sha256(json.dumps([server.name, remote.kind, remote.url, remote.headers], sort_keys=True).encode()).hexdigest()
    entry = {name: server.config[name] for name in _ENTRY_KEYS if name in server.config}
    return Spec(server.name, server.label, "", (), {}, entry, key, (server.plugin or {}).get("name"), remote)


def _specs(cwd: str, env: dict[str, str]) -> list[Spec]:
    specs = []
    held = mcp_remote.held_urls()
    for server in _offered(cwd):
        cfg = server.config
        remote = claude_assets.remote_mcp(cfg)
        if remote is not None and remote.url in held:
            specs.append(_remote_spec(server, remote))
            continue
        if (cfg.get("type") or "stdio") != "stdio" or not isinstance(cfg.get("command"), str):
            continue
        plugin = _plugin_vars(server.plugin)
        options = _option_vars(server.plugin, env)
        launch = _expanded(cfg, {**env, **plugin, **options})
        if launch is None:
            continue
        shape = _expanded(cfg, {**env, **plugin, **{name: f"${{{name}}}" for name in options}})
        key = hashlib.sha256(json.dumps([server.name, *shape, plugin], sort_keys=True).encode()).hexdigest()
        command, args, own = launch
        entry = {name: cfg[name] for name in _ENTRY_KEYS if name in cfg}
        specs.append(Spec(server.name, server.label, command, tuple(args), {**plugin, **own}, entry, key, (server.plugin or {}).get("name")))
    return specs


def _load_catalogs(specs: list[Spec]) -> None:
    wanted = [spec for spec in specs if spec.key not in _catalogs]
    if not wanted:
        return
    with Session() as session:
        for row in session.query(McpCatalog).filter(McpCatalog.key.in_([spec.key for spec in wanted])):
            _catalogs[row.key] = row.catalog
        missing = {spec.name: spec.key for spec in wanted if spec.key not in _catalogs}
        if not missing:
            return
        earlier = session.query(McpCatalog).filter(McpCatalog.name.in_(list(missing))).order_by(McpCatalog.updated_at)
        for row in earlier:
            _catalogs[missing[row.name]] = row.catalog
            _borrowed.add(missing[row.name])


def _store(spec: Spec, catalog: dict[str, Any]) -> None:
    _catalogs[spec.key] = catalog
    _borrowed.discard(spec.key)
    with Session() as session:
        stale = session.query(McpCatalog).filter(McpCatalog.name == spec.name, McpCatalog.key != spec.key)
        for (key,) in stale.with_entities(McpCatalog.key):
            _catalogs.pop(key, None)
        stale.delete()
        session.merge(McpCatalog(key=spec.key, name=spec.name, catalog=catalog, updated_at=datetime.now(UTC)))
        session.commit()


def _spawn_env(base: dict[str, str], spec: Spec, cwd: str, session_id: str | None) -> dict[str, str]:
    env = {name: value for name, value in base.items() if name not in _CLI_DROPPED}
    env.update(CLAUDECODE="1", CLAUDE_PROJECT_DIR=cwd)
    if session_id:
        env["CLAUDE_CODE_SESSION_ID"] = session_id
    env.update(spec.env)
    return env


def _short_name(process: psutil.Process) -> str:
    return process.name().lower().removesuffix(".exe").split(" ", 1)[0]


def _is_launcher(process: psutil.Process) -> bool:
    name = _short_name(process)
    if name in _LAUNCHERS:
        return True
    return name == "node" and any(part.endswith(_LAUNCHER_SCRIPTS) for part in process.cmdline()[1:2])


def _launched(marker: str) -> Launch | None:
    """What a launcher ended up running: the first process below it that is not one itself."""
    try:
        tree = psutil.Process().children(recursive=True)
    except psutil.Error:
        return None
    marked: dict[int, psutil.Process] = {}
    for process in tree:
        with suppress(psutil.Error):
            if process.environ().get(SPAWN_MARKER) == marker:
                marked[process.pid] = process
    try:
        roots = [process for process in marked.values() if process.ppid() not in marked]
        if len(roots) != 1:
            return None
        node = roots[0]
        while _is_launcher(node):
            below = [child for child in node.children() if child.pid in marked and _short_name(child) != _CONSOLE_HOST]
            if len(below) != 1:
                return None
            node = below[0]
        if node is roots[0]:
            return None
        with node.oneshot():
            return Launch(node.exe(), tuple(node.cmdline()[1:]), node.environ())
    except psutil.Error:
        return None


def _wire(model: Any) -> dict[str, Any]:
    return model.model_dump(by_alias=True, mode="json", exclude_none=True)


def offers_skills(catalog: dict[str, Any]) -> bool:
    return catalog.get(_SKILLS) is not None


async def _pages(session: ClientSession, key: str, method: str) -> list[Any]:
    items: list[Any] = []
    cursor = None
    while True:
        params = {"cursor": cursor} if cursor else None
        page = await session.send_request(types.Request[dict[str, Any] | None, str](method=method, params=params), _RAW)
        items.extend(page.get(key) or [])
        cursor = page.get("nextCursor")
        if not cursor:
            return items


async def _read_lists(session: ClientSession, capabilities: types.ServerCapabilities) -> dict[str, Any]:
    offered = {
        "tools": capabilities.tools is not None,
        "prompts": capabilities.prompts is not None,
        "resources": capabilities.resources is not None,
        "resourceTemplates": capabilities.resources is not None,
    }
    lists: dict[str, Any] = {}
    for key, method in _LISTS.items():
        try:
            lists[key] = await _pages(session, key, method) if offered[key] else []
        except MCPError as exc:
            if exc.error.code != types.METHOD_NOT_FOUND:
                raise
            lists[key] = []
    return lists


@asynccontextmanager
async def _modern(spec: Spec, env: dict[str, str], cwd: str) -> AsyncGenerator[Client]:
    params = StdioServerParameters(command=spec.command, args=list(spec.args), env=env, cwd=cwd, encoding_error_handler="replace")
    with open(os.devnull, "w", encoding="utf-8") as errlog:
        async with Client(stdio_client(params, errlog=errlog), mode="auto", read_timeout_seconds=_PROBE_TIMEOUT) as client:
            yield client


async def skills_listed(client: Client) -> list[Any] | None:
    if _SKILLS_EXTENSION not in (client.server_capabilities.extensions or {}):
        return None
    with suppress(MCPError):
        return await _pages(client.session, _SKILLS, _SKILLS_LIST)
    return []


async def _modern_list(session: ClientSession, key: str, method: str) -> dict[str, Any]:
    first: dict[str, Any] = {}
    items: list[Any] = []
    cursor = None
    while True:
        params = {"cursor": cursor} if cursor else None
        page = await session.send_request(types.Request[dict[str, Any] | None, str](method=method, params=params), _RAW)
        first = first or page
        items.extend(page.get(key) or [])
        cursor = page.get("nextCursor")
        if not cursor:
            return {**{name: value for name, value in first.items() if name != "nextCursor"}, key: items}


def _relayable(discovered: types.DiscoverResult) -> dict[str, Any]:
    wire = _wire(discovered)
    capabilities = wire.get("capabilities") or {}
    for name in ("tools", "prompts", "resources"):
        if isinstance(capabilities.get(name), dict):
            capabilities[name] = {key: value for key, value in capabilities[name].items() if key not in _CHANGE_STREAMS}
    return wire


async def _modern_snapshot(client: Client) -> dict[str, Any] | None:
    """What a server with skills answers in the 2026 protocol, replayed to the CLI without starting it."""
    discovered = client.session.discover_result
    capabilities = client.server_capabilities
    if discovered is None or _SKILLS_EXTENSION not in (capabilities.extensions or {}):
        return None
    offered = {"tools": capabilities.tools, "prompts": capabilities.prompts, "resources": capabilities.resources}
    offered["resourceTemplates"] = capabilities.resources
    snapshot: dict[str, Any] = {_DISCOVER: _relayable(discovered)}
    for key, method in {**_LISTS, _SKILLS: _SKILLS_LIST}.items():
        if key != _SKILLS and offered[key] is None:
            continue
        try:
            snapshot[method] = await _modern_list(client.session, key, method)
        except MCPError as exc:
            if exc.error.code != types.METHOD_NOT_FOUND:
                raise
    return snapshot


def _skills_in(modern: dict[str, Any] | None) -> list[Any] | None:
    return None if modern is None else (modern.get(_SKILLS_LIST) or {}).get(_SKILLS) or []


async def _modern_of(spec: Spec, env: dict[str, str], cwd: str) -> dict[str, Any] | None:
    try:
        async with _modern(spec, env, cwd) as client:
            return await _modern_snapshot(client)
    except Exception:
        return None


def _local(cwd: str) -> tuple[list[Spec], dict[str, str]]:
    base = {**os.environ, **_SDK_ENV}
    specs = [spec for spec in _specs(cwd, base) if spec.remote is None]
    _load_catalogs(specs)
    return specs, base


async def local_skills(cwd: str) -> dict[str, list[Any]]:
    specs, base = await asyncio.to_thread(_local, cwd)
    found = {}
    for spec in specs:
        catalog = _catalogs.get(spec.key)
        if catalog is None or _SKILLS not in catalog or spec.key in _borrowed:
            _build_later(spec, base, cwd)
        if catalog is not None and catalog.get(_SKILLS):
            found[spec.name] = catalog[_SKILLS]
    return found


async def read_local(name: str, uri: str, cwd: str) -> types.ReadResourceResult | None:
    specs, base = await asyncio.to_thread(_local, cwd)
    spec = next((spec for spec in specs if spec.name == name), None)
    if spec is None:
        return None
    async with _modern(spec, _spawn_env(base, spec, cwd, None), cwd) as client:
        return await client.read_resource(uri)


class _Upstream:
    """The real server process and its client session, owned by one task from start to close."""

    def __init__(self, spec: Spec, env: dict[str, str], cwd: str, link: _Link | None = None, modern: bool = False):
        self.spec = spec
        self.env = env
        self.cwd = cwd
        self.link = link
        self.modern = modern
        self.session: ClientSession | None = None
        self.client: Client | None = None
        self.initialized: types.InitializeResult | None = None
        self.error: BaseException | None = None
        self.ready = anyio.Event()
        self.stop = anyio.Event()
        self.done = anyio.Event()

    def _params(self) -> tuple[StdioServerParameters, str | None]:
        marker = uuid.uuid4().hex
        spawned = {SPAWN_MARKER: marker, SPAWN_NAME: self.spec.label}
        direct = _direct.get(self.spec.key)
        if direct is not None and Path(direct.command).is_file():
            env = {**self.env, **direct.env, **spawned}
            return StdioServerParameters(command=direct.command, args=list(direct.args), env=env, cwd=self.cwd, encoding_error_handler="replace"), None
        env = {**self.env, **spawned}
        return StdioServerParameters(command=self.spec.command, args=list(self.spec.args), env=env, cwd=self.cwd, encoding_error_handler="replace"), marker

    def _callbacks(self) -> dict[str, Any]:
        link = self.link
        if link is None or link.connection is None:
            return {}
        caps = link.connection.client_capabilities or types.ClientCapabilities()
        out: dict[str, Any] = {"logging_callback": link.on_log, "message_handler": link.on_message}
        if caps.elicitation is not None:
            out["elicitation_callback"] = link.on_elicit
        if caps.sampling is not None:
            out["sampling_callback"] = link.on_sample
            out["sampling_capabilities"] = caps.sampling
        if caps.roots is not None:
            out["list_roots_callback"] = link.on_roots
        return out

    async def _run_remote(self, remote: claude_assets.RemoteMcp) -> None:
        async with mcp_remote.transport(remote, mcp_remote.auth_for(remote.url)) as (read, write):
            async with ClientSession(read, write, **self._callbacks()) as session:
                self.initialized = await session.initialize()
                await self._hold(session, None, None)

    async def _run_local(self, params: StdioServerParameters, marker: str | None) -> None:
        with open(os.devnull, "w", encoding="utf-8") as errlog:
            if self.modern:
                async with Client(stdio_client(params, errlog=errlog), mode="auto") as client:
                    self.client = client
                    await self._hold(client.session, params, marker)
            else:
                async with stdio_client(params, errlog=errlog) as (read, write):
                    async with ClientSession(read, write, **self._callbacks()) as session:
                        self.initialized = await session.initialize()
                        await self._hold(session, params, marker)

    async def run(self) -> None:
        remote = self.spec.remote
        params, marker = (None, None) if remote is not None else self._params()
        try:
            await (self._run_remote(remote) if remote is not None else self._run_local(params, marker))
        except BaseException as exc:
            self.error = exc
            if marker is None and remote is None:
                _direct.pop(self.spec.key, None)
            if not isinstance(exc, Exception):
                raise
        finally:
            self.session = None
            self.client = None
            self.ready.set()
            self.done.set()

    async def _hold(self, session: ClientSession, params: StdioServerParameters | None, marker: str | None) -> None:
        if marker is not None:
            launched = await asyncio.to_thread(_launched, marker)
            if launched is not None:
                spawned = params.env or {}
                delta = {name: value for name, value in launched.env.items() if name != SPAWN_MARKER and spawned.get(name) != value}
                _direct[self.spec.key] = Launch(launched.command, launched.args, delta)
        self.session = session
        self.ready.set()
        await self.stop.wait()

    async def request(self, method: str, params: dict[str, Any] | None, progress: Any = None) -> dict[str, Any]:
        if self.session is None:
            raise MCPError(code=types.INTERNAL_ERROR, message=f"{self.spec.name} is not running")
        request = types.Request[dict[str, Any] | None, str](method=method, params=params)
        try:
            return await self.session.send_request(request, _RAW, progress_callback=progress)
        except OAuthError as exc:
            raise MCPError(code=types.INTERNAL_ERROR, message=str(exc)) from exc

    async def close(self) -> None:
        self.stop.set()
        with anyio.CancelScope(shield=True):
            await self.done.wait()


class _Link:
    """One CLI session on one server: the process it starts on first use and the messages that flow back."""

    def __init__(self, served: _Served, connection: Any | None):
        self.served = served
        self.connection = connection
        self.inflight: list[ServerRequestContext] = []
        self.upstream: _Upstream | None = None
        self.level: str | None = None
        self.used_at = time.monotonic()
        self.lock = anyio.Lock()

    async def ensure(self) -> _Upstream:
        async with self.lock:
            if self.upstream is not None and self.upstream.session is not None:
                return self.upstream
            direct = self.served.spec.key in _direct
            upstream = await self._start()
            if upstream.session is None and direct:
                upstream = await self._start()
            if upstream.session is None:
                raise MCPError(code=types.INTERNAL_ERROR, message=f"{self.served.spec.name} failed to start: {upstream.error!r}")
            self.upstream = upstream
            if self.level is not None:
                await upstream.request(_LOG_LEVEL, {"level": self.level})
        try:
            await self._settle(upstream)
        except Exception as exc:
            logger.debug(f"{self.served.spec.name}: catalog not refreshed: {type(exc).__name__}: {exc}")
        return upstream

    async def _start(self) -> _Upstream:
        served = self.served
        upstream = _Upstream(served.spec, served.env(), served.cwd, self, modern=self.connection is None)
        served.group.start_soon(upstream.run)
        await upstream.ready.wait()
        return upstream

    async def _settle(self, upstream: _Upstream) -> None:
        if upstream.client is not None:
            await self.served.refresh_modern(upstream.client)
            return
        initialized = upstream.initialized
        if initialized is None or upstream.session is None:
            return
        lists = await _read_lists(upstream.session, initialized.capabilities)
        current = self.served.catalog
        fresh = {"initialize": _wire(initialized), **lists, **{key: current[key] for key in (_SKILLS, _MODERN) if key in current}}
        if fresh == current:
            return
        await asyncio.to_thread(_store, self.served.spec, fresh)
        if lists.get("tools") != current.get("tools"):
            await self.connection.send_tool_list_changed()
        if lists.get("prompts") != current.get("prompts"):
            await self.connection.send_prompt_list_changed()
        if lists.get("resources") != current.get("resources") or lists.get("resourceTemplates") != current.get("resourceTemplates"):
            await self.connection.send_resource_list_changed()

    async def stop_upstream(self) -> None:
        async with self.lock:
            upstream, self.upstream = self.upstream, None
        if upstream is not None:
            await upstream.close()

    async def close(self) -> None:
        _links.discard(self)
        await self.stop_upstream()

    async def _back(self, request: Any, result_type: Any) -> Any:
        if self.inflight:
            ctx = self.inflight[-1]
            return await ctx.session.send_request(request, result_type, metadata=ServerMessageMetadata(related_request_id=ctx.request_id))
        return await self.connection.send_request(request, result_type=result_type)

    async def on_elicit(self, cctx: ClientRequestContext, params: types.ElicitRequestParams) -> Any:
        try:
            return await self._back(types.ElicitRequest(params=params), types.ElicitResult)
        except MCPError as exc:
            return exc.error

    async def on_sample(self, cctx: ClientRequestContext, params: types.CreateMessageRequestParams) -> Any:
        result_type = types.CreateMessageResultWithTools if params.tools or params.tool_choice else types.CreateMessageResult
        try:
            return await self._back(types.CreateMessageRequest(params=params), result_type)
        except MCPError as exc:
            return exc.error

    async def on_roots(self, cctx: ClientRequestContext) -> Any:
        try:
            return await self._back(types.ListRootsRequest(), types.ListRootsResult)
        except MCPError as exc:
            return exc.error

    async def on_log(self, params: types.LoggingMessageNotificationParams) -> None:
        notification = types.LoggingMessageNotification(params=params)
        if self.inflight:
            ctx = self.inflight[-1]
            await ctx.session.send_notification(notification, related_request_id=ctx.request_id)
        else:
            await self.connection.notify(notification.method, _wire(params))

    async def on_message(self, message: Any) -> None:
        match message:
            case types.ToolListChangedNotification() | types.PromptListChangedNotification() | types.ResourceListChangedNotification():
                upstream = self.upstream
                if upstream is not None and upstream.session is not None and upstream.initialized is not None:
                    await self._settle(upstream)
            case types.ResourceUpdatedNotification(params=params):
                await self.connection.send_resource_updated(params.uri)
            case types.ElicitCompleteNotification(params=params):
                await self.connection.notify(message.method, _wire(params))
            case Exception():
                logger.debug(f"{self.served.spec.name}: upstream transport error: {message!r}")


class _Proxy(Server):
    def __init__(self, served: _Served):
        initialize = types.InitializeResult.model_validate(served.catalog["initialize"])
        info = initialize.server_info
        super().__init__(
            info.name,
            version=info.version,
            title=info.title,
            description=info.description,
            instructions=initialize.instructions,
            website_url=info.website_url,
            icons=info.icons,
        )
        self.served = served
        self.capabilities = initialize.capabilities
        for key, method in _LISTS.items():
            self.add_request_handler(method, types.PaginatedRequestParams, self._listed(key, method))
        for method, params_type in _FORWARDED.items():
            self.add_request_handler(method, params_type, self._forward)
        if _MODERN in served.catalog:
            self.add_request_handler(_DISCOVER, types.RequestParams, self._discovered)
            self.add_request_handler(_SKILLS_LIST, types.PaginatedRequestParams, self._listed(_SKILLS, _SKILLS_LIST))
            self.add_request_handler(_SKILLS_GET, types.RequestParams, self._forward)
        self.add_request_handler(_LOG_LEVEL, types.SetLevelRequestParams, self._set_level)
        self.add_notification_handler("notifications/roots/list_changed", types.NotificationParams, self._roots_changed)

    def get_capabilities(self, *args: Any, **kwargs: Any) -> types.ServerCapabilities:
        return self.capabilities

    def _listed(self, key: str, method: str) -> Callable:
        async def handler(ctx: ServerRequestContext, params: Any) -> dict[str, Any]:
            modern = self.served.catalog.get(_MODERN) or {}
            if ctx.protocol_version in MODERN_PROTOCOL_VERSIONS and method in modern:
                return modern[method]
            return {key: self.served.catalog.get(key) or []}

        return handler

    async def _discovered(self, ctx: ServerRequestContext, params: Any) -> dict[str, Any]:
        return self.served.catalog[_MODERN][_DISCOVER]

    def _link(self, ctx: ServerRequestContext) -> _Link:
        connection = ctx.session._connection
        link = connection.state.get("link")
        if link is None:
            link = connection.state["link"] = _Link(self.served, connection)
            _links.add(link)
            connection.exit_stack.push_async_callback(link.close)
        return link

    async def _forward(self, ctx: ServerRequestContext, params: Any) -> dict[str, Any]:
        link = self.served.modern_link() if ctx.protocol_version in MODERN_PROTOCOL_VERSIONS else self._link(ctx)
        raw = dict(ctx.params or {})
        meta = {name: value for name, value in (raw.get("_meta") or {}).items() if name not in _CALLER_META}
        token = meta.pop("progressToken", None)
        if meta:
            raw["_meta"] = meta
        else:
            raw.pop("_meta", None)

        async def relay(progress: float, total: float | None, message: str | None) -> None:
            await ctx.session.report_progress(progress, total, message)

        link.inflight.append(ctx)
        try:
            upstream = await link.ensure()
            return await upstream.request(ctx.method, raw or None, relay if token is not None else None)
        finally:
            link.inflight.remove(ctx)
            link.used_at = time.monotonic()

    async def _set_level(self, ctx: ServerRequestContext, params: Any) -> dict[str, Any]:
        link = self._link(ctx)
        link.level = (ctx.params or {}).get("level")
        upstream = link.upstream
        if upstream is not None and upstream.session is not None and link.level is not None:
            await upstream.request(_LOG_LEVEL, {"level": link.level})
        return {}

    async def _roots_changed(self, ctx: ServerRequestContext, params: Any) -> None:
        link = ctx.session._connection.state.get("link")
        upstream = link.upstream if link is not None else None
        if upstream is not None and upstream.session is not None:
            await upstream.session.send_roots_list_changed()


class _Served:
    """One server offered to one CLI over HTTP, alive as long as that CLI."""

    def __init__(self, spec: Spec, base: dict[str, str], cwd: str, session_id: Callable[[], str | None]):
        self.spec = spec
        self.base = base
        self.cwd = cwd
        self.session_id = session_id
        self.token = secrets.token_urlsafe(24)
        self.group: Any = None
        self.manager: StreamableHTTPSessionManager | None = None
        self._modern: _Link | None = None
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    @property
    def catalog(self) -> dict[str, Any]:
        return _catalogs.get(self.spec.key) or {}

    def modern_link(self) -> _Link:
        if self._modern is None:
            self._modern = _Link(self, None)
            _links.add(self._modern)
        return self._modern

    async def refresh_modern(self, client: Client) -> None:
        modern = await _modern_snapshot(client)
        current = self.catalog
        if modern is not None and modern != current.get(_MODERN) and self.spec.key not in _borrowed:
            await asyncio.to_thread(_store, self.spec, {**current, _MODERN: modern, _SKILLS: _skills_in(modern)})

    def env(self) -> dict[str, str]:
        return _spawn_env(self.base, self.spec, self.cwd, self.session_id())

    @property
    def entry(self) -> dict[str, Any]:
        return {"type": "http", "url": f"http://127.0.0.1:{PORT}{PATH}/{self.token}", **self.spec.entry}

    async def start(self) -> None:
        ready = asyncio.Event()
        self._task = asyncio.create_task(self._serve(ready))
        await ready.wait()
        _served[self.token] = self

    async def _serve(self, ready: asyncio.Event) -> None:
        try:
            async with anyio.create_task_group() as group:
                self.group = group
                self.manager = StreamableHTTPSessionManager(
                    app=_Proxy(self), json_response=False, stateless=False, session_idle_timeout=None, max_request_body_size=_MAX_BODY,
                )
                async with self.manager.run():
                    ready.set()
                    await self._stop.wait()
                group.cancel_scope.cancel()
        finally:
            ready.set()

    async def close(self) -> None:
        _served.pop(self.token, None)
        if self._modern is not None:
            await self._modern.close()
        self._stop.set()
        if self._task is not None:
            with anyio.CancelScope(shield=True):
                await self._task


class LazyServers:
    """The servers one CLI gets through the backend, closed with that CLI."""

    def __init__(self, served: list[_Served], handed: dict[str, dict[str, Any]] | None, cwd: str, base: dict[str, str]):
        self._served = served
        self._handed = handed
        self._cwd = cwd
        self._base = base
        self._config: Path | None = None

    def entries(self) -> dict[str, dict]:
        return {**(self._handed or {}), **{served.spec.name: served.entry for served in self._served}}

    async def outdated(self) -> bool:
        """Whether the handed servers, or the remote ones CConnect signs in to, changed since it started."""
        if self._handed is not None and await asyncio.to_thread(_handed, self._cwd, self._base) != self._handed:
            return True
        served = {item.spec.key for item in self._served if item.spec.remote is not None}
        return await asyncio.to_thread(_remote_keys, self._cwd, self._base) != served

    def apply(self, options: Any) -> Any:
        """Hand the servers to the CLI in a private file instead of its arguments."""
        own = options.mcp_servers or {}
        self._config = _write_config({name: entry for name, entry in self.entries().items() if name not in own})
        return dataclasses.replace(options, extra_args={**(options.extra_args or {}), _CONFIG_FLAG: str(self._config)})

    async def prune(self) -> list[str]:
        enabled = {plugin["name"] for plugin in await asyncio.to_thread(claude_assets.list_plugins) if plugin["enabled"]}
        gone = [item for item in self._served if item.spec.plugin is not None and item.spec.plugin not in enabled]
        self._served = [item for item in self._served if item not in gone]
        await asyncio.gather(*(item.close() for item in gone), return_exceptions=True)
        return [item.spec.name for item in gone]

    async def close(self) -> None:
        served, self._served = self._served, []
        await asyncio.gather(*(item.close() for item in served), return_exceptions=True)
        if self._config is not None:
            _configs.discard(self._config)
            self._config.unlink(missing_ok=True)


def _write_config(servers: dict[str, dict]) -> Path:
    CONFIGS_DIR.mkdir(mode=files.PRIVATE_DIR, parents=True, exist_ok=True)
    for stale in CONFIGS_DIR.glob("*.json"):
        if stale not in _configs:
            stale.unlink(missing_ok=True)
    path = CONFIGS_DIR / f"{uuid.uuid4().hex}.json"
    files.write_private(path, json.dumps({"mcpServers": servers}))
    _configs.add(path)
    return path


async def _build(spec: Spec, base: dict[str, str], cwd: str) -> None:
    try:
        async with _BUILDS:
            env = _spawn_env(base, spec, cwd, None)
            upstream = _Upstream(spec, env, cwd)
            catalog: dict[str, Any] | None = None
            async with anyio.create_task_group() as group:
                group.start_soon(upstream.run)
                await upstream.ready.wait()
                try:
                    if upstream.session is not None and upstream.initialized is not None:
                        lists = await _read_lists(upstream.session, upstream.initialized.capabilities)
                        catalog = {"initialize": _wire(upstream.initialized), **lists}
                finally:
                    await upstream.close()
            if catalog is not None:
                modern = None if spec.remote is not None else await _modern_of(spec, env, cwd)
                catalog[_SKILLS] = _skills_in(modern)
                if modern is not None:
                    catalog[_MODERN] = modern
                await asyncio.to_thread(_store, spec, catalog)
    except Exception as exc:
        logger.debug(f"MCP catalog of {spec.name} unavailable: {type(exc).__name__}: {exc}")
    finally:
        _building.discard(spec.key)


def _remote_keys(cwd: str, base: dict[str, str]) -> set[str]:
    specs = [spec for spec in _specs(cwd, base) if spec.remote is not None]
    _load_catalogs(specs)
    return {spec.key for spec in specs if spec.key in _catalogs}


async def prepare(name: str, cwd: str | None) -> None:
    """Read what a remote server offers right after its sign-in, so the next CLI is handed it."""
    folder = claude_assets.project_folder(cwd)
    base = {**os.environ, **_SDK_ENV}
    spec = next((spec for spec in await asyncio.to_thread(_specs, folder, base) if spec.name == name and spec.remote), None)
    if spec is not None:
        await _build(spec, base, folder)


def _build_later(spec: Spec, base: dict[str, str], cwd: str) -> None:
    if spec.key in _building:
        return
    _building.add(spec.key)
    spawn(_build(spec, base, cwd))


async def open_for(options: Any, session_id: Callable[[], str | None]) -> LazyServers | None:
    """Serve local servers through the backend; a CLI that reads no settings gets the rest handed over."""
    cwd = str(options.cwd or "")
    base = {**os.environ, **_SDK_ENV, **(options.env or {})}
    specs = await asyncio.to_thread(_specs, cwd, base)
    await asyncio.to_thread(_load_catalogs, specs)
    served = []
    for spec in specs:
        catalog = _catalogs.get(spec.key)
        relayable = catalog is not None and (not offers_skills(catalog) or _MODERN in catalog)
        if catalog is None or _SKILLS not in catalog or not relayable or spec.key in _borrowed:
            _build_later(spec, base, cwd)
        if relayable:
            item = _Served(spec, base, cwd, session_id)
            await item.start()
            served.append(item)
    handed = None if USER_SETTINGS in (options.setting_sources or []) else await asyncio.to_thread(_handed, cwd, base)
    return LazyServers(served, handed, cwd, base) if served or handed else None


async def release_idle(still_short: Callable[[], bool]) -> None:
    """Stop the server processes no call is using, least recently used first, while ``still_short`` holds."""
    for link in sorted(_links, key=lambda item: item.used_at):
        if not still_short():
            return
        if link.upstream is not None and not link.inflight:
            await link.stop_upstream()


def _find(token: str) -> _Served | None:
    return next((served for key, served in _served.items() if token and hmac.compare_digest(key, token)), None)


async def _answer(send: Any, status: int, body: bytes = b"") -> None:
    headers = [(b"content-type", b"application/json")] if body else []
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def _handshake_era(scope: dict) -> bool:
    """Whether the request speaks a handshake-era protocol version."""
    version = next((value.decode("latin-1") for name, value in scope.get("headers") or [] if name == _VERSION_HEADER), None)
    return version is None or version in HANDSHAKE_PROTOCOL_VERSIONS


async def asgi(scope: dict, receive: Any, send: Any) -> None:
    path = scope.get("path") or ""
    root = scope.get("root_path") or ""
    token = (path[len(root):] if root and path.startswith(root) else path).strip("/").split("/", 1)[0]
    served = _find(token) if scope.get("type") == "http" else None
    if served is None or served.manager is None:
        await _answer(send, 404)
        return
    if not _handshake_era(scope) and _MODERN not in served.catalog:
        await _answer(send, 400, _UNSUPPORTED_VERSION)
        return
    await served.manager.handle_request({**scope, "path": "/", "raw_path": b"/"}, receive, send)
