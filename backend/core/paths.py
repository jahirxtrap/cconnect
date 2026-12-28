"""Every path the backend owns, grouped by what the data is."""

import os
import shutil
import stat
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGE_DIR.parent

INSTALLED = not (BACKEND_DIR / "pyproject.toml").exists()
"""True when imported from a wheel rather than from a source tree."""

CHECKOUT_ENV_FILE = BACKEND_DIR / ".env"
if not INSTALLED:
    load_dotenv(CHECKOUT_ENV_FILE)

HOME_DATA_DIR = Path.home() / ".cconnect" / "data"

CLAUDE_FOLDER = ".claude"
_CLAUDE_CONFIG_DIR = os.environ.get("CLAUDE_CONFIG_DIR")
CLAUDE_HOME = Path(_CLAUDE_CONFIG_DIR) if _CLAUDE_CONFIG_DIR else Path.home() / CLAUDE_FOLDER
CLAUDE_JSON = (Path(_CLAUDE_CONFIG_DIR) if _CLAUDE_CONFIG_DIR else Path.home()) / ".claude.json"
CLAUDE_INSTALLED_PLUGINS = CLAUDE_HOME / "plugins" / "installed_plugins.json"

DATA_DIR = Path(
    os.environ.get("CCONNECT_DATA_DIR") or (HOME_DATA_DIR if INSTALLED else BACKEND_DIR / "data")
)

CONFIG_DIR = DATA_DIR / "config"
STATE_DIR = DATA_DIR / "state"
LOGS_DIR = DATA_DIR / "logs"
SHARED_DIR = Path(os.environ.get("CCONNECT_SHARED_DIR") or DATA_DIR / "shared")
TRASH_DIR = DATA_DIR / "trash"
AGENTS_DIR = DATA_DIR / "agents"
WORKING_DIR = STATE_DIR if INSTALLED else BACKEND_DIR

CACHE_DIR = Path(os.environ.get("CCONNECT_CACHE_DIR") or DATA_DIR.parent / "cache")

PROMPTS_DIR = PACKAGE_DIR / "prompts"
SCRIPTS_DIR = PACKAGE_DIR / "scripts"
CAPTURE_DIR = PACKAGE_DIR / "capture"
BUILTIN_PACKS_DIR = PACKAGE_DIR / "packs"
CHAT_MOD_DIR = PACKAGE_DIR / "chat_mod"
TERMINAL_MOD_DIR = PACKAGE_DIR / "terminal_mod"
DATABASE_ENGINES_FILE = PACKAGE_DIR / "databases" / "engines.json"
FILE_CONTENTS_FILE = PACKAGE_DIR / "files" / "contents.json"
MEDIA_FORMATS_FILE = PACKAGE_DIR / "media" / "formats.json"
ARCHIVE_FORMATS_FILE = PACKAGE_DIR / "archives" / "formats.json"
DEVICE_TOOLS_FILE = PACKAGE_DIR / "devices" / "tools.json"
DEVICE_PROFILES_FILE = PACKAGE_DIR / "devices" / "profiles.json"
CONNECTION_TOOLS_FILE = PACKAGE_DIR / "connections" / "tools.json"
MIGRATIONS_DIR = PACKAGE_DIR / "migrations"
ENV_FILE = CONFIG_DIR / ".env"
SECRET_ENV_FILES = (ENV_FILE,) if INSTALLED else (CHECKOUT_ENV_FILE, ENV_FILE)

DB_FILE = CONFIG_DIR / "cconnect.db"
ACCOUNTS_DIR = CONFIG_DIR / "accounts"
USER_PROMPT_FILE = CONFIG_DIR / "prompts" / "USER.md"
COMMIT_PROMPT_FILE = CONFIG_DIR / "prompts" / "COMMIT.md"
PROJECT_PROMPTS_DIR = CONFIG_DIR / "prompts" / "projects"
PACKS_DIR = CONFIG_DIR / "packs"

RUNTIME_FILE = STATE_DIR / ".runtime"
RESTART_FLAG = STATE_DIR / ".restart"
STOP_FLAG = STATE_DIR / ".stop"
SUPERVISOR_DOOR_FILE = STATE_DIR / ".supervisor"
DETACHED_PID_FILE = STATE_DIR / ".detached.pid"
DETACHED_PROVIDER_FILE = STATE_DIR / ".detached.provider"
UPGRADE_FLAG = STATE_DIR / ".upgrade"
AI_WORKDIR = Path(os.environ.get("AI_WORKDIR") or STATE_DIR / "internal_task")

NETWORK_STATE_FILE = CACHE_DIR / "network_state.json"
CONTEXT_WINDOWS_FILE = CACHE_DIR / "context_windows.json"
BROWSER_PROFILE_DIR = Path(os.environ.get("BROWSER_PROFILE_DIR") or CACHE_DIR / "browser")
ANDROID_TOOLS_DIR = CACHE_DIR / "android"
IOS_TOOLS_DIR = CACHE_DIR / "ios"
IOS_IMAGES_DIR = IOS_TOOLS_DIR / "devimages"
CONNECTION_TOOLS_DIR = CACHE_DIR / "connections"

SERVER_LOG_FILE = LOGS_DIR / "server.jsonl"
PREVIOUS_SERVER_LOG_FILE = LOGS_DIR / "server.prev.jsonl"
DETACHED_LOG_FILE = LOGS_DIR / "detached.log"
PREVIOUS_DETACHED_LOG_FILE = LOGS_DIR / "detached.prev.log"
UPDATE_LOG_FILE = LOGS_DIR / "update.log"


def is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        return bool(os.stat(path, follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except (OSError, AttributeError):
        return False


def unlink_dir(target: Path) -> None:
    """Detach a link without touching what it points at."""
    if not target.exists() and not target.is_symlink():
        return
    if sys.platform == "win32":
        subprocess.run(
            ["cmd", "/c", "rmdir", str(target)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        target.unlink()


def remove_tree(target: Path) -> bool:
    for item in target.rglob("*"):
        if item.is_file() and not os.access(item, os.W_OK):
            item.chmod(stat.S_IWRITE)
    shutil.rmtree(target, ignore_errors=True)
    return not target.exists()


def tree_size(target: Path) -> int:
    total = 0
    for folder, _, files in os.walk(target):
        for name in files:
            with suppress(OSError):
                total += os.stat(os.path.join(folder, name)).st_size
    return total


OWNED_DIRS = (
    CONFIG_DIR,
    STATE_DIR,
    CACHE_DIR,
    LOGS_DIR,
    SHARED_DIR,
    TRASH_DIR,
    PROJECT_PROMPTS_DIR,
    PACKS_DIR,
    AI_WORKDIR,
)


def ensure_dirs() -> None:
    for directory in OWNED_DIRS:
        directory.mkdir(parents=True, exist_ok=True)


ensure_dirs()
