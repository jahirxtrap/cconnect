"""Claude Agent SDK lifecycle: subscription auth and auto-update on startup."""

import asyncio
import importlib.metadata
import os
import subprocess
import sys
from typing import Optional

from loguru import logger

from core import packages

SDK_PACKAGE = "claude-agent-sdk"
SDK_MODULE = "claude_agent_sdk"
SETTING = "sdk_auto_update"
_INHERITED_AUTH = ("ANTHROPIC_API_KEY", "CLAUDE_SECURESTORAGE_CONFIG_DIR")
_installing = asyncio.Lock()
_updating: Optional[asyncio.Task] = None


def ensure_subscription_auth():
    """Drop the credentials the server inherits, so every CLI bills the account CConnect gives it."""
    for name in _INHERITED_AUTH:
        if os.environ.pop(name, None):
            logger.info(f"Removed {name} from the process env; each CLI gets its account's own.")


def installed_version() -> str | None:
    try:
        return importlib.metadata.version(SDK_PACKAGE)
    except importlib.metadata.PackageNotFoundError:
        return None


def loaded_version() -> str | None:
    module = sys.modules.get(SDK_MODULE)
    return getattr(module, "__version__", None) if module else None


async def update_sdk() -> dict:
    """Upgrade the SDK with a fixed argument list (no shell), in a worker thread so it does
    not depend on the event loop type: Windows SelectorEventLoop cannot spawn subprocesses."""
    async with _installing:
        logger.info(f"Updating {SDK_PACKAGE}...")
        result = await asyncio.to_thread(
            subprocess.run,
            packages.install_command(SDK_PACKAGE),
            capture_output=True,
            text=True,
        )
    if result.returncode != 0:
        logger.warning(f"SDK update failed:\n{result.stdout}{result.stderr}")
    status = sdk_status()
    loaded = loaded_version()
    return {
        **status,
        "ok": result.returncode == 0,
        "message": (result.stderr or result.stdout).strip(),
        "changed": loaded is not None and loaded != status["version"],
    }


async def _update_after(ready: asyncio.Task) -> None:
    await asyncio.wait({ready})
    try:
        await update_sdk()
    except OSError as exc:
        logger.warning(f"SDK update failed: {exc}")


def ensure_sdk_installed(after: asyncio.Task) -> None:
    """Checks the SDK is installed; the auto-update runs once `after` is done and loads next start."""
    global _updating
    from services import settings_store

    version = installed_version()
    if version is None:
        raise RuntimeError(f"{SDK_PACKAGE} is not installed. Run: {' '.join(packages.install_command(SDK_PACKAGE))}")
    logger.info(f"{SDK_PACKAGE} ready (v{version}).")
    if settings_store.get(SETTING):
        _updating = asyncio.create_task(_update_after(after))


async def update_settled() -> None:
    """Waits for the update started at startup, so stopping the server never cuts an install half done."""
    if _updating is not None:
        await asyncio.wait({_updating})


def sdk_status() -> dict:
    return {"package": SDK_PACKAGE, "version": installed_version()}
