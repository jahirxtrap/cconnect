"""Application configuration loaded from environment variables (.env for local dev)."""

import os
from pathlib import Path
from urllib.parse import urlparse

from core import paths, release

try:
    from dotenv import load_dotenv
    load_dotenv(paths.ENV_FILE)
except ImportError:
    pass

DEFAULT_PORT = 8723
PORT = int(os.environ.get("PORT", str(DEFAULT_PORT)))
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")

SHARED_SCHEME = "cconnect://shared"

SERVER_VERSION = release.VERSION
SUPPORTED_APP = release.SUPPORTED_APP
SUPPORTED_CLI = release.SUPPORTED_CLI

CLAUDE_PROJECTS_DIR = os.environ.get(
    "CLAUDE_PROJECTS_DIR",
    str(paths.CLAUDE_HOME / "projects"),
)

RESTART_EXIT_CODE = 42
SUPERVISOR_VAR = "CCONNECT_SUPERVISOR"
EXPOSE_VAR = "CCONNECT_EXPOSE"
TAILSCALE_DOMAIN = ".ts.net"

DEFAULT_CWD = os.environ.get(
    "DEFAULT_CWD", str(Path.home() if paths.INSTALLED else paths.BACKEND_DIR.parent)
)

_FALLBACK_PERMISSION_MODES = ("default", "acceptEdits", "plan", "dontAsk", "bypassPermissions", "auto")

DEFAULT_PERMISSION_MODE = os.environ.get("DEFAULT_PERMISSION_MODE", "bypassPermissions")
FALLBACK_PERMISSION_MODE = "auto"

_RUNNING_AS_ROOT = getattr(os, "geteuid", lambda: -1)() == 0
DEFAULT_EFFORT = os.environ.get("DEFAULT_EFFORT", "xhigh")

DEFAULT_MODEL = os.environ.get("DEFAULT_MODEL", "default")

MEDIA_LIMIT_BYTES = 24 * 1024 * 1024

BYPASS_MODE = "bypassPermissions"
YOLO_MODE = "yolo"
PLAN_MODE = "plan"
YOLO_ENV = {"CLAUDE_CODE_EVEN_MORE_DANGEROUSLY_SKIP_PERMISSIONS": "1"}
_BY_FREEDOM = (YOLO_MODE, BYPASS_MODE, "auto", "acceptEdits", "default", "dontAsk", PLAN_MODE)

PERMISSION_LABELS = {
    "default": "Default",
    "acceptEdits": "Accept edits",
    PLAN_MODE: "Plan",
    BYPASS_MODE: "Bypass",
    YOLO_MODE: "YOLO",
    "dontAsk": "Don't ask",
    "auto": "Auto",
}

COLORS = ["red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink"]

COMMANDS = [
    {"name": "clear", "description": "Clear this conversation", "kind": "client",
     "require_confirmation": True, "own_description": True},
    {"name": "compact", "description": "Compact the conversation", "kind": "prompt"},
    {"name": "context", "description": "Show context window usage", "kind": "prompt"},
    {"name": "usage", "description": "Show plan token usage", "kind": "usage"},
    {"name": "status", "description": "Show this chat's session, folder, model and account",
     "kind": "session_info", "own_description": True},
    {"name": "reload-plugins", "description": "Reload plugins", "kind": "reload"},
    {"name": "reload-skills", "description": "Reload skills", "kind": "reload"},
    {"name": "reload-session", "description": "Restart this chat's Claude process", "kind": "reload"},
]


def _bypass_refused(account: str | None) -> bool:
    if _RUNNING_AS_ROOT or os.environ.get("CLAUDE_CODE_RESTRICTED") == "1":
        return True
    from services import cli_info

    return cli_info.bypass_disabled(account)


def permission_modes(account: str | None = None) -> tuple[str, ...]:
    """Permission modes from the installed SDK, minus the ones this process cannot use."""
    try:
        from typing import get_args

        from claude_agent_sdk.types import PermissionMode
        modes = tuple(get_args(PermissionMode)) or _FALLBACK_PERMISSION_MODES
    except Exception:
        modes = _FALLBACK_PERMISSION_MODES
    offered = [mode for mode in modes if mode != BYPASS_MODE] if _bypass_refused(account) else list(modes)
    if BYPASS_MODE in offered:
        offered.append(YOLO_MODE)
    return tuple(sorted(offered, key=lambda mode: _BY_FREEDOM.index(mode) if mode in _BY_FREEDOM else len(_BY_FREEDOM)))


def freer(mode: str, other: str) -> bool:
    return mode in _BY_FREEDOM and (other not in _BY_FREEDOM or _BY_FREEDOM.index(mode) < _BY_FREEDOM.index(other))


def resolve_permission_mode(mode: str | None, account: str | None = None) -> str:
    return mode if mode in permission_modes(account) else FALLBACK_PERMISSION_MODE


def cli_permission_mode(mode: str) -> str:
    return BYPASS_MODE if mode == YOLO_MODE else mode


PUBLIC_ACCESS_TOKEN: str | None = (
    os.environ.get("PUBLIC_ACCESS_TOKEN") if os.environ.get("CCONNECT_AUTH_ACTIVE") == "1" else None
)


def _expose_mode() -> str:
    if os.environ.get(EXPOSE_VAR):
        return os.environ[EXPOSE_VAR]
    if not PUBLIC_URL:
        return "local"
    if not (urlparse(PUBLIC_URL).hostname or "").endswith(TAILSCALE_DOMAIN):
        return "caddy"
    return "tailnet" if PUBLIC_ACCESS_TOKEN is None else "tailscale"


EXPOSE_MODE = _expose_mode()

SECURITY_KEY: str | None = os.environ.get("SECURITY_KEY") or None

BROWSER_EXECUTABLE = os.environ.get("BROWSER_EXECUTABLE", "")
BROWSER_DEBUG_PORT = int(os.environ.get("BROWSER_DEBUG_PORT", "9333"))
BROWSER_HEADLESS = os.environ.get("BROWSER_HEADLESS", "1") not in ("0", "false", "False")
BROWSER_QUALITY = max(20, min(95, int(os.environ.get("BROWSER_QUALITY", "70"))))

CONTRACT_CHECK = os.environ.get("CCONNECT_CONTRACT_CHECK") == "1"

__all__ = [
    "PORT",
    "SERVER_VERSION",
    "SUPPORTED_APP",
    "SUPPORTED_CLI",
    "CLAUDE_PROJECTS_DIR",
    "DEFAULT_CWD",
    "DEFAULT_PERMISSION_MODE",
    "FALLBACK_PERMISSION_MODE",
    "resolve_permission_mode",
    "DEFAULT_EFFORT",
    "DEFAULT_MODEL",
    "COLORS",
    "permission_modes",
    "PUBLIC_ACCESS_TOKEN",
    "SECURITY_KEY",
    "BROWSER_EXECUTABLE",
    "BROWSER_DEBUG_PORT",
    "BROWSER_HEADLESS",
    "BROWSER_QUALITY",
    "CONTRACT_CHECK",
]
