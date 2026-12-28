"""CConnect — FastAPI application entry point."""

import asyncio
import importlib
import os
import pkgutil
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

import routers as routers_pkg
from core import detached, paths, process_tree
from core.config import PORT, SUPERVISOR_VAR
from core.db import init_db
from core.rate_limit import limiter
from core.responses import api_response
from core.sdk import ensure_sdk_installed, ensure_subscription_auth, update_settled
from middleware.compression import register_compression_middleware
from middleware.error_handler import register_error_handlers
from middleware.public_auth import MCP_PATHS, TOKEN_PATHS, register_public_auth_middleware
from middleware.security import register_security_middleware
from services import (
    accounts,
    agent_mcp,
    chat_list,
    cli_info,
    databases,
    device_screen,
    devices,
    live_sessions,
    mcp_lazy,
    memory_pressure,
    network,
    packs,
    power,
    project_watch,
    provider_bridge,
    public_tunnels,
    settings_store,
    shared_watch,
    system_monitor,
    system_watch,
    temp,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings_store.load()
    await asyncio.to_thread(accounts.purge_forgotten)
    paths.RUNTIME_FILE.write_text(
        f"PORT={PORT}\nPID={os.getpid()}\nSUPERVISOR={os.environ.get(SUPERVISOR_VAR, '')}\nINSTALL={detached.INSTALL}\n",
        encoding="utf-8",
    )
    system_monitor.setup_log_capture(TOKEN_PATHS, MCP_PATHS)
    ensure_subscription_auth()
    ensure_sdk_installed(after=cli_info.refresh())
    await chat_list.hub.start()
    await shared_watch.hub.start()
    await temp.keeper.start()
    await packs.watch.start()
    await project_watch.hub.start()
    await system_watch.hub.start()
    await network.watchdog.start()
    memory_pressure.watch(live_sessions.registry.relieve)
    power.watch.start()
    yield
    await update_settled()
    chat_list.hub.stop()
    shared_watch.hub.stop()
    temp.keeper.stop()
    packs.watch.stop()
    project_watch.hub.stop()
    system_watch.hub.stop()
    network.watchdog.stop()
    await live_sessions.close_processes()
    await provider_bridge.close()
    await public_tunnels.close_all()
    await device_screen.close_all()
    devices.hub.close()
    await asyncio.to_thread(databases.close_all)
    await asyncio.to_thread(process_tree.terminate_descendants)
    paths.RUNTIME_FILE.unlink(missing_ok=True)


app = FastAPI(
    title="CConnect API",
    version="0.1.0",
    description="Remote bridge between the CConnect mobile app and Claude Code",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

app.state.limiter = limiter


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return api_response(status=429)


app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)

register_compression_middleware(app)
register_security_middleware(app)
register_public_auth_middleware(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["ETag"],
)
register_error_handlers(app)

for module_info in pkgutil.iter_modules(routers_pkg.__path__):
    module = importlib.import_module(f"routers.{module_info.name}")
    if hasattr(module, "router"):
        app.include_router(module.router, prefix="/api")

app.mount(agent_mcp.PATH, agent_mcp.asgi)
app.mount(mcp_lazy.PATH, mcp_lazy.asgi)
app.mount(provider_bridge.PATH, provider_bridge.asgi)


@app.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"],
    include_in_schema=False,
)
async def catch_all(request: Request, path: str):
    return api_response(status=404)
